"""C99 GEM AES + VDI 3.1 Multi-Window Desktop Hosting Presentation Team 2.0.

Combines two freestanding zero-heap C99 Digital Research GEM engines into a live
overlapping-window desktop compositor:
  1. `libdri_gem_aes.so` (`dri_gem_aes.c` + `dri_gem_vdi.c`):
       Real AES Window Manager (`wind_create`, `wind_open`, `wind_close`,
       `wind_top`, `wind_set_curr`, `wind_full`, `wind_calc`, `wind_update`,
       exact `WF_FIRSTXYWH`/`WF_NEXTXYWH` ORECT visible-rectangle subtraction,
       chrome hit-testing, 16-byte IPC messages, and Miller-bounded `form_alert`).
  2. `libgem_vdi.so` (`gem_vdi.c`):
       Freestanding VDI 3.1 engine rendering every desktop surface, AES window
       frame, ORECT-clipped client viewport, Presentation Team `.GEM`/`.PTP`
       slide plate, and interactive vector annotation across ARGB32 Screen (Dev 1),
       1-Bit Monochrome Printer (Dev 21), `.GEM` Metafile (Dev 31), and SVG (Dev 41).

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import subprocess
from typing import Any, Callable, Mapping, Sequence

import cairo

from .gem_vdi import (
    GEM_VDI_CONSTITUTIONAL,
    GEM_VDI_PALETTE_NAMES,
    GemVdiEngine,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_PRINTER_MONO1,
    VDI_DEV_SCREEN_ARGB32,
    VDI_DEV_SVG_VECTOR,
    VDI_FIS_HATCH,
    VDI_FIS_HOLLOW,
    VDI_FIS_PATTERN,
    VDI_FIS_SOLID,
    VDI_LE_ARROWED,
    VDI_LE_ROUNDED,
    VDI_LE_SQUARED,
    VDI_MD_REPLACE,
    VDI_MD_TRANS,
    VDI_MD_XOR,
    VDI_TF_THICKENED,
)

AES_VDI_WM_CONTRACT = "nuclide-gem-aes-vdi-pt/v1.0"
CONSTITUTIONAL_FLAGS: dict[str, bool] = dict(GEM_VDI_CONSTITUTIONAL)

REPO_ROOT = Path(__file__).resolve().parents[2]
C99_DIR = REPO_ROOT / "native" / "c99"
DEFAULT_DRI_AES_SO = C99_DIR / "libdri_gem_aes.so"
DEFAULT_EXPORT_DIR = Path.home() / ".local" / "share" / "gem-aes-vdi" / "exports"

# Canonical AES Window Element Flags (must match native/c99/dri_gem_aes.h)
DRI_WK_NAME = 0x0001
DRI_WK_CLOSER = 0x0002
DRI_WK_FULLER = 0x0004
DRI_WK_MOVER = 0x0008
DRI_WK_INFO = 0x0010
DRI_WK_HSLIDE = 0x0020
DRI_WK_VSLIDE = 0x0040
DRI_WK_SIZER = 0x0080
DRI_WK_UPARROW = 0x0100
DRI_WK_DNARROW = 0x0200
DRI_WK_LFARROW = 0x0400
DRI_WK_RTARROW = 0x0800
DRI_WK_ALL = 0x0FFF

# AES wind_get / wind_set fields
DRI_WF_WORKXYWH = 4
DRI_WF_CURRXYWH = 5
DRI_WF_PREVXYWH = 6
DRI_WF_FULLXYWH = 7

# AES wind_update codes
DRI_END_UPDATE = 0
DRI_BEG_UPDATE = 1
DRI_END_MCTRL = 2
DRI_BEG_MCTRL = 3

# AES 16-byte message IDs
DRI_MN_SELECTED = 10
DRI_WM_REDRAW = 20
DRI_WM_TOPPED = 21
DRI_WM_CLOSED = 22
DRI_WM_FULLED = 23
DRI_WM_ARROWED = 24
DRI_WM_HSLID = 25
DRI_WM_VSLID = 26
DRI_WM_SIZED = 27
DRI_WM_MOVED = 28
DRI_AC_OPEN = 30

MSG_NAMES: dict[int, str] = {
    DRI_MN_SELECTED: "MN_SELECTED",
    DRI_WM_REDRAW: "WM_REDRAW",
    DRI_WM_TOPPED: "WM_TOPPED",
    DRI_WM_CLOSED: "WM_CLOSED",
    DRI_WM_FULLED: "WM_FULLED",
    DRI_WM_ARROWED: "WM_ARROWED",
    DRI_WM_HSLID: "WM_HSLID",
    DRI_WM_VSLID: "WM_VSLID",
    DRI_WM_SIZED: "WM_SIZED",
    DRI_WM_MOVED: "WM_MOVED",
    DRI_AC_OPEN: "AC_OPEN",
}

# Hit-test part codes (must match native/c99/dri_gem_aes.h)
DRI_WHIT_NONE = 0
DRI_WHIT_WORK = 1
DRI_WHIT_TITLE = 2
DRI_WHIT_CLOSER = 3
DRI_WHIT_FULLER = 4
DRI_WHIT_INFO = 5
DRI_WHIT_SIZER = 6
DRI_WHIT_UPARROW = 7
DRI_WHIT_DNARROW = 8
DRI_WHIT_VSLIDE = 9
DRI_WHIT_LFARROW = 10
DRI_WHIT_RTARROW = 11
DRI_WHIT_HSLIDE = 12
DRI_WHIT_BORDER = 13


class _DriGRect(ctypes.Structure):
    _fields_ = [
        ("g_x", ctypes.c_int16),
        ("g_y", ctypes.c_int16),
        ("g_w", ctypes.c_int16),
        ("g_h", ctypes.c_int16),
    ]


class _DriFormAlert(ctypes.Structure):
    _fields_ = [
        ("icon_id", ctypes.c_uint8),
        ("line_count", ctypes.c_uint8),
        ("button_count", ctypes.c_uint8),
        ("default_button", ctypes.c_uint8),
        ("lines", (ctypes.c_char * 41) * 5),
        ("buttons", (ctypes.c_char * 21) * 3),
    ]


_BOUND_AES_LIBS: dict[str, ctypes.CDLL] = {}


def ensure_libdri_gem_aes(so_path: Path | None = None) -> Path:
    """Return path to compiled libdri_gem_aes.so, building it on demand if absent."""
    target = Path(so_path) if so_path is not None else DEFAULT_DRI_AES_SO
    if target.is_file():
        return target
    src_aes = C99_DIR / "dri_gem_aes.c"
    src_vdi = C99_DIR / "dri_gem_vdi.c"
    if not src_aes.is_file() or not src_vdi.is_file():
        raise FileNotFoundError(f"Missing C99 AES sources under {C99_DIR}")
    subprocess.run(
        [
            "gcc", "-std=c99", "-O3", "-fPIC", "-shared", "-Wall", "-Wextra", "-Werror",
            str(src_aes), str(src_vdi), "-o", str(target),
        ],
        check=True,
        cwd=str(C99_DIR),
    )
    return target


def _bind_aes_lib(lib: ctypes.CDLL) -> None:
    pv = ctypes.c_void_p
    i16 = ctypes.c_int16
    u16 = ctypes.c_uint16
    i32 = ctypes.c_int32
    sz = ctypes.c_size_t
    pi16 = ctypes.POINTER(i16)
    pu16 = ctypes.POINTER(u16)
    pr = ctypes.POINTER(_DriGRect)

    lib.dri_aes_ctx_size.argtypes = []
    lib.dri_aes_ctx_size.restype = sz
    lib.dri_aes_init.argtypes = [pv, i16, i16, i16, i16]
    lib.dri_aes_init.restype = i32
    lib.dri_aes_set_desktop.argtypes = [pv, i16, i16, i16, i16]
    lib.dri_aes_set_desktop.restype = i32
    lib.dri_aes_appl_init.argtypes = [pv, ctypes.c_char_p, pi16]
    lib.dri_aes_appl_init.restype = i32
    lib.dri_aes_appl_exit.argtypes = [pv, i16]
    lib.dri_aes_appl_exit.restype = i32
    lib.dri_aes_appl_write.argtypes = [pv, i16, u16, pv]
    lib.dri_aes_appl_write.restype = i32
    lib.dri_aes_appl_read.argtypes = [pv, i16, u16, pv]
    lib.dri_aes_appl_read.restype = i32
    lib.dri_aes_wind_update.argtypes = [pv, i16, i32]
    lib.dri_aes_wind_update.restype = i32
    lib.dri_aes_wind_calc.argtypes = [i32, u16, pr, pr]
    lib.dri_aes_wind_calc.restype = i32
    lib.dri_aes_wind_create.argtypes = [pv, i16, u16, pr, pi16]
    lib.dri_aes_wind_create.restype = i32
    lib.dri_aes_wind_open.argtypes = [pv, i16, pr]
    lib.dri_aes_wind_open.restype = i32
    lib.dri_aes_wind_close.argtypes = [pv, i16]
    lib.dri_aes_wind_close.restype = i32
    lib.dri_aes_wind_delete.argtypes = [pv, i16]
    lib.dri_aes_wind_delete.restype = i32
    lib.dri_aes_wind_top.argtypes = [pv, i16]
    lib.dri_aes_wind_top.restype = i32
    lib.dri_aes_wind_set_curr.argtypes = [pv, i16, pr]
    lib.dri_aes_wind_set_curr.restype = i32
    lib.dri_aes_wind_full.argtypes = [pv, i16]
    lib.dri_aes_wind_full.restype = i32
    lib.dri_aes_wind_set_title.argtypes = [pv, i16, ctypes.c_char_p]
    lib.dri_aes_wind_set_title.restype = i32
    lib.dri_aes_wind_set_info.argtypes = [pv, i16, ctypes.c_char_p]
    lib.dri_aes_wind_set_info.restype = i32
    lib.dri_aes_wind_set_slider.argtypes = [pv, i16, i32, u16, u16]
    lib.dri_aes_wind_set_slider.restype = i32
    lib.dri_aes_wind_get_rect.argtypes = [pv, i16, i32, pr]
    lib.dri_aes_wind_get_rect.restype = i32
    lib.dri_aes_wind_get_meta.argtypes = [
        pv, i16, pi16, pi16, pu16, pu16, pu16, pu16, pu16,
        ctypes.c_char_p, sz, ctypes.c_char_p, sz,
    ]
    lib.dri_aes_wind_get_meta.restype = i32
    lib.dri_aes_wind_get_top.argtypes = [pv]
    lib.dri_aes_wind_get_top.restype = i32
    lib.dri_aes_wind_z_order.argtypes = [pv, pi16, u16, pu16]
    lib.dri_aes_wind_z_order.restype = i32
    lib.dri_aes_wind_find.argtypes = [pv, i16, i16]
    lib.dri_aes_wind_find.restype = i32
    lib.dri_aes_wind_hit_test.argtypes = [pv, i16, i16, i16]
    lib.dri_aes_wind_hit_test.restype = i32
    lib.dri_aes_wind_post_msg.argtypes = [pv, i16, i16, i16, i16, i16, i16]
    lib.dri_aes_wind_post_msg.restype = i32
    lib.dri_aes_wind_all_orects.argtypes = [pv, i16, pr, u16, pu16]
    lib.dri_aes_wind_all_orects.restype = i32
    lib.dri_aes_parse_form_alert.argtypes = [i32, ctypes.c_char_p, ctypes.POINTER(_DriFormAlert)]
    lib.dri_aes_parse_form_alert.restype = i32


class NativeGemAesKernel:
    """Direct ctypes binding to the freestanding zero-heap C99 GEM AES Window Manager."""

    def __init__(self, desk_w: int = 1200, desk_h: int = 740, menu_h: int = 24, *, so_path: Path | None = None) -> None:
        resolved = ensure_libdri_gem_aes(so_path)
        key = str(resolved)
        lib = _BOUND_AES_LIBS.get(key)
        if lib is None:
            lib = ctypes.CDLL(key)
            _bind_aes_lib(lib)
            _BOUND_AES_LIBS[key] = lib
        self._lib = lib
        self._ctx_size = int(self._lib.dri_aes_ctx_size())
        self._ctx_buf = ctypes.create_string_buffer(self._ctx_size)
        self._ctx = ctypes.c_void_p(ctypes.addressof(self._ctx_buf))
        rc = int(self._lib.dri_aes_init(self._ctx, int(desk_w), int(desk_h), 8, 16))
        if rc != 0:
            raise RuntimeError(f"dri_aes_init failed: {rc}")
        self.set_desktop(0, menu_h, desk_w, max(64, desk_h - menu_h))

    @property
    def ctx_bytes(self) -> int:
        return self._ctx_size

    def set_desktop(self, x: int, y: int, w: int, h: int) -> None:
        rc = int(self._lib.dri_aes_set_desktop(self._ctx, int(x), int(y), int(w), int(h)))
        if rc != 0:
            raise ValueError(f"dri_aes_set_desktop failed: {rc}")

    def appl_init(self, name8: str) -> int:
        out = ctypes.c_int16(0)
        rc = int(self._lib.dri_aes_appl_init(self._ctx, name8.encode("ascii", "replace")[:8], ctypes.byref(out)))
        if rc != 0:
            raise RuntimeError(f"dri_aes_appl_init failed: {rc}")
        return int(out.value)

    def wind_update(self, ap_id: int, code: int) -> int:
        return int(self._lib.dri_aes_wind_update(self._ctx, int(ap_id), int(code)))

    def wind_create(self, ap_id: int, kind: int, full_rect: tuple[int, int, int, int]) -> int:
        fr = _DriGRect(int(full_rect[0]), int(full_rect[1]), int(full_rect[2]), int(full_rect[3]))
        out = ctypes.c_int16(0)
        rc = int(self._lib.dri_aes_wind_create(self._ctx, int(ap_id), int(kind), ctypes.byref(fr), ctypes.byref(out)))
        if rc != 0:
            raise RuntimeError(f"dri_aes_wind_create failed: {rc}")
        return int(out.value)

    def wind_open(self, wh: int, rect: tuple[int, int, int, int]) -> None:
        r = _DriGRect(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        rc = int(self._lib.dri_aes_wind_open(self._ctx, int(wh), ctypes.byref(r)))
        if rc != 0:
            raise RuntimeError(f"dri_aes_wind_open({wh}) failed: {rc}")

    def wind_close(self, wh: int) -> None:
        self._lib.dri_aes_wind_close(self._ctx, int(wh))

    def wind_top(self, wh: int) -> None:
        self._lib.dri_aes_wind_top(self._ctx, int(wh))

    def wind_set_curr(self, wh: int, rect: tuple[int, int, int, int]) -> None:
        r = _DriGRect(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        self._lib.dri_aes_wind_set_curr(self._ctx, int(wh), ctypes.byref(r))

    def wind_full(self, wh: int) -> None:
        self._lib.dri_aes_wind_full(self._ctx, int(wh))

    def wind_set_title(self, wh: int, title: str) -> None:
        self._lib.dri_aes_wind_set_title(self._ctx, int(wh), title.encode("ascii", "replace")[:39])

    def wind_set_info(self, wh: int, info: str) -> None:
        self._lib.dri_aes_wind_set_info(self._ctx, int(wh), info.encode("ascii", "replace")[:63])

    def wind_set_slider(self, wh: int, *, is_vert: bool, pos: int, size: int) -> None:
        self._lib.dri_aes_wind_set_slider(self._ctx, int(wh), 1 if is_vert else 0, int(pos), int(size))

    def wind_get_rect(self, wh: int, field_id: int = DRI_WF_CURRXYWH) -> tuple[int, int, int, int]:
        r = _DriGRect()
        rc = int(self._lib.dri_aes_wind_get_rect(self._ctx, int(wh), int(field_id), ctypes.byref(r)))
        if rc != 0:
            return (0, 0, 0, 0)
        return (int(r.g_x), int(r.g_y), int(r.g_w), int(r.g_h))

    def wind_get_meta(self, wh: int) -> dict[str, Any]:
        is_open = ctypes.c_int16(0)
        zv = ctypes.c_int16(0)
        knd = ctypes.c_uint16(0)
        hs = ctypes.c_uint16(0)
        vs = ctypes.c_uint16(0)
        hsz = ctypes.c_uint16(1000)
        vsz = ctypes.c_uint16(1000)
        tbuf = ctypes.create_string_buffer(40)
        ibuf = ctypes.create_string_buffer(64)
        rc = int(
            self._lib.dri_aes_wind_get_meta(
                self._ctx, int(wh),
                ctypes.byref(is_open), ctypes.byref(zv), ctypes.byref(knd),
                ctypes.byref(hs), ctypes.byref(vs), ctypes.byref(hsz), ctypes.byref(vsz),
                tbuf, 40, ibuf, 64,
            )
        )
        if rc != 0:
            return {"open": False, "z": -1, "kind": 0, "title": "", "info": ""}
        return {
            "open": bool(is_open.value),
            "z": int(zv.value),
            "kind": int(knd.value),
            "hslide": int(hs.value),
            "vslide": int(vs.value),
            "hslsiz": int(hsz.value),
            "vslsiz": int(vsz.value),
            "title": tbuf.value.decode("ascii", "replace"),
            "info": ibuf.value.decode("ascii", "replace"),
        }

    def wind_get_top(self) -> int:
        return int(self._lib.dri_aes_wind_get_top(self._ctx))

    def wind_z_order(self) -> list[int]:
        arr = (ctypes.c_int16 * 16)()
        cnt = ctypes.c_uint16(0)
        self._lib.dri_aes_wind_z_order(self._ctx, arr, 16, ctypes.byref(cnt))
        return [int(arr[i]) for i in range(int(cnt.value))]

    def wind_find(self, mx: int, my: int) -> int:
        return int(self._lib.dri_aes_wind_find(self._ctx, int(mx), int(my)))

    def wind_hit_test(self, wh: int, mx: int, my: int) -> int:
        return int(self._lib.dri_aes_wind_hit_test(self._ctx, int(wh), int(mx), int(my)))

    def wind_post_msg(self, wh: int, msg_type: int, p4: int = 0, p5: int = 0, p6: int = 0, p7: int = 0) -> None:
        self._lib.dri_aes_wind_post_msg(self._ctx, int(wh), int(msg_type), int(p4), int(p5), int(p6), int(p7))

    def appl_drain_msgs(self, ap_id: int) -> list[tuple[int, ...]]:
        out: list[tuple[int, ...]] = []
        buf = (ctypes.c_int16 * 8)()
        while int(self._lib.dri_aes_appl_read(self._ctx, int(ap_id), 16, buf)) == 0:
            out.append(tuple(int(buf[i]) for i in range(8)))
        return out

    def wind_orects(self, wh: int) -> list[tuple[int, int, int, int]]:
        arr = (_DriGRect * 128)()
        cnt = ctypes.c_uint16(0)
        rc = int(self._lib.dri_aes_wind_all_orects(self._ctx, int(wh), arr, 128, ctypes.byref(cnt)))
        if rc != 0:
            return []
        return [(int(arr[i].g_x), int(arr[i].g_y), int(arr[i].g_w), int(arr[i].g_h)) for i in range(int(cnt.value))]

    def parse_form_alert(self, def_button: int, spec: str) -> dict[str, Any]:
        fa = _DriFormAlert()
        rc = int(self._lib.dri_aes_parse_form_alert(int(def_button), spec.encode("ascii", "replace"), ctypes.byref(fa)))
        if rc != 0:
            raise ValueError(f"Invalid GEM form_alert spec (rc={rc}): {spec}")
        return {
            "icon_id": int(fa.icon_id),
            "default_button": int(fa.default_button),
            "lines": [fa.lines[i].value.decode("ascii", "replace") for i in range(int(fa.line_count))],
            "buttons": [fa.buttons[i].value.decode("ascii", "replace") for i in range(int(fa.button_count))],
        }


# ---------------------------------------------------------------------------
# Presentation Team Slide Model & VDI Primitives
# ---------------------------------------------------------------------------

@dataclass
class VdiSlideAnnotation:
    """Interactive Plane-2 VDI vector overlay placed in normalized [0..1] slide space."""

    kind: str  # "bar" | "rfbox" | "circle" | "pline" | "arrow" | "text"
    x0: float
    y0: float
    x1: float
    y1: float
    color_idx: int = 4
    fill_interior: int = VDI_FIS_HOLLOW
    text: str = ""


@dataclass
class AesPtSlide:
    """Presentation Team slide rendered purely through C99 VDI 3.1."""

    slide_id: str
    title: str
    subtitle: str
    kind: str  # "title" | "simplex" | "automaton" | "discordance" | "lcb_bus" | "metafile"
    bullets: list[str] = field(default_factory=list)
    bars: list[tuple[str, float, int]] = field(default_factory=list)
    metafile_bytes: bytes | None = None
    source_name: str = "BUILT-IN"
    annotations: list[VdiSlideAnnotation] = field(default_factory=list)


def default_presentation_slides(telemetry: Mapping[str, Any] | None = None) -> list[AesPtSlide]:
    """Build 6 grounded Presentation Team slides rendered cleanly via C99 VDI 3.1."""
    t = dict(telemetry or {})
    n_ev = int(t.get("n_events", 0))
    n_models = int(t.get("n_models", 2))
    a_tau = float(t.get("a_tau", 1.0))
    phi4 = float(t.get("phi4", 0.884))
    vpin = float(t.get("vpin", 0.14))
    session_id = str(t.get("session_id", "live-aes-vdi"))[:28]

    return [
        AesPtSlide(
            slide_id="S01",
            title="NUCLIDE RESEARCH ||| PRESENTATION TEAM 2.0",
            subtitle=f"Native C99 GEM AES + VDI 3.1 Windowed Engine  |  Session: {session_id}",
            kind="title",
            bullets=[
                "100% Freestanding C99 VDI 3.1 (libgem_vdi.so) + C99 AES WM (libdri_gem_aes.so)",
                "Zero-backing-store overlapping windows with exact WF_FIRSTXYWH ORECT clipping",
                "Multi-driver output: ARGB32 Screen (1), 1-Bit Mono (21), .GEM (31), SVG (41)",
                "Constitutional floor: advisory_only=True | clinical_action_authorized=False",
            ],
            bars=[("VDI", 0.96, 4), ("AES", 0.94, 7), ("ORECT", 1.00, 3), ("C99", 0.98, 5)],
        ),
        AesPtSlide(
            slide_id="S02",
            title="OUTPUT DISTRIBUTION SIMPLEX (A_tau & Phi_4)",
            subtitle=f"tau=0.12 frozen  |  A_tau={a_tau:.1f}  |  Phi_4={phi4:.3f}  |  VPIN={vpin:.2f}",
            kind="simplex",
            bullets=[
                f"Active session records: {n_ev} events across {n_models} model peers",
                "Selective Abstention triggers when A_tau(p) >= 2 or Phi_4 drops below floor",
                "Bandpass kernel K_band(p) eliminates low-prob noise and top-1 monopoly",
            ],
            bars=[
                ("TOK_1", min(0.95, max(0.25, phi4)), 4),
                ("TOK_2", 0.24, 7),
                ("TOK_3", 0.14, 5),
                ("TOK_4", 0.08, 6),
                ("TAIL", 0.03, 13),
            ],
        ),
        AesPtSlide(
            slide_id="S03",
            title="HALBWACHS SYNCHRONOUS CONTROL AUTOMATON",
            subtitle="Loop-free bounded kernel  |  C0_READY -> C1_ESCALATED -> C2_CONTAINED",
            kind="automaton",
            bullets=[
                "Every feedback edge carries explicit pre(state) register delay",
                "Async LLM calls preempted without blocking AES evnt_multi loop",
                "Past-time invariants verified exhaustively: never(clinical_action)",
            ],
        ),
        AesPtSlide(
            slide_id="S04",
            title="CROSS-FAMILY DISCORDANCE & CALIBRATION",
            subtitle="McNemar discordant pairs  |  Overconfident error isolation",
            kind="discordance",
            bullets=[
                "Peer A vs Peer B agreement tracked per frozen threshold tau",
                "High sharpness + wrong answer flagged as Calibration Failure",
                "Every trace sealed in SHA-384 immutable record ledger",
            ],
            bars=[("BOTH_OK", 0.72, 3), ("PEER_A", 0.11, 4), ("PEER_B", 0.09, 7), ("BOTH_ERR", 0.08, 2)],
        ),
        AesPtSlide(
            slide_id="S05",
            title="TEXT-FREE LCB 8b/6b HARDWARE CONTROL BUS",
            subtitle="16-bit constant-weight wire boundary  |  Ring-0 / ECP5-85F / Bare-Metal",
            kind="lcb_bus",
            bullets=[
                "Encodes A_tau, Phi_4, and Delta A_tau in 16-bit balanced codewords",
                "65,536-word exhaustive digest verified: 0x780111AF across C99 & RTL",
                "Zero raw prose crosses hardware boundary into actuation plane",
            ],
            bars=[("C99", 1.00, 4), ("RV64", 1.00, 3), ("ECP5", 1.00, 7), ("WASM", 1.00, 5)],
        ),
        AesPtSlide(
            slide_id="S06",
            title="1990 DIGITAL RESEARCH .GEM VDI METAFILE PLATE",
            subtitle="Native 0xFFFF v400 binary replay through gem_vdi_replay_metafile()",
            kind="metafile",
            bullets=[
                "Replays authentic 1990 Presentation Team .GEM / .PTS vector streams",
                "Zero DOSBox required; 1-click export back to .GEM, .SVG, .PNG, or 1-Bit Mono",
                "Click & drag inside stage with Rect / RBox / Circle / Arrow / Text tools",
            ],
        ),
    ]


# ---------------------------------------------------------------------------
# Color Themes (16-color GEM VDI RGB1000 tables)
# ---------------------------------------------------------------------------

OBSIDIAN_RGB1000: dict[int, tuple[int, int, int]] = {
    0: (68, 76, 102),      # Window client paper (#11131A)
    1: (965, 976, 988),    # Primary crisp ink (#F6F9FC)
    2: (937, 267, 267),    # Alert Red (#EF4444)
    3: (63, 725, 506),     # Verified Green (#10B981)
    4: (231, 510, 965),    # Nuclide Blue (#3B82F6)
    5: (24, 714, 831),     # Cyan (#06B6D4)
    6: (961, 620, 43),     # Amber (#F59E0B)
    7: (925, 282, 600),    # Nuclide Pink (#EC4899)
    8: (125, 145, 196),    # Window chrome / inactive title (#202532)
    9: (43, 43, 51),       # Obsidian desktop (#0B0B0D)
    10: (90, 102, 141),    # Menu bar (#171A24)
    11: (106, 122, 165),   # Inset card (#1B1F2A)
    12: (114, 306, 847),   # Deep Blue (#1D4ED8)
    13: (580, 639, 722),   # Muted Slate (#94A3B8)
    14: (180, 208, 275),   # Crisp Border (#2E3546)
    15: (55, 63, 86),      # Slide Stage (#0E1016)
}

CLASSIC_GEM_RGB1000: dict[int, tuple[int, int, int]] = {
    0: (980, 984, 992),    # Paper White
    1: (60, 70, 90),       # Crisp Ink Black
    2: (820, 120, 140),    # Classic Red
    3: (40, 560, 340),     # Classic Green
    4: (160, 390, 880),    # Nuclide Blue
    5: (0, 580, 640),      # Teal Cyan
    6: (820, 500, 0),      # Ochre Amber
    7: (850, 160, 470),    # Nuclide Pink
    8: (820, 850, 895),    # Classic Window Chrome Grey
    9: (40, 440, 450),     # Classic 1985 GEM Teal Desktop
    10: (940, 955, 975),   # Classic White Menu Bar
    11: (905, 925, 955),   # Light Inset Card
    12: (90, 240, 620),    # Deep Blue
    13: (360, 400, 470),   # Slate Muted
    14: (480, 520, 600),   # Border Grey
    15: (1000, 1000, 1000),  # Bright Slide Paper
}


# ---------------------------------------------------------------------------
# Multi-Window GEM AES + VDI 3.1 Desktop Compositor
# ---------------------------------------------------------------------------

MENU_ITEMS: tuple[tuple[str, list[tuple[str, str]]], ...] = (
    ("Desk", [
        ("GEMOBS.ACC Desk Accessory", "win:desk_acc"),
        ("Constitutional form_alert...", "alert:const"),
        ("About GEM AES + VDI 3.1", "alert:about"),
    ]),
    ("File", [
        ("Export Active Slide .GEM", "export:gem"),
        ("Export Active Slide .SVG", "export:svg"),
        ("Export Desktop .PNG", "export:png"),
        ("Reset Built-in Slides", "slides:reset"),
    ]),
    ("Slides", [
        ("Previous Slide", "slide:prev"),
        ("Next Slide", "slide:next"),
        ("Add Blank Vector Slide", "slide:add"),
        ("Undo Annotation", "ann:undo"),
        ("Clear Slide Annotations", "ann:clear"),
    ]),
    ("Tools", [
        ("Select / Inspect", "tool:select"),
        ("Rectangle (v_bar)", "tool:bar"),
        ("Round Box (v_rfbox)", "tool:rfbox"),
        ("Circle (v_circle)", "tool:circle"),
        ("Polyline (v_pline)", "tool:pline"),
        ("Arrow (vsl_ends)", "tool:arrow"),
        ("GDOS Text (v_gtext)", "tool:text"),
    ]),
    ("VDI", [
        ("Driver [1] ARGB32 Screen", "vdi:screen"),
        ("Driver [21] 1-Bit Mono", "vdi:mono"),
        ("Toggle ORECT Clip X-Ray", "vdi:orect"),
        ("Toggle Obsidian / Classic Teal", "vdi:theme"),
    ]),
    ("Window", [
        ("Presentation Team 2.0", "win:pt_stage"),
        ("VDI 3.1 Inspector", "win:vdi_insp"),
        ("GEMOBS.ACC Desk Acc", "win:desk_acc"),
        ("Slide Sorter Filmstrip", "win:sorter"),
        ("Cascade All Windows", "layout:cascade"),
        ("Tile All Windows", "layout:tile"),
    ]),
)

PT_TOOLS: tuple[tuple[str, str], ...] = (
    ("select", "SEL"),
    ("bar", "BAR"),
    ("rfbox", "RBOX"),
    ("circle", "CIRC"),
    ("pline", "LINE"),
    ("arrow", "ARRW"),
    ("text", "TEXT"),
)


class GemAesVdiDesktop:
    """Full multi-window C99 AES + VDI 3.1 desktop hosting Presentation Team 2.0."""

    MENU_BAR_H = 24

    def __init__(
        self,
        width: int = 1200,
        height: int = 740,
        *,
        theme: str = "obsidian",
        telemetry: Mapping[str, Any] | None = None,
    ) -> None:
        self.width = max(640, int(width))
        self.height = max(440, int(height))
        self.theme = "classic" if theme == "classic" else "obsidian"
        self.driver_mode = "screen"  # "screen" | "mono"
        self.show_orects = False
        self.active_tool = "rfbox"
        self.active_color = 4  # Nuclide Blue
        self.active_fill = VDI_FIS_HOLLOW
        self.text_stamp = "VDI CALLOUT"

        # C99 AES & VDI engines
        self.aes = NativeGemAesKernel(self.width, self.height, self.MENU_BAR_H)
        self.vdi = GemVdiEngine()
        self._wk_handle: int = 0
        self._open_vdi_surface()

        # Register AES application & create 4 overlapping windows
        self.ap_id = self.aes.appl_init("PT2_DESK")
        self.win_ids: dict[str, int] = {}
        self.win_roles: dict[int, str] = {}
        self._create_default_windows()

        # Presentation Team slides & undo stack
        self._telemetry: dict[str, Any] = dict(telemetry or {})
        self.slides: list[AesPtSlide] = default_presentation_slides(self._telemetry)
        self._load_sample_metafile_for_s06()
        self.slide_idx: int = 0
        self._ann_undo: list[tuple[int, list[VdiSlideAnnotation]]] = []

        # Interactive AES menu, modal form_alert, drag & rubberband state
        self._open_menu_idx: int = -1
        self._menu_rects: list[tuple[int, int, int, int]] = []
        self._dropdown_items: list[tuple[tuple[int, int, int, int], str]] = []
        self._stage_rect: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._stage_buttons: list[tuple[tuple[int, int, int, int], str]] = []
        self._sorter_cards: list[tuple[tuple[int, int, int, int], int]] = []
        self._palette_swatches: list[tuple[tuple[int, int, int, int], int]] = []
        self._alert_modal: dict[str, Any] | None = None
        self._alert_btn_rects: list[tuple[tuple[int, int, int, int], int]] = []

        self._drag_kind: str = ""  # "" | "move" | "size" | "draw"
        self._drag_wh: int = 0
        self._drag_start_xy: tuple[int, int] = (0, 0)
        self._drag_orig_rect: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._draw_cur_xy: tuple[int, int] = (0, 0)
        self._ipc_log: list[str] = ["INIT: AES WM + VDI 3.1 ready"]
        self._last_orect_counts: dict[int, int] = {}
        self._last_stats: dict[str, int] = {}
        self._last_status: str = "GEM AES + VDI 3.1 Presentation Team ready."
        self._meta_cache_key: tuple[str, int, int, str, str] | None = None
        self._meta_cache_eng: GemVdiEngine | None = None
        self._meta_cache_wk: int = 0

        self.render()

    def _open_vdi_surface(self) -> None:
        if self._wk_handle:
            self.vdi.close_workstation(self._wk_handle)
            self._wk_handle = 0
        dev = VDI_DEV_PRINTER_MONO1 if self.driver_mode == "mono" else VDI_DEV_SCREEN_ARGB32
        slot = self.vdi.open_workstation(dev, self.width, self.height)
        self._wk_handle = slot.handle
        self._apply_palette()

    def _apply_palette(self) -> None:
        pal = CLASSIC_GEM_RGB1000 if self.theme == "classic" else OBSIDIAN_RGB1000
        for idx, (r, g, b) in pal.items():
            self.vdi.vs_color(self._wk_handle, idx, r, g, b)

    def _create_default_windows(self) -> None:
        desk = (0, self.MENU_BAR_H, self.width, self.height - self.MENU_BAR_H)
        pt_w = max(460, min(790, int(self.width * 0.65)))
        pt_h = max(320, min(520, int((self.height - self.MENU_BAR_H) * 0.72)))
        side_x = min(self.width - 280, pt_w + 30)
        side_w = max(260, self.width - side_x - 14)

        specs = [
            (
                "sorter",
                "SLIDE SORTER  (FILMSTRIP)",
                "Click any plate to switch active slide",
                DRI_WK_NAME | DRI_WK_CLOSER | DRI_WK_FULLER | DRI_WK_MOVER | DRI_WK_SIZER | DRI_WK_INFO,
                (16, self.MENU_BAR_H + pt_h + 22, pt_w, max(126, self.height - (self.MENU_BAR_H + pt_h + 34))),
            ),
            (
                "desk_acc",
                "GEMOBS.ACC  (DESK ACCESSORY)",
                "advisory_only=1 | clinical_action=0",
                DRI_WK_NAME | DRI_WK_CLOSER | DRI_WK_MOVER | DRI_WK_SIZER | DRI_WK_INFO,
                (side_x, self.MENU_BAR_H + 332, side_w, max(180, self.height - (self.MENU_BAR_H + 344))),
            ),
            (
                "vdi_insp",
                "VDI 3.1 & AES ORECT INSPECTOR",
                "Live opcodes, spans, clip rects & palette",
                DRI_WK_NAME | DRI_WK_CLOSER | DRI_WK_FULLER | DRI_WK_MOVER | DRI_WK_SIZER | DRI_WK_INFO,
                (side_x, self.MENU_BAR_H + 12, side_w, 308),
            ),
            (
                "pt_stage",
                "PRESENTATION TEAM 2.0",
                "Slide 1/6  |  C99 VDI 3.1 Stage",
                DRI_WK_ALL,
                (16, self.MENU_BAR_H + 12, pt_w, pt_h),
            ),
        ]
        for role, title, info, kind, rect in specs:
            wh = self.aes.wind_create(self.ap_id, kind, desk)
            self.aes.wind_set_title(wh, title)
            self.aes.wind_set_info(wh, info)
            self.aes.wind_set_slider(wh, is_vert=True, pos=0, size=600)
            self.aes.wind_set_slider(wh, is_vert=False, pos=0, size=800)
            self.aes.wind_open(wh, rect)
            self.win_ids[role] = wh
            self.win_roles[wh] = role

    def _load_sample_metafile_for_s06(self) -> None:
        """Compile a clean-room 0xFFFF v400 .GEM metafile plate into Slide 6 for live C99 replay."""
        meta_eng = GemVdiEngine()
        mslot = meta_eng.open_workstation(VDI_DEV_METAFILE_GEM, 640, 400)
        mh = mslot.handle
        meta_eng.vsf_interior(mh, VDI_FIS_SOLID)
        meta_eng.vsf_color(mh, 15)
        meta_eng.v_bar(mh, 0, 0, 639, 399)
        meta_eng.vsf_color(mh, 4)
        meta_eng.v_bar(mh, 24, 24, 615, 74)
        meta_eng.vst_color(mh, 15 if self.theme == "classic" else 1)
        meta_eng.v_gtext(mh, 44, 54, "DIGITAL RESEARCH GEM 0xFFFF v400 METAFILE PLATE")
        meta_eng.vsf_interior(mh, VDI_FIS_HATCH)
        meta_eng.vsf_style(mh, 4)
        meta_eng.vsf_color(mh, 4)
        meta_eng.v_rfbox(mh, 34, 102, 290, 292)
        meta_eng.vsf_interior(mh, VDI_FIS_PATTERN)
        meta_eng.vsf_style(mh, 5)
        meta_eng.vsf_color(mh, 7)
        meta_eng.v_circle(mh, 465, 198, 92)
        meta_eng.vsl_color(mh, 3)
        meta_eng.vsl_width(mh, 3)
        meta_eng.vsl_ends(mh, VDI_LE_ROUNDED, VDI_LE_ARROWED)
        meta_eng.v_pline(mh, [(296, 198), (366, 198)])
        meta_eng.vst_color(mh, 1)
        meta_eng.v_gtext(mh, 58, 194, "AES ORECT CLIP")
        meta_eng.v_gtext(mh, 412, 194, "VDI 3.1")
        meta_eng.v_gtext(mh, 44, 344, "Replayed natively via C99 gem_vdi_replay_metafile() (0 DOSBox)")
        raw = meta_eng.close_workstation(mh)
        for s in self.slides:
            if s.kind == "metafile":
                s.metafile_bytes = raw
                s.source_name = f"NATIVE_V400.GEM ({len(raw)} B)"

    def resize(self, width: int, height: int) -> None:
        nw = max(640, int(width))
        nh = max(440, int(height))
        if nw == self.width and nh == self.height:
            return
        self.width = nw
        self.height = nh
        self.aes.set_desktop(0, self.MENU_BAR_H, self.width, self.height - self.MENU_BAR_H)
        self._open_vdi_surface()
        self.render()

    def set_telemetry(self, telemetry: Mapping[str, Any]) -> None:
        self._telemetry = dict(telemetry)
        fresh = default_presentation_slides(self._telemetry)
        # Preserve user annotations & custom loaded slides
        for i in range(min(len(fresh), len(self.slides))):
            if self.slides[i].slide_id == fresh[i].slide_id:
                fresh[i].annotations = list(self.slides[i].annotations)
                if self.slides[i].metafile_bytes is not None:
                    fresh[i].metafile_bytes = self.slides[i].metafile_bytes
                    fresh[i].source_name = self.slides[i].source_name
        extra = self.slides[len(fresh) :]
        self.slides = fresh + extra
        self.slide_idx = max(0, min(self.slide_idx, len(self.slides) - 1))
        self.render()

    def load_gem_metafile(self, path: Path) -> None:
        raw = Path(path).read_bytes()
        slide = AesPtSlide(
            slide_id=f"G{len(self.slides) + 1:02d}",
            title=f"IMPORTED .GEM: {Path(path).name.upper()}",
            subtitle=f"Native C99 gem_vdi_replay_metafile()  |  {len(raw):,} bytes",
            kind="metafile",
            metafile_bytes=raw,
            source_name=Path(path).name,
        )
        self.slides.append(slide)
        self.slide_idx = len(self.slides) - 1
        self._ensure_window_open("pt_stage")
        self._last_status = f"Loaded .GEM metafile {Path(path).name} ({len(raw):,} B) into Presentation Team window."
        self.render()

    def load_ptp_deck(self, ptp_path: Path) -> int:
        """Load a 1990 Presentation Team .PTP manifest and its .PTS/.GEM slides."""
        from .gem_formats.pt2_compiler import parse_pt2_ptp_manifest

        ptp_p = Path(ptp_path)
        parsed = parse_pt2_ptp_manifest(ptp_p.read_bytes())
        loaded = 0
        new_slides: list[AesPtSlide] = []
        base_dir = ptp_p.parent
        for idx, entry in enumerate(parsed.get("visuals", ())):
            rel = str(entry.get("file", "")).replace("\\", "/")
            cand = base_dir / rel
            if not cand.is_file():
                cand = base_dir / ptp_p.stem / Path(rel).name
            if not cand.is_file():
                cand = base_dir / Path(rel).name
            if cand.is_file():
                raw = cand.read_bytes()
                new_slides.append(
                    AesPtSlide(
                        slide_id=f"P{idx + 1:02d}",
                        title=str(entry.get("title") or cand.stem).upper()[:42],
                        subtitle=f"{ptp_p.name} -> {cand.name}  ({len(raw):,} B C99 VDI replay)",
                        kind="metafile",
                        metafile_bytes=raw,
                        source_name=f"{ptp_p.name}/{cand.name}",
                    )
                )
                loaded += 1
        if new_slides:
            self.slides = new_slides
            self.slide_idx = 0
            self._ensure_window_open("pt_stage")
            self._last_status = f"Loaded {loaded} .PTS/.GEM slides from {ptp_p.name} into AES+VDI Presentation Team."
            self.render()
        return loaded

    def _log_ipc(self, entry: str) -> None:
        self._ipc_log.append(entry[:44])
        if len(self._ipc_log) > 10:
            self._ipc_log = self._ipc_log[-10:]

    def _drain_ipc(self) -> None:
        for msg in self.aes.appl_drain_msgs(self.ap_id):
            mtype = MSG_NAMES.get(msg[0], f"MSG_{msg[0]}")
            self._log_ipc(f"{mtype} w={msg[3]} ({msg[4]},{msg[5]},{msg[6]},{msg[7]})")

    def _ensure_window_open(self, role: str) -> None:
        wh = self.win_ids.get(role)
        if not wh:
            return
        meta = self.aes.wind_get_meta(wh)
        if not meta.get("open"):
            rect = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
            if rect[2] <= 0 or rect[3] <= 0:
                rect = (40, self.MENU_BAR_H + 30, 560, 380)
            self.aes.wind_open(wh, rect)
            self.aes.wind_post_msg(wh, DRI_WM_REDRAW, *rect)
        else:
            self.aes.wind_top(wh)
            self.aes.wind_post_msg(wh, DRI_WM_TOPPED, 0, 0, 0, 0)
        self._drain_ipc()

    def layout_cascade(self) -> None:
        step = 32
        order = ("sorter", "desk_acc", "vdi_insp", "pt_stage")
        for i, role in enumerate(order):
            wh = self.win_ids[role]
            x = 24 + i * step
            y = self.MENU_BAR_H + 16 + i * step
            w = min(self.width - x - 24, 760 if role == "pt_stage" else 520)
            h = min(self.height - y - 24, 500 if role == "pt_stage" else 340)
            self.aes.wind_open(wh, (x, y, max(240, w), max(160, h)))
            self.aes.wind_post_msg(wh, DRI_WM_MOVED, x, y, w, h)
        self._drain_ipc()
        self._last_status = "Cascaded all 4 AES windows."
        self.render()

    def layout_tile(self) -> None:
        top_y = self.MENU_BAR_H + 8
        avail_h = self.height - top_y - 10
        left_w = int((self.width - 26) * 0.64)
        right_x = left_w + 18
        right_w = self.width - right_x - 8
        pt_h = int(avail_h * 0.72)
        sort_y = top_y + pt_h + 8
        sort_h = max(120, avail_h - pt_h - 8)
        insp_h = int(avail_h * 0.54)
        acc_y = top_y + insp_h + 8
        acc_h = max(140, avail_h - insp_h - 8)
        rects = {
            "sorter": (8, sort_y, left_w, sort_h),
            "desk_acc": (right_x, acc_y, right_w, acc_h),
            "vdi_insp": (right_x, top_y, right_w, insp_h),
            "pt_stage": (8, top_y, left_w, pt_h),
        }
        for role, r in rects.items():
            wh = self.win_ids[role]
            self.aes.wind_open(wh, r)
            self.aes.wind_post_msg(wh, DRI_WM_SIZED, *r)
        self._drain_ipc()
        self._last_status = "Tiled all 4 AES windows."
        self.render()

    def show_alert(self, kind: str) -> None:
        if kind == "const":
            spec = "[1][Constitutional Protection Floor|advisory_only=True|clinical_action_authorized=False|wet_lab_validation_required=True][Acknowledge|Close]"
        else:
            spec = "[1][Nuclide Research GEM AES + VDI 3.1|Presentation Team 2.0 Window Host|Zero-Heap C99 ORECT Compositor][OK]"
        self._alert_modal = self.aes.parse_form_alert(1, spec)
        self._last_status = f"Opened C99 AES form_alert ({kind})."
        self.render()

    def export_active_slide(self, fmt: str, out_path: Path | None = None) -> dict[str, Any]:
        """Export the active Presentation Team slide via C99 VDI Device 31 (.GEM), 41 (.SVG), or PNG."""
        DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        slide = self.slides[self.slide_idx]
        stem = f"pt_aes_{slide.slide_id.lower()}"
        if fmt == "png":
            dst = Path(out_path) if out_path else (DEFAULT_EXPORT_DIR / f"{stem}_desktop.png")
            surf = self.to_cairo_surface()
            surf.write_to_png(str(dst))
            raw = dst.read_bytes()
            sha = hashlib.sha384(raw).hexdigest()
            self._last_status = f"Exported AES+VDI desktop PNG ({len(raw):,} B) -> {dst.name}"
            return {"format": "png", "path": str(dst), "bytes": len(raw), "sha384": sha}

        dev = VDI_DEV_SVG_VECTOR if fmt == "svg" else VDI_DEV_METAFILE_GEM
        ext = "svg" if fmt == "svg" else "gem"
        dst = Path(out_path) if out_path else (DEFAULT_EXPORT_DIR / f"{stem}.{ext}")
        exp = GemVdiEngine()
        slot = exp.open_workstation(dev, 800, 500)
        pal = CLASSIC_GEM_RGB1000 if self.theme == "classic" else OBSIDIAN_RGB1000
        for idx, (r, g, b) in pal.items():
            exp.vs_color(slot.handle, idx, r, g, b)
        self._render_slide_into_vdi(exp, slot.handle, slide, (0, 0, 800, 500))
        raw = exp.close_workstation(slot.handle)
        dst.write_bytes(raw)
        sha = hashlib.sha384(raw).hexdigest()
        self._last_status = f"Exported C99 VDI {ext.upper()} ({len(raw):,} B, SHA-384={sha[:12]}) -> {dst.name}"
        return {"format": ext, "path": str(dst), "bytes": len(raw), "sha384": sha}

    # -----------------------------------------------------------------------
    # Action Dispatch (Menu Items & Tool Buttons)
    # -----------------------------------------------------------------------

    def execute_action(self, action: str) -> None:
        self._open_menu_idx = -1
        if action.startswith("win:"):
            self._ensure_window_open(action.split(":", 1)[1])
        elif action == "layout:cascade":
            self.layout_cascade()
            return
        elif action == "layout:tile":
            self.layout_tile()
            return
        elif action == "slide:prev":
            self.slide_idx = (self.slide_idx - 1) % len(self.slides)
            self._last_status = f"Switched to {self.slides[self.slide_idx].slide_id}: {self.slides[self.slide_idx].title}"
        elif action == "slide:next":
            self.slide_idx = (self.slide_idx + 1) % len(self.slides)
            self._last_status = f"Switched to {self.slides[self.slide_idx].slide_id}: {self.slides[self.slide_idx].title}"
        elif action == "slide:add":
            n = len(self.slides) + 1
            self.slides.append(
                AesPtSlide(
                    slide_id=f"S{n:02d}",
                    title=f"CUSTOM VDI VECTOR PLATE #{n}",
                    subtitle="Draw directly with Rect / RBox / Circle / Line / Arrow / Text",
                    kind="title",
                    bullets=["Click & drag anywhere inside the VDI slide canvas to draw primitives."],
                )
            )
            self.slide_idx = len(self.slides) - 1
            self._last_status = f"Added blank VDI slide S{n:02d}."
        elif action == "slides:reset":
            self.slides = default_presentation_slides(self._telemetry)
            self._load_sample_metafile_for_s06()
            self.slide_idx = 0
            self._last_status = "Reset Presentation Team slides."
        elif action == "ann:undo":
            if self._ann_undo:
                sidx, prev = self._ann_undo.pop()
                if 0 <= sidx < len(self.slides):
                    self.slides[sidx].annotations = prev
                    self._last_status = "Undid last VDI slide annotation."
        elif action == "ann:clear":
            s = self.slides[self.slide_idx]
            if s.annotations:
                self._ann_undo.append((self.slide_idx, list(s.annotations)))
                s.annotations.clear()
                self._last_status = f"Cleared annotations on {s.slide_id}."
        elif action.startswith("tool:"):
            self.active_tool = action.split(":", 1)[1]
            self._last_status = f"Selected VDI tool: {self.active_tool}"
        elif action == "vdi:screen":
            self.driver_mode = "screen"
            self._open_vdi_surface()
            self._last_status = "Switched C99 VDI Driver -> [1] ARGB32 Screen."
        elif action == "vdi:mono":
            self.driver_mode = "mono"
            self._open_vdi_surface()
            self._last_status = "Switched C99 VDI Driver -> [21] 1-Bit Monochrome Printer."
        elif action == "vdi:orect":
            self.show_orects = not self.show_orects
            self._last_status = f"ORECT Visible-Rectangle X-Ray: {'ON' if self.show_orects else 'OFF'}."
        elif action == "vdi:theme":
            self.theme = "classic" if self.theme == "obsidian" else "obsidian"
            self._apply_palette()
            self._last_status = f"Switched GEM AES/VDI theme -> {self.theme}."
        elif action.startswith("alert:"):
            self.show_alert(action.split(":", 1)[1])
            return
        elif action.startswith("export:"):
            self.export_active_slide(action.split(":", 1)[1])
        self.render()

    # -----------------------------------------------------------------------
    # Pointer & Keyboard Event Handling (AES evnt_multi semantics)
    # -----------------------------------------------------------------------

    def on_mouse_press(self, mx: int, my: int, button: int = 1) -> None:
        if button != 1:
            return
        # 1. Modal form_alert intercepts all clicks
        if self._alert_modal is not None:
            for (rx, ry, rw, rh), btn_idx in self._alert_btn_rects:
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self._log_ipc(f"FORM_ALERT btn={btn_idx}")
                    self._alert_modal = None
                    self.render()
                    return
            return

        # 2. Open AES menu dropdown hit-test
        if self._open_menu_idx >= 0:
            for (rx, ry, rw, rh), act in self._dropdown_items:
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self._log_ipc(f"MN_SELECTED {act}")
                    self.execute_action(act)
                    return

        # 3. Top AES Menu Bar click
        if 0 <= my < self.MENU_BAR_H:
            for idx, (rx, ry, rw, rh) in enumerate(self._menu_rects):
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self._open_menu_idx = -1 if self._open_menu_idx == idx else idx
                    self.render()
                    return
            self._open_menu_idx = -1
            self.render()
            return

        if self._open_menu_idx >= 0:
            self._open_menu_idx = -1

        # 4. C99 AES wind_find + chrome hit-test
        wh = self.aes.wind_find(mx, my)
        if wh <= 0:
            self.render()
            return

        top_wh = self.aes.wind_get_top()
        if wh != top_wh:
            self.aes.wind_top(wh)
            self.aes.wind_post_msg(wh, DRI_WM_TOPPED, 0, 0, 0, 0)
            self._drain_ipc()

        part = self.aes.wind_hit_test(wh, mx, my)
        curr = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
        if part == DRI_WHIT_CLOSER:
            self.aes.wind_close(wh)
            self.aes.wind_post_msg(wh, DRI_WM_CLOSED, 0, 0, 0, 0)
            self._drain_ipc()
            self._last_status = f"Closed AES window #{wh} ({self.win_roles.get(wh, '')}). Reopen from Window menu."
            self.render()
            return
        if part == DRI_WHIT_FULLER:
            self.aes.wind_full(wh)
            nc = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
            self.aes.wind_post_msg(wh, DRI_WM_FULLED, *nc)
            self._drain_ipc()
            self.render()
            return
        if part == DRI_WHIT_TITLE:
            self._drag_kind = "move"
            self._drag_wh = wh
            self._drag_start_xy = (mx, my)
            self._drag_orig_rect = curr
            self.render()
            return
        if part == DRI_WHIT_SIZER:
            self._drag_kind = "size"
            self._drag_wh = wh
            self._drag_start_xy = (mx, my)
            self._drag_orig_rect = curr
            self.render()
            return
        if part in (DRI_WHIT_UPARROW, DRI_WHIT_DNARROW, DRI_WHIT_VSLIDE):
            meta = self.aes.wind_get_meta(wh)
            cur_v = int(meta.get("vslide", 0))
            if part == DRI_WHIT_UPARROW:
                cur_v = max(0, cur_v - 150)
            elif part == DRI_WHIT_DNARROW:
                cur_v = min(1000, cur_v + 150)
            else:
                rel = max(0.0, min(1.0, (my - curr[1] - 34) / max(1, curr[3] - 60)))
                cur_v = int(rel * 1000)
            self.aes.wind_set_slider(wh, is_vert=True, pos=cur_v, size=int(meta.get("vslsiz", 600)))
            self.aes.wind_post_msg(wh, DRI_WM_VSLID, cur_v, 0, 0, 0)
            self._drain_ipc()
            self.render()
            return
        if part in (DRI_WHIT_LFARROW, DRI_WHIT_RTARROW, DRI_WHIT_HSLIDE):
            if self.win_roles.get(wh) == "pt_stage":
                if part == DRI_WHIT_LFARROW:
                    self.execute_action("slide:prev")
                    return
                if part == DRI_WHIT_RTARROW:
                    self.execute_action("slide:next")
                    return
            meta = self.aes.wind_get_meta(wh)
            cur_h = int(meta.get("hslide", 0))
            cur_h = max(0, min(1000, cur_h + (-150 if part == DRI_WHIT_LFARROW else 150)))
            self.aes.wind_set_slider(wh, is_vert=False, pos=cur_h, size=int(meta.get("hslsiz", 800)))
            self.aes.wind_post_msg(wh, DRI_WM_HSLID, cur_h, 0, 0, 0)
            self._drain_ipc()
            self.render()
            return

        # 5. Client Work Area Click Dispatch
        role = self.win_roles.get(wh, "")
        if role == "pt_stage" and part == DRI_WHIT_WORK:
            for (rx, ry, rw, rh), act in self._stage_buttons:
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self.execute_action(act)
                    return
            sx, sy, sw, sh = self._stage_rect
            if sw > 20 and sh > 20 and sx <= mx < sx + sw and sy <= my < sy + sh:
                if self.active_tool == "text":
                    nx = (mx - sx) / sw
                    ny = (my - sy) / sh
                    s = self.slides[self.slide_idx]
                    self._ann_undo.append((self.slide_idx, list(s.annotations)))
                    s.annotations.append(
                        VdiSlideAnnotation("text", nx, ny, nx, ny, self.active_color, VDI_FIS_SOLID, self.text_stamp)
                    )
                    self._last_status = f"Placed VDI GDOS text on {s.slide_id}."
                    self.render()
                    return
                if self.active_tool != "select":
                    self._drag_kind = "draw"
                    self._drag_wh = wh
                    self._drag_start_xy = (mx, my)
                    self._draw_cur_xy = (mx, my)
                    self.render()
                    return
        elif role == "sorter" and part == DRI_WHIT_WORK:
            for (rx, ry, rw, rh), idx in self._sorter_cards:
                if rx <= mx < rx + rw and ry <= my < ry + rh and 0 <= idx < len(self.slides):
                    self.slide_idx = idx
                    self.aes.wind_post_msg(self.win_ids["pt_stage"], DRI_WM_REDRAW, 0, 0, 0, 0)
                    self._drain_ipc()
                    self._last_status = f"Selected slide {self.slides[idx].slide_id}: {self.slides[idx].title}"
                    self.render()
                    return
        elif role == "vdi_insp" and part == DRI_WHIT_WORK:
            for (rx, ry, rw, rh), cidx in self._palette_swatches:
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self.active_color = cidx
                    cname = GEM_VDI_PALETTE_NAMES[cidx] if cidx < len(GEM_VDI_PALETTE_NAMES) else f"Color {cidx}"
                    self._last_status = f"Selected VDI draw color [{cidx}] {cname}."
                    self.render()
                    return
        elif role == "desk_acc" and part == DRI_WHIT_WORK:
            for (rx, ry, rw, rh), act in self._stage_buttons:
                if rx <= mx < rx + rw and ry <= my < ry + rh:
                    self.execute_action(act)
                    return

        self.render()

    def on_mouse_move(self, mx: int, my: int) -> None:
        if not self._drag_kind:
            return
        dx = mx - self._drag_start_xy[0]
        dy = my - self._drag_start_xy[1]
        ox, oy, ow, oh = self._drag_orig_rect
        if self._drag_kind == "move":
            self.aes.wind_set_curr(self._drag_wh, (ox + dx, oy + dy, ow, oh))
            self.render()
        elif self._drag_kind == "size":
            self.aes.wind_set_curr(self._drag_wh, (ox, oy, max(180, ow + dx), max(110, oh + dy)))
            self.render()
        elif self._drag_kind == "draw":
            self._draw_cur_xy = (mx, my)
            self.render()

    def on_mouse_release(self, mx: int, my: int) -> None:
        if not self._drag_kind:
            return
        kind = self._drag_kind
        wh = self._drag_wh
        self._drag_kind = ""
        self._drag_wh = 0
        if kind == "move":
            nc = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
            self.aes.wind_post_msg(wh, DRI_WM_MOVED, *nc)
            self._drain_ipc()
        elif kind == "size":
            nc = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
            self.aes.wind_post_msg(wh, DRI_WM_SIZED, *nc)
            self._drain_ipc()
        elif kind == "draw":
            sx, sy, sw, sh = self._stage_rect
            if sw > 20 and sh > 20:
                x0 = max(0.0, min(1.0, (self._drag_start_xy[0] - sx) / sw))
                y0 = max(0.0, min(1.0, (self._drag_start_xy[1] - sy) / sh))
                x1 = max(0.0, min(1.0, (mx - sx) / sw))
                y1 = max(0.0, min(1.0, (my - sy) / sh))
                if abs(x1 - x0) > 0.01 or abs(y1 - y0) > 0.01:
                    s = self.slides[self.slide_idx]
                    self._ann_undo.append((self.slide_idx, list(s.annotations)))
                    s.annotations.append(
                        VdiSlideAnnotation(self.active_tool, x0, y0, x1, y1, self.active_color, self.active_fill)
                    )
                    self._last_status = f"Added VDI {self.active_tool} to {s.slide_id} ({len(s.annotations)} total)."
        self.render()

    def on_key_press(self, key_name: str) -> bool:
        k = str(key_name or "").lower()
        if k in ("left", "page_up"):
            self.execute_action("slide:prev")
            return True
        if k in ("right", "page_down", "space"):
            self.execute_action("slide:next")
            return True
        if k == "escape":
            self._open_menu_idx = -1
            self._alert_modal = None
            self.render()
            return True
        return False

    # -----------------------------------------------------------------------
    # Pure C99 VDI 3.1 + AES ORECT Compositor
    # -----------------------------------------------------------------------

    def _vdi_box(self, h: int, x: int, y: int, w: int, ht: int, fill_col: int, border_col: int | None = None) -> None:
        if w <= 0 or ht <= 0:
            return
        self.vdi.vsf_interior(h, VDI_FIS_SOLID)
        self.vdi.vsf_color(h, fill_col)
        self.vdi.vsf_perimeter(h, 0)
        self.vdi.v_bar(h, x, y, x + w - 1, y + ht - 1)
        if border_col is not None:
            self.vdi.vsl_color(h, border_col)
            self.vdi.vsl_width(h, 1)
            self.vdi.vsl_type(h, 1)
            self.vdi.v_pline(h, [(x, y), (x + w - 1, y), (x + w - 1, y + ht - 1), (x, y + ht - 1), (x, y)])

    def _vdi_text(self, h: int, x: int, y: int, text: str, col: int, *, bold: bool = False) -> None:
        if not text:
            return
        self.vdi.vswr_mode(h, VDI_MD_TRANS)
        self.vdi.vst_color(h, col)
        self.vdi.vst_height(h, 8)
        self.vdi.vst_effects(h, VDI_TF_THICKENED if bold else 0)
        self.vdi.v_gtext(h, x, y, text)
        self.vdi.vst_effects(h, 0)
        self.vdi.vswr_mode(h, VDI_MD_REPLACE)

    def _render_slide_into_vdi(
        self,
        eng: GemVdiEngine,
        h: int,
        slide: AesPtSlide,
        rect: tuple[int, int, int, int],
    ) -> None:
        sx, sy, sw, sh = rect
        if sw < 40 or sh < 40:
            return
        # Stage paper + clean border
        eng.vsf_interior(h, VDI_FIS_SOLID)
        eng.vsf_color(h, 15)
        eng.vsf_perimeter(h, 0)
        eng.v_bar(h, sx, sy, sx + sw - 1, sy + sh - 1)
        eng.vsl_color(h, 14)
        eng.vsl_width(h, 1)
        eng.v_pline(h, [(sx, sy), (sx + sw - 1, sy), (sx + sw - 1, sy + sh - 1), (sx, sy + sh - 1), (sx, sy)])

        # Rule-of-3 top stripe inside slide
        b3 = max(1, sw // 3)
        eng.vsf_color(h, 4)
        eng.v_bar(h, sx + 1, sy + 1, sx + b3, sy + 4)
        eng.vsf_color(h, 1)
        eng.v_bar(h, sx + b3 + 1, sy + 1, sx + b3 * 2, sy + 4)
        eng.vsf_color(h, 7)
        eng.v_bar(h, sx + b3 * 2 + 1, sy + 1, sx + sw - 2, sy + 4)

        # If binary 0xFFFF .GEM metafile plate, replay via C99 gem_vdi_replay_metafile
        # into an exact-sized offscreen VDI workstation and blit via C99 vro_cpyfm (obeying vs_clip ORECTs!)
        if slide.kind == "metafile" and slide.metafile_bytes:
            eng.vsf_color(h, 11)
            eng.v_bar(h, sx + 6, sy + 10, sx + sw - 7, sy + 44)
            eng.vswr_mode(h, VDI_MD_TRANS)
            eng.vst_color(h, 1)
            eng.vst_effects(h, VDI_TF_THICKENED)
            eng.v_gtext(h, sx + 14, sy + 24, slide.title[: max(10, (sw - 28) // 8)])
            eng.vst_effects(h, 0)
            eng.vst_color(h, 13)
            eng.v_gtext(h, sx + 14, sy + 38, slide.subtitle[: max(10, (sw - 28) // 8)])
            eng.vswr_mode(h, VDI_MD_REPLACE)
            vp_x, vp_y = sx + 8, sy + 50
            vp_w, vp_h = max(32, sw - 16), max(32, sh - 58)
            try:
                if eng is self.vdi:
                    ckey = (slide.slide_id, vp_w, vp_h, self.theme, self.driver_mode)
                    if self._meta_cache_key != ckey or self._meta_cache_eng is None:
                        dev = VDI_DEV_PRINTER_MONO1 if self.driver_mode == "mono" else VDI_DEV_SCREEN_ARGB32
                        meng = GemVdiEngine()
                        mslot = meng.open_workstation(dev, vp_w, vp_h)
                        pal = CLASSIC_GEM_RGB1000 if self.theme == "classic" else OBSIDIAN_RGB1000
                        for idx, (r, g, b) in pal.items():
                            meng.vs_color(mslot.handle, idx, r, g, b)
                        meng.v_clrwk(mslot.handle)
                        meng.replay_metafile(mslot.handle, slide.metafile_bytes)
                        self._meta_cache_eng = meng
                        self._meta_cache_wk = mslot.handle
                        self._meta_cache_key = ckey
                    eng.blit_workstation(h, self._meta_cache_eng, self._meta_cache_wk, vp_x, vp_y)
                else:
                    eng.replay_metafile(h, slide.metafile_bytes)
            except Exception:
                eng.vswr_mode(h, VDI_MD_TRANS)
                eng.vst_color(h, 2)
                eng.v_gtext(h, sx + 20, sy + 80, "Metafile replay error (corrupt .GEM stream)")
                eng.vswr_mode(h, VDI_MD_REPLACE)
        else:
            # Header block
            max_ch = max(12, (sw - 28) // 8)
            eng.vsf_color(h, 11)
            eng.v_bar(h, sx + 8, sy + 10, sx + sw - 9, sy + 52)
            eng.vswr_mode(h, VDI_MD_TRANS)
            eng.vst_color(h, 1)
            eng.vst_effects(h, VDI_TF_THICKENED)
            eng.v_gtext(h, sx + 16, sy + 26, slide.title[:max_ch])
            eng.vst_effects(h, 0)
            eng.vst_color(h, 4)
            eng.v_gtext(h, sx + 16, sy + 44, slide.subtitle[:max_ch])
            eng.vswr_mode(h, VDI_MD_REPLACE)

            body_y = sy + 64
            body_h = max(40, sh - 74)

            if slide.kind == "automaton":
                # Halbwachs synchronous state diagram: C0 -> C1 -> C2 + pre(state) loop
                cy = body_y + min(76, body_h // 3)
                r = max(34, min(48, sw // 13))
                xs = [sx + sw // 5, sx + sw // 2, sx + (sw * 4) // 5]
                labels = [("C0_READY", 3), ("C1_ESCAL", 6), ("C2_CONTAIN", 7)]
                eng.vsl_width(h, 2)
                eng.vsl_ends(h, VDI_LE_SQUARED, VDI_LE_ARROWED)
                eng.vsl_color(h, 4)
                eng.v_pline(h, [(xs[0] + r + 4, cy), (xs[1] - r - 6, cy)])
                eng.v_pline(h, [(xs[1] + r + 4, cy), (xs[2] - r - 6, cy)])
                # pre(state) feedback arc along bottom
                fb_y = cy + r + 24
                eng.vsl_color(h, 7)
                eng.v_pline(h, [(xs[2], cy + r + 2), (xs[2], fb_y), (xs[0], fb_y), (xs[0], cy + r + 4)])
                eng.vsl_ends(h, VDI_LE_SQUARED, VDI_LE_SQUARED)
                eng.vsl_width(h, 1)
                for cx_i, (lbl, cidx) in zip(xs, labels):
                    eng.vsf_interior(h, VDI_FIS_SOLID)
                    eng.vsf_color(h, 11)
                    eng.v_circle(h, cx_i, cy, r)
                    eng.vsl_color(h, cidx)
                    eng.v_arc(h, cx_i, cy, r, 0, 3600)
                    eng.vswr_mode(h, VDI_MD_TRANS)
                    eng.vst_color(h, cidx)
                    eng.v_gtext(h, cx_i - len(lbl) * 4, cy + 4, lbl)
                    eng.vswr_mode(h, VDI_MD_REPLACE)
                eng.vswr_mode(h, VDI_MD_TRANS)
                eng.vst_color(h, 7)
                eng.v_gtext(h, xs[1] - 64, fb_y + 14, "pre(state) DELAY")
                eng.vswr_mode(h, VDI_MD_REPLACE)
                bul_y = fb_y + 34
            else:
                # Bar chart if present
                if slide.bars:
                    chart_h = min(124, max(64, body_h // 2))
                    chart_x = sx + 16
                    chart_w = sw - 32
                    eng.vsf_interior(h, VDI_FIS_SOLID)
                    eng.vsf_color(h, 11)
                    eng.v_bar(h, chart_x, body_y, chart_x + chart_w, body_y + chart_h)
                    n_b = len(slide.bars)
                    slot_w = max(24, (chart_w - 24) // max(1, n_b))
                    bw = max(14, slot_w - 16)
                    base_y = body_y + chart_h - 22
                    max_bh = max(16, chart_h - 34)
                    for i, (blbl, bval, bcol) in enumerate(slide.bars):
                        bx = chart_x + 14 + i * slot_w
                        bh = max(4, int(max_bh * max(0.0, min(1.0, bval))))
                        eng.vsf_interior(h, VDI_FIS_SOLID)
                        eng.vsf_color(h, bcol)
                        eng.v_bar(h, bx, base_y - bh, bx + bw, base_y)
                        eng.vswr_mode(h, VDI_MD_TRANS)
                        eng.vst_color(h, 1)
                        eng.v_gtext(h, bx, base_y + 12, blbl[: max(3, bw // 8)])
                        eng.vst_color(h, bcol)
                        eng.v_gtext(h, bx, base_y - bh - 4, f"{int(bval * 100)}%")
                        eng.vswr_mode(h, VDI_MD_REPLACE)
                    bul_y = body_y + chart_h + 18
                else:
                    bul_y = body_y + 10

            # Grounded bullets
            eng.vswr_mode(h, VDI_MD_TRANS)
            for idx, line in enumerate(slide.bullets):
                ly = bul_y + idx * 20
                if ly + 10 > sy + sh - 12:
                    break
                eng.vsf_interior(h, VDI_FIS_SOLID)
                eng.vsf_color(h, 4 if idx % 2 == 0 else 7)
                eng.v_bar(h, sx + 16, ly - 6, sx + 21, ly - 1)
                eng.vst_color(h, 1)
                eng.v_gtext(h, sx + 28, ly, line[: max(10, (sw - 40) // 8)])
            eng.vswr_mode(h, VDI_MD_REPLACE)

        # Plane-2 Interactive VDI Annotations
        for ann in slide.annotations:
            ax0 = sx + int(ann.x0 * sw)
            ay0 = sy + int(ann.y0 * sh)
            ax1 = sx + int(ann.x1 * sw)
            ay1 = sy + int(ann.y1 * sh)
            eng.vsl_color(h, ann.color_idx)
            eng.vsf_color(h, ann.color_idx)
            eng.vsl_width(h, 2)
            if ann.kind == "bar":
                eng.vsf_interior(h, ann.fill_interior)
                eng.vsf_perimeter(h, 1)
                eng.v_bar(h, min(ax0, ax1), min(ay0, ay1), max(ax0, ax1), max(ay0, ay1))
            elif ann.kind == "rfbox":
                eng.vsf_interior(h, ann.fill_interior)
                eng.vsf_perimeter(h, 1)
                eng.v_rfbox(h, min(ax0, ax1), min(ay0, ay1), max(ax0, ax1), max(ay0, ay1))
            elif ann.kind == "circle":
                r = max(4, int(math.hypot(ax1 - ax0, ay1 - ay0)))
                eng.vsf_interior(h, ann.fill_interior)
                eng.v_circle(h, ax0, ay0, r)
            elif ann.kind in ("pline", "arrow"):
                eng.vsl_ends(h, VDI_LE_SQUARED, VDI_LE_ARROWED if ann.kind == "arrow" else VDI_LE_SQUARED)
                eng.v_pline(h, [(ax0, ay0), (ax1, ay1)])
                eng.vsl_ends(h, VDI_LE_SQUARED, VDI_LE_SQUARED)
            elif ann.kind == "text":
                eng.vswr_mode(h, VDI_MD_TRANS)
                eng.vst_color(h, ann.color_idx)
                eng.vst_effects(h, VDI_TF_THICKENED)
                eng.v_gtext(h, ax0, ay0, ann.text or "VDI")
                eng.vst_effects(h, 0)
                eng.vswr_mode(h, VDI_MD_REPLACE)
            eng.vsl_width(h, 1)

    def _draw_window_chrome(self, h: int, wh: int, is_top: bool) -> None:
        curr = self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)
        work = self.aes.wind_get_rect(wh, DRI_WF_WORKXYWH)
        meta = self.aes.wind_get_meta(wh)
        x, y, w, ht = curr
        kind = int(meta.get("kind", 0))
        if w <= 0 or ht <= 0:
            return

        # Clip chrome to full desktop below menu bar
        self.vdi.vs_clip(h, True, 0, self.MENU_BAR_H, self.width - 1, self.height - 1)
        # Drop shadow (3px) + Outer border box
        self._vdi_box(h, x + 3, y + 3, w, ht, 9)
        self._vdi_box(h, x, y, w, ht, 8, 4 if is_top else 14)

        # Title bar (18px)
        title_h = 18 if (kind & DRI_WK_NAME) else 2
        if kind & DRI_WK_NAME:
            tcol = 4 if is_top else 8
            self._vdi_box(h, x + 1, y + 1, w - 2, title_h - 1, tcol, 14)
            if kind & DRI_WK_CLOSER:
                self._vdi_box(h, x + 2, y + 2, 16, 14, 11, 1)
                self._vdi_text(h, x + 6, y + 13, "X", 7 if is_top else 13, bold=True)
            if kind & DRI_WK_FULLER:
                self._vdi_box(h, x + w - 18, y + 2, 16, 14, 11, 1)
                self._vdi_text(h, x + w - 14, y + 13, "^", 1, bold=True)
            tx = x + (24 if (kind & DRI_WK_CLOSER) else 8)
            max_tw = max(4, (w - 48) // 8)
            title_txt = str(meta.get("title", ""))[:max_tw]
            title_ink = (15 if self.theme == "classic" else 1) if is_top else 13
            self._vdi_text(h, tx, y + 13, title_txt, title_ink, bold=is_top)

        # Info line (16px)
        info_h = 16 if (kind & DRI_WK_INFO) else 0
        if kind & DRI_WK_INFO:
            iy = y + title_h
            self._vdi_box(h, x + 1, iy, w - 2, info_h, 10, 14)
            max_iw = max(4, (w - 16) // 8)
            self._vdi_text(h, x + 8, iy + 12, str(meta.get("info", ""))[:max_iw], 13)

        # Scrollbars & Sizer
        bot_h = 14 if (kind & (DRI_WK_HSLIDE | DRI_WK_SIZER)) else 2
        right_w = 14 if (kind & (DRI_WK_VSLIDE | DRI_WK_SIZER)) else 2
        if kind & DRI_WK_VSLIDE:
            vx = x + w - right_w
            vy = y + title_h + info_h
            vh = max(16, ht - title_h - info_h - bot_h)
            self._vdi_box(h, vx, vy, right_w - 1, vh, 10, 14)
            if kind & DRI_WK_UPARROW:
                self._vdi_box(h, vx, vy, right_w - 1, 14, 8, 14)
                self._vdi_text(h, vx + 3, vy + 11, "^", 1)
            if kind & DRI_WK_DNARROW:
                self._vdi_box(h, vx, vy + vh - 14, right_w - 1, 14, 8, 14)
                self._vdi_text(h, vx + 3, vy + vh - 3, "v", 1)
            track_y = vy + 15
            track_h = max(8, vh - 30)
            th = max(10, int(track_h * int(meta.get("vslsiz", 600)) / 1000))
            ty = track_y + int((track_h - th) * int(meta.get("vslide", 0)) / 1000)
            self._vdi_box(h, vx + 2, ty, right_w - 5, th, 4 if is_top else 13)

        if kind & DRI_WK_HSLIDE:
            hx = x + 1
            hy = y + ht - bot_h
            hw = max(16, w - right_w - 1)
            self._vdi_box(h, hx, hy, hw, bot_h - 1, 10, 14)
            if kind & DRI_WK_LFARROW:
                self._vdi_box(h, hx, hy, 16, bot_h - 1, 8, 14)
                self._vdi_text(h, hx + 4, hy + 10, "<", 1)
            if kind & DRI_WK_RTARROW:
                self._vdi_box(h, hx + hw - 16, hy, 16, bot_h - 1, 8, 14)
                self._vdi_text(h, hx + hw - 12, hy + 10, ">", 1)
            track_x = hx + 17
            track_w = max(8, hw - 34)
            tw = max(12, int(track_w * int(meta.get("hslsiz", 800)) / 1000))
            tx = track_x + int((track_w - tw) * int(meta.get("hslide", 0)) / 1000)
            self._vdi_box(h, tx, hy + 2, tw, bot_h - 5, 4 if is_top else 13)

        if kind & DRI_WK_SIZER:
            sx = x + w - right_w
            sy = y + ht - bot_h
            self._vdi_box(h, sx, sy, right_w - 1, bot_h - 1, 11, 4 if is_top else 14)
            self.vdi.vsl_color(h, 7 if is_top else 13)
            self.vdi.v_pline(h, [(sx + 3, sy + bot_h - 4), (sx + right_w - 4, sy + 3)])
            self.vdi.v_pline(h, [(sx + 7, sy + bot_h - 4), (sx + right_w - 4, sy + 7)])

        # Clear client interior border
        wx, wy, ww, wh_px = work
        if ww > 0 and wh_px > 0:
            self._vdi_box(h, wx, wy, ww, wh_px, 0)

    def _draw_window_client(self, h: int, wh: int, role: str, work: tuple[int, int, int, int]) -> None:
        wx, wy, ww, wh_px = work
        if ww <= 8 or wh_px <= 8:
            return
        if role == "pt_stage":
            slide = self.slides[self.slide_idx]
            rail_w = 62 if ww >= 300 else 0
            # Left Modeless VDI Tool Rail (Balma Ch. 6)
            if rail_w > 0:
                self._vdi_box(h, wx, wy, rail_w, wh_px, 10, 14)
                by = wy + 6
                for tid, tlbl in PT_TOOLS:
                    if by + 22 > wy + wh_px - 60:
                        break
                    active = (self.active_tool == tid)
                    self._vdi_box(h, wx + 5, by, rail_w - 10, 20, 4 if active else 11, 7 if active else 14)
                    self._vdi_text(h, wx + 11, by + 14, tlbl, 1, bold=active)
                    self._stage_buttons.append(((wx + 5, by, rail_w - 10, 20), f"tool:{tid}"))
                    by += 24
                # Quick Prev / Next / Undo buttons at bottom of rail
                for lbl, act in (("PREV", "slide:prev"), ("NEXT", "slide:next"), ("UNDO", "ann:undo")):
                    if by + 22 > wy + wh_px - 4:
                        break
                    self._vdi_box(h, wx + 5, by, rail_w - 10, 20, 8, 14)
                    self._vdi_text(h, wx + 11, by + 14, lbl, 1)
                    self._stage_buttons.append(((wx + 5, by, rail_w - 10, 20), act))
                    by += 24

            # Main Slide Stage
            sx = wx + rail_w + 8
            sy = wy + 8
            sw = max(40, ww - rail_w - 16)
            sh = max(40, wh_px - 16)
            self._stage_rect = (sx, sy, sw, sh)
            self._render_slide_into_vdi(self.vdi, h, slide, self._stage_rect)

            # Live rubberband preview while drawing
            if self._drag_kind == "draw" and self._drag_wh == wh:
                x0, y0 = self._drag_start_xy
                x1, y1 = self._draw_cur_xy
                self.vdi.vswr_mode(h, VDI_MD_XOR)
                self.vdi.vsl_color(h, 7)
                self.vdi.v_pline(h, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
                self.vdi.vswr_mode(h, VDI_MD_REPLACE)

        elif role == "vdi_insp":
            y = wy + 14
            max_ch = max(10, (ww - 16) // 8)
            stats = self.vdi.get_stats(h)
            lines = [
                f"DRIVER: {'[21] 1-BIT MONO' if self.driver_mode == 'mono' else '[1] ARGB32 SCREEN'}",
                f"OPCODES: {stats.get('opcodes_executed', 0):,}  SPANS: {stats.get('spans_drawn', 0):,}",
                f"PIXELS:  {stats.get('pixels_drawn', 0):,}  CLIP: {stats.get('clipped_rejects', 0):,}",
                f"ORECTS:  " + " ".join(f"w{k}={v}" for k, v in sorted(self._last_orect_counts.items())),
                f"TOOL:    {self.active_tool.upper()}  COLOR: [{self.active_color}]",
            ]
            for idx, ln in enumerate(lines):
                if y > wy + wh_px - 12:
                    break
                self._vdi_text(h, wx + 8, y, ln[:max_ch], 4 if idx == 0 else 1, bold=(idx == 0))
                y += 16

            # Clickable 16-Color GEM VDI Palette Strip
            y += 4
            if y + 40 < wy + wh_px:
                self._vdi_text(h, wx + 8, y, "VDI 16-COLOR PALETTE (CLICK):", 13)
                y += 8
                sw_sz = max(14, min(22, (ww - 24) // 8))
                for cidx in range(16):
                    col = cidx % 8
                    row = cidx // 8
                    px = wx + 8 + col * (sw_sz + 3)
                    py = y + row * (sw_sz + 3)
                    if py + sw_sz < wy + wh_px - 24:
                        self._vdi_box(h, px, py, sw_sz, sw_sz, cidx, 7 if cidx == self.active_color else 14)
                        self._palette_swatches.append(((px, py, sw_sz, sw_sz), cidx))
                y += 2 * (sw_sz + 3) + 12

            # Live 16-byte AES IPC Message Log
            if y + 14 < wy + wh_px:
                self._vdi_text(h, wx + 8, y, "AES 16-BYTE IPC RING:", 7, bold=True)
                y += 15
                for entry in self._ipc_log[-5:]:
                    if y > wy + wh_px - 6:
                        break
                    self._vdi_text(h, wx + 8, y, entry[:max_ch], 13)
                    y += 14

        elif role == "desk_acc":
            y = wy + 16
            max_ch = max(10, (ww - 16) // 8)
            slide = self.slides[self.slide_idx]
            rows = [
                ("GEMOBS.ACC  8086/C99 DESK ACC", 7, True),
                (f"ACTIVE: {slide.slide_id} ({slide.source_name})", 4, False),
                (f"ANNOTATIONS: {len(slide.annotations)}  THEME: {self.theme.upper()}", 1, False),
                ("advisory_only=True  cure_claim=False", 3, False),
                ("clinical_action=False  wet_lab=True", 3, False),
            ]
            for txt, col, bld in rows:
                if y > wy + wh_px - 36:
                    break
                self._vdi_text(h, wx + 8, y, txt[:max_ch], col, bold=bld)
                y += 18
            # Interactive Desk Accessory action buttons
            y += 6
            btns = (
                ("form_alert", "alert:const"),
                ("ORECT X-Ray", "vdi:orect"),
                ("Export .GEM", "export:gem"),
            )
            bx = wx + 8
            bw = max(72, (ww - 28) // 3)
            if y + 24 < wy + wh_px - 4:
                for blbl, bact in btns:
                    self._vdi_box(h, bx, y, bw, 24, 11, 4)
                    self._vdi_text(h, bx + 6, y + 16, blbl[: max(4, (bw - 8) // 8)], 1)
                    self._stage_buttons.append(((bx, y, bw, 24), bact))
                    bx += bw + 6

        elif role == "sorter":
            n = len(self.slides)
            if n == 0:
                return
            pad = 8
            cw = max(92, min(124, (ww - pad * (n + 1)) // max(1, min(n, 6))))
            ch = max(56, min(wh_px - 16, 86))
            cy = wy + max(6, (wh_px - ch) // 2)
            cx = wx + pad
            for idx, sl in enumerate(self.slides):
                if cx + cw > wx + ww - 4:
                    break
                sel = (idx == self.slide_idx)
                self._vdi_box(h, cx, cy, cw, ch, 11 if sel else 15, 4 if sel else 14)
                # Mini top Rule-of-3 bar inside card
                self._vdi_box(h, cx + 2, cy + 2, cw - 4, 3, 7 if sel else 4)
                self._vdi_text(h, cx + 6, cy + 18, sl.slide_id, 4 if sel else 13, bold=True)
                self._vdi_text(h, cx + 6, cy + 34, sl.title[: max(6, (cw - 12) // 8)], 1)
                self._vdi_text(h, cx + 6, cy + 50, f"ann:{len(sl.annotations)}", 7 if sl.annotations else 13)
                self._sorter_cards.append(((cx, cy, cw, ch), idx))
                cx += cw + pad

    def _draw_menu_bar_and_dropdown(self, h: int) -> None:
        self.vdi.vs_clip(h, True, 0, 0, self.width - 1, self.height - 1)
        self._vdi_box(h, 0, 0, self.width, self.MENU_BAR_H, 10, 14)
        self._menu_rects = []
        self._dropdown_items = []
        x = 10
        for idx, (label, _items) in enumerate(MENU_ITEMS):
            mw = len(label) * 8 + 18
            active = (idx == self._open_menu_idx)
            if active:
                self._vdi_box(h, x, 2, mw, self.MENU_BAR_H - 4, 4)
            self._vdi_text(h, x + 9, 16, label, 1, bold=active)
            self._menu_rects.append((x, 0, mw, self.MENU_BAR_H))
            x += mw + 4

        # Right-aligned canonical wordmark + live ORECT badge (9px/char accounts for thickened bold glyphs)
        tag = "Nuclide Research |||  AES+VDI 3.1"
        tx = max(x + 12, self.width - len(tag) * 9 - 20)
        self._vdi_text(h, tx, 16, tag, 4, bold=True)

        if 0 <= self._open_menu_idx < len(MENU_ITEMS):
            mx = self._menu_rects[self._open_menu_idx][0]
            items = MENU_ITEMS[self._open_menu_idx][1]
            dw = max(len(lbl) * 8 + 24 for lbl, _ in items)
            dh = len(items) * 22 + 8
            if mx + dw > self.width - 4:
                mx = max(4, self.width - dw - 4)
            self._vdi_box(h, mx + 3, self.MENU_BAR_H + 3, dw, dh, 9)
            self._vdi_box(h, mx, self.MENU_BAR_H, dw, dh, 10, 4)
            iy = self.MENU_BAR_H + 4
            for lbl, act in items:
                self._vdi_text(h, mx + 10, iy + 15, lbl, 1)
                self._dropdown_items.append(((mx + 2, iy, dw - 4, 22), act))
                iy += 22

    def _draw_alert_modal(self, h: int) -> None:
        if self._alert_modal is None:
            return
        self.vdi.vs_clip(h, True, 0, 0, self.width - 1, self.height - 1)
        lines = self._alert_modal["lines"]
        btns = self._alert_modal["buttons"]
        aw = 390
        ah = 78 + len(lines) * 18
        ax = (self.width - aw) // 2
        ay = (self.height - ah) // 2
        self._vdi_box(h, ax + 4, ay + 4, aw, ah, 9)
        self._vdi_box(h, ax, ay, aw, ah, 10, 7)
        self._vdi_box(h, ax + 2, ay + 2, aw - 4, 20, 4)
        self._vdi_text(h, ax + 10, ay + 16, "GEM AES FORM_ALERT (C99 VERIFIED)", 1, bold=True)
        for i, ln in enumerate(lines):
            self._vdi_text(h, ax + 16, ay + 40 + i * 18, ln, 1)
        self._alert_btn_rects = []
        bw = 110
        tot_bw = len(btns) * bw + max(0, len(btns) - 1) * 12
        bx = ax + (aw - tot_bw) // 2
        by = ay + ah - 34
        for idx, blbl in enumerate(btns, start=1):
            is_def = (idx == int(self._alert_modal.get("default_button", 1)))
            self._vdi_box(h, bx, by, bw, 24, 4 if is_def else 11, 7 if is_def else 14)
            self._vdi_text(h, bx + 12, by + 16, blbl[:12], 1, bold=is_def)
            self._alert_btn_rects.append(((bx, by, bw, 24), idx))
            bx += bw + 12

    def render(self) -> dict[str, Any]:
        """Execute one full C99 AES ORECT-clipped VDI 3.1 desktop frame."""
        h = self._wk_handle
        slide = self.slides[self.slide_idx]
        self.aes.wind_set_info(
            self.win_ids["pt_stage"],
            f"{slide.slide_id}/{len(self.slides)} {slide.title[:22]} | tool={self.active_tool} | {slide.source_name[:18]}",
        )
        self._stage_buttons = []
        self._sorter_cards = []
        self._palette_swatches = []
        self._last_orect_counts = {}

        # Balanced C99 wind_update(BEG_UPDATE .. END_UPDATE) screen lock
        self.aes.wind_update(self.ap_id, DRI_BEG_UPDATE)
        try:
            # 1. Desktop background pattern
            self.vdi.vs_clip(h, True, 0, 0, self.width - 1, self.height - 1)
            self._vdi_box(h, 0, self.MENU_BAR_H, self.width, self.height - self.MENU_BAR_H, 9)
            # Subtle 1985 GEM desktop dot grid via VDI pattern fill
            self.vdi.vsf_interior(h, VDI_FIS_PATTERN)
            self.vdi.vsf_style(h, 1)
            self.vdi.vsf_color(h, 14)
            self.vdi.vswr_mode(h, VDI_MD_TRANS)
            self.vdi.v_bar(h, 0, self.MENU_BAR_H, self.width - 1, self.height - 1)
            self.vdi.vswr_mode(h, VDI_MD_REPLACE)

            # 2. Painter's-order Z-walk of all open AES windows + exact ORECT clipping
            z_handles = self.aes.wind_z_order()
            top_wh = self.aes.wind_get_top()
            orects_by_wh = {w_id: self.aes.wind_orects(w_id) for w_id in z_handles}
            self._last_orect_counts = {w_id: len(rlist) for w_id, rlist in orects_by_wh.items()}
            for wh in z_handles:
                role = self.win_roles.get(wh, "")
                is_top = (wh == top_wh)
                self._draw_window_chrome(h, wh, is_top=is_top)

                work = self.aes.wind_get_rect(wh, DRI_WF_WORKXYWH)
                orects = orects_by_wh.get(wh, ())
                for ox, oy, ow, oh in orects:
                    if ow <= 0 or oh <= 0:
                        continue
                    self.vdi.vs_clip(h, True, ox, oy, ox + ow - 1, oy + oh - 1)
                    self._draw_window_client(h, wh, role, work)
                    if self.show_orects:
                        self.vdi.vsl_color(h, 7)
                        self.vdi.vsl_width(h, 1)
                        self.vdi.v_pline(
                            h,
                            [(ox, oy), (ox + ow - 1, oy), (ox + ow - 1, oy + oh - 1), (ox, oy + oh - 1), (ox, oy)],
                        )

            # 3. Top AES Menu Bar, active Dropdown & Modal form_alert
            self._draw_menu_bar_and_dropdown(h)
            self._draw_alert_modal(h)
            self.vdi.v_updwk(h)
        finally:
            self.aes.wind_update(self.ap_id, DRI_END_UPDATE)

        self._last_stats = self.vdi.get_stats(h)
        return self.snapshot_state()

    def to_cairo_surface(self) -> cairo.ImageSurface:
        return self.vdi.to_cairo_surface(self._wk_handle)

    def snapshot_state(self) -> dict[str, Any]:
        windows: dict[str, dict[str, Any]] = {}
        for role, wh in self.win_ids.items():
            meta = self.aes.wind_get_meta(wh)
            windows[role] = {
                "handle": wh,
                "open": bool(meta.get("open")),
                "z": int(meta.get("z", -1)),
                "curr": list(self.aes.wind_get_rect(wh, DRI_WF_CURRXYWH)),
                "work": list(self.aes.wind_get_rect(wh, DRI_WF_WORKXYWH)),
                "orects": [list(r) for r in self.aes.wind_orects(wh)],
                "title": meta.get("title", ""),
            }
        return {
            "contract": AES_VDI_WM_CONTRACT,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
            "desktop": {"width": self.width, "height": self.height, "theme": self.theme, "driver": self.driver_mode},
            "aes_ctx_bytes": self.aes.ctx_bytes,
            "vdi_ctx_bytes": self.vdi.ctx_bytes,
            "top_window": self.aes.wind_get_top(),
            "active_slide": self.slides[self.slide_idx].slide_id if self.slides else "",
            "slide_count": len(self.slides),
            "active_tool": self.active_tool,
            "show_orects": self.show_orects,
            "windows": windows,
            "vdi_stats": dict(self._last_stats),
            "framebuffer_sha384": self.vdi.framebuffer_sha384(self._wk_handle),
            "status": self._last_status,
        }


# ---------------------------------------------------------------------------
# Embeddable & Pop-Out Native GTK3 View Hosting GemAesVdiDesktop
# ---------------------------------------------------------------------------

AES_VDI_WM_CSS: str = """
.gem-aeswm-bar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-aeswm-status {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.14);
    font-family: monospace;
    font-size: 11px;
}
"""


class GemAesVdiPresentationView:
    """GTK3 host embedding the C99 GEM AES + VDI 3.1 Multi-Window Presentation Team Desktop."""

    def __init__(
        self,
        *,
        width: int = 1200,
        height: int = 740,
        on_status: Callable[[str], None] | None = None,
        on_popout: Callable[[], None] | None = None,
        on_launch_1990_pt2: Callable[[], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk  # type: ignore

        self._Gdk = Gdk
        self._Gtk = Gtk
        self._on_status = on_status
        self._on_popout = on_popout
        self._on_launch_1990_pt2 = on_launch_1990_pt2
        self.desktop = GemAesVdiDesktop(width=width, height=height)
        self._last_surface: cairo.ImageSurface | None = self.desktop.to_cairo_surface()
        self._draw_rect: tuple[float, float, float, float] = (0.0, 0.0, float(width), float(height))

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)

        # Compact top action strip
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-aeswm-bar")
        lbl = Gtk.Label(label="GEM AES + VDI 3.1  ·  PRESENTATION TEAM")
        lbl.set_xalign(0.0)
        bar.pack_start(lbl, False, False, 4)

        for blbl, act in (
            ("Prev", "slide:prev"),
            ("Next", "slide:next"),
            ("Cascade", "layout:cascade"),
            ("Tile", "layout:tile"),
            ("ORECT X-Ray", "vdi:orect"),
            ("1-Bit Mono", "vdi:mono"),
            ("ARGB32", "vdi:screen"),
            ("Classic Teal", "vdi:theme"),
        ):
            b = Gtk.Button(label=blbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.connect("clicked", lambda _b, a=act: self._run_action(a))
            bar.pack_start(b, False, False, 0)

        btn_load = Gtk.Button(label="Load .GEM/.PTP")
        btn_load.set_relief(Gtk.ReliefStyle.NONE)
        btn_load.connect("clicked", self._on_open_file_dialog)
        bar.pack_end(btn_load, False, False, 0)

        btn_exp = Gtk.Button(label="Export .GEM")
        btn_exp.set_relief(Gtk.ReliefStyle.NONE)
        btn_exp.connect("clicked", lambda *_: self._run_action("export:gem"))
        bar.pack_end(btn_exp, False, False, 0)

        if self._on_launch_1990_pt2 is not None:
            btn_1990 = Gtk.Button(label="1990 PT 2.0 VGA")
            btn_1990.set_relief(Gtk.ReliefStyle.NONE)
            btn_1990.connect("clicked", lambda *_: self._on_launch_1990_pt2())
            bar.pack_end(btn_1990, False, False, 0)

        if self._on_popout is not None:
            btn_pop = Gtk.Button(label="Pop Out AES Window")
            btn_pop.get_style_context().add_class("suggested-action")
            btn_pop.connect("clicked", lambda *_: self._on_popout())
            bar.pack_end(btn_pop, False, False, 0)

        root.pack_start(bar, False, False, 0)

        # Interactive C99 VDI Framebuffer DrawingArea
        da = Gtk.DrawingArea()
        da.set_hexpand(True)
        da.set_vexpand(True)
        da.set_can_focus(True)
        da.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
        )
        da.connect("draw", self._on_draw)
        da.connect("button-press-event", self._on_button_press)
        da.connect("button-release-event", self._on_button_release)
        da.connect("motion-notify-event", self._on_motion)
        da.connect("key-press-event", self._on_key_press)
        self._da = da
        root.pack_start(da, True, True, 0)

        self._status_lbl = Gtk.Label(label=self.desktop._last_status, xalign=0.0)
        self._status_lbl.get_style_context().add_class("gem-aeswm-status")
        root.pack_start(self._status_lbl, False, False, 0)

        self.widget = root

    def _refresh_surface(self) -> None:
        self._last_surface = self.desktop.to_cairo_surface()
        st = self.desktop.snapshot_state()
        vdi_s = st["vdi_stats"]
        line = (
            f"{st['status']}  |  AES={st['aes_ctx_bytes']}B  VDI={st['vdi_ctx_bytes']}B  "
            f"ops={vdi_s.get('opcodes_executed', 0):,}  top=w{st['top_window']}"
        )
        self._status_lbl.set_text(line)
        if self._on_status:
            try:
                self._on_status(st["status"])
            except Exception:
                pass
        self._da.queue_draw()

    def _run_action(self, action: str) -> None:
        self.desktop.execute_action(action)
        self._refresh_surface()

    def set_telemetry(self, telemetry: Mapping[str, Any]) -> None:
        self.desktop.set_telemetry(telemetry)
        self._refresh_surface()

    def _map_widget_xy(self, wx: float, wy: float) -> tuple[int, int]:
        dx, dy, dw, dh = self._draw_rect
        if dw <= 1.0 or dh <= 1.0:
            return (0, 0)
        mx = int((wx - dx) * self.desktop.width / dw)
        my = int((wy - dy) * self.desktop.height / dh)
        return (max(0, min(self.desktop.width - 1, mx)), max(0, min(self.desktop.height - 1, my)))

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        aw, ah = max(1, int(alloc.width)), max(1, int(alloc.height))
        if self._last_surface is None:
            self._last_surface = self.desktop.to_cairo_surface()
        sw, sh = float(self.desktop.width), float(self.desktop.height)
        scale = min(aw / sw, ah / sh)
        dw, dh = sw * scale, sh * scale
        dx, dy = (aw - dw) * 0.5, (ah - dh) * 0.5
        self._draw_rect = (dx, dy, dw, dh)

        cr.set_source_rgb(0.043, 0.043, 0.051)
        cr.paint()
        cr.save()
        cr.translate(dx, dy)
        cr.scale(scale, scale)
        cr.set_source_surface(self._last_surface, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.paint()
        cr.restore()
        return True

    def _on_button_press(self, widget: Any, ev: Any) -> bool:
        widget.grab_focus()
        mx, my = self._map_widget_xy(ev.x, ev.y)
        self.desktop.on_mouse_press(mx, my, int(ev.button))
        self._refresh_surface()
        return True

    def _on_motion(self, _widget: Any, ev: Any) -> bool:
        if not self.desktop._drag_kind:
            return False
        mx, my = self._map_widget_xy(ev.x, ev.y)
        self.desktop.on_mouse_move(mx, my)
        self._refresh_surface()
        return True

    def _on_button_release(self, _widget: Any, ev: Any) -> bool:
        if not self.desktop._drag_kind:
            return False
        mx, my = self._map_widget_xy(ev.x, ev.y)
        self.desktop.on_mouse_release(mx, my)
        self._refresh_surface()
        return True

    def _on_key_press(self, _widget: Any, ev: Any) -> bool:
        kname = self._Gdk.keyval_name(ev.keyval) or ""
        if self.desktop.on_key_press(kname):
            self._refresh_surface()
            return True
        return False

    def _on_open_file_dialog(self, *_args: Any) -> None:
        Gtk = self._Gtk
        dlg = Gtk.FileChooserDialog(
            title="Open .GEM Metafile or .PTP Presentation Deck",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("GEM Presentation Files (*.gem, *.pts, *.ptp)")
        for pat in ("*.gem", "*.GEM", "*.pts", "*.PTS", "*.ptp", "*.PTP"):
            flt.add_pattern(pat)
        dlg.add_filter(flt)
        try:
            if dlg.run() == Gtk.ResponseType.OK:
                fn = dlg.get_filename()
                if fn:
                    p = Path(fn)
                    if p.suffix.lower() == ".ptp":
                        self.desktop.load_ptp_deck(p)
                    else:
                        self.desktop.load_gem_metafile(p)
                    self._refresh_surface()
        finally:
            dlg.destroy()


def open_aes_vdi_presentation_window(
    *,
    width: int = 1200,
    height: int = 740,
    telemetry: Mapping[str, Any] | None = None,
    on_status: Callable[[str], None] | None = None,
    on_launch_1990_pt2: Callable[[], None] | None = None,
    standalone_main: bool = False,
) -> Any:
    """Open Presentation Team inside a standalone native GTK3 window backed by C99 AES + VDI 3.1."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk  # type: ignore

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        prov.load_from_data(AES_VDI_WM_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Gtk.Window(title="Nuclide Research ||| Presentation Team 2.0 (C99 GEM AES + VDI 3.1)")
    win.set_default_size(width + 16, height + 72)
    view = GemAesVdiPresentationView(
        width=width,
        height=height,
        on_status=on_status,
        on_launch_1990_pt2=on_launch_1990_pt2,
    )
    if telemetry:
        view.set_telemetry(telemetry)
    win.add(view.widget)
    if standalone_main:
        win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if standalone_main:
        Gtk.main()
    return win
