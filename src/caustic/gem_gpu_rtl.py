"""Python ctypes Bridge to GEM-G1 Live Verilated SystemVerilog VDI GPU (Device 71).

Drives native/c99/libgem_gpu_rtl.so (compiled directly from native/rtl_gem_gpu/rtl/gem_gpu_top.sv
via Verilator) and plugs cleanly into libgem_vdi.so and GTK3 GEM VDI Studio ("gpu_rtl").

Capabilities exposed live from SystemVerilog silicon:
  - Full Balma & Fitler (1986) Chapter 3 VDI command execution (64B cache-line BAR0 slots)
  - Hardware .GEM v400 Metafile Display-List DMA replay (OP_GPU_EXEC_META)
  - Hardware 16x16 scanout mouse cursor overlay (leaves VRAM untouched!)
  - Hardware 16-rect AES Window Scissor List (OP_GPU_CLIP_LIST)
  - Hardware 16x8 bit-matrix planar <-> chunky transpose DMA (vr_trnfm)
  - Live silicon telemetry counters (cycles, cmds, pixels, spans, clips, blits, oob_writes)
  - Zero-divider 256x24 CLUT RAMDAC -> Cairo FORMAT_ARGB32 scanout surface

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import struct
from pathlib import Path
from typing import Any, Optional

import cairo

GEM_GPU_CONTRACT = "gem-g1-sv-rtl-gpu/v1.0"
GEM_GPU_MAGIC = 0x47505531
GEM_GPU_CONSTITUTIONAL_MASK = 0x09
VDI_DEV_GPU_RTL = 71

GEM_GPU_OP_CLIP_LIST = 0xF0
GEM_GPU_OP_EXEC_META = 0xF1
GEM_GPU_OP_CURSOR_POS = 0xF2
GEM_GPU_OP_CURSOR_ROW = 0xF3

GEM_GPU_FLAG_BIG_ENDIAN = 0x1
GEM_GPU_FLAG_AUX_VRAM = 0x2
GEM_GPU_FLAG_FENCE_IRQ = 0x4

_DEFAULT_SO_PATH = Path(__file__).resolve().parents[2] / "native" / "c99" / "libgem_gpu_rtl.so"


class GemGpuTelemetry(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("abi_version", ctypes.c_uint32),
        ("constitutional_mask", ctypes.c_uint32),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("cycles", ctypes.c_uint32),
        ("cmds_retired", ctypes.c_uint32),
        ("pixels_written", ctypes.c_uint32),
        ("spans_emitted", ctypes.c_uint32),
        ("clipped_rejects", ctypes.c_uint32),
        ("blits_done", ctypes.c_uint32),
        ("oob_writes", ctypes.c_uint32),
        ("cursor_x", ctypes.c_uint32),
        ("cursor_y", ctypes.c_uint32),
        ("cursor_visible", ctypes.c_uint32),
    ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": GEM_GPU_CONTRACT,
            "magic": f"0x{self.magic:08x}",
            "abi_version": f"0x{self.abi_version:08x}",
            "constitutional_mask": f"0x{self.constitutional_mask:02x}",
            "width": int(self.width),
            "height": int(self.height),
            "cycles": int(self.cycles),
            "cmds_retired": int(self.cmds_retired),
            "pixels_written": int(self.pixels_written),
            "spans_emitted": int(self.spans_emitted),
            "clipped_rejects": int(self.clipped_rejects),
            "blits_done": int(self.blits_done),
            "oob_writes": int(self.oob_writes),
            "cursor_x": int(self.cursor_x),
            "cursor_y": int(self.cursor_y),
            "cursor_visible": bool(self.cursor_visible),
            "advisory_only": True,
            "clinical_action_authorized": False,
            "cure_claim": False,
            "wet_lab_validation_required": True,
            "sentience_claimed": False,
            "zoe_clone_claimed": False,
            "l5_agi_qualified": False,
        }


def pack_cmd_slot(
    opcode: int,
    sub_id: int = 0,
    handle: int = 0,
    flags: int = 0,
    n_pts: int = 0,
    n_int: int = 0,
    aux0: int = 0,
    i16_args: tuple[int, ...] | list[int] = (),
    raw_bytes: bytes = b"",
    raw_offset: int = 0,
) -> bytes:
    """Pack an exact 64-byte (1 cache-line) GEM-G1 BAR0 command slot."""
    buf = bytearray(64)
    handle_flags = ((flags & 0x0F) << 4) | (handle & 0x0F)
    struct.pack_into("<BBBBHH", buf, 0, opcode & 0xFF, sub_id & 0xFF, handle_flags, n_pts & 0xFF, n_int & 0xFFFF, aux0 & 0xFFFF)
    for idx, val in enumerate(i16_args[:28]):
        v = max(-32768, min(32767, int(val)))
        struct.pack_into("<h", buf, 8 + idx * 2, v)
    if raw_bytes:
        start = 8 + int(raw_offset)
        end = min(64, start + len(raw_bytes))
        buf[start:end] = raw_bytes[: end - start]
    return bytes(buf)


def _load_gpu_lib(so_path: Optional[Path] = None) -> ctypes.CDLL:
    path = Path(so_path) if so_path is not None else _DEFAULT_SO_PATH
    if not path.is_file():
        raise FileNotFoundError(
            f"GEM-G1 Verilated RTL driver not built: {path}. "
            f"Run: make -C native/rtl_gem_gpu shared"
        )
    lib = ctypes.CDLL(str(path))
    lib.gem_gpu_rtl_create.argtypes = [ctypes.c_uint16, ctypes.c_uint16]
    lib.gem_gpu_rtl_create.restype = ctypes.c_void_p
    lib.gem_gpu_rtl_destroy.argtypes = [ctypes.c_void_p]
    lib.gem_gpu_rtl_destroy.restype = None
    lib.gem_gpu_rtl_reset.argtypes = [ctypes.c_void_p]
    lib.gem_gpu_rtl_reset.restype = None
    lib.gem_gpu_rtl_mmio_read.argtypes = [ctypes.c_void_p, ctypes.c_uint16]
    lib.gem_gpu_rtl_mmio_read.restype = ctypes.c_uint32
    lib.gem_gpu_rtl_mmio_write.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint32]
    lib.gem_gpu_rtl_mmio_write.restype = None
    lib.gem_gpu_rtl_submit_slot.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    lib.gem_gpu_rtl_submit_slot.restype = ctypes.c_int32
    lib.gem_gpu_rtl_exec_slots.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    lib.gem_gpu_rtl_exec_slots.restype = ctypes.c_int32
    lib.gem_gpu_rtl_wait_idle.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gem_gpu_rtl_wait_idle.restype = ctypes.c_int32
    lib.gem_gpu_rtl_replay_metafile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    lib.gem_gpu_rtl_replay_metafile.restype = ctypes.c_int32
    lib.gem_gpu_rtl_set_cursor.argtypes = [ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int]
    lib.gem_gpu_rtl_set_cursor.restype = None
    lib.gem_gpu_rtl_set_clip_list.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint16]
    lib.gem_gpu_rtl_set_clip_list.restype = ctypes.c_int32
    lib.gem_gpu_rtl_vr_trnfm.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_uint16, ctypes.c_uint8, ctypes.c_int,
    ]
    lib.gem_gpu_rtl_vr_trnfm.restype = ctypes.c_int32
    lib.gem_gpu_rtl_scanout_argb32.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    lib.gem_gpu_rtl_scanout_argb32.restype = ctypes.c_int32
    lib.gem_gpu_rtl_get_pixel.argtypes = [
        ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16,
        ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.gem_gpu_rtl_get_pixel.restype = ctypes.c_int32
    lib.gem_gpu_rtl_get_telemetry.argtypes = [ctypes.c_void_p, ctypes.POINTER(GemGpuTelemetry)]
    lib.gem_gpu_rtl_get_telemetry.restype = ctypes.c_int32
    return lib


def is_gpu_rtl_available(so_path: Optional[Path] = None) -> bool:
    return (Path(so_path) if so_path is not None else _DEFAULT_SO_PATH).is_file()


class GemGpuRtlEngine:
    """High-level controller for the live Verilated GEM-G1 SystemVerilog GPU."""

    def __init__(self, width: int = 640, height: int = 480, so_path: Optional[Path] = None) -> None:
        self._lib = _load_gpu_lib(so_path)
        self.width = int(width)
        self.height = int(height)
        self._ctx = self._lib.gem_gpu_rtl_create(self.width, self.height)
        if not self._ctx:
            raise RuntimeError("gem_gpu_rtl_create returned NULL")

    def close(self) -> None:
        if getattr(self, "_ctx", None):
            self._lib.gem_gpu_rtl_destroy(self._ctx)
            self._ctx = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def reset(self) -> None:
        self._lib.gem_gpu_rtl_reset(self._ctx)

    def mmio_read(self, addr: int) -> int:
        return int(self._lib.gem_gpu_rtl_mmio_read(self._ctx, int(addr)))

    def mmio_write(self, addr: int, val: int) -> None:
        self._lib.gem_gpu_rtl_mmio_write(self._ctx, int(addr), int(val))

    def exec_slots(self, slots: list[bytes]) -> None:
        if not slots:
            return
        blob = b"".join(slots)
        if len(blob) != len(slots) * 64:
            raise ValueError("Each command slot must be exactly 64 bytes")
        buf = ctypes.create_string_buffer(blob, len(blob))
        rc = self._lib.gem_gpu_rtl_exec_slots(self._ctx, buf, len(slots))
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_exec_slots failed with rc={rc}")

    def replay_metafile(self, meta_bytes: bytes, *, scale_to_canvas: bool = True) -> None:
        buf = ctypes.create_string_buffer(meta_bytes, len(meta_bytes))
        rc = self._lib.gem_gpu_rtl_replay_metafile(self._ctx, buf, len(meta_bytes), 1 if scale_to_canvas else 0)
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_replay_metafile failed with rc={rc}")

    def set_cursor(self, x: int, y: int, visible: bool = True) -> None:
        self._lib.gem_gpu_rtl_set_cursor(self._ctx, int(x), int(y), 1 if visible else 0)

    def set_clip_list(self, rects: list[tuple[int, int, int, int]]) -> None:
        if not rects:
            self._lib.gem_gpu_rtl_set_clip_list(self._ctx, None, 0)
            return
        flat: list[int] = []
        for r in rects[:16]:
            flat.extend([int(r[0]), int(r[1]), int(r[2]), int(r[3])])
        arr = (ctypes.c_int16 * len(flat))(*flat)
        rc = self._lib.gem_gpu_rtl_set_clip_list(self._ctx, arr, len(rects[:16]))
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_set_clip_list failed with rc={rc}")

    def vr_trnfm(self, src: bytes, tiles: int, nplanes: int, *, chunky_to_planar: bool = False) -> bytes:
        out_len = (tiles * 2 * nplanes) if chunky_to_planar else (tiles * 16)
        in_buf = ctypes.create_string_buffer(src, len(src))
        out_buf = ctypes.create_string_buffer(out_len)
        rc = self._lib.gem_gpu_rtl_vr_trnfm(
            self._ctx, in_buf, out_buf, int(tiles), int(nplanes), 1 if chunky_to_planar else 0
        )
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_vr_trnfm failed with rc={rc}")
        return bytes(out_buf.raw)

    def get_pixel(self, x: int, y: int) -> tuple[int, int]:
        hw = ctypes.c_uint8(0)
        idx = ctypes.c_uint8(0)
        rc = self._lib.gem_gpu_rtl_get_pixel(self._ctx, int(x), int(y), ctypes.byref(hw), ctypes.byref(idx))
        if rc != 0:
            raise ValueError(f"Out of bounds get_pixel({x}, {y})")
        return int(hw.value), int(idx.value)

    def telemetry(self) -> dict[str, Any]:
        tel = GemGpuTelemetry()
        rc = self._lib.gem_gpu_rtl_get_telemetry(self._ctx, ctypes.byref(tel))
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_get_telemetry failed with rc={rc}")
        return tel.to_dict()

    def execute_command_dicts(self, commands: list[dict[str, Any]], *, max_step: int | None = None) -> int:
        """Translate VdiCommandList dicts directly into 64B GEM-G1 RTL slots and execute."""
        slots: list[bytes] = []
        limit = len(commands) if max_step is None else min(len(commands), max(0, int(max_step)))
        for cmd in commands[:limit]:
            op = str(cmd.get("op", ""))
            if op == "v_clrwk":
                slots.append(pack_cmd_slot(3))
            elif op == "vswr_mode":
                slots.append(pack_cmd_slot(32, n_int=1, i16_args=[int(cmd.get("mode", 1))]))
            elif op == "vsl_type":
                slots.append(pack_cmd_slot(15, n_int=1, i16_args=[int(cmd.get("style", 1))]))
            elif op == "vsl_udsty":
                slots.append(pack_cmd_slot(113, n_int=1, i16_args=[int(cmd.get("pattern", 0xFFFF)) - 0x10000 if int(cmd.get("pattern", 0xFFFF)) > 32767 else int(cmd.get("pattern", 0xFFFF))]))
            elif op == "vsl_width":
                slots.append(pack_cmd_slot(16, n_int=1, i16_args=[int(cmd.get("width", 1))]))
            elif op == "vsl_color":
                slots.append(pack_cmd_slot(17, n_int=1, i16_args=[int(cmd.get("color", 1))]))
            elif op == "vsl_ends":
                slots.append(pack_cmd_slot(108, n_int=2, i16_args=[int(cmd.get("beg", 0)), int(cmd.get("end", 0))]))
            elif op == "vsm_type":
                slots.append(pack_cmd_slot(18, n_int=1, i16_args=[int(cmd.get("type", 3))]))
            elif op == "vsm_height":
                slots.append(pack_cmd_slot(19, n_int=1, i16_args=[int(cmd.get("height", 8))]))
            elif op == "vsm_color":
                slots.append(pack_cmd_slot(20, n_int=1, i16_args=[int(cmd.get("color", 1))]))
            elif op == "vsf_interior":
                slots.append(pack_cmd_slot(23, n_int=1, i16_args=[int(cmd.get("interior", 1))]))
            elif op == "vsf_style":
                slots.append(pack_cmd_slot(24, n_int=1, i16_args=[int(cmd.get("style", 1))]))
            elif op == "vsf_color":
                slots.append(pack_cmd_slot(25, n_int=1, i16_args=[int(cmd.get("color", 1))]))
            elif op == "vsf_perimeter":
                slots.append(pack_cmd_slot(104, n_int=1, i16_args=[int(cmd.get("vis", 1))]))
            elif op == "vst_font":
                slots.append(pack_cmd_slot(21, n_int=1, i16_args=[int(cmd.get("font", 1))]))
            elif op == "vst_color":
                slots.append(pack_cmd_slot(22, n_int=1, i16_args=[int(cmd.get("color", 1))]))
            elif op == "vst_height":
                slots.append(pack_cmd_slot(12, n_int=1, i16_args=[int(cmd.get("height", 8))]))
            elif op == "vst_rotation":
                slots.append(pack_cmd_slot(13, n_int=1, i16_args=[int(cmd.get("angle", 0))]))
            elif op == "vst_effects":
                slots.append(pack_cmd_slot(106, n_int=1, i16_args=[int(cmd.get("effects", 0))]))
            elif op == "vst_alignment":
                slots.append(pack_cmd_slot(39, n_int=2, i16_args=[int(cmd.get("hor", 0)), int(cmd.get("vert", 0))]))
            elif op == "vs_clip":
                slots.append(pack_cmd_slot(
                    129, n_pts=2, n_int=1,
                    i16_args=[
                        1 if cmd.get("enabled", True) else 0,
                        int(cmd.get("x0", 0)), int(cmd.get("y0", 0)),
                        int(cmd.get("x1", self.width - 1)), int(cmd.get("y1", self.height - 1)),
                    ],
                ))
            elif op == "vs_color":
                rgb = cmd.get("rgb", [1000, 1000, 1000])
                slots.append(pack_cmd_slot(14, n_int=4, i16_args=[int(cmd.get("index", 1)), int(rgb[0]), int(rgb[1]), int(rgb[2])]))
            elif op == "vr_recfl":
                slots.append(pack_cmd_slot(
                    114, n_pts=2,
                    i16_args=[int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"])],
                ))
            elif op in ("v_bar", "v_rbox", "v_rfbox"):
                sub = 1 if op == "v_bar" else (8 if op == "v_rbox" else 9)
                slots.append(pack_cmd_slot(
                    11, sub_id=sub, n_pts=2,
                    i16_args=[int(cmd["x0"]), int(cmd["y0"]), int(cmd["x1"]), int(cmd["y1"])],
                ))
            elif op == "v_circle":
                slots.append(pack_cmd_slot(
                    11, sub_id=4, n_pts=3,
                    i16_args=[int(cmd["xc"]), int(cmd["yc"]), int(cmd["r"])],
                ))
            elif op == "v_ellipse":
                slots.append(pack_cmd_slot(
                    11, sub_id=5, n_pts=2,
                    i16_args=[int(cmd["xc"]), int(cmd["yc"]), int(cmd["xrad"]), int(cmd["yrad"])],
                ))
            elif op in ("v_arc", "v_pieslice"):
                sub = 2 if op == "v_arc" else 3
                slots.append(pack_cmd_slot(
                    11, sub_id=sub, n_pts=4, n_int=2,
                    i16_args=[int(cmd["xc"]), int(cmd["yc"]), int(cmd["r"]), int(cmd["sang"]), int(cmd["eang"])],
                ))
            elif op in ("v_ellarc", "v_ellpie"):
                sub = 6 if op == "v_ellarc" else 7
                slots.append(pack_cmd_slot(
                    11, sub_id=sub, n_pts=2, n_int=2,
                    i16_args=[int(cmd["xc"]), int(cmd["yc"]), int(cmd["xrad"]), int(cmd["yrad"]), int(cmd["sang"]), int(cmd["eang"])],
                ))
            elif op in ("v_pline", "v_pmarker", "v_fillarea"):
                pts = cmd.get("points", [])
                if pts:
                    op_id = 6 if op == "v_pline" else (7 if op == "v_pmarker" else 9)
                    flat: list[int] = []
                    for pt in pts[:14]:
                        flat.extend([int(pt[0]), int(pt[1])])
                    slots.append(pack_cmd_slot(op_id, n_pts=len(pts[:14]), i16_args=flat))
            elif op == "v_gtext":
                raw = str(cmd.get("text", "")).encode("ascii", errors="replace")[:50]
                slots.append(pack_cmd_slot(
                    8, n_pts=1, n_int=len(raw),
                    i16_args=[int(cmd["x"]), int(cmd["y"])],
                    raw_bytes=raw, raw_offset=4,
                ))
            elif op == "v_justified":
                raw = str(cmd.get("text", "")).encode("ascii", errors="replace")[:44]
                slots.append(pack_cmd_slot(
                    11, sub_id=10, n_pts=2, n_int=len(raw),
                    i16_args=[
                        int(cmd["x"]), int(cmd["y"]), int(cmd.get("length", 200)),
                        int(cmd.get("word_space", 1)), int(cmd.get("char_space", 0)),
                    ],
                    raw_bytes=raw, raw_offset=10,
                ))
        self.exec_slots(slots)
        return len(slots)

    def scanout_bytes(self, *, include_cursor: bool = True) -> bytes:
        n_px = self.width * self.height
        arr = (ctypes.c_uint32 * n_px)()
        rc = self._lib.gem_gpu_rtl_scanout_argb32(self._ctx, arr, n_px, 1 if include_cursor else 0)
        if rc != 0:
            raise RuntimeError(f"gem_gpu_rtl_scanout_argb32 failed with rc={rc}")
        return bytes(arr)

    def to_cairo_surface(self, *, include_cursor: bool = True) -> cairo.ImageSurface:
        raw = bytearray(self.scanout_bytes(include_cursor=include_cursor))
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, self.width)
        return cairo.ImageSurface.create_for_data(raw, cairo.FORMAT_ARGB32, self.width, self.height, stride)

    def framebuffer_sha384(self, *, include_cursor: bool = False) -> str:
        return hashlib.sha384(self.scanout_bytes(include_cursor=include_cursor)).hexdigest()


__all__ = [
    "GEM_GPU_CONSTITUTIONAL_MASK",
    "GEM_GPU_CONTRACT",
    "GEM_GPU_MAGIC",
    "GemGpuRtlEngine",
    "GemGpuTelemetry",
    "VDI_DEV_GPU_RTL",
    "is_gpu_rtl_available",
    "pack_cmd_slot",
]
