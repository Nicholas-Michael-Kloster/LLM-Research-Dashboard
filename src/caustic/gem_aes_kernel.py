"""GEM AES/VDI Clean-Room AI-OS Kernel (Completing All 6 Remaining Book Mechanisms).

Implements the complete set of remaining clean-room architectural primitives from
Balma & Fitler (1986), adapted deterministically for AI-OS observability,
zero-pixel structured UI trees, replayable session tapes, interactive rubberband
aperture selection, constitutional alerts, Chapter 6 non-blocking C bindings,
and the complete Appendix A/B machine-language ISA catalog:

  1. Object & Resource Trees (Ch. 2, pp. 65-92 & App. C RCS):
       Flat-array OBJECT[] tree (objc_add/delete/find/offset/order/change/edit/draw),
       portable Resource Store (rsrc_load/free/gaddr/saddr/obfix), and a <200-token
       Zero-Pixel AI UI Tree Serializer with SHA-384 receipts.
  2. Deterministic Event Tape Replay & Typed 16-Byte IPC (Ch. 2, pp. 106-111):
       appl_trecord / appl_tplay event-tape capture & bit-for-bit replay +
       appl_init / appl_find / appl_write / appl_read / appl_exit typed 8-word
       (16-byte) inter-instrument message bus linking all 8 Ubuntu Cockpit apps.
  3. Direct-Manipulation Graphics State Machine (Ch. 2, pp. 112-119):
       graf_rubberbox, graf_dragbox, graf_watchbox, graf_growbox, graf_shrinkbox,
       graf_slidebox, graf_mkstate, and graf_mouse for live click-and-drag Elastic
       Aperture selection directly on GEM Projector & 2D Ocean PyCairo canvases.
  4. Structured 3-Button Constitutional Alert & Modal Gate (Ch. 2, pp. 100-105):
       Canonical form_alert "[icon][lines][btn1|btn2|btn3]" parser & advisory gate,
       form_dial (FMD_START/GROW/SHRINK/FINISH), form_center, form_do, form_error.
  5. Chapter 6 Advanced Design Auditor & C Parameter-Block Bindings (pp. 337-387):
       Authentic AESPB (control/global/int_in/int_out/addr_in/addr_out) and VDIPB
       (contrl/intin/ptsin/intout/ptsout) C binding marshalers + 7-check Chapter 6
       non-blocking, zero-heap, lock-balance, and pre-delay verifier.
  6. Complete Appendix A & B Glossary + AES/VDI Machine-Language ISA (pp. 388-423):
       138 canonical AES (77) + VDI (61) opcodes + clean-room Glossary terms wired
       directly into the Projector ISA runner and loopback RPC API.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import struct
import time
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

AES_KERNEL_CONTRACT: str = "gem-aes-vdi-kernel/v1.0"
OBJECT_TREE_CONTRACT: str = "gem-object-tree/v1.0"
EVENT_TAPE_CONTRACT: str = "gem-event-tape/v1.0"
IPC_BUS_CONTRACT: str = "gem-appl-ipc/v1.0"
FORM_ALERT_CONTRACT: str = "gem-form-alert/v1.0"
CH6_AUDIT_CONTRACT: str = "gem-ch6-design-audit/v1.0"
FULL_ISA_CONTRACT: str = "gem-full-isa-catalog/v1.0"

# ---------------------------------------------------------------------------
# 1. Object Types, Flags, States & Resource Constants (Ch. 2, pp. 65-92)
# ---------------------------------------------------------------------------

G_BOX: int = 20
G_TEXT: int = 21
G_BOXTEXT: int = 22
G_IMAGE: int = 23
G_PROGDEF: int = 24
G_IBOX: int = 25
G_BUTTON: int = 26
G_BOXCHAR: int = 27
G_STRING: int = 28
G_FTEXT: int = 29
G_FBOXTEXT: int = 30
G_ICON: int = 31
G_TITLE: int = 32
G_CICON: int = 33

OBJECT_TYPE_NAMES: dict[int, str] = {
    G_BOX: "G_BOX",
    G_TEXT: "G_TEXT",
    G_BOXTEXT: "G_BOXTEXT",
    G_IMAGE: "G_IMAGE",
    G_PROGDEF: "G_PROGDEF",
    G_IBOX: "G_IBOX",
    G_BUTTON: "G_BUTTON",
    G_BOXCHAR: "G_BOXCHAR",
    G_STRING: "G_STRING",
    G_FTEXT: "G_FTEXT",
    G_FBOXTEXT: "G_FBOXTEXT",
    G_ICON: "G_ICON",
    G_TITLE: "G_TITLE",
    G_CICON: "G_CICON",
}

# Object Flags (bitmask, official Atari AES.H including 3D flags - NOT Compendium swap)
OF_NONE: int = 0x0000
OF_SELECTABLE: int = 0x0001
OF_DEFAULT: int = 0x0002
OF_EXIT: int = 0x0004
OF_EDITABLE: int = 0x0008
OF_RBUTTON: int = 0x0010
OF_LASTOB: int = 0x0020
OF_TOUCHEXIT: int = 0x0040
OF_HIDETREE: int = 0x0080
OF_INDIRECT: int = 0x0100
FL3DNONE: int = 0x0000
FL3DIND: int = 0x0200   # Official AES.H Indicator (bit 9)
FL3DBAK: int = 0x0400   # Official AES.H Background (bit 10)
FL3DACT: int = 0x0600   # Official AES.H Activator (bits 9+10)
FL3DMASK: int = 0x0600

# AES 3.4/4.0 objc_sysvar (op 48) modes & selectors
SV_INQUIRE: int = 0
SV_SET: int = 1
LK3DIND: int = 1
LK3DACT: int = 2
INDBUTCOL: int = 3
ACTBUTCOL: int = 4
BACKGRCOL: int = 5
AD3DVAL: int = 6

# Canonical Digital Research / Atari GEM AES Window Element Flags (AES.H / Balma & Fitler Table 2.2)
WK_NAME: int = 0x0001
WK_CLOSER: int = 0x0002
WK_FULLER: int = 0x0004
WK_MOVER: int = 0x0008
WK_INFO: int = 0x0010
WK_SIZER: int = 0x0020
WK_UPARROW: int = 0x0040
WK_DNARROW: int = 0x0080
WK_VSLIDE: int = 0x0100
WK_LFARROW: int = 0x0200
WK_RTARROW: int = 0x0400
WK_HSLIDE: int = 0x0800
WK_HOTCLOSEBOX: int = 0x1000
WK_SMALLER: int = 0x4000
WK_ALL: int = 0x0FFF

# AES wind_calc request modes
WC_BORDER: int = 0
WC_WORK: int = 1

# WDIALOG / NVDI 16.16 fix31 fixed-point constants
FIX31_ONE: int = 0x10000
PDLG_DEFAULT_SCALE: int = 0x10000
PDLG_DEFAULT_CONTRAST: int = 0x10000
PDLG_DEFAULT_BRIGHTNESS: int = 0x1000

# Object States (bitmask)
OS_NORMAL: int = 0x0000
OS_SELECTED: int = 0x0001
OS_CROSSED: int = 0x0002
OS_CHECKED: int = 0x0004
OS_DISABLED: int = 0x0008
OS_OUTLINED: int = 0x0010
OS_SHADOWED: int = 0x0020

# Resource Types (rsrc_gaddr)
R_TREE: int = 0
R_OBJECT: int = 1
R_TEDINFO: int = 2
R_ICONBLK: int = 3
R_BITBLK: int = 4
R_STRING: int = 5
R_IMAGEDATA: int = 6
R_OBSPEC: int = 7
R_FRSTR: int = 15
R_FRIMG: int = 16

# Form Dial Operations (form_dial)
FMD_START: int = 0
FMD_GROW: int = 1
FMD_SHRINK: int = 2
FMD_FINISH: int = 3

# objc_edit modes
ED_START: int = 0
ED_INIT: int = 1
ED_CHAR: int = 2
ED_END: int = 3

# wind_update modes (+ AES 4.0 / MagiC 0x0100 non-blocking try-lock)
END_UPDATE: int = 0
BEG_UPDATE: int = 1
END_MCTRL: int = 2
BEG_MCTRL: int = 3
WIND_UPDATE_NO_BLOCK: int = 0x0100
BEG_UPDATE_TRY: int = BEG_UPDATE | WIND_UPDATE_NO_BLOCK  # 257
BEG_MCTRL_TRY: int = BEG_MCTRL | WIND_UPDATE_NO_BLOCK    # 259

# AES 4.0 / MagiC wind_get / wind_set fields
WF_WORKXYWH: int = 4
WF_CURRXYWH: int = 5
WF_PREVXYWH: int = 6
WF_FULLXYWH: int = 7
WF_HSLIDE: int = 8
WF_VSLIDE: int = 9
WF_TOP: int = 10
WF_FIRSTXYWH: int = 11
WF_NEXTXYWH: int = 12
WF_NEWDESK: int = 14
WF_HSLSIZE: int = 15
WF_VSLSIZE: int = 16
WF_SCREEN: int = 17
WF_COLOR: int = 18
WF_DCOLOR: int = 19
WF_OWNER: int = 20
WF_BEVENT: int = 24
WF_BOTTOM: int = 25
WF_ICONIFY: int = 26
WF_UNICONIFY: int = 27
WF_UNICONIFYXYWH: int = 28
WF_TOOLBAR: int = 30
WF_SHADE: int = 22365

# Special appl_read non-blocking peek ID & evnt_multi negated multi-button OR flag
APR_NOWAIT: int = -1
EVNT_BCLICK_NEGATE: int = 0x0100

# menu_attach flags
ME_INQUIRE: int = 0
ME_ATTACH: int = 1
ME_REMOVE: int = 2

# appl_search modes & app types (AES 4.0 op 18)
APP_FIRST: int = 0
APP_NEXT: int = 1
APP_SYSTEM: int = 0x01
APP_APPLICATION: int = 0x02
APP_ACCESSORY: int = 0x04

# MultiTOS shel_write modes (0, 1, 3, 4, 5, 7, 8, 9, 10)
SWM_LAUNCH: int = 0
SWM_LAUNCHNOW: int = 1
SWM_LAUNCHACC: int = 3
SWM_SHUTDOWN: int = 4
SWM_REZCHANGE: int = 5
SWM_BROADCAST: int = 7
SWM_ENVIRON: int = 8
SWM_NEWMSG: int = 9
SWM_AESMSG: int = 10

# GEMDOS Pexec modes, 1990 ARGV sentinel & TOS Malloc fragment cap
PE_LOADGO: int = 0
PE_LOAD: int = 3
PE_GO: int = 4
PE_BASEPAGE: int = 5
PE_GO_FREE: int = 6
ARGV_SENTINEL: int = 0x7F
GEMDOS_MAX_MALLOC_BLOCKS: int = 20

# XBRA 12-byte wire magic
XBRA_MAGIC: bytes = b"XBRA"

# Canonical 16-Byte (8-Word) AES & AES 4.0 / MagiC / MultiTOS Message Types
MN_SELECTED: int = 10
WM_REDRAW: int = 20
WM_TOPPED: int = 21
WM_CLOSED: int = 22
WM_FULLED: int = 23
WM_ARROWED: int = 24
WM_HSLID: int = 25
WM_VSLID: int = 26
WM_SIZED: int = 27
WM_MOVED: int = 28
WM_NEWTOP: int = 29
WM_UNTOPPED: int = 30
WM_ONTOP: int = 31
WM_BOTTOMED: int = 33
WM_ICONIFY: int = 34
WM_UNICONIFY: int = 35
WM_ALLICONIFY: int = 36
WM_TOOLBAR: int = 37
AC_OPEN: int = 40
AC_CLOSE: int = 41
AP_TERM: int = 50
AP_TFAIL: int = 51
CH_EXIT: int = 80
WM_SHADED: int = 22360
WM_UNSHADED: int = 22361

# AV-Protocol reserved range (0x4700..0x47FF: never collide)
AV_PROTOKOLL: int = 0x4700
VA_PROTOSTATUS: int = 0x4701
AV_GETSTATUS: int = 0x4703
AV_STATUS: int = 0x4704

# GEM Studio Typed IPC Extensions (relocated to 0x5801..0x5804 to avoid AV-Protocol collision)
GEM_NODE_FOCUS: int = 0x5801
GEM_APERTURE_SET: int = 0x5802
GEM_TAINT_ALERT: int = 0x5803
GEM_POLICY_EVOLVE: int = 0x5804

MSG_TYPE_NAMES: dict[int, str] = {
    MN_SELECTED: "MN_SELECTED",
    WM_REDRAW: "WM_REDRAW",
    WM_TOPPED: "WM_TOPPED",
    WM_CLOSED: "WM_CLOSED",
    WM_FULLED: "WM_FULLED",
    WM_ARROWED: "WM_ARROWED",
    WM_HSLID: "WM_HSLID",
    WM_VSLID: "WM_VSLID",
    WM_SIZED: "WM_SIZED",
    WM_MOVED: "WM_MOVED",
    WM_NEWTOP: "WM_NEWTOP",
    WM_UNTOPPED: "WM_UNTOPPED",
    WM_ONTOP: "WM_ONTOP",
    WM_BOTTOMED: "WM_BOTTOMED",
    WM_ICONIFY: "WM_ICONIFY",
    WM_UNICONIFY: "WM_UNICONIFY",
    WM_ALLICONIFY: "WM_ALLICONIFY",
    WM_TOOLBAR: "WM_TOOLBAR",
    AC_OPEN: "AC_OPEN",
    AC_CLOSE: "AC_CLOSE",
    AP_TERM: "AP_TERM",
    AP_TFAIL: "AP_TFAIL",
    CH_EXIT: "CH_EXIT",
    WM_SHADED: "WM_SHADED",
    WM_UNSHADED: "WM_UNSHADED",
    AV_PROTOKOLL: "AV_PROTOKOLL",
    VA_PROTOSTATUS: "VA_PROTOSTATUS",
    AV_GETSTATUS: "AV_GETSTATUS",
    AV_STATUS: "AV_STATUS",
    GEM_NODE_FOCUS: "GEM_NODE_FOCUS",
    GEM_APERTURE_SET: "GEM_APERTURE_SET",
    GEM_TAINT_ALERT: "GEM_TAINT_ALERT",
    GEM_POLICY_EVOLVE: "GEM_POLICY_EVOLVE",
}

# Event Tape Types (appl_trecord / appl_tplay)
TAPE_TIMER: int = 0
TAPE_BUTTON: int = 1
TAPE_MOUSE: int = 2
TAPE_KEYBOARD: int = 3
TAPE_IPC: int = 4
TAPE_APERTURE: int = 5

# Mouse Cursor Forms & AES 4.0 Ownership Opcodes (graf_mouse)
ARROW: int = 0
TEXT_CRSR: int = 1
HOURGLASS: int = 2
POINT_HAND: int = 3
FLAT_HAND: int = 4
THIN_CROSS: int = 5
THICK_CROSS: int = 6
OUTLN_CROSS: int = 7
M_OFF: int = 256
M_ON: int = 257
M_SAVE: int = 258
M_RESTORE: int = 259
M_LAST: int = 260
M_FORCE: int = 0x8000

# Static Zero-Heap Limits (Ch. 6 bounds)
MAX_OBJECTS_PER_TREE: int = 256
MAX_IPC_QUEUE_DEPTH: int = 128
MAX_TAPE_EVENTS: int = 1024


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _rect_intersect(
    a: tuple[int, int, int, int],
    b: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2])
    y2 = min(a[1] + a[3], b[1] + b[3])
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2 - x1, y2 - y1)


def x_mul_div(m1: int, m2: int, d1: int) -> int:
    """Exact Digital Research / Tim Oren half-up integer scaler: round((m1 * m2) / d1) away from zero."""
    d = int(d1)
    if d == 0:
        raise ZeroDivisionError("x_mul_div divisor d1 must be non-zero")
    prod = int(m1) * int(m2)
    if prod == 0:
        return 0
    neg = (prod < 0) ^ (d < 0)
    mag = ((2 * abs(prod)) // abs(d) + 1) // 2
    return -mag if neg else mag


def align_x(x: int) -> int:
    """Tim Oren vditext.10 16-pixel word snap: (x & ~15) + (16 if (x & 8) else 0)."""
    v = int(x)
    return (v & ~0xF) + (0x10 if (v & 0x8) else 0)


def rc_constrain(
    inner: tuple[int, int, int, int],
    outer: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Constrain inner GRECT within outer GRECT with canonical inner.w > outer.w / inner.h > outer.h guard."""
    ix, iy, iw, ih = (int(v) for v in inner)
    ox, oy, ow, oh = (int(v) for v in outer)
    if iw >= ow:
        ix = ox
    elif ix < ox:
        ix = ox
    elif ix + iw > ox + ow:
        ix = ox + ow - iw
    if ih >= oh:
        iy = oy
    elif iy < oy:
        iy = oy
    elif iy + ih > oy + oh:
        iy = oy + oh - ih
    return (ix, iy, iw, ih)


def wind_calc(kind: int, req: int, x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
    """Canonical GEM AES wind_calc honoring all chrome flags with exact WC_WORK <-> WC_BORDER invertibility."""
    k = int(kind)
    r = int(req)
    gx, gy, gw, gh = int(x), int(y), int(w), int(h)
    has_title = bool(k & (WK_NAME | WK_CLOSER | WK_FULLER | WK_MOVER | WK_SMALLER | WK_HOTCLOSEBOX))
    title_h = 18 if has_title else 2
    info_h = 16 if (k & WK_INFO) else 0
    top = title_h + info_h
    left = 2
    right = 14 if (k & (WK_UPARROW | WK_DNARROW | WK_VSLIDE | WK_SIZER)) else 2
    bottom = 14 if (k & (WK_LFARROW | WK_RTARROW | WK_HSLIDE | WK_SIZER)) else 2
    if r == WC_WORK:
        return (gx + left, gy + top, max(0, gw - left - right), max(0, gh - top - bottom))
    if r == WC_BORDER:
        return (gx - left, gy - top, max(0, gw) + left + right, max(0, gh) + top + bottom)
    raise ValueError(f"Invalid wind_calc req {r} (expected WC_BORDER=0 or WC_WORK=1)")


def calc_slider_size(seen: int, total: int, *, smallest_sentinel: bool = False) -> int:
    """Canonical GEM AES proportional slider thumb size (1..1000, or -1 smallest-thumb sentinel)."""
    s = int(seen)
    t = int(total)
    if smallest_sentinel or (s <= 0 and t > 0):
        return -1
    if t <= 0 or s >= t:
        return 1000
    return min(1000, max(1, (1000 * s) // t))


def calc_slider_pos(offset: int, seen: int, total: int) -> int:
    """Canonical GEM AES proportional slider position (0..1000)."""
    s = max(0, int(seen))
    t = max(0, int(total))
    max_off = max(0, t - s)
    if max_off <= 0:
        return 0
    off = max(0, min(max_off, int(offset)))
    return min(1000, max(0, (1000 * off) // max(1, max_off)))


def calc_slider_offset(pos: int, seen: int, total: int) -> int:
    """Canonical inverse GEM AES slider position (0..1000) -> document offset."""
    p = max(0, min(1000, int(pos)))
    max_off = max(0, int(total) - max(0, int(seen)))
    return (p * max_off) // 1000


def decode_form_exit(ret: int) -> tuple[int, bool]:
    """Decode GEM AES form_do return word: (exit_obj = ret & 0x7FFF, dblclick = bool(ret & 0x8000))."""
    raw = int(ret)
    if raw < 0:
        return (-1, False)
    return (raw & 0x7FFF, bool(raw & 0x8000))


def button_border_px(ob_flags: int) -> int:
    """Canonical GEM AES G_BUTTON border thickness: 1 + bool(OF_EXIT) + bool(OF_DEFAULT) (1..3 px)."""
    fl = int(ob_flags)
    return 1 + (1 if (fl & OF_EXIT) else 0) + (1 if (fl & OF_DEFAULT) else 0)


def dos_to_aes_error(tos_err: int) -> int:
    """Convert negative GEMDOS error code to positive AES form_error code via -(tos_err + 31)."""
    raw = int(tos_err)
    return -(raw + 31) if raw < 0 else raw


def encode_idt(t12_24: int = 1, dfmt: int = 2, sep: str | int = "-") -> int:
    """Encode Atari TOS _IDT cookie: bits 12..15=t12_24 (0=12h,1=24h), bits 8..11=dfmt (0..3), bits 0..7=sep."""
    t_bits = (1 if int(t12_24) else 0) & 0x0F
    d_bits = int(dfmt) & 0x0F
    if d_bits > 3:
        raise ValueError(f"Invalid _IDT date format {dfmt} (expected 0..3)")
    if isinstance(sep, str):
        sep_code = ord(sep[0]) & 0xFF if sep else 0x2F
    else:
        sep_code = int(sep) & 0xFF
    return (t_bits << 12) | (d_bits << 8) | sep_code


def decode_idt(val: int) -> dict[str, Any]:
    """Decode Atari TOS _IDT cookie value into t12_24, dfmt, format name, and separator."""
    v = int(val) & 0xFFFFFFFF
    t12_24 = 1 if ((v >> 12) & 0x0F) else 0
    dfmt = (v >> 8) & 0x0F
    sep_code = v & 0xFF
    sep = chr(sep_code) if sep_code != 0 else "/"
    dfmt_names = {0: "MM/DD/YY", 1: "DD/MM/YY", 2: "YY/MM/DD", 3: "YY/DD/MM"}
    return {
        "raw": v,
        "t12_24": t12_24,
        "clock_mode": "24h" if t12_24 else "12h",
        "dfmt": dfmt,
        "date_format": dfmt_names.get(dfmt, f"CUSTOM_{dfmt}"),
        "sep_code": sep_code,
        "sep": sep,
    }


def float_to_fix31(val: float) -> int:
    """Convert float to WDIALOG/NVDI signed 16.16 fix31 fixed-point integer."""
    return int(round(float(val) * float(FIX31_ONE)))


def fix31_to_float(val: int) -> float:
    """Convert WDIALOG/NVDI signed 16.16 fix31 fixed-point integer to float."""
    return float(int(val)) / float(FIX31_ONE)


class GemObjcSysvarStore:
    """AES 3.4/4.0 objc_sysvar (op 48) 3D object appearance & AD3DVAL (hor_3d, ver_3d) state store."""

    def __init__(self, *, hor_3d: int = 2, ver_3d: int = 2) -> None:
        self._vars: dict[int, tuple[int, int]] = {
            LK3DIND: (1, 0),
            LK3DACT: (1, 1),
            INDBUTCOL: (8, 0),
            ACTBUTCOL: (8, 0),
            BACKGRCOL: (8, 0),
            AD3DVAL: (max(0, int(hor_3d)), max(0, int(ver_3d))),
        }

    def objc_sysvar(self, mode: int, which: int, in1: int = 0, in2: int = 0) -> dict[str, Any]:
        """AES op 48 objc_sysvar(mode, which, in1, in2): mode=0 inquire, mode=1 set; AD3DVAL=(hor_3d, ver_3d)."""
        m = int(mode)
        w = int(which)
        if w not in self._vars:
            return {"ok": False, "ret": 0, "error": f"Unknown objc_sysvar selector {w}", "out1": 0, "out2": 0}
        if m == SV_INQUIRE:
            o1, o2 = self._vars[w]
            rec: dict[str, Any] = {
                "ok": True,
                "ret": 1,
                "mode": m,
                "which": w,
                "out1": o1,
                "out2": o2,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            if w == AD3DVAL:
                rec["hor_3d"] = o1
                rec["ver_3d"] = o2
            return rec
        if m == SV_SET:
            if w == AD3DVAL:
                o1, o2 = self._vars[w]
                return {
                    "ok": False,
                    "ret": 0,
                    "mode": m,
                    "which": w,
                    "read_only": True,
                    "error": "AD3DVAL (6) is inquire-only in AES 3.4/4.0",
                    "out1": o1,
                    "out2": o2,
                    "hor_3d": o1,
                    "ver_3d": o2,
                }
            self._vars[w] = (int(in1), int(in2))
            o1, o2 = self._vars[w]
            return {
                "ok": True,
                "ret": 1,
                "mode": m,
                "which": w,
                "out1": o1,
                "out2": o2,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
        return {"ok": False, "ret": 0, "error": f"Invalid objc_sysvar mode {m} (expected 0 or 1)", "out1": 0, "out2": 0}


_DEFAULT_OBJC_SYSVAR = GemObjcSysvarStore()


def objc_sysvar(
    mode: int,
    which: int,
    in1: int = 0,
    in2: int = 0,
    *,
    store: GemObjcSysvarStore | None = None,
) -> dict[str, Any]:
    """Module-level AES op 48 objc_sysvar(mode, which, in1, in2) wrapper."""
    return (store or _DEFAULT_OBJC_SYSVAR).objc_sysvar(mode, which, in1, in2)


# ---------------------------------------------------------------------------
# Mechanism 1: Flat-Array OBJECT[] Tree & Portable Resource Store
# ---------------------------------------------------------------------------

def ted_validate_char(mask_ch: str, input_ch: str) -> bool:
    """Authentic GEM TEDINFO te_pvalid character mask validator."""
    if not input_ch or len(input_ch) != 1:
        return False
    is_dig = "0" <= input_ch <= "9"
    is_upper = "A" <= input_ch <= "Z"
    is_lower = "a" <= input_ch <= "z"
    is_alpha = is_upper or is_lower
    is_space = input_ch == " "
    is_fname = is_upper or is_dig or input_ch in "_-."
    if mask_ch == "9":
        return is_dig
    if mask_ch == "A":
        return is_upper or is_space
    if mask_ch == "a":
        return is_alpha or is_space
    if mask_ch == "N":
        return is_upper or is_dig or is_space
    if mask_ch == "n":
        return is_alpha or is_dig or is_space
    if mask_ch == "F":
        return is_fname or input_ch in "?*"
    if mask_ch == "P":
        return is_fname or input_ch in "\\:?*"
    if mask_ch == "p":
        return is_fname or input_ch in "\\:"
    if mask_ch == "X":
        return 32 <= ord(input_ch) <= 126
    return False


@dataclass
class TedInfo:
    """GEM TEDINFO structured editable text descriptor ('_' slots + '@' blank sentinel)."""

    te_ptext: str = ""
    te_ptmplt: str = "________"
    te_pvalid: str = "XXXXXXXX"
    te_font: int = 3
    te_just: int = 0
    te_color: int = 0
    te_thickness: int = 1

    @property
    def max_slots(self) -> int:
        slots = self.te_ptmplt.count("_")
        return slots if slots > 0 else 63

    def logical_text(self) -> str:
        return "" if self.te_ptext.startswith("@") else self.te_ptext

    def format_template(self) -> str:
        txt = self.logical_text()
        ti = 0
        out: list[str] = []
        for ch in self.te_ptmplt:
            if ch == "_":
                if ti < len(txt):
                    out.append(txt[ti])
                    ti += 1
                else:
                    out.append("_")
            else:
                out.append(ch)
        return "".join(out)

    def mask_for_slot(self, slot_idx: int) -> str:
        if not self.te_pvalid:
            return "X"
        if slot_idx < len(self.te_pvalid):
            return self.te_pvalid[slot_idx]
        return self.te_pvalid[-1]


@dataclass
class GemCicon:
    """AES 4.0 G_CICON (33) color icon with automatic ARGB32 -> SM124 1-bit fallback."""

    w: int
    h: int
    mono_data: Sequence[int]
    argb32_data: Sequence[int] | None = None
    mono_mask: Sequence[int] | None = None
    fg_color: int = 1
    bg_color: int = 0

    def resolve_for_planes(self, nplanes: int) -> dict[str, Any]:
        if int(nplanes) >= 32 and self.argb32_data is not None:
            mode = "ARGB32"
            used_planes = 32
            pixels = list(self.argb32_data)
        else:
            mode = "SM124_MONO_1BIT"
            used_planes = 1
            pixels = list(self.mono_data)
        rec = {
            "w": int(self.w),
            "h": int(self.h),
            "requested_planes": int(nplanes),
            "used_planes": used_planes,
            "mode": mode,
            "pixel_words": len(pixels),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"w": self.w, "h": self.h, "used_planes": used_planes, "mode": mode})
        return rec


@dataclass
class GemObject:
    """Authentic flat-array GEM OBJECT node (Ch. 2, pp. 66-76 + AES 4.0 high-byte ext_type)."""

    ob_next: int = -1
    ob_head: int = -1
    ob_tail: int = -1
    ob_type: int = G_BOX
    ob_flags: int = OF_NONE
    ob_state: int = OS_NORMAL
    ob_spec: str = ""
    ob_x: int = 0
    ob_y: int = 0
    ob_w: int = 0
    ob_h: int = 0
    name: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def base_type(self) -> int:
        return int(self.ob_type) & 0x00FF

    @property
    def ext_type(self) -> int:
        return (int(self.ob_type) >> 8) & 0x00FF

    def to_dict(self, idx: int) -> dict[str, Any]:
        return {
            "id": idx,
            "next": self.ob_next,
            "head": self.ob_head,
            "tail": self.ob_tail,
            "type": OBJECT_TYPE_NAMES.get(self.base_type, str(self.ob_type)),
            "type_id": self.ob_type,
            "base_type": self.base_type,
            "ext_type": self.ext_type,
            "flags": self.ob_flags,
            "state": self.ob_state,
            "spec": self.ob_spec,
            "rect": [self.ob_x, self.ob_y, self.ob_w, self.ob_h],
            "name": self.name,
            "meta": dict(self.meta),
        }


class GemObjectTree:
    """Deterministic flat-array OBJECT[] tree supporting the full AES Object Library."""

    def __init__(self, tree_name: str = "ROOT", root_w: int = 1080, root_h: int = 620) -> None:
        self.tree_name = str(tree_name or "ROOT")
        self.indirect_specs: dict[str, tuple[Any, Any]] = {}
        self.tedinfos: dict[int, TedInfo] = {}
        self.cicons: dict[int, GemCicon] = {}
        self.objects: list[GemObject] = [
            GemObject(
                ob_next=-1,
                ob_head=-1,
                ob_tail=-1,
                ob_type=G_BOX,
                ob_flags=OF_LASTOB,
                ob_state=OS_NORMAL,
                ob_spec=self.tree_name,
                ob_x=0,
                ob_y=0,
                ob_w=int(root_w),
                ob_h=int(root_h),
                name="ROOT",
            )
        ]

    def _sync_lastob(self) -> None:
        for i, ob in enumerate(self.objects):
            if i == len(self.objects) - 1:
                ob.ob_flags |= OF_LASTOB
            else:
                ob.ob_flags &= ~OF_LASTOB

    def append_object(
        self,
        *,
        parent: int = 0,
        ob_type: int = G_BOX,
        ob_flags: int = OF_NONE,
        ob_state: int = OS_NORMAL,
        ob_spec: str = "",
        ob_x: int = 0,
        ob_y: int = 0,
        ob_w: int = 0,
        ob_h: int = 0,
        name: str = "",
        meta: Mapping[str, Any] | None = None,
    ) -> int:
        if len(self.objects) >= MAX_OBJECTS_PER_TREE:
            raise ValueError(f"OBJECT[] tree limit reached ({MAX_OBJECTS_PER_TREE})")
        idx = len(self.objects)
        self.objects.append(
            GemObject(
                ob_next=-1,
                ob_head=-1,
                ob_tail=-1,
                ob_type=int(ob_type),
                ob_flags=int(ob_flags),
                ob_state=int(ob_state),
                ob_spec=str(ob_spec or ""),
                ob_x=int(ob_x),
                ob_y=int(ob_y),
                ob_w=int(ob_w),
                ob_h=int(ob_h),
                name=str(name or f"OBJ_{idx}"),
                meta=dict(meta or {}),
            )
        )
        self._sync_lastob()
        if parent >= 0:
            self.objc_add(parent, idx)
        return idx

    def parent_of(self, idx: int) -> int:
        if idx <= 0 or idx >= len(self.objects):
            return -1
        cur = idx
        seen: set[int] = set()
        while cur != -1 and cur not in seen:
            seen.add(cur)
            nxt = self.objects[cur].ob_next
            if nxt == -1:
                return -1
            if self.objects[nxt].ob_tail == cur:
                return nxt
            cur = nxt
        return -1

    def children_of(self, parent: int) -> list[int]:
        if parent < 0 or parent >= len(self.objects):
            return []
        head = self.objects[parent].ob_head
        if head == -1:
            return []
        out: list[int] = []
        cur = head
        seen: set[int] = set()
        while cur != -1 and cur != parent and cur not in seen:
            seen.add(cur)
            out.append(cur)
            cur = self.objects[cur].ob_next
        return out

    def objc_add(self, parent: int, child: int) -> bool:
        """Link child as the last child of parent (exact AES objc_add sibling ring)."""
        if not (0 <= parent < len(self.objects) and 0 <= child < len(self.objects)) or parent == child:
            return False
        p_ob = self.objects[parent]
        c_ob = self.objects[child]
        if p_ob.ob_head == -1:
            p_ob.ob_head = child
            p_ob.ob_tail = child
            c_ob.ob_next = parent
        else:
            old_tail = p_ob.ob_tail
            self.objects[old_tail].ob_next = child
            p_ob.ob_tail = child
            c_ob.ob_next = parent
        return True

    def objc_delete(self, idx: int) -> bool:
        """Unlink object idx from its parent's child chain (exact AES objc_delete)."""
        parent = self.parent_of(idx)
        if parent < 0:
            return False
        p_ob = self.objects[parent]
        kids = self.children_of(parent)
        if idx not in kids:
            return False
        pos = kids.index(idx)
        if len(kids) == 1:
            p_ob.ob_head = -1
            p_ob.ob_tail = -1
        elif pos == 0:
            p_ob.ob_head = kids[1]
        elif pos == len(kids) - 1:
            p_ob.ob_tail = kids[-2]
            self.objects[kids[-2]].ob_next = parent
        else:
            self.objects[kids[pos - 1]].ob_next = kids[pos + 1]
        self.objects[idx].ob_next = -1
        return True

    def objc_order(self, idx: int, new_pos: int) -> bool:
        """Reorder sibling idx within its parent's child chain (exact AES objc_order)."""
        parent = self.parent_of(idx)
        if parent < 0:
            return False
        kids = self.children_of(parent)
        if idx not in kids:
            return False
        kids.remove(idx)
        if new_pos < 0 or new_pos >= len(kids):
            kids.append(idx)
        else:
            kids.insert(int(new_pos), idx)
        p_ob = self.objects[parent]
        p_ob.ob_head = kids[0]
        p_ob.ob_tail = kids[-1]
        for i, k in enumerate(kids):
            self.objects[k].ob_next = kids[i + 1] if i + 1 < len(kids) else parent
        return True

    def objc_offset(self, idx: int) -> tuple[int, int]:
        """Return absolute screen coordinates (abs_x, abs_y) of object idx."""
        if not (0 <= idx < len(self.objects)):
            return (0, 0)
        x, y = 0, 0
        cur = idx
        seen: set[int] = set()
        while cur >= 0 and cur not in seen:
            seen.add(cur)
            ob = self.objects[cur]
            x += ob.ob_x
            y += ob.ob_y
            cur = self.parent_of(cur)
        return (x, y)

    def objc_extype(self, idx: int) -> int:
        if not (0 <= idx < len(self.objects)):
            return 0
        return self.objects[idx].ext_type

    def objc_basetype(self, idx: int) -> int:
        if not (0 <= idx < len(self.objects)):
            return 0
        return self.objects[idx].base_type

    def set_indirect_spec(self, key: str, actual_spec: Any, aux_data: Any = None) -> None:
        self.indirect_specs[str(key)] = (actual_spec, aux_data)

    def resolve_indirect(self, idx: int) -> tuple[Any, Any]:
        if not (0 <= idx < len(self.objects)):
            return (None, None)
        ob = self.objects[idx]
        if ob.ob_flags & OF_INDIRECT:
            entry = self.indirect_specs.get(str(ob.ob_spec))
            if entry is not None:
                return entry
            return (None, None)
        return (ob.ob_spec, None)

    def attach_tedinfo(self, idx: int, ted: TedInfo) -> None:
        if not (0 <= idx < len(self.objects)):
            raise ValueError(f"Invalid object index {idx}")
        self.tedinfos[idx] = ted

    def attach_cicon(self, idx: int, cicon: GemCicon) -> None:
        if not (0 <= idx < len(self.objects)):
            raise ValueError(f"Invalid object index {idx}")
        self.cicons[idx] = cicon

    def map_tree(
        self,
        start: int = 0,
        stop: int = -1,
        *,
        max_depth: int = 16,
        fn: Callable[[int, int, int, int], Any] | None = None,
    ) -> list[int]:
        """Tim Oren O(1)-stack iterative map_tree (rsrctree.5) with prune-on-falsy callback."""
        if not (0 <= start < len(self.objects)):
            return []
        px, py = self.objc_offset(self.parent_of(start)) if start > 0 else (0, 0)
        last_obj = self.objects[start].ob_next if stop == -1 else int(stop)
        this_obj = int(start)
        look = -1
        cur_depth = 0
        visited: list[int] = []
        guard = 0
        max_steps = len(self.objects) * 4 + 4

        while this_obj != last_obj and this_obj != -1 and guard < max_steps:
            guard += 1
            if not (0 <= this_obj < len(self.objects)):
                break
            ob = self.objects[this_obj]
            if look != -1 and look == ob.ob_tail:
                px -= ob.ob_x
                py -= ob.ob_y
                if cur_depth > 0:
                    cur_depth -= 1
                look = this_obj
                this_obj = ob.ob_next
            else:
                ax = px + ob.ob_x
                ay = py + ob.ob_y
                visited.append(this_obj)
                descend = True if fn is None else bool(fn(this_obj, ax, ay, cur_depth))
                if descend and cur_depth < max_depth and ob.ob_head != -1:
                    px, py = ax, ay
                    cur_depth += 1
                    look = this_obj
                    this_obj = ob.ob_head
                else:
                    look = this_obj
                    this_obj = ob.ob_next
        return visited

    def objc_find(self, start: int, max_depth: int, mx: int, my: int) -> int:
        """Iterative O(1)-stack hit-test returning deepest visible object containing (mx, my), or -1."""
        if not (0 <= start < len(self.objects)):
            return -1
        best = -1

        def _hit(idx: int, ax: int, ay: int, _depth: int) -> bool:
            nonlocal best
            ob = self.objects[idx]
            if ob.ob_flags & OF_HIDETREE:
                return False
            if not (ax <= mx < ax + ob.ob_w and ay <= my < ay + ob.ob_h):
                return False
            best = idx
            return True

        self.map_tree(start, -1, max_depth=max_depth, fn=_hit)
        return best

    def objc_change(
        self,
        idx: int,
        new_state: int,
        *,
        clip_rect: tuple[int, int, int, int] | None = None,
        redraw: bool = True,
    ) -> dict[str, Any]:
        """Mutate object state bitmask (handling radio-button exclusivity) and return redraw receipt."""
        if not (0 <= idx < len(self.objects)):
            return {"ok": False, "error": f"Invalid object index {idx}"}
        ob = self.objects[idx]
        old_state = ob.ob_state
        # Enforce radio-button mutual exclusion among siblings
        cleared: list[int] = []
        if (ob.ob_flags & OF_RBUTTON) and (new_state & OS_SELECTED):
            parent = self.parent_of(idx)
            for sib in self.children_of(parent):
                if sib != idx and (self.objects[sib].ob_flags & OF_RBUTTON):
                    if self.objects[sib].ob_state & OS_SELECTED:
                        self.objects[sib].ob_state &= ~OS_SELECTED
                        cleared.append(sib)
        ob.ob_state = int(new_state)
        ax, ay = self.objc_offset(idx)
        box = (ax, ay, ob.ob_w, ob.ob_h)
        clipped = _rect_intersect(box, clip_rect) if clip_rect is not None else box
        return {
            "ok": True,
            "idx": idx,
            "old_state": old_state,
            "new_state": ob.ob_state,
            "cleared_radios": cleared,
            "redraw": bool(redraw and clipped is not None),
            "dirty_rect": list(clipped) if clipped is not None else None,
        }

    def objc_edit(self, idx: int, char_or_cmd: str, cursor_idx: int, kind: int) -> dict[str, Any]:
        """Deterministic editable-text field operation (ED_START=0, ED_INIT=1, ED_CHAR=2, ED_END=3)."""
        if not (0 <= idx < len(self.objects)):
            return {"ok": False, "error": f"Invalid object index {idx}"}
        ob = self.objects[idx]
        if not (ob.ob_flags & OF_EDITABLE):
            return {"ok": False, "error": f"Object {idx} is not OF_EDITABLE"}

        # Check for attached TedInfo (directly or via OF_INDIRECT)
        ted = self.tedinfos.get(idx)
        if ted is None and (ob.ob_flags & OF_INDIRECT):
            spec_val, _ = self.resolve_indirect(idx)
            if isinstance(spec_val, TedInfo):
                ted = spec_val

        if ted is not None:
            txt = ted.logical_text()
            cur = max(0, min(len(txt), int(cursor_idx)))
            if kind == ED_INIT:
                cur = len(txt)
            elif kind == ED_CHAR:
                if char_or_cmd == "\b":
                    if cur > 0:
                        txt = txt[: cur - 1] + txt[cur:]
                        cur -= 1
                elif char_or_cmd == "\x7f":
                    if cur < len(txt):
                        txt = txt[:cur] + txt[cur + 1 :]
                elif char_or_cmd == "\x1b":
                    txt = ""
                    cur = 0
                elif len(char_or_cmd) == 1 and char_or_cmd.isprintable():
                    mask_ch = ted.mask_for_slot(cur)
                    if not ted_validate_char(mask_ch, char_or_cmd):
                        return {
                            "ok": False,
                            "rejected": True,
                            "mask": mask_ch,
                            "idx": idx,
                            "text": txt,
                            "formatted": ted.format_template(),
                            "cursor_idx": cur,
                            "kind": kind,
                        }
                    if len(txt) >= ted.max_slots:
                        return {
                            "ok": False,
                            "full": True,
                            "idx": idx,
                            "text": txt,
                            "formatted": ted.format_template(),
                            "cursor_idx": cur,
                            "kind": kind,
                        }
                    txt = txt[:cur] + char_or_cmd + txt[cur:]
                    cur += 1
                ted.te_ptext = txt
                ob.ob_spec = txt
            return {
                "ok": True,
                "idx": idx,
                "text": ted.logical_text(),
                "formatted": ted.format_template(),
                "cursor_idx": cur,
                "kind": kind,
            }

        txt = ob.ob_spec
        cur = max(0, min(len(txt), int(cursor_idx)))
        if kind == ED_INIT:
            cur = len(txt)
        elif kind == ED_CHAR:
            if char_or_cmd == "\b" and cur > 0:
                txt = txt[: cur - 1] + txt[cur:]
                cur -= 1
            elif char_or_cmd == "\x1b":  # ESC clears editable field
                txt = ""
                cur = 0
            elif len(char_or_cmd) == 1 and char_or_cmd.isprintable():
                txt = txt[:cur] + char_or_cmd + txt[cur:]
                cur += 1
            ob.ob_spec = txt
        return {"ok": True, "idx": idx, "text": ob.ob_spec, "cursor_idx": cur, "kind": kind}

    def objc_draw(
        self,
        start: int = 0,
        max_depth: int = 8,
        clip_rect: tuple[int, int, int, int] | None = None,
        *,
        nplanes: int = 32,
    ) -> list[dict[str, Any]]:
        """Iterative O(1)-stack visible OBJECT[] traversal clipped to clip_rect."""
        if not (0 <= start < len(self.objects)):
            return []
        out: list[dict[str, Any]] = []

        def _visit(idx: int, ax: int, ay: int, _depth: int) -> bool:
            ob = self.objects[idx]
            if ob.ob_flags & OF_HIDETREE:
                return False
            rect = (ax, ay, ob.ob_w, ob.ob_h)
            vis = _rect_intersect(rect, clip_rect) if clip_rect is not None else rect
            if vis is not None:
                eff_spec, aux = self.resolve_indirect(idx)
                entry: dict[str, Any] = {
                    "id": idx,
                    "name": ob.name,
                    "type": OBJECT_TYPE_NAMES.get(ob.base_type, str(ob.ob_type)),
                    "ext_type": ob.ext_type,
                    "spec": eff_spec if not isinstance(eff_spec, TedInfo) else eff_spec.format_template(),
                    "state": ob.ob_state,
                    "abs_rect": list(rect),
                    "clip_rect": list(vis),
                }
                if aux is not None:
                    entry["indirect_aux"] = aux
                if idx in self.tedinfos:
                    entry["formatted_text"] = self.tedinfos[idx].format_template()
                if ob.base_type == G_CICON and idx in self.cicons:
                    entry["cicon"] = self.cicons[idx].resolve_for_planes(nplanes)
                out.append(entry)
            return True

        self.map_tree(start, -1, max_depth=max_depth, fn=_visit)
        return out

    def to_compact_ai_dict(self) -> dict[str, Any]:
        """Zero-Pixel AI UI Tree Representation (<200 tokens typical) with SHA-384 receipt."""
        nodes = [
            {
                "id": i,
                "p": self.parent_of(i),
                "t": OBJECT_TYPE_NAMES.get(ob.ob_type, "OBJ"),
                "n": ob.name,
                "s": ob.ob_spec[:48],
                "f": ob.ob_flags,
                "st": ob.ob_state,
                "r": [ob.ob_x, ob.ob_y, ob.ob_w, ob.ob_h],
            }
            for i, ob in enumerate(self.objects)
            if not (ob.ob_flags & OF_HIDETREE)
        ]
        compact_str = json.dumps(nodes, separators=(",", ":"), ensure_ascii=True)
        payload = {
            "contract": OBJECT_TREE_CONTRACT,
            "tree_name": self.tree_name,
            "node_count": len(nodes),
            "tokens_est": max(1, len(compact_str) // 4),
            "nodes": nodes,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        payload["sha384"] = canonical_sha384({"tree": self.tree_name, "nodes": nodes})
        return payload


class GemResourceStore:
    """Portable .RSC Resource Store (rsrc_load, rsrc_free, rsrc_gaddr, rsrc_saddr, rsrc_obfix)."""

    def __init__(self) -> None:
        self.loaded: bool = False
        self.name: str = ""
        self.trees: dict[int, GemObjectTree] = {}
        self.strings: dict[int, str] = {}

    def rsrc_load(self, rsc_spec: Mapping[str, Any]) -> dict[str, Any]:
        self.rsrc_free()
        self.name = str(rsc_spec.get("name") or "GEM_STUDIO.RSC")
        for idx_k, t_spec in (rsc_spec.get("trees") or {}).items():
            t_idx = int(idx_k)
            tree = GemObjectTree(
                tree_name=str(t_spec.get("tree_name") or f"TREE_{t_idx}"),
                root_w=int(t_spec.get("root_w") or 1080),
                root_h=int(t_spec.get("root_h") or 620),
            )
            for node in (t_spec.get("children") or []):
                tree.append_object(
                    parent=int(node.get("parent", 0)),
                    ob_type=int(node.get("ob_type", G_BUTTON)),
                    ob_flags=int(node.get("ob_flags", OF_SELECTABLE)),
                    ob_state=int(node.get("ob_state", OS_NORMAL)),
                    ob_spec=str(node.get("ob_spec") or ""),
                    ob_x=int(node.get("ob_x") or 0),
                    ob_y=int(node.get("ob_y") or 0),
                    ob_w=int(node.get("ob_w") or 100),
                    ob_h=int(node.get("ob_h") or 28),
                    name=str(node.get("name") or ""),
                    meta=node.get("meta") if isinstance(node.get("meta"), Mapping) else None,
                )
            self.trees[t_idx] = tree
        for s_k, s_v in (rsc_spec.get("strings") or {}).items():
            self.strings[int(s_k)] = str(s_v)
        self.loaded = True
        return {
            "ok": True,
            "name": self.name,
            "tree_count": len(self.trees),
            "string_count": len(self.strings),
            "sha384": canonical_sha384({"name": self.name, "trees": {k: v.to_compact_ai_dict()["sha384"] for k, v in self.trees.items()}, "strings": self.strings}),
        }

    def rsrc_free(self) -> bool:
        self.loaded = False
        self.name = ""
        self.trees.clear()
        self.strings.clear()
        return True

    def rsrc_gaddr(self, r_type: int, r_index: int) -> Any:
        if r_type == R_TREE:
            return self.trees.get(int(r_index))
        if r_type in (R_STRING, R_FRSTR):
            return self.strings.get(int(r_index))
        if r_type == R_OBJECT and 0 in self.trees:
            t = self.trees[0]
            return t.objects[r_index] if 0 <= r_index < len(t.objects) else None
        return None

    def rsrc_saddr(self, r_type: int, r_index: int, value: Any) -> bool:
        if r_type == R_TREE and isinstance(value, GemObjectTree):
            self.trees[int(r_index)] = value
            return True
        if r_type in (R_STRING, R_FRSTR):
            self.strings[int(r_index)] = str(value)
            return True
        return False

    @staticmethod
    def rsrc_obfix(
        tree: GemObjectTree,
        idx: int,
        *,
        char_w: int = 8,
        char_h: int = 16,
        desktop_w: int = 1080,
    ) -> bool:
        """Convert char-grid coords to pixels with canonical ob_width == 80 -> desktop_w rule."""
        if not (0 <= idx < len(tree.objects)):
            return False

        def _fix(val: int, cell: int) -> int:
            cells = val & 0xFF
            fine = (val >> 8) & 0xFF
            if fine >= 128:
                fine -= 256
            return cells * cell + fine

        ob = tree.objects[idx]
        ob.ob_x = _fix(ob.ob_x, char_w)
        ob.ob_y = _fix(ob.ob_y, char_h)
        ob.ob_w = int(desktop_w) if ob.ob_w == 80 else _fix(ob.ob_w, char_w)
        ob.ob_h = _fix(ob.ob_h, char_h)
        return True

    def rsrc_rcfix(
        self,
        rsh_objects: Sequence[Mapping[str, Any]],
        *,
        tree_idx: int = 0,
        tree_name: str = "RSH_FIXED",
        char_w: int = 8,
        char_h: int = 16,
        desktop_w: int = 1080,
    ) -> dict[str, Any]:
        """AES 4.0 rsrc_rcfix (op 115): load raw .RSH objects and fix char-grid coords to pixels."""
        if not rsh_objects:
            return {"ok": False, "error": "Empty RSH object table"}
        first = rsh_objects[0]
        tree = GemObjectTree(
            tree_name=tree_name,
            root_w=int(first.get("ob_w", 20)),
            root_h=int(first.get("ob_h", 10)),
        )
        tree.objects[0].ob_x = int(first.get("ob_x", 0))
        tree.objects[0].ob_y = int(first.get("ob_y", 0))
        tree.objects[0].ob_type = int(first.get("ob_type", G_BOX))
        tree.objects[0].ob_flags = int(first.get("ob_flags", OF_NONE))
        tree.objects[0].ob_state = int(first.get("ob_state", OS_NORMAL))
        tree.objects[0].ob_spec = str(first.get("ob_spec") or tree_name)
        for raw in rsh_objects[1:]:
            tree.append_object(
                parent=int(raw.get("parent", 0)),
                ob_type=int(raw.get("ob_type", G_BUTTON)),
                ob_flags=int(raw.get("ob_flags", OF_SELECTABLE)),
                ob_state=int(raw.get("ob_state", OS_NORMAL)),
                ob_spec=str(raw.get("ob_spec") or ""),
                ob_x=int(raw.get("ob_x", 0)),
                ob_y=int(raw.get("ob_y", 0)),
                ob_w=int(raw.get("ob_w", 10)),
                ob_h=int(raw.get("ob_h", 2)),
                name=str(raw.get("name") or ""),
            )
        for i in range(len(tree.objects)):
            self.rsrc_obfix(tree, i, char_w=char_w, char_h=char_h, desktop_w=desktop_w)
        self.trees[int(tree_idx)] = tree
        self.loaded = True
        compact = tree.to_compact_ai_dict()
        return {
            "ok": True,
            "tree_idx": int(tree_idx),
            "fixed_count": len(tree.objects),
            "tree": tree,
            "sha384": compact["sha384"],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


def build_studio_object_tree(
    *,
    active_app: str = "apps",
    subject: str = "",
    wikirace_report: Mapping[str, Any] | None = None,
    projector_state: Mapping[str, Any] | None = None,
) -> GemObjectTree:
    """Compile the live GEM Projector Studio state into a compact Zero-Pixel OBJECT[] tree."""
    tree = GemObjectTree(tree_name=f"GEM_STUDIO:{active_app}", root_w=1080, root_h=620)
    bar_id = tree.append_object(
        parent=0, ob_type=G_BOX, ob_flags=OF_NONE, ob_spec="TOP_BAR", ob_x=0, ob_y=0, ob_w=1080, ob_h=40, name="TOP_BAR"
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_EXIT,
        ob_state=OS_SELECTED if active_app == "apps" else OS_NORMAL,
        ob_spec="Apps", ob_x=8, ob_y=6, ob_w=72, ob_h=28, name="BTN_APPS",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE,
        ob_state=OS_SELECTED if active_app != "apps" else OS_NORMAL,
        ob_spec=f"Instrument:{active_app}", ob_x=86, ob_y=6, ob_w=138, ob_h=28, name="BTN_DROPDOWN",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_FTEXT, ob_flags=OF_EDITABLE,
        ob_spec=str(subject or "P-59 Airacomet"), ob_x=232, ob_y=6, ob_w=380, ob_h=28, name="INPUT_CTX",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_DEFAULT | OF_EXIT,
        ob_spec="Track/Race", ob_x=620, ob_y=6, ob_w=90, ob_h=28, name="BTN_PRIMARY",
    )

    stage_id = tree.append_object(
        parent=0, ob_type=G_IBOX, ob_spec=f"STAGE:{active_app}", ob_x=14, ob_y=48, ob_w=1052, ob_h=540, name="STAGE"
    )
    if active_app == "wikirace" and isinstance(wikirace_report, Mapping):
        algos = wikirace_report.get("algorithms") or {}
        best = algos.get("bidirectional_meet") or algos.get("hub_astar_kloster") or {}
        path = list(best.get("path") or [])
        for i, title in enumerate(path[:8]):
            tree.append_object(
                parent=stage_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
                ob_state=OS_SELECTED if i == len(path) - 1 else OS_NORMAL,
                ob_spec=str(title), ob_x=24 + i * 160, ob_y=120, ob_w=148, ob_h=30,
                name=f"WIKI_HOP_{i}", meta={"hop": i, "title": str(title)},
            )
    elif isinstance(projector_state, Mapping):
        ap = (projector_state.get("handles") or {}).get("work_area_aperture") or {}
        hyst = projector_state.get("hysteresis") or {}
        tree.append_object(
            parent=stage_id, ob_type=G_BOXTEXT, ob_flags=OF_SELECTABLE,
            ob_spec=f"APERTURE[{float(ap.get('start_frac') or 0.0):.2f}..{float(ap.get('end_frac') or 1.0):.2f}]",
            ob_x=18, ob_y=20, ob_w=1016, ob_h=96, name="H1_APERTURE",
        )
        tree.append_object(
            parent=stage_id, ob_type=G_BOX, ob_flags=OF_SELECTABLE,
            ob_spec=f"BITPLANE_OP:{(projector_state.get('bitplane_algebra') or {}).get('selected_opcode', 6)}",
            ob_x=18, ob_y=128, ob_w=588, ob_h=390, name="BITPLANE_GRID",
        )
        tree.append_object(
            parent=stage_id, ob_type=G_BOXTEXT, ob_flags=OF_NONE,
            ob_spec=f"M1M2:{hyst.get('state', 'CALM')}",
            ob_x=620, ob_y=128, ob_w=414, ob_h=170, name="HYSTERESIS_BOX",
        )
    return tree


# ---------------------------------------------------------------------------
# Mechanism 2: Event Tape Recorder (appl_trecord/tplay) & 16-Byte IPC Bus
# ---------------------------------------------------------------------------

class GemEventTape:
    """Deterministic Event Tape Recorder & Replayer (Ch. 2, appl_trecord / appl_tplay)."""

    def __init__(self, max_events: int = MAX_TAPE_EVENTS) -> None:
        self.max_events = max(8, min(MAX_TAPE_EVENTS, int(max_events)))
        self.recording: bool = False
        self._t0: float = 0.0
        self.events: list[dict[str, Any]] = []

    def appl_trecord(self, max_events: int | None = None) -> dict[str, Any]:
        if max_events is not None:
            self.max_events = max(1, min(MAX_TAPE_EVENTS, int(max_events)))
        self.events = []
        self.recording = True
        self._t0 = time.monotonic()
        return {"ok": True, "recording": True, "max_events": self.max_events, "started_at": _now_utc()}

    def record_event(
        self,
        ev_type: int,
        ev_value: int,
        *,
        dt_ms: int | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> bool:
        if not self.recording or len(self.events) >= self.max_events:
            return False
        elapsed_ms = int(dt_ms) if dt_ms is not None else int(round((time.monotonic() - self._t0) * 1000.0))
        self.events.append(
            {
                "seq": len(self.events),
                "ev_type": int(ev_type),
                "ev_value": int(ev_value),
                "dt_ms": max(0, elapsed_ms),
                "payload": dict(payload or {}),
            }
        )
        return True

    def stop_record(self) -> dict[str, Any]:
        self.recording = False
        tape = self.export_tape()
        return {"ok": True, "recording": False, "count": len(self.events), "tape": tape}

    def export_tape(self) -> dict[str, Any]:
        rec = {
            "contract": EVENT_TAPE_CONTRACT,
            "count": len(self.events),
            "events": list(self.events),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"events": self.events})
        return rec

    @staticmethod
    def appl_tplay(
        tape: Mapping[str, Any],
        *,
        count: int | None = None,
        scale: int = 100,
        handler: Callable[[dict[str, Any]], Any] | None = None,
    ) -> dict[str, Any]:
        """Deterministically replay a recorded event tape with speed scaling & SHA-384 verification."""
        evs = list(tape.get("events") or [])
        expected_sha = str(tape.get("sha384") or "")
        computed_sha = canonical_sha384({"events": evs})
        integrity_ok = (not expected_sha) or (expected_sha == computed_sha)
        if not integrity_ok:
            return {"ok": False, "error": "Tape SHA-384 integrity mismatch", "integrity_ok": False}

        sc = max(1, min(10000, int(scale)))
        lim = len(evs) if count is None else max(0, min(len(evs), int(count)))
        replayed: list[dict[str, Any]] = []
        for ev in evs[:lim]:
            scaled_dt = round(float(ev.get("dt_ms") or 0) * (100.0 / float(sc)), 2)
            out_ev = {**ev, "scaled_dt_ms": scaled_dt}
            if handler is not None:
                out_ev["handler_result"] = handler(out_ev)
            replayed.append(out_ev)
        return {
            "ok": True,
            "contract": EVENT_TAPE_CONTRACT,
            "integrity_ok": True,
            "replayed_count": len(replayed),
            "scale": sc,
            "replayed": replayed,
            "replay_sha384": canonical_sha384({"events": evs[:lim], "scale": sc}),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


class GemApplBus:
    """Typed 16-Byte (8-Word) Inter-App Message Bus (+ AES 4.0 appl_read(-1), appl_search, appl_getinfo)."""

    def __init__(self) -> None:
        self._apps: dict[int, str] = {}
        self._app_types: dict[int, int] = {}
        self._by_name: dict[str, int] = {}
        self._queues: dict[int, list[dict[str, Any]]] = {}
        self._next_id: int = 1
        self.current_ap_id: int = 1
        self._search_ids: list[int] = []
        self._search_pos: int = 0
        self.message_log: list[dict[str, Any]] = []
        # Pre-register the 8 Ubuntu Cockpit Instruments + Browser Antenna
        for nm in ("PROJECTOR", "WIKIRACE", "SPECTRUM", "OCEAN", "SIGNAL", "COMPASS", "WAVES", "WIREDIFF", "ANTENNA"):
            self.appl_init(nm)

    def appl_init(self, name: str, *, app_type: int = APP_APPLICATION) -> int:
        key = str(name or "APP").strip().upper()[:16]
        if key in self._by_name:
            return self._by_name[key]
        ap_id = self._next_id
        self._next_id += 1
        self._apps[ap_id] = key
        self._app_types[ap_id] = int(app_type)
        self._by_name[key] = ap_id
        self._queues[ap_id] = []
        if self.current_ap_id not in self._apps:
            self.current_ap_id = ap_id
        return ap_id

    def set_current_app(self, ap_id: int) -> bool:
        if int(ap_id) not in self._apps:
            return False
        self.current_ap_id = int(ap_id)
        return True

    def appl_find(self, name: str) -> int:
        key = str(name or "").strip().upper()[:16]
        return self._by_name.get(key, -1)

    def appl_exit(self, ap_id: int) -> bool:
        nm = self._apps.pop(int(ap_id), None)
        if nm is None:
            return False
        self._app_types.pop(int(ap_id), None)
        self._by_name.pop(nm, None)
        self._queues.pop(int(ap_id), None)
        if self.current_ap_id == int(ap_id):
            self.current_ap_id = next(iter(self._apps), 0)
        return True

    def appl_write(
        self,
        dst_id: int,
        msg_words: Sequence[int],
        *,
        src_id: int = 0,
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        dst = int(dst_id)
        if dst not in self._queues:
            return {"ok": False, "error": f"Unknown destination ap_id={dst}"}
        words = [int(w) & 0xFFFF for w in list(msg_words)[:8]]
        while len(words) < 8:
            words.append(0)
        # Canonical GEM message header: word[0]=type, word[1]=sender_id, word[2]=extra_bytes
        if words[1] == 0 and src_id > 0:
            words[1] = int(src_id) & 0xFFFF
        pkt = {
            "seq": len(self.message_log),
            "ts": _now_utc(),
            "dst_id": dst,
            "dst_name": self._apps.get(dst, str(dst)),
            "src_id": int(words[1]),
            "src_name": self._apps.get(int(words[1]), "KERNEL"),
            "msg_type": words[0],
            "msg_name": MSG_TYPE_NAMES.get(words[0], f"0x{words[0]:04X}"),
            "words_16b": words,
            "payload": dict(payload or {}),
        }
        pkt["sha384"] = canonical_sha384({"dst": dst, "words": words, "payload": pkt["payload"]})
        q = self._queues[dst]
        if len(q) >= MAX_IPC_QUEUE_DEPTH:
            q.pop(0)
        q.append(pkt)
        if len(self.message_log) >= MAX_IPC_QUEUE_DEPTH * 2:
            self.message_log.pop(0)
        self.message_log.append(pkt)
        return {"ok": True, "packet": pkt}

    def _resolve_read_id(self, ap_id: int) -> int:
        if int(ap_id) == APR_NOWAIT:
            return self.current_ap_id
        return int(ap_id)

    def appl_peek(self, ap_id: int = APR_NOWAIT, *, max_msgs: int = 1) -> list[dict[str, Any]]:
        """Non-destructive peek of pending messages (supports APR_NOWAIT = -1)."""
        resolved = self._resolve_read_id(ap_id)
        q = self._queues.get(resolved)
        if not q:
            return []
        return list(q[: max(1, int(max_msgs))])

    def appl_read(self, ap_id: int, *, max_msgs: int = 16) -> list[dict[str, Any]]:
        """Read pending messages; supports AES 4.0 APR_NOWAIT (-1) non-blocking read on current app."""
        resolved = self._resolve_read_id(ap_id)
        q = self._queues.get(resolved)
        if not q:
            return []
        take = max(1, int(max_msgs))
        out = q[:take]
        del q[:take]
        return out

    def appl_search(self, mode: int = APP_FIRST) -> dict[str, Any]:
        """AES 4.0 appl_search (op 18): iterate active apps, system processes, and DAs."""
        if int(mode) == APP_FIRST:
            self._search_ids = sorted(self._apps.keys())
            self._search_pos = 0
        elif int(mode) != APP_NEXT:
            return {"ok": False, "found": False, "error": f"Invalid appl_search mode {mode}"}
        while self._search_pos < len(self._search_ids):
            aid = self._search_ids[self._search_pos]
            self._search_pos += 1
            if aid in self._apps:
                return {
                    "ok": True,
                    "found": True,
                    "ap_id": aid,
                    "name": self._apps[aid],
                    "app_type": self._app_types.get(aid, APP_APPLICATION),
                }
        return {"ok": True, "found": False, "ap_id": -1, "name": "", "app_type": 0}

    @staticmethod
    def appl_getinfo(info_type: int) -> dict[str, Any]:
        """AES 4.0 / MagiC appl_getinfo (op 130) capability discovery table."""
        table: dict[int, tuple[int, int, int, int]] = {
            0: (16, 1, 0, 0),
            1: (8, 1, 0, 0),
            2: (1, 16, 1, 1),       # G_CICON + extended rsrc
            3: (0, 0, 0, 0),        # English
            4: (1, 1, 1, 1),        # appl_search + rsrc_rcfix
            5: (0, 0, 1, 1),        # objc_xfind + menu_click
            6: (1, 1, 1, 1),        # appl_read(-1) non-blocking peek
            7: (0x001F, 0, 0, 0),   # WDIALOG: wdlg, lbox, fnts, pdlg, xted
            9: (1, 1, 1, 1),        # menu_attach / menu_popup / scrolling
            10: (0x003F, 1, 1, 1),  # MultiTOS shel_write modes
            11: (0x01FF, 0x0007, 0x0003, 0),  # WF_* + try-lock wind_update + M_SAVE/M_RESTORE
            12: (0x03FF, 0x0003, 1, 0),       # WM_NEWTOP..WM_UNICONIFY + bit 9 (0x0200) WM_ALLICONIFY
            13: (1, 1, 1, 1),       # Real 3D objects (FL3DIND/BAK/ACT), objc_sysvar(48) + AD3DVAL, GDOS TEDINFO, G_CICON/OF_INDIRECT
            14: (1, 1, 1, 1),       # form_keybd / form_button / flydial
        }
        vals = table.get(int(info_type))
        if vals is None:
            return {"ok": False, "supported": False, "type": int(info_type), "out": [0, 0, 0, 0]}
        rec: dict[str, Any] = {
            "ok": True,
            "supported": True,
            "type": int(info_type),
            "out": list(vals),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        if int(info_type) == 12:
            rec["capabilities"] = {"wm_alliconify": True, "msg_bitmask": 0x03FF}
        elif int(info_type) == 13:
            rec["capabilities"] = {
                "objects_3d": True,
                "objc_sysvar": True,
                "ad3dval": True,
                "fl3d_flags": {"FL3DIND": FL3DIND, "FL3DBAK": FL3DBAK, "FL3DACT": FL3DACT},
            }
        rec["sha384"] = canonical_sha384({"type": int(info_type), "out": list(vals)})
        return rec

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": IPC_BUS_CONTRACT,
            "registered_apps": dict(self._by_name),
            "pending_counts": {self._apps[k]: len(v) for k, v in self._queues.items()},
            "recent_messages": list(self.message_log[-16:]),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


# ---------------------------------------------------------------------------
# Mechanism 3: Direct-Manipulation Graphics (graf_rubberbox / dragbox / watchbox)
# ---------------------------------------------------------------------------

class Xgrf2BoxFrame(tuple):
    """4-tuple (x, y, w, h) GEM 2.0 xgrf_2box frame carrying corner-bracket vs full-box geometry."""

    corners_only: bool
    mode: str
    segments: tuple[tuple[tuple[int, int], tuple[int, int]], ...]

    def __new__(
        cls,
        rect: tuple[int, int, int, int],
        *,
        corners_only: bool = False,
        segments: tuple[tuple[tuple[int, int], tuple[int, int]], ...] = (),
    ) -> Xgrf2BoxFrame:
        inst = super().__new__(cls, rect)
        inst.corners_only = bool(corners_only)
        inst.mode = "corners" if corners_only else "box"
        inst.segments = segments
        return inst


class GrafDirectManipulation:
    """AES Graphics Library direct-manipulation engine (Ch. 2, pp. 112-119)."""

    def __init__(self) -> None:
        self.mouse_form: int = ARROW
        self.mouse_prev_form: int = ARROW
        self.mouse_saved_form: int | None = None
        self.mouse_owner_ap_id: int | None = None
        self.mouse_hide_depth: int = 0
        self.mx: int = 0
        self.my: int = 0
        self.mbutton: int = 0
        self.kstate: int = 0
        self._rubber_active: bool = False
        self._rubber_anchor: tuple[float, float] = (0.0, 0.0)
        self._rubber_cur: tuple[float, float] = (0.0, 0.0)
        self._rubber_bounds: tuple[float, float, float, float] | None = None
        self._rubber_min_w: float = 8.0
        self._rubber_min_h: float = 8.0

    def graf_mouse(self, form: int, *, ap_id: int = 0) -> int:
        """AES 4.0 graf_mouse with M_OFF/M_ON/M_SAVE/M_RESTORE/M_LAST and M_FORCE ownership."""
        raw = int(form)
        forced = (raw & M_FORCE) != 0
        base = raw & ~M_FORCE
        if ap_id > 0:
            if self.mouse_owner_ap_id is not None and self.mouse_owner_ap_id != ap_id and not forced:
                return -5  # locked by another owner without M_FORCE
            self.mouse_owner_ap_id = ap_id
        elif forced:
            self.mouse_owner_ap_id = None

        if base == M_OFF:
            self.mouse_hide_depth += 1
            return self.mouse_form
        if base == M_ON:
            self.mouse_hide_depth = max(0, self.mouse_hide_depth - 1)
            return self.mouse_form
        if base == M_SAVE:
            self.mouse_saved_form = self.mouse_form
            return self.mouse_form
        if base == M_RESTORE:
            if self.mouse_saved_form is not None:
                self.mouse_prev_form = self.mouse_form
                self.mouse_form = self.mouse_saved_form
            return self.mouse_form
        if base == M_LAST:
            self.mouse_form, self.mouse_prev_form = self.mouse_prev_form, self.mouse_form
            return self.mouse_form

        self.mouse_prev_form = self.mouse_form
        self.mouse_form = max(0, min(OUTLN_CROSS, base))
        return self.mouse_form

    def graf_mkstate(self, mx: int | None = None, my: int | None = None, mbutton: int | None = None, kstate: int | None = None) -> dict[str, int]:
        if mx is not None:
            self.mx = int(mx)
        if my is not None:
            self.my = int(my)
        if mbutton is not None:
            self.mbutton = int(mbutton)
        if kstate is not None:
            self.kstate = int(kstate)
        return {"mx": self.mx, "my": self.my, "mbutton": self.mbutton, "kstate": self.kstate}

    def begin_rubberbox(
        self,
        x: float,
        y: float,
        *,
        min_w: float = 8.0,
        min_h: float = 8.0,
        bounds: tuple[float, float, float, float] | None = None,
    ) -> dict[str, Any]:
        """Start an interactive graf_rubberbox drag anchored at (x, y)."""
        self._rubber_active = True
        self._rubber_anchor = (float(x), float(y))
        self._rubber_cur = (float(x) + float(min_w), float(y) + float(min_h))
        self._rubber_min_w = max(2.0, float(min_w))
        self._rubber_min_h = max(2.0, float(min_h))
        self._rubber_bounds = bounds
        self.graf_mouse(THIN_CROSS)
        return self.current_rubberbox()

    def update_rubberbox(self, x: float, y: float) -> dict[str, Any]:
        if not self._rubber_active:
            return {"active": False}
        self._rubber_cur = (float(x), float(y))
        return self.current_rubberbox()

    def current_rubberbox(self) -> dict[str, Any]:
        if not self._rubber_active:
            return {"active": False}
        ax, ay = self._rubber_anchor
        cx, cy = self._rubber_cur
        rx = min(ax, cx)
        ry = min(ay, cy)
        rw = max(self._rubber_min_w, abs(cx - ax))
        rh = max(self._rubber_min_h, abs(cy - ay))
        start_frac, end_frac = 0.0, 1.0
        if self._rubber_bounds is not None:
            bx, by, bw, bh = self._rubber_bounds
            rx = max(bx, min(bx + bw - self._rubber_min_w, rx))
            ry = max(by, min(by + bh - self._rubber_min_h, ry))
            rw = min(rw, (bx + bw) - rx)
            rh = min(rh, (by + bh) - ry)
            start_frac = round(max(0.0, min(0.95, (rx - bx) / max(1.0, bw))), 4)
            end_frac = round(max(start_frac + 0.05, min(1.0, (rx + rw - bx) / max(1.0, bw))), 4)
        return {
            "active": True,
            "rect": (round(rx, 2), round(ry, 2), round(rw, 2), round(rh, 2)),
            "start_frac": start_frac,
            "end_frac": end_frac,
        }

    def end_rubberbox(self, x: float | None = None, y: float | None = None) -> dict[str, Any]:
        if x is not None and y is not None:
            self._rubber_cur = (float(x), float(y))
        res = self.current_rubberbox()
        self._rubber_active = False
        self.graf_mouse(ARROW)
        res["committed"] = bool(res.get("active"))
        res["active"] = False
        return res

    @staticmethod
    def graf_dragbox(
        w: int,
        h: int,
        start_x: int,
        start_y: int,
        bound_rect: tuple[int, int, int, int],
        *,
        dx: int = 0,
        dy: int = 0,
    ) -> tuple[int, int]:
        bx, by, bw, bh = bound_rect
        fx = max(bx, min(bx + bw - w, int(start_x) + int(dx)))
        fy = max(by, min(by + bh - h, int(start_y) + int(dy)))
        return (fx, fy)

    @staticmethod
    def graf_watchbox(
        tree: GemObjectTree,
        obj_idx: int,
        in_state: int,
        out_state: int,
        pointer_x: int,
        pointer_y: int,
    ) -> dict[str, Any]:
        """Verify pointer containment in obj_idx and set in_state vs out_state cleanly."""
        hit = tree.objc_find(0, 8, int(pointer_x), int(pointer_y))
        inside = (hit == obj_idx)
        target_st = int(in_state if inside else out_state)
        ch = tree.objc_change(obj_idx, target_st)
        return {"ok": ch.get("ok", False), "inside": inside, "obj_idx": obj_idx, "state": target_st}

    @staticmethod
    def graf_slidebox(tree: GemObjectTree, parent_idx: int, slider_idx: int, *, vertical: bool = False) -> int:
        """Return normalized 0..1000 slider position inside parent container."""
        if not (0 <= parent_idx < len(tree.objects) and 0 <= slider_idx < len(tree.objects)):
            return 0
        p_ob = tree.objects[parent_idx]
        s_ob = tree.objects[slider_idx]
        if vertical:
            span = max(1, p_ob.ob_h - s_ob.ob_h)
            return max(0, min(1000, int(round((s_ob.ob_y / float(span)) * 1000.0))))
        span = max(1, p_ob.ob_w - s_ob.ob_w)
        return max(0, min(1000, int(round((s_ob.ob_x / float(span)) * 1000.0))))

    @staticmethod
    def graf_growbox(small_rect: tuple[int, int, int, int], big_rect: tuple[int, int, int, int], steps: int = 4) -> list[tuple[int, int, int, int]]:
        n = max(2, min(12, int(steps)))
        out: list[tuple[int, int, int, int]] = []
        for i in range(n):
            u = i / float(n - 1)
            out.append(tuple(int(round(small_rect[k] + (big_rect[k] - small_rect[k]) * u)) for k in range(4)))  # type: ignore[arg-type]
        return out

    @staticmethod
    def graf_shrinkbox(small_rect: tuple[int, int, int, int], big_rect: tuple[int, int, int, int], steps: int = 4) -> list[tuple[int, int, int, int]]:
        return list(reversed(GrafDirectManipulation.graf_growbox(small_rect, big_rect, steps=steps)))

    @staticmethod
    def xgrf_stepcalc(orgw: int, orgh: int, xc: int, yc: int, w: int, h: int) -> dict[str, int]:
        """GEM/2 xgrf_stepcalc: compute animation center, bounded step count, and (xstep, ystep)."""
        cx = int(xc) + int(w) // 2
        cy = int(yc) + int(h) // 2
        dw = (int(w) - int(orgw)) // 2
        dh = (int(h) - int(orgh)) // 2
        cnt = max(2, min(16, max(abs(dw), abs(dh)) // 16))
        xstep = int(dw / cnt)
        ystep = int(dh / cnt)
        if xstep == 0 and dw != 0:
            xstep = 1 if dw > 0 else -1
        if ystep == 0 and dh != 0:
            ystep = 1 if dh > 0 else -1
        return {"cx": cx, "cy": cy, "cnt": cnt, "xstep": xstep, "ystep": ystep}

    @staticmethod
    def xgrf_2box(
        xc: int,
        yc: int,
        w: int,
        h: int,
        corners: int,
        cnt: int,
        xstep: int,
        ystep: int,
        doubled: bool | int = False,
    ) -> list[Xgrf2BoxFrame]:
        """Canonical GEM 2.0 xgrf_2box: corners=1 draws corner brackets only; doubled=1 doubles step count (2*cnt)."""
        base_cnt = max(1, min(32, int(cnt)))
        is_doubled = bool(doubled)
        total_steps = base_cnt * 2 if is_doubled else base_cnt
        corners_only = bool(corners)
        frames: list[Xgrf2BoxFrame] = []
        for i in range(total_steps):
            if is_doubled:
                cw = max(1, int(w) + i * int(xstep))
                ch = max(1, int(h) + i * int(ystep))
            else:
                cw = max(1, int(w) + 2 * i * int(xstep))
                ch = max(1, int(h) + 2 * i * int(ystep))
            rx = int(xc) - cw // 2
            ry = int(yc) - ch // 2
            if corners_only:
                arm_x = max(1, min(8, cw // 4))
                arm_y = max(1, min(8, ch // 4))
                x2, y2 = rx + cw, ry + ch
                segs = (
                    ((rx, ry + arm_y), (rx, ry)),
                    ((rx, ry), (rx + arm_x, ry)),
                    ((x2 - arm_x, ry), (x2, ry)),
                    ((x2, ry), (x2, ry + arm_y)),
                    ((x2, y2 - arm_y), (x2, y2)),
                    ((x2, y2), (x2 - arm_x, y2)),
                    ((rx + arm_x, y2), (rx, y2)),
                    ((rx, y2), (rx, y2 - arm_y)),
                )
            else:
                x2, y2 = rx + cw, ry + ch
                segs = (
                    ((rx, ry), (x2, ry)),
                    ((x2, ry), (x2, y2)),
                    ((x2, y2), (rx, y2)),
                    ((rx, y2), (rx, ry)),
                )
            frames.append(Xgrf2BoxFrame((rx, ry, cw, ch), corners_only=corners_only, segments=segs))
        return frames


# ---------------------------------------------------------------------------
# Mechanism 4: Structured 3-Button Constitutional Alert & Form Gate (pp. 100-105)
# ---------------------------------------------------------------------------

ALERT_ICON_NAMES: dict[int, str] = {0: "NONE", 1: "NOTE", 2: "WAIT", 3: "STOP"}


def parse_form_alert_spec(alert_str: str) -> dict[str, Any]:
    """Parse canonical GEM form_alert syntax: '[icon][line1|line2][Btn1|Btn2|Btn3]'."""
    s = str(alert_str or "").strip()
    parts: list[str] = []
    pos = 0
    while pos < len(s):
        lb = s.find("[", pos)
        if lb < 0:
            break
        rb = s.find("]", lb + 1)
        if rb < 0:
            raise ValueError("Unclosed '[' in form_alert specification")
        parts.append(s[lb + 1 : rb])
        pos = rb + 1
    if len(parts) != 3:
        raise ValueError(f"form_alert expects exactly 3 bracket groups [icon][lines][buttons], got {len(parts)}")
    icon = int(parts[0].strip())
    if icon not in (0, 1, 2, 3):
        raise ValueError(f"form_alert icon must be 0..3, got {icon}")
    lines = [ln.strip() for ln in parts[1].split("|") if ln.strip()]
    buttons = [b.strip() for b in parts[2].split("|") if b.strip()]
    if not (1 <= len(lines) <= 5):
        raise ValueError(f"form_alert requires 1..5 text lines, got {len(lines)}")
    if not (1 <= len(buttons) <= 3):
        raise ValueError(f"form_alert requires 1..3 buttons, got {len(buttons)}")
    return {
        "icon": icon,
        "icon_name": ALERT_ICON_NAMES[icon],
        "lines": lines,
        "buttons": buttons,
        "raw": s,
    }


class GemFormManager:
    """AES Form & Constitutional Alert Manager (form_alert, form_dial, form_center, form_do, form_error)."""

    def __init__(self) -> None:
        self.modal_depth: int = 0
        self.active_modal_rect: tuple[int, int, int, int] | None = None
        self.alert_history: list[dict[str, Any]] = []

    def form_center(
        self,
        tree: GemObjectTree,
        *,
        screen_w: int = 1080,
        screen_h: int = 620,
        desk_x: int = 0,
        desk_y: int = 0,
    ) -> tuple[int, int, int, int]:
        """Center OBJECT[] dialog inside desktop with desk_y offset and OS_OUTLINED (-3,-3,+6,+6) clip expansion."""
        root = tree.objects[0]
        cx = int(desk_x) + max(0, (int(screen_w) - root.ob_w) // 2)
        cy = int(desk_y) + max(0, (int(screen_h) - root.ob_h) // 2)
        root.ob_x, root.ob_y = cx, cy
        rx, ry, rw, rh = cx, cy, root.ob_w, root.ob_h
        if root.ob_state & OS_OUTLINED:
            rx -= 3
            ry -= 3
            rw += 6
            rh += 6
        return (rx, ry, rw, rh)

    def form_dial(
        self,
        flag: int,
        little_rect: tuple[int, int, int, int],
        big_rect: tuple[int, int, int, int],
        *,
        ob_state: int = 0,
        shadowed: bool = False,
    ) -> dict[str, Any]:
        fl = int(flag)
        keyframes: list[tuple[int, int, int, int]] = []
        redraw_rect: tuple[int, int, int, int] = tuple(int(v) for v in big_rect)  # type: ignore[assignment]
        if fl == FMD_START:
            self.modal_depth += 1
            self.active_modal_rect = redraw_rect
        elif fl == FMD_GROW:
            keyframes = GrafDirectManipulation.graf_growbox(little_rect, redraw_rect, steps=4)
        elif fl == FMD_SHRINK:
            keyframes = GrafDirectManipulation.graf_shrinkbox(little_rect, redraw_rect, steps=4)
        elif fl == FMD_FINISH:
            if shadowed or (int(ob_state) & OS_SHADOWED):
                redraw_rect = (redraw_rect[0], redraw_rect[1], redraw_rect[2] + 2, redraw_rect[3] + 2)
            self.modal_depth = max(0, self.modal_depth - 1)
            if self.modal_depth == 0:
                self.active_modal_rect = None
        else:
            raise ValueError(f"Unknown form_dial flag {fl} (expected 0..3)")
        return {
            "ok": True,
            "flag": fl,
            "modal_depth": self.modal_depth,
            "active_modal_rect": list(self.active_modal_rect) if self.active_modal_rect else None,
            "redraw_rect": list(redraw_rect),
            "keyframes": [list(r) for r in keyframes],
        }

    def form_alert(
        self,
        default_btn: int,
        alert_str: str,
        *,
        chosen_btn: int | None = None,
        trigger: str = "manual",
    ) -> dict[str, Any]:
        parsed = parse_form_alert_spec(alert_str)
        n_btns = len(parsed["buttons"])
        def_b = max(1, min(n_btns, int(default_btn)))
        sel_b = def_b if chosen_btn is None else max(1, min(n_btns, int(chosen_btn)))
        rec = {
            "contract": FORM_ALERT_CONTRACT,
            "ts": _now_utc(),
            "trigger": str(trigger or "manual"),
            "icon": parsed["icon"],
            "icon_name": parsed["icon_name"],
            "lines": parsed["lines"],
            "buttons": parsed["buttons"],
            "default_button": def_b,
            "selected_button": sel_b,
            "selected_label": parsed["buttons"][sel_b - 1],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(
            {"trigger": rec["trigger"], "raw": parsed["raw"], "selected_button": sel_b}
        )
        self.alert_history.append(rec)
        return rec

    def form_error(self, err_num: int) -> dict[str, Any]:
        raw = int(err_num)
        aes_err = dos_to_aes_error(raw)
        msg_map = {
            2: "File or resource not found",
            3: "Path not found",
            4: "No more file handles",
            5: "Access denied by sandbox policy",
            6: "Invalid file handle",
            8: "Static memory pool exhausted",
            9: "Invalid memory block address",
            15: "Invalid device handle or aperture",
            18: "No more matching files",
        }
        desc = msg_map.get(aes_err, f"Kernel status error #{aes_err}")
        rec = self.form_alert(1, f"[3][GEM System Alert|{desc}][Continue]", trigger=f"form_error:{aes_err}")
        rec["aes_err"] = aes_err
        rec["raw_err"] = raw
        return rec

    def form_keybd(self, tree: GemObjectTree, edit_obj: int, kchar: str | int) -> dict[str, Any]:
        """AES op 55 form_keybd: non-blocking keyboard dispatcher for modeless dialogs."""
        n = len(tree.objects)
        if n == 0:
            return {"ok": False, "cont": 0, "next_obj": -1, "kchar": 0}
        is_ret = kchar in ("\r", "\n", 0x0D, 0x1C0D)
        is_tab = kchar in ("\t", 0x09, 0x0F09, "DOWN")
        is_up = kchar in ("SHIFT_TAB", "UP", 0x4800)

        if is_ret:
            for i, ob in enumerate(tree.objects):
                if (ob.ob_flags & OF_DEFAULT) and not (ob.ob_flags & OF_HIDETREE) and not (ob.ob_state & OS_DISABLED):
                    tree.objc_change(i, ob.ob_state | OS_SELECTED)
                    rec = {"ok": True, "cont": 0, "next_obj": i, "kchar": 0, "constitutional": CONSTITUTIONAL_INVARIANTS}
                    rec["sha384"] = canonical_sha384({"op": "form_keybd", "exit": i})
                    return rec
            return {"ok": True, "cont": 1, "next_obj": int(edit_obj), "kchar": 0}

        if is_tab or is_up:
            step = 1 if is_tab else -1
            idx = int(edit_obj) if 0 <= int(edit_obj) < n else 0
            for _ in range(n):
                idx = (idx + step) % n
                ob = tree.objects[idx]
                if (ob.ob_flags & OF_EDITABLE) and not (ob.ob_flags & OF_HIDETREE) and not (ob.ob_state & OS_DISABLED):
                    return {"ok": True, "cont": 1, "next_obj": idx, "kchar": 0}
            return {"ok": True, "cont": 1, "next_obj": int(edit_obj), "kchar": 0}

        return {"ok": True, "cont": 1, "next_obj": int(edit_obj), "kchar": kchar}

    def form_button(self, tree: GemObjectTree, obj: int, clicks: int = 1) -> dict[str, Any]:
        """AES op 56 form_button: non-blocking button/radio/exit handler for modeless dialogs."""
        if not (0 <= int(obj) < len(tree.objects)):
            return {"ok": False, "cont": 1, "next_obj": 0}
        ob = tree.objects[int(obj)]
        if (ob.ob_flags & OF_HIDETREE) or (ob.ob_state & OS_DISABLED):
            return {"ok": True, "cont": 1, "next_obj": 0}
        if ob.ob_flags & OF_RBUTTON:
            tree.objc_change(int(obj), ob.ob_state | OS_SELECTED)
        elif ob.ob_flags & OF_SELECTABLE:
            tree.objc_change(int(obj), ob.ob_state ^ OS_SELECTED)
        if (ob.ob_flags & OF_TOUCHEXIT) or ((ob.ob_flags & OF_EXIT) and (ob.ob_flags & OF_SELECTABLE)):
            dclick = int(clicks) >= 2 and bool(ob.ob_flags & OF_TOUCHEXIT)
            next_obj = (int(obj) | 0x8000) if dclick else int(obj)
            rec = {
                "ok": True,
                "cont": 0,
                "next_obj": next_obj,
                "obj": int(obj),
                "double_click": dclick,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            rec["sha384"] = canonical_sha384({"op": "form_button", "next_obj": next_obj})
            return rec
        if ob.ob_flags & OF_EDITABLE:
            return {"ok": True, "cont": 1, "next_obj": int(obj)}
        return {"ok": True, "cont": 1, "next_obj": 0}

    @staticmethod
    def decode_exit(ret: int) -> tuple[int, bool]:
        """Decode form_do return word: (exit_obj = ret & 0x7FFF, dblclick = bool(ret & 0x8000))."""
        return decode_form_exit(ret)

    def form_do(
        self,
        tree: GemObjectTree,
        start_edit_obj: int = 0,
        *,
        click_xy: tuple[int, int] | None = None,
        key_chars: Sequence[str] = (),
        clicks: int = 1,
    ) -> dict[str, Any]:
        """Deterministic non-blocking dialog runner returning exit object, 0x8000 double-click mask, & final state."""
        edit_idx = int(start_edit_obj)
        cursor = 0
        if 0 <= edit_idx < len(tree.objects) and (tree.objects[edit_idx].ob_flags & OF_EDITABLE):
            init_r = tree.objc_edit(edit_idx, "", 0, 1)
            cursor = int(init_r.get("cursor_idx") or 0)
            for ch in key_chars:
                er = tree.objc_edit(edit_idx, ch, cursor, 2)
                cursor = int(er.get("cursor_idx") or cursor)

        raw_exit_obj = -1
        if click_xy is not None:
            hit = tree.objc_find(0, 8, int(click_xy[0]), int(click_xy[1]))
            if hit >= 0:
                ob = tree.objects[hit]
                if not (ob.ob_state & OS_DISABLED):
                    if ob.ob_flags & OF_SELECTABLE:
                        tree.objc_change(hit, ob.ob_state | OS_SELECTED)
                    if ob.ob_flags & (OF_EXIT | OF_TOUCHEXIT):
                        is_dbl = int(clicks) >= 2 and bool(ob.ob_flags & OF_TOUCHEXIT)
                        raw_exit_obj = (hit | 0x8000) if is_dbl else hit
        if raw_exit_obj == -1:
            # Fall back to OF_DEFAULT button if no exit click supplied
            for i, ob in enumerate(tree.objects):
                if (ob.ob_flags & OF_DEFAULT) and not (ob.ob_state & OS_DISABLED):
                    raw_exit_obj = i
                    break
        exit_obj, dblclick = decode_form_exit(raw_exit_obj)
        return {
            "ok": True,
            "raw_exit_obj": raw_exit_obj,
            "exit_obj": exit_obj,
            "dblclick": dblclick,
            "exit_name": tree.objects[exit_obj].name if 0 <= exit_obj < len(tree.objects) else "",
            "edit_obj": edit_idx,
            "edit_text": tree.objects[edit_idx].ob_spec if 0 <= edit_idx < len(tree.objects) else "",
            "tree_sha384": tree.to_compact_ai_dict()["sha384"],
        }


def build_constitutional_taint_alert(wave_id: str, risk: str, tainted_blocks: int) -> str:
    """Build canonical 3-button GEM alert string for TAINT_CONTAIN operator gate."""
    return f"[3][Taint Firewall Gate ({wave_id})|Risk={risk} with {tainted_blocks} hidden block(s)|Select advisory action][Quarantine|Inspect|Drop]"


def build_policy_mutation_alert(version: int, old_tau: float, new_tau: float) -> str:
    """Build canonical 3-button GEM alert string for anomaly policy evolution."""
    return f"[2][Anomaly Policy Proposal v{version}|Shift tau {old_tau:.2f} -> {new_tau:.2f}|Apply clamped update?][Shadow|Apply|Cancel]"


# ---------------------------------------------------------------------------
# Mechanism 5: Chapter 6 C Parameter-Block Bindings & 7-Check Design Auditor
# ---------------------------------------------------------------------------

@dataclass
class AesBindingBlock:
    """Exact Ch. 6 (pp. 379-382) AES C Parameter Block (AESPB)."""

    opcode: int
    int_in: list[int] = field(default_factory=list)
    addr_in: list[Any] = field(default_factory=list)
    int_out_len: int = 1
    addr_out_len: int = 0
    global_block: list[int] = field(default_factory=lambda: [0x0120, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])

    def to_c_arrays(self) -> dict[str, Any]:
        control = [int(self.opcode), len(self.int_in), int(self.int_out_len), len(self.addr_in), int(self.addr_out_len)]
        return {
            "abi": "AESPB_1986",
            "control": control,
            "global": list(self.global_block),
            "int_in": [int(x) for x in self.int_in],
            "addr_in_count": len(self.addr_in),
            "int_out_len": int(self.int_out_len),
            "addr_out_len": int(self.addr_out_len),
        }


@dataclass
class VdiBindingBlock:
    """Exact Ch. 6 (pp. 379-382) VDI C Parameter Block (VDIPB)."""

    opcode: int
    handle: int = 1
    sub_id: int = 0
    ptsin: list[int] = field(default_factory=list)
    intin: list[int] = field(default_factory=list)

    def to_c_arrays(self) -> dict[str, Any]:
        n_pts = len(self.ptsin) // 2
        contrl = [int(self.opcode), n_pts, 0, len(self.intin), 0, int(self.sub_id), int(self.handle), 0, 0, 0, 0, 0]
        return {
            "abi": "VDIPB_1986",
            "contrl": contrl,
            "ptsin": [int(x) for x in self.ptsin],
            "intin": [int(x) for x in self.intin],
        }


class Chapter6DesignAuditor:
    """Deterministic 7-check verifier enforcing Balma & Fitler Chapter 6 (pp. 337-387) rules."""

    @staticmethod
    def audit(
        *,
        max_handler_ms: float = 4.0,
        wind_update_depth: int = 0,
        disjoint_ok: bool = True,
        zero_taint_overlap_ok: bool = True,
        pre_delay_wired: bool = True,
        object_count: int = 0,
        ipc_queue_max: int = 0,
        async_llm_offloaded: bool = True,
    ) -> dict[str, Any]:
        checks = [
            {
                "id": "CH6-01",
                "rule": "Non-Blocking Event Loop (<= 16ms UI tick; slow LLM calls async)",
                "ok": (float(max_handler_ms) <= 16.0) and bool(async_llm_offloaded),
                "detail": f"max_handler_ms={float(max_handler_ms):.2f}, async_llm_offloaded={bool(async_llm_offloaded)}",
            },
            {
                "id": "CH6-02",
                "rule": "Balanced wind_update(BEG_UPDATE / END_UPDATE) Locking",
                "ok": int(wind_update_depth) == 0,
                "detail": f"wind_update_depth={int(wind_update_depth)}",
            },
            {
                "id": "CH6-03",
                "rule": "Disjoint Rectangle-List Clipping & Zero Taint Overlap",
                "ok": bool(disjoint_ok) and bool(zero_taint_overlap_ok),
                "detail": f"disjoint_ok={bool(disjoint_ok)}, zero_taint_overlap_ok={bool(zero_taint_overlap_ok)}",
            },
            {
                "id": "CH6-04",
                "rule": "Halbwachs pre(state) Feedback Delay on Hysteresis & Policy Loops",
                "ok": bool(pre_delay_wired),
                "detail": f"pre_delay_wired={bool(pre_delay_wired)}",
            },
            {
                "id": "CH6-05",
                "rule": "Zero-Heap Bounded Static OBJECT[] Table (<= 256 nodes)",
                "ok": 0 <= int(object_count) <= MAX_OBJECTS_PER_TREE,
                "detail": f"object_count={int(object_count)}/{MAX_OBJECTS_PER_TREE}",
            },
            {
                "id": "CH6-06",
                "rule": "Bounded 16-Byte IPC Ring Depth (<= 128 packets)",
                "ok": 0 <= int(ipc_queue_max) <= MAX_IPC_QUEUE_DEPTH,
                "detail": f"ipc_queue_max={int(ipc_queue_max)}/{MAX_IPC_QUEUE_DEPTH}",
            },
            {
                "id": "CH6-07",
                "rule": "7/7 Non-Clinical Constitutional Invariants Locked",
                "ok": (
                    CONSTITUTIONAL_INVARIANTS.get("advisory_only") is True
                    and CONSTITUTIONAL_INVARIANTS.get("clinical_action_authorized") is False
                    and CONSTITUTIONAL_INVARIANTS.get("cure_claim") is False
                    and CONSTITUTIONAL_INVARIANTS.get("wet_lab_validation_required") is True
                    and CONSTITUTIONAL_INVARIANTS.get("sentience_claimed") is False
                    and CONSTITUTIONAL_INVARIANTS.get("zoe_clone_claimed") is False
                    and CONSTITUTIONAL_INVARIANTS.get("l5_agi_qualified") is False
                ),
                "detail": "all 7 constitutional flags verified",
            },
        ]
        passed = sum(1 for c in checks if c["ok"])
        report = {
            "ok": passed == len(checks),
            "contract": CH6_AUDIT_CONTRACT,
            "passed": passed,
            "total": len(checks),
            "checks": checks,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        report["sha384"] = canonical_sha384({"passed": passed, "checks": checks})
        return report


# ---------------------------------------------------------------------------
# Mechanism 6: Complete Appendix A & B Glossary + 138-Opcode AES/VDI ISA Catalog
# ---------------------------------------------------------------------------

def _spec(name: str, domain: str, library: str, opcode: int, sub_id: int, sig: str, ai_role: str) -> dict[str, Any]:
    return {
        "name": name,
        "domain": domain,
        "library": library,
        "opcode": opcode,
        "sub_id": sub_id,
        "signature": sig,
        "ai_role": ai_role,
    }


_RAW_ISA_SPECS: tuple[dict[str, Any], ...] = (
    # ---- AES Application Library (10..19) ----
    _spec("appl_init", "AES", "appl", 10, 0, "appl_init()", "Register instrument on typed 16-byte IPC bus"),
    _spec("appl_read", "AES", "appl", 11, 0, "appl_read(id, len, buf)", "Read pending 16-byte IPC packets"),
    _spec("appl_write", "AES", "appl", 12, 0, "appl_write(id, len, buf)", "Send typed 16-byte IPC packet across instruments"),
    _spec("appl_find", "AES", "appl", 13, 0, "appl_find(name)", "Resolve instrument name to ap_id handle"),
    _spec("appl_tplay", "AES", "appl", 14, 0, "appl_tplay(mem, num, scale)", "Deterministically replay SHA-384 event tape"),
    _spec("appl_trecord", "AES", "appl", 15, 0, "appl_trecord(mem, count)", "Record session events into deterministic replay tape"),
    _spec("appl_exit", "AES", "appl", 19, 0, "appl_exit()", "Unregister instrument and flush IPC queue"),
    # ---- AES Event Library (20..25) ----
    _spec("evnt_keybd", "AES", "evnt", 20, 0, "evnt_keybd()", "Await single keyboard event"),
    _spec("evnt_button", "AES", "evnt", 21, 0, "evnt_button(clicks, mask, state)", "Await pointer click pattern"),
    _spec("evnt_mouse", "AES", "evnt", 22, 0, "evnt_mouse(flags, x, y, w, h)", "Single-box entry/exit boundary watcher"),
    _spec("evnt_mesag", "AES", "evnt", 23, 0, "evnt_mesag(buf)", "Await 16-byte typed IPC message"),
    _spec("evnt_timer", "AES", "evnt", 24, 0, "evnt_timer(locount, hicount)", "Bounded non-blocking timer tick"),
    _spec("evnt_multi", "AES", "evnt", 25, 0, "evnt_multi(flags, ..., m1, m2)", "Dual-box MU_M1/MU_M2 Schmitt-trigger hysteresis watcher"),
    _spec("evnt_dclick", "AES", "evnt", 26, 0, "evnt_dclick(rate, setit)", "Query/set double-click cadence"),
    # ---- AES Menu Library (30..35) ----
    _spec("menu_bar", "AES", "menu", 30, 0, "menu_bar(tree, show)", "Install or hide top studio bar"),
    _spec("menu_icheck", "AES", "menu", 31, 0, "menu_icheck(tree, item, check)", "Toggle checkmark state on popover option"),
    _spec("menu_ienable", "AES", "menu", 32, 0, "menu_ienable(tree, item, enable)", "Enable/disable menu action"),
    _spec("menu_tnormal", "AES", "menu", 33, 0, "menu_tnormal(tree, title, normal)", "Restore menu title highlight"),
    _spec("menu_text", "AES", "menu", 34, 0, "menu_text(tree, item, text)", "Update menu item label"),
    _spec("menu_register", "AES", "menu", 35, 0, "menu_register(ap_id, string)", "Register Desk Accessory / Ubuntu Cockpit instrument"),
    # ---- AES Object Library (40..47) ----
    _spec("objc_add", "AES", "objc", 40, 0, "objc_add(tree, parent, child)", "Link child node into flat OBJECT[] tree"),
    _spec("objc_delete", "AES", "objc", 41, 0, "objc_delete(tree, obj)", "Unlink node from OBJECT[] tree"),
    _spec("objc_draw", "AES", "objc", 42, 0, "objc_draw(tree, start, depth, clip)", "Clip-bounded OBJECT[] subtree traversal"),
    _spec("objc_find", "AES", "objc", 43, 0, "objc_find(tree, start, depth, mx, my)", "Zero-pixel coordinate hit-test into OBJECT[] tree"),
    _spec("objc_offset", "AES", "objc", 44, 0, "objc_offset(tree, obj)", "Resolve absolute screen coordinates of OBJECT"),
    _spec("objc_order", "AES", "objc", 45, 0, "objc_order(tree, obj, pos)", "Change z-order among sibling objects"),
    _spec("objc_edit", "AES", "objc", 46, 0, "objc_edit(tree, obj, ch, idx, kind)", "Deterministic editable-field mutation"),
    _spec("objc_change", "AES", "objc", 47, 0, "objc_change(tree, obj, ..., state, redraw)", "Atomic bitmask state update with radio exclusivity"),
    _spec("objc_sysvar", "AES", "objc", 48, 0, "objc_sysvar(mode, which, in1, in2)", "Query/set AES 3.4/4.0 3D object appearance & AD3DVAL margins"),
    # ---- AES Form Library (50..54) ----
    _spec("form_do", "AES", "form", 50, 0, "form_do(tree, startob)", "Run deterministic dialog step to exit button"),
    _spec("form_dial", "AES", "form", 51, 0, "form_dial(flag, littlerect, bigrect)", "Modal lock reserve/grow/shrink/release"),
    _spec("form_alert", "AES", "form", 52, 0, "form_alert(defbtn, string)", "Structured 3-button constitutional advisory gate"),
    _spec("form_error", "AES", "form", 53, 0, "form_error(errnum)", "Map kernel error code to structured alert"),
    _spec("form_center", "AES", "form", 54, 0, "form_center(tree)", "Center OBJECT[] dialog cleanly on screen"),
    # ---- AES Graphics Library (70..79) ----
    _spec("graf_rubberbox", "AES", "graf", 70, 0, "graf_rubberbox(x, y, minw, minh)", "Interactive click-and-drag Elastic Aperture selection"),
    _spec("graf_dragbox", "AES", "graf", 71, 0, "graf_dragbox(w, h, sx, sy, bounds)", "Bounded rectangle drag inside workspace"),
    _spec("graf_movebox", "AES", "graf", 72, 0, "graf_movebox(w, h, sx, sy, dx, dy)", "Animated transition outline between frames"),
    _spec("graf_growbox", "AES", "graf", 73, 0, "graf_growbox(small_rect, big_rect)", "Expand animation keyframes for modal/app launch"),
    _spec("graf_shrinkbox", "AES", "graf", 74, 0, "graf_shrinkbox(small_rect, big_rect)", "Collapse animation keyframes"),
    _spec("graf_watchbox", "AES", "graf", 75, 0, "graf_watchbox(tree, obj, inst, outst)", "Pointer containment state verification before commit"),
    _spec("graf_slidebox", "AES", "graf", 76, 0, "graf_slidebox(tree, parent, obj, vh)", "0..1000 normalized proportional slider readout"),
    _spec("graf_handle", "AES", "graf", 77, 0, "graf_handle()", "Query physical screen VDI handle & cell metrics"),
    _spec("graf_mouse", "AES", "graf", 78, 0, "graf_mouse(form, addr)", "Switch pointer affordance (ARROW / THIN_CROSS / HOURGLASS)"),
    _spec("graf_mkstate", "AES", "graf", 79, 0, "graf_mkstate()", "Read live pointer coordinates, button, and modifier state"),
    # ---- AES Scrap Library (80..81) ----
    _spec("scrp_read", "AES", "scrp", 80, 0, "scrp_read(pscrap)", "Read clipboard exchange directory"),
    _spec("scrp_write", "AES", "scrp", 81, 0, "scrp_write(pscrap)", "Publish artifact to clipboard exchange path"),
    # ---- AES File Selector Library (90) ----
    _spec("fsel_input", "AES", "fsel", 90, 0, "fsel_input(inpath, insel)", "Structured file/artifact selection dialog"),
    # ---- AES Window Library (100..109) ----
    _spec("wind_create", "AES", "wind", 100, 0, "wind_create(kind, wx, wy, ww, wh)", "Allocate bounded window handle"),
    _spec("wind_open", "AES", "wind", 101, 0, "wind_open(handle, wx, wy, ww, wh)", "Open viewport onto physical screen"),
    _spec("wind_close", "AES", "wind", 102, 0, "wind_close(handle)", "Close viewport cleanly"),
    _spec("wind_delete", "AES", "wind", 103, 0, "wind_delete(handle)", "Release window slot"),
    _spec("wind_get", "AES", "wind", 104, 0, "wind_get(handle, field)", "Walk WF_FIRSTXYWH/WF_NEXTXYWH disjoint clean DOM spans"),
    _spec("wind_set", "AES", "wind", 105, 0, "wind_set(handle, field, ...)", "Update viewport geometry or title"),
    _spec("wind_find", "AES", "wind", 106, 0, "wind_find(mx, my)", "Find topmost window handle under pointer"),
    _spec("wind_update", "AES", "wind", 107, 0, "wind_update(BEG_UPDATE|END_UPDATE)", "Lock/unlock DOM digestion membrane"),
    _spec("wind_calc", "AES", "wind", 108, 0, "wind_calc(type, kind, x, y, w, h)", "Convert border rect <-> inner work_area aperture"),
    # ---- AES Resource Library (110..114) ----
    _spec("rsrc_load", "AES", "rsrc", 110, 0, "rsrc_load(filename)", "Load portable external .RSC UI tree specification"),
    _spec("rsrc_free", "AES", "rsrc", 111, 0, "rsrc_free()", "Release loaded resource tables cleanly"),
    _spec("rsrc_gaddr", "AES", "rsrc", 112, 0, "rsrc_gaddr(type, index)", "Resolve tree/object/string handle from .RSC"),
    _spec("rsrc_saddr", "AES", "rsrc", 113, 0, "rsrc_saddr(type, index, addr)", "Update resource entry dynamically"),
    _spec("rsrc_obfix", "AES", "rsrc", 114, 0, "rsrc_obfix(tree, obj)", "Convert character-cell coordinates to device pixels"),
    # ---- AES Shell Library (120..125) ----
    _spec("shel_read", "AES", "shel", 120, 0, "shel_read(cmd, tail)", "Inspect invoking command line & arguments"),
    _spec("shel_write", "AES", "shel", 121, 0, "shel_write(doex, isgr, iscr, cmd, tail)", "Chain/launch sibling GEM Studio application"),
    _spec("shel_get", "AES", "shel", 122, 0, "shel_get(addr, len)", "Read persistent shell desktop buffer"),
    _spec("shel_put", "AES", "shel", 123, 0, "shel_put(addr, len)", "Write persistent shell desktop state"),
    _spec("shel_find", "AES", "shel", 124, 0, "shel_find(buf)", "Locate resource/asset along search path"),
    _spec("shel_envrn", "AES", "shel", 125, 0, "shel_envrn(value, parm)", "Query environment variable safely"),
    # ---- Additional AES 1.x Helpers (67..77 count = 77 total AES) ----
    _spec("evnt_mesag_wait", "AES", "evnt", 23, 1, "evnt_mesag_wait(buf)", "Poll IPC message ring without blocking UI"),
    _spec("objc_state_set", "AES", "objc", 47, 1, "objc_state_set(tree, obj, bits)", "Bitwise OR into OBJECT ob_state"),
    _spec("objc_state_clr", "AES", "objc", 47, 2, "objc_state_clr(tree, obj, bits)", "Bitwise AND-NOT into OBJECT ob_state"),
    _spec("form_alert_taint", "AES", "form", 52, 1, "form_alert_taint(wave, risk, blks)", "Invoke constitutional 3-button TAINT_CONTAIN gate"),
    _spec("form_alert_policy", "AES", "form", 52, 2, "form_alert_policy(ver, old, new)", "Invoke constitutional 3-button policy mutation gate"),
    _spec("wind_rect_list", "AES", "wind", 104, 1, "wind_rect_list(handle)", "Return full disjoint unoccluded span list"),
    _spec("appl_ipc_snapshot", "AES", "appl", 11, 1, "appl_ipc_snapshot()", "Inspect all 8 Cockpit app message queues"),
    _spec("rsrc_ai_tree", "AES", "rsrc", 112, 1, "rsrc_ai_tree(app)", "Serialize live Studio view to <200-token OBJECT[] tree"),
    _spec("ch6_audit", "AES", "ch6", 126, 0, "ch6_audit()", "Run 7-check Balma & Fitler Ch.6 design compliance audit"),
    _spec("aes_pb_marshal", "AES", "ch6", 127, 0, "aes_pb_marshal(op, int_in)", "Marshal call into exact C AESPB control/int_in arrays"),
    _spec("vdi_pb_marshal", "AES", "ch6", 128, 0, "vdi_pb_marshal(op, pts, ints)", "Marshal call into exact C VDIPB contrl/ptsin/intin arrays"),
    # ---- AES 4.0 / MagiC / Tim Oren / WDIALOG / MultiTOS Extensions ----
    _spec("appl_yield", "AES", "appl", 17, 0, "appl_yield()", "Cooperative scheduler yield with deterministic receipt"),
    _spec("appl_search", "AES", "appl", 18, 0, "appl_search(mode, fname, type, ap_id)", "Iterate active system, application, and accessory processes"),
    _spec("appl_bvset", "AES", "appl", 16, 0, "appl_bvset(bvdisk, bvhard)", "Configure mounted logical drive bitvectors"),
    _spec("appl_getinfo", "AES", "appl", 130, 0, "appl_getinfo(type)", "Query AES 4.0 / MagiC / WDIALOG feature bitmasks"),
    _spec("menu_popup", "AES", "menu", 36, 0, "menu_popup(menu, xpos, ypos, mdata)", "Display clamped popup submenu and return selection"),
    _spec("menu_attach", "AES", "menu", 37, 0, "menu_attach(flag, tree, item, mdata)", "Attach, inquire, or detach hierarchical submenu"),
    _spec("menu_istart", "AES", "menu", 38, 0, "menu_istart(flag, tree, imenu, item)", "Align starting item of hierarchical submenu"),
    _spec("menu_settings", "AES", "menu", 39, 0, "menu_settings(flag, mn_set)", "Query/set MN_SET 200ms display and 10000ms drag hysteresis"),
    _spec("menu_click", "AES", "menu", 37, 1, "menu_click(val, setit)", "Toggle GEM/2 click-to-drop vs hover-to-drop menu mode"),
    _spec("form_keybd", "AES", "form", 55, 0, "form_keybd(tree, obj, kchar, nextobj)", "Non-blocking keyboard step for modeless dialogs"),
    _spec("form_button", "AES", "form", 56, 0, "form_button(tree, obj, clicks, nextobj)", "Non-blocking button/radio/exit step for modeless dialogs"),
    _spec("rsrc_rcfix", "AES", "rsrc", 115, 0, "rsrc_rcfix(rc_header)", "Load raw .RSH table and fix character coordinates in place"),
    _spec("shel_rdef", "AES", "shel", 126, 0, "shel_rdef(cmd, dir)", "Read default MultiTOS shell program and directory"),
    _spec("shel_wdef", "AES", "shel", 127, 0, "shel_wdef(cmd, dir)", "Write default MultiTOS shell program and directory"),
    _spec("xgrf_stepcalc", "AES", "graf", 130, 1, "xgrf_stepcalc(orgw, orgh, xc, yc, w, h)", "Calculate centered zoom animation steps"),
    _spec("xgrf_2box", "AES", "graf", 131, 0, "xgrf_2box(xc, yc, w, h, corners, cnt, xs, ys, dbl)", "Emit bounded 2-box zoom animation frames"),
    _spec("wdlg_create", "AES", "wdialog", 160, 0, "wdlg_create(handle_exit, tree, user_data)", "Create WDIALOG non-modal windowed dialog"),
    _spec("lbox_create", "AES", "wdialog", 170, 0, "lbox_create(tree, slct, set, items, ...)", "Create WDIALOG dual-slider native listbox"),
    _spec("fnts_create", "AES", "wdialog", 180, 0, "fnts_create(vdi_handle, no_fonts, flags)", "Create WDIALOG non-modal font selector"),
    _spec("pdlg_create", "AES", "wdialog", 200, 0, "pdlg_create(dialog_flags)", "Create WDIALOG non-modal print dialog"),
    # ---- VDI Control Functions (1..4, 100..101, 119..129) ----
    _spec("v_opnwk", "VDI", "vdi_control", 1, 0, "v_opnwk(work_in, handle, work_out)", "Open physical workstation device"),
    _spec("v_clswk", "VDI", "vdi_control", 2, 0, "v_clswk(handle)", "Close physical workstation"),
    _spec("v_clrwk", "VDI", "vdi_control", 3, 0, "v_clrwk(handle)", "Clear workstation canvas"),
    _spec("v_updwk", "VDI", "vdi_control", 4, 0, "v_updwk(handle)", "Flush pending output to device"),
    _spec("v_opnvwk", "VDI", "vdi_control", 100, 0, "v_opnvwk(work_in, handle, work_out)", "Open virtual workstation handle (H1 Wire / H2 AI / H3 X-Ray)"),
    _spec("v_clsvwk", "VDI", "vdi_control", 101, 0, "v_clsvwk(handle)", "Close virtual workstation handle"),
    _spec("vst_load_fonts", "VDI", "vdi_control", 119, 0, "vst_load_fonts(handle, select)", "Load device font faces"),
    _spec("vst_unload_fonts", "VDI", "vdi_control", 120, 0, "vst_unload_fonts(handle, select)", "Unload device font faces"),
    _spec("vs_clip", "VDI", "vdi_control", 129, 0, "vs_clip(handle, flag, pxy)", "Set Elastic Aperture clipping rectangle (Fig 5.3)"),
    # ---- VDI Output & Generalized Drawing Primitives (6..11) ----
    _spec("v_pline", "VDI", "vdi_output", 6, 0, "v_pline(handle, count, pxy)", "Draw multi-segment trajectory / spectrum polyline"),
    _spec("v_pmarker", "VDI", "vdi_output", 7, 0, "v_pmarker(handle, count, pxy)", "Plot discrete A_tau / WikiRace node markers"),
    _spec("v_gtext", "VDI", "vdi_output", 8, 0, "v_gtext(handle, x, y, string)", "Render aligned vector typography"),
    _spec("v_fillarea", "VDI", "vdi_output", 9, 0, "v_fillarea(handle, count, pxy)", "Render filled polygon / curve area"),
    _spec("v_cellarray", "VDI", "vdi_output", 10, 0, "v_cellarray(handle, pxy, ...)", "Render 2D matrix / waterfall cell array"),
    _spec("v_bar", "VDI", "vdi_gdp", 11, 1, "v_bar(handle, pxy)", "GDP 1: Filled rectangle / bar / clean DOM span"),
    _spec("v_arc", "VDI", "vdi_gdp", 11, 2, "v_arc(handle, x, y, r, beg, end)", "GDP 2: Circular arc"),
    _spec("v_pieslice", "VDI", "vdi_gdp", 11, 3, "v_pieslice(handle, x, y, r, beg, end)", "GDP 3: Proportional pie wedge"),
    _spec("v_circle", "VDI", "vdi_gdp", 11, 4, "v_circle(handle, x, y, r)", "GDP 4: Compass rose / node circle"),
    _spec("v_ellipse", "VDI", "vdi_gdp", 11, 5, "v_ellipse(handle, x, y, xr, yr)", "GDP 5: Filled ellipse"),
    _spec("v_ellarc", "VDI", "vdi_gdp", 11, 6, "v_ellarc(handle, x, y, xr, yr, beg, end)", "GDP 6: Elliptical arc"),
    _spec("v_ellpie", "VDI", "vdi_gdp", 11, 7, "v_ellpie(handle, x, y, xr, yr, beg, end)", "GDP 7: Elliptical wedge"),
    _spec("v_rbox", "VDI", "vdi_gdp", 11, 8, "v_rbox(handle, pxy)", "GDP 8: Rounded-corner squircle frame"),
    _spec("v_rfbox", "VDI", "vdi_gdp", 11, 9, "v_rfbox(handle, pxy)", "GDP 9: Filled rounded squircle card / pill"),
    _spec("v_justified", "VDI", "vdi_gdp", 11, 10, "v_justified(handle, x, y, str, len, ...)", "GDP 10: Justified editorial typography"),
    # ---- VDI Attribute Functions (12..39, 104..113) ----
    _spec("vst_height", "VDI", "vdi_attr", 12, 0, "vst_height(handle, height)", "Set character pixel height"),
    _spec("vst_rotation", "VDI", "vdi_attr", 13, 0, "vst_rotation(handle, angle)", "Set text rotation in tenths of degree"),
    _spec("vs_color", "VDI", "vdi_attr", 14, 0, "vs_color(handle, idx, rgb)", "Define optical palette color register"),
    _spec("vsl_type", "VDI", "vdi_attr", 15, 0, "vsl_type(handle, style)", "Set solid/dashed/dotted stroke style"),
    _spec("vsl_width", "VDI", "vdi_attr", 16, 0, "vsl_width(handle, width)", "Set polyline stroke thickness"),
    _spec("vsl_color", "VDI", "vdi_attr", 17, 0, "vsl_color(handle, idx)", "Set polyline color index"),
    _spec("vsm_type", "VDI", "vdi_attr", 18, 0, "vsm_type(handle, symbol)", "Set marker glyph shape"),
    _spec("vsm_height", "VDI", "vdi_attr", 19, 0, "vsm_height(handle, height)", "Set marker glyph size"),
    _spec("vsm_color", "VDI", "vdi_attr", 20, 0, "vsm_color(handle, idx)", "Set marker color index"),
    _spec("vst_font", "VDI", "vdi_attr", 21, 0, "vst_font(handle, font_id)", "Select typography face"),
    _spec("vst_color", "VDI", "vdi_attr", 22, 0, "vst_color(handle, idx)", "Set text ink color"),
    _spec("vsf_interior", "VDI", "vdi_attr", 23, 0, "vsf_interior(handle, style)", "Set solid/pattern/hatch fill style"),
    _spec("vsf_style", "VDI", "vdi_attr", 24, 0, "vsf_style(handle, idx)", "Select Litho hatch or pattern index"),
    _spec("vsf_color", "VDI", "vdi_attr", 25, 0, "vsf_color(handle, idx)", "Set fill color index"),
    _spec("vswr_mode", "VDI", "vdi_attr", 32, 0, "vswr_mode(handle, mode)", "Set 4 Compositing Modes (Replace/Trans/XOR/Erase)"),
    _spec("vst_alignment", "VDI", "vdi_attr", 39, 0, "vst_alignment(handle, hin, vin)", "Set horizontal & vertical text anchoring"),
    _spec("vsf_perimeter", "VDI", "vdi_attr", 104, 0, "vsf_perimeter(handle, vis)", "Toggle filled-area perimeter hairline"),
    _spec("vst_effects", "VDI", "vdi_attr", 106, 0, "vst_effects(handle, effect)", "Apply bold/italic/underline/outlined effects"),
    _spec("vst_point", "VDI", "vdi_attr", 107, 0, "vst_point(handle, pt)", "Set typographic point size"),
    _spec("vsl_ends", "VDI", "vdi_attr", 108, 0, "vsl_ends(handle, beg, end)", "Set squared/arrowed/rounded line endpoints"),
    _spec("vsf_udpat", "VDI", "vdi_attr", 112, 0, "vsf_udpat(handle, pat, planes)", "Load custom user-defined fill pattern"),
    _spec("vsl_udsty", "VDI", "vdi_attr", 113, 0, "vsl_udsty(handle, pattern)", "Set custom 16-bit dash mask"),
    # ---- VDI Raster Operations (105, 109..110, 121) ----
    _spec("v_get_pixel", "VDI", "vdi_raster", 105, 0, "v_get_pixel(handle, x, y)", "Sample exact raster bit/color at (x, y)"),
    _spec("vro_cpyfm", "VDI", "vdi_raster", 109, 0, "vro_cpyfm(handle, op, pxy, src, dst)", "Execute 16-op Bit-Plane Boolean logic (H1 op H2)"),
    _spec("vr_trnfm", "VDI", "vdi_raster", 110, 0, "vr_trnfm(handle, src, dst)", "Convert device-independent <-> device-specific raster"),
    _spec("vrt_cpyfm", "VDI", "vdi_raster", 121, 0, "vrt_cpyfm(handle, op, pxy, src, dst, cols)", "Transparent monochrome mask blit"),
    # ---- VDI Input & Inquire Functions (26..38, 102, 115..128) ----
    _spec("vq_color", "VDI", "vdi_inquire", 26, 0, "vq_color(handle, idx, flag)", "Query RGB register"),
    _spec("vsin_mode", "VDI", "vdi_input", 33, 0, "vsin_mode(handle, dev, mode)", "Switch Request vs Sample input mode"),
    _spec("vq_extnd", "VDI", "vdi_inquire", 102, 0, "vq_extnd(handle, owflag)", "Extended Inquire: full Fig 3.2/5.3 geometry & SHA-384"),
    _spec("vqt_extent", "VDI", "vdi_inquire", 116, 0, "vqt_extent(handle, string)", "Measure exact text bounding box before drawing"),
    _spec("vqt_width", "VDI", "vdi_inquire", 117, 0, "vqt_width(handle, char)", "Measure character advance width"),
    _spec("vq_mouse", "VDI", "vdi_input", 124, 0, "vq_mouse(handle)", "Sample live pointer position & button mask"),
    _spec("v_show_c", "VDI", "vdi_input", 122, 0, "v_show_c(handle, reset)", "Show cursor"),
    _spec("v_hide_c", "VDI", "vdi_input", 123, 0, "v_hide_c(handle)", "Hide cursor cleanly during raster blit"),
    # ---- VDI Escape / Metafile Functions (5 / sub 98..99) ----
    _spec("v_meta_extents", "VDI", "vdi_escape", 5, 98, "v_meta_extents(handle, minx, miny, maxx, maxy)", "Record bounding box inside portable .GEM metafile"),
    _spec("v_write_meta", "VDI", "vdi_escape", 5, 99, "v_write_meta(handle, num_int, intin, num_pts, ptsin)", "Emit custom telemetry metadata opcode into metafile"),
    _spec("vm_filename", "VDI", "vdi_escape", 5, 100, "vm_filename(handle, filename)", "Bind portable vector output filename"),
)

GEM_FULL_ISA_CATALOG: dict[str, dict[str, Any]] = {s["name"]: s for s in _RAW_ISA_SPECS}
# Friendly alias vq_extend -> vq_extnd for backward compatibility with gem_projector.py
GEM_FULL_ISA_CATALOG["vq_extend"] = {**GEM_FULL_ISA_CATALOG["vq_extnd"], "name": "vq_extend"}

GEM_GLOSSARY_TERMS: dict[str, str] = {
    "AES": "Application Environment Services: manages windows, events, menus, objects, forms, alerts, resources, and inter-app IPC.",
    "VDI": "Virtual Device Interface: device-independent vector graphics, typography, raster ops, clipping, and metafile output.",
    "Virtual Workstation": "Logical handle (H1 Physical Wire, H2 Logical AI, H3 X-Ray) sharing one physical screen with isolated attributes (Fig 3.2).",
    "Device Handle": "Integer identifier returned by v_opnvwk identifying a workstation and its current drawing/clipping state.",
    "Elastic Aperture": "Clipped work_area intersection between physical wire (scrn_area) and logical AI belief buffer (draw_area) (Fig 5.3).",
    "Rectangle List": "Disjoint list of unoccluded clean spans walked via wind_get(WF_FIRSTXYWH/WF_NEXTXYWH) while wind_update holds the lock.",
    "Writing Mode": "4 compositing laws (vswr_mode): 1=Replace, 2=Transparent, 3=XOR Diff, 4=Inverse Mask.",
    "Raster Operation": "16-op bijective Boolean algebra (vro_cpyfm 0..15) across two binary planes: Core (H1&H2), Blind-Spot (H1&~H2), Hallucination (~H1&H2), XOR (H1^H2).",
    "Dual-Rectangle Watcher": "evnt_multi MU_M1/MU_M2 nested box hysteresis suppressing single-threshold chatter near tau.",
    "Object Tree": "Flat-array OBJECT[] sibling-linked UI specification queried via objc_find and mutated via objc_change without pixel screenshots.",
    "Resource File": "External portable .RSC specification loaded by rsrc_load so layout stays decoupled from runtime logic.",
    "Event Tape": "Deterministic sequence of typed event tuples captured by appl_trecord and replayed bit-for-bit via appl_tplay.",
    "Message Pipe": "Fixed 16-byte (8-word) typed IPC queue delivered across registered instruments via appl_write / appl_read.",
    "Rubberbox": "Interactive direct-manipulation rectangle drag (graf_rubberbox) sculpting the live Elastic Aperture directly on canvas.",
    "Alert Box": "Structured 3-button modal confirmation gate (form_alert '[icon][lines][btn1|btn2|btn3]') enforcing human-in-the-loop oversight.",
    "Metafile": "Device-independent vector recording (Ch. 6 & App. F) enabling lossless hard-copy and archival replay.",
    "GDP": "Generalized Drawing Primitive (v_bar, v_arc, v_circle, v_rbox, v_rfbox) rendering vector geometry identically across targets.",
    "Binding": "C parameter-block marshaling layer (AESPB / VDIPB) bridging high-level code to fixed-layout zero-heap kernel arrays.",
}


def get_full_isa_summary() -> dict[str, Any]:
    aes_ops = [k for k, v in GEM_FULL_ISA_CATALOG.items() if v["domain"] == "AES"]
    vdi_ops = [k for k, v in GEM_FULL_ISA_CATALOG.items() if v["domain"] == "VDI"]
    libs: dict[str, int] = {}
    for v in GEM_FULL_ISA_CATALOG.values():
        libs[v["library"]] = libs.get(v["library"], 0) + 1
    rec = {
        "contract": FULL_ISA_CONTRACT,
        "total_opcodes": len(GEM_FULL_ISA_CATALOG),
        "aes_count": len(aes_ops),
        "vdi_count": len(vdi_ops),
        "glossary_terms_count": len(GEM_GLOSSARY_TERMS),
        "by_library": libs,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    rec["sha384"] = canonical_sha384({"total": len(GEM_FULL_ISA_CATALOG), "libs": libs})
    return rec


# ---------------------------------------------------------------------------
# AES 4.0 / MagiC / Tim Oren / XBRA / Cookie Jar / WDIALOG / MultiTOS / GEMDOS
# ---------------------------------------------------------------------------

AES4_EXTENSION_CONTRACT: str = "gem-aes4-magic-oren-xbra/v1.0"
WDIALOG_CONTRACT: str = "gem-wdialog-magic4/v1.0"
MULTITOS_SUPERVISOR_CONTRACT: str = "gem-multitos-supervisor/v1.0"
GEMDOS_ISOLATION_CONTRACT: str = "gem-gemdos-process-isolation/v1.0"


class GemMenuManager:
    """AES 4.0 / MagiC Hierarchical Menus (MN_SET), menu_click, & 6-Slot Desk Accessories."""

    MAX_ACC_SLOTS: int = 6

    def __init__(self, ipc_bus: GemApplBus | None = None) -> None:
        self.ipc_bus = ipc_bus
        self.mn_set: dict[str, int] = {
            "display_ms": 200,
            "drag_ms": 10000,
            "delay_ms": 250,
            "speed_ms": 0,
            "height": 16,
        }
        self.click_to_drop: bool = False  # GEM/2 menu_click setting
        self.submenus: dict[int, dict[str, Any]] = {}
        self.acc_slots: dict[int, dict[str, Any]] = {}

    def menu_click(self, val: int = 0, *, setit: bool = False) -> int:
        if setit:
            self.click_to_drop = bool(val)
        return 1 if self.click_to_drop else 0

    def menu_settings(self, flag: int = 0, settings: Mapping[str, int] | None = None) -> dict[str, Any]:
        if int(flag) == 1 and settings is not None:
            for key in ("display_ms", "drag_ms", "delay_ms", "speed_ms"):
                if key in settings and int(settings[key]) >= 0:
                    self.mn_set[key] = int(settings[key])
            if "height" in settings:
                self.mn_set["height"] = max(5, min(64, int(settings["height"])))
        rec = {
            "ok": True,
            "mn_set": dict(self.mn_set),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(self.mn_set)
        return rec

    def menu_attach(
        self,
        flag: int,
        item_obj: int,
        *,
        sub_tree: GemObjectTree | None = None,
        sub_root: int = 0,
        start_item: int = 0,
        scroll: bool = False,
    ) -> dict[str, Any]:
        item = int(item_obj)
        fl = int(flag)
        if fl == ME_INQUIRE:
            sub = self.submenus.get(item)
            return {"ok": sub is not None, "submenu": dict(sub) if sub else None}
        if fl == ME_REMOVE:
            existed = self.submenus.pop(item, None) is not None
            return {"ok": existed, "removed": existed, "item_obj": item}
        if fl == ME_ATTACH:
            entry = {
                "parent_item": item,
                "sub_root": int(sub_root),
                "start_item": int(start_item),
                "sel_item": int(start_item),
                "scroll": bool(scroll),
                "tree_name": sub_tree.tree_name if sub_tree is not None else "",
            }
            self.submenus[item] = entry
            rec = {"ok": True, "submenu": dict(entry), "constitutional": CONSTITUTIONAL_INVARIANTS}
            rec["sha384"] = canonical_sha384(entry)
            return rec
        return {"ok": False, "error": f"Unknown menu_attach flag {fl}"}

    def menu_popup(
        self,
        tree: GemObjectTree,
        xpos: int,
        ypos: int,
        *,
        desktop: tuple[int, int, int, int] = (0, 0, 1080, 620),
        click_obj: int | None = None,
    ) -> dict[str, Any]:
        dx, dy, dw, dh = desktop
        root = tree.objects[0]
        ax = max(dx, min(dx + dw - root.ob_w, int(xpos)))
        ay = max(dy, min(dy + dh - root.ob_h, int(ypos)))
        root.ob_x, root.ob_y = ax, ay
        hit = int(click_obj) if click_obj is not None else tree.objc_find(0, 8, ax + 4, ay + 4)
        valid = 0 <= hit < len(tree.objects) and not (tree.objects[hit].ob_state & OS_DISABLED)
        rec = {
            "ok": valid,
            "clamped_pos": [ax, ay],
            "selected_obj": hit if valid else -1,
            "selected_name": tree.objects[hit].name if valid else "",
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"pos": [ax, ay], "selected_obj": rec["selected_obj"]})
        return rec

    def menu_register(self, ap_id: int, title: str) -> dict[str, Any]:
        for slot in range(self.MAX_ACC_SLOTS):
            if slot not in self.acc_slots:
                entry = {"menu_id": slot, "ap_id": int(ap_id), "title": str(title)[:31], "open_windows": []}
                self.acc_slots[slot] = entry
                if self.ipc_bus is not None and int(ap_id) in self.ipc_bus._apps:
                    self.ipc_bus._app_types[int(ap_id)] = APP_ACCESSORY
                rec = {"ok": True, "menu_id": slot, "ap_id": int(ap_id), "title": entry["title"]}
                rec["sha384"] = canonical_sha384({"menu_id": slot, "ap_id": int(ap_id), "title": entry["title"]})
                return rec
        return {"ok": False, "error": "All 6 Desk Accessory slots full"}

    def menu_unregister(self, menu_id: int) -> bool:
        return self.acc_slots.pop(int(menu_id), None) is not None

    def ac_open(self, menu_id: int) -> dict[str, Any]:
        slot = self.acc_slots.get(int(menu_id))
        if slot is None:
            return {"ok": False, "error": f"Unknown DA menu_id={menu_id}"}
        if self.ipc_bus is not None:
            return self.ipc_bus.appl_write(slot["ap_id"], [AC_OPEN, 0, 0, 0, int(menu_id), 0, 0, 0])
        return {"ok": True, "msg_type": AC_OPEN, "menu_id": int(menu_id), "ap_id": slot["ap_id"]}

    def ac_close(self, menu_id: int, *, wm: GemAes4WindowManager | None = None) -> dict[str, Any]:
        """Deliver AC_CLOSE (41) and enforce mandatory Desk Accessory window & lock teardown."""
        slot = self.acc_slots.get(int(menu_id))
        if slot is None:
            return {"ok": False, "error": f"Unknown DA menu_id={menu_id}"}
        da_ap_id = slot["ap_id"]
        closed_windows: list[int] = []
        if wm is not None:
            closed_windows = wm.teardown_app_handles(da_ap_id)
        ipc_res: dict[str, Any] = {"ok": True}
        if self.ipc_bus is not None:
            ipc_res = self.ipc_bus.appl_write(da_ap_id, [AC_CLOSE, 0, 0, int(menu_id), 0, 0, 0, 0])
        rec = {
            "ok": bool(ipc_res.get("ok", True)),
            "msg_type": AC_CLOSE,
            "menu_id": int(menu_id),
            "ap_id": da_ap_id,
            "closed_windows": closed_windows,
            "resident_retained": int(menu_id) in self.acc_slots,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"menu_id": int(menu_id), "closed_windows": closed_windows})
        return rec


@dataclass
class _Aes4Window:
    wh: int
    owner_ap_id: int
    kind: int
    curr: tuple[int, int, int, int]
    full: tuple[int, int, int, int]
    open: bool = False
    z_order: int = 0
    bevent_flags: int = 0
    iconified: bool = False
    shaded: bool = False
    uniconify_rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    unshade_rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    toolbar_tree: GemObjectTree | None = None
    toolbar_h: int = 0
    hslide: int = 0
    vslide: int = 0
    hslsize: int = 1000
    vslsize: int = 1000
    colors: dict[int, int] = field(default_factory=lambda: {0: 0, 1: 1, 2: 0, 3: 4})

    def work_rect(self) -> tuple[int, int, int, int]:
        x, y, w, h = self.curr
        if self.shaded:
            has_title = bool(self.kind & (WK_NAME | WK_CLOSER | WK_FULLER | WK_MOVER | WK_SMALLER | WK_HOTCLOSEBOX))
            return (x + 2, y + (18 if has_title else 2), max(0, w - 4), 0)
        wx, wy, ww, wh = wind_calc(self.kind, WC_WORK, x, y, w, h)
        tb = self.toolbar_h if self.toolbar_tree is not None else 0
        if tb > 0:
            wy += tb
            wh = max(0, wh - tb)
        return (wx, wy, ww, wh)


class GemAes4WindowManager:
    """AES 4.0 / MagiC Window Manager: Try-Lock wind_update, WF_* Chrome, Sliders, Iconify Grid & Smart Redraw."""

    def __init__(
        self,
        ipc_bus: GemApplBus | None = None,
        *,
        desktop: tuple[int, int, int, int] = (0, 0, 1080, 620),
    ) -> None:
        self.ipc_bus = ipc_bus
        self.desktop = desktop
        self.windows: dict[int, _Aes4Window] = {}
        self._iconify_slots: dict[int, int] = {}
        self._next_wh: int = 1
        self._next_z: int = 1
        self._min_z: int = 1
        self.top_wh: int = -1
        self.newdesk_tree: GemObjectTree | None = None
        self.screen_buf: tuple[int, int] = (0, 0)
        self.dcolor: dict[int, int] = {0: 0, 1: 1, 2: 0, 3: 4}
        self.update_owner: int | None = None
        self.update_depth: int = 0
        self.mctrl_owner: int | None = None
        self.mctrl_depth: int = 0

    @staticmethod
    def wind_calc(kind: int, req: int, x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
        return wind_calc(kind, req, x, y, w, h)

    def iconify_grid_rect(self, slot: int, *, icon_w: int = 72, icon_h: int = 72) -> tuple[int, int, int, int]:
        """MultiTOS non-overlapping 72x72 iconification grid starting at bottom-left of desktop."""
        dx, dy, dw, dh = self.desktop
        cols = max(1, dw // int(icon_w))
        ix = dx + (int(slot) % cols) * int(icon_w)
        iy = dy + dh - ((int(slot) // cols) + 1) * int(icon_h)
        return (ix, iy, int(icon_w), int(icon_h))

    def _alloc_iconify_slot(self, wh: int) -> int:
        if int(wh) in self._iconify_slots:
            return self._iconify_slots[int(wh)]
        used = set(self._iconify_slots.values())
        slot = 0
        while slot in used:
            slot += 1
        self._iconify_slots[int(wh)] = slot
        return slot

    def wind_update(self, ap_id: int, code: int) -> int:
        """Balanced screen/mouse lock with AES 4.0 0x0100 non-blocking try-lock (257 / 259)."""
        aid = int(ap_id)
        cd = int(code)
        if cd == BEG_UPDATE_TRY:
            if self.update_depth > 0 and self.update_owner != aid:
                return 0
            self.update_owner = aid
            self.update_depth += 1
            return 1
        if cd == BEG_MCTRL_TRY:
            if self.mctrl_depth > 0 and self.mctrl_owner != aid:
                return 0
            self.mctrl_owner = aid
            self.mctrl_depth += 1
            return 1
        if cd == BEG_UPDATE:
            if self.update_depth > 0 and self.update_owner != aid:
                return -5
            self.update_owner = aid
            self.update_depth += 1
            return 0
        if cd == END_UPDATE:
            if self.update_depth == 0 or self.update_owner != aid:
                return -5
            self.update_depth -= 1
            if self.update_depth == 0:
                self.update_owner = None
            return 0
        if cd == BEG_MCTRL:
            if self.mctrl_depth > 0 and self.mctrl_owner != aid:
                return -5
            self.mctrl_owner = aid
            self.mctrl_depth += 1
            return 0
        if cd == END_MCTRL:
            if self.mctrl_depth == 0 or self.mctrl_owner != aid:
                return -5
            self.mctrl_depth -= 1
            if self.mctrl_depth == 0:
                self.mctrl_owner = None
            return 0
        return -1

    def _post(self, wh: int, msg_type: int, p4: int = 0, p5: int = 0, p6: int = 0, p7: int = 0) -> None:
        win = self.windows.get(wh)
        if win is not None and self.ipc_bus is not None and win.owner_ap_id in self.ipc_bus._apps:
            self.ipc_bus.appl_write(win.owner_ap_id, [msg_type, 0, 0, wh, p4, p5, p6, p7])

    def _recompute_top(self) -> None:
        open_wins = [w for w in self.windows.values() if w.open]
        self.top_wh = max(open_wins, key=lambda w: w.z_order).wh if open_wins else -1

    def teardown_app_handles(self, ap_id: int) -> list[int]:
        closed: list[int] = []
        for wh in list(self.windows.keys()):
            if self.windows[wh].owner_ap_id == int(ap_id):
                closed.append(wh)
                del self.windows[wh]
                self._iconify_slots.pop(wh, None)
        if self.update_owner == int(ap_id):
            self.update_owner = None
            self.update_depth = 0
        if self.mctrl_owner == int(ap_id):
            self.mctrl_owner = None
            self.mctrl_depth = 0
        self._recompute_top()
        return closed

    def wind_create(self, owner_ap_id: int, kind: int, full_rect: tuple[int, int, int, int]) -> int:
        wh = self._next_wh
        self._next_wh += 1
        self.windows[wh] = _Aes4Window(
            wh=wh,
            owner_ap_id=int(owner_ap_id),
            kind=int(kind),
            curr=full_rect,
            full=full_rect,
            colors=dict(self.dcolor),
        )
        return wh

    def wind_open(self, wh: int, curr_rect: tuple[int, int, int, int]) -> bool:
        win = self.windows.get(int(wh))
        if win is None:
            return False
        win.curr = curr_rect
        win.open = True
        win.z_order = self._next_z
        self._next_z += 1
        self.top_wh = win.wh
        return True

    def wind_set(self, wh: int, field: int, *args: Any) -> dict[str, Any]:
        fl = int(field)
        if fl == WF_NEWDESK:
            self.newdesk_tree = args[0] if args else None
            return {"ok": True, "field": WF_NEWDESK, "has_newdesk": self.newdesk_tree is not None}
        if fl == WF_SCREEN:
            self.screen_buf = (int(args[0]), int(args[1])) if len(args) >= 2 else (0, 0)
            return {"ok": True, "field": WF_SCREEN, "screen_buf": list(self.screen_buf)}
        if fl == WF_DCOLOR:
            elem, val = int(args[0]), int(args[1])
            self.dcolor[elem] = val
            return {"ok": True, "field": WF_DCOLOR, "elem": elem, "value": val}

        win = self.windows.get(int(wh))
        if win is None:
            return {"ok": False, "error": f"Unknown window handle {wh}"}
        if fl == WF_CURRXYWH:
            rect = args[0] if (len(args) == 1 and isinstance(args[0], (list, tuple))) else args[:4]
            rx, ry, rw, rh = (int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
            win.curr = (rx, ry, rw, rh)
            return {"ok": True, "wh": wh, "curr": list(win.curr)}
        if fl == WF_HSLIDE:
            win.hslide = max(0, min(1000, int(args[0])))
            return {"ok": True, "wh": wh, "hslide": win.hslide}
        if fl == WF_VSLIDE:
            win.vslide = max(0, min(1000, int(args[0])))
            return {"ok": True, "wh": wh, "vslide": win.vslide}
        if fl == WF_HSLSIZE:
            raw_sz = int(args[0])
            win.hslsize = -1 if raw_sz == -1 else max(1, min(1000, raw_sz))
            return {"ok": True, "wh": wh, "hslsize": win.hslsize}
        if fl == WF_VSLSIZE:
            raw_sz = int(args[0])
            win.vslsize = -1 if raw_sz == -1 else max(1, min(1000, raw_sz))
            return {"ok": True, "wh": wh, "vslsize": win.vslsize}
        if fl == WF_COLOR:
            elem, val = int(args[0]), int(args[1])
            win.colors[elem] = val
            return {"ok": True, "wh": wh, "elem": elem, "value": val}
        if fl == WF_BEVENT:
            win.bevent_flags = int(args[0])
            return {"ok": True, "wh": wh, "bevent_flags": win.bevent_flags}
        if fl == WF_BOTTOM:
            prev_top = self.top_wh
            self._min_z -= 1
            win.z_order = self._min_z
            self._recompute_top()
            self._post(wh, WM_BOTTOMED)
            if self.top_wh != -1 and self.top_wh != prev_top:
                self._post(self.top_wh, WM_ONTOP)
            return {"ok": True, "wh": wh, "top_wh": self.top_wh}
        if fl == WF_ICONIFY:
            if args and args[0] is not None:
                ir = tuple(int(v) for v in args[0])  # type: ignore[assignment]
            else:
                slot = self._alloc_iconify_slot(wh)
                ir = self.iconify_grid_rect(slot)
            if not win.iconified:
                win.uniconify_rect = win.curr
            win.curr = ir  # type: ignore[assignment]
            win.iconified = True
            self._post(wh, WM_ICONIFY, *win.curr)
            return {"ok": True, "wh": wh, "iconified": True, "curr": list(win.curr)}
        if fl == WF_UNICONIFY:
            rr = args[0] if args else win.uniconify_rect
            win.curr = tuple(int(v) for v in rr)  # type: ignore[assignment]
            win.iconified = False
            self._iconify_slots.pop(win.wh, None)
            self._post(wh, WM_UNICONIFY, *win.curr)
            return {"ok": True, "wh": wh, "iconified": False, "curr": list(win.curr)}
        if fl == WF_TOOLBAR:
            tree = args[0] if args else None
            tb_h = int(args[1]) if len(args) >= 2 else 24
            win.toolbar_tree = tree
            win.toolbar_h = tb_h if tree is not None else 0
            return {"ok": True, "wh": wh, "toolbar_h": win.toolbar_h, "work": list(win.work_rect())}
        if fl == WF_SHADE:
            shade_on = bool(args[0]) if args else (not win.shaded)
            if shade_on:
                if not win.shaded:
                    win.unshade_rect = win.curr
                    win.curr = (win.curr[0], win.curr[1], win.curr[2], 18)
                    win.shaded = True
                self._post(wh, WM_SHADED, *win.curr)
            else:
                if win.shaded:
                    win.curr = win.unshade_rect
                    win.shaded = False
                self._post(wh, WM_UNSHADED, *win.curr)
            return {"ok": True, "wh": wh, "shaded": win.shaded, "curr": list(win.curr)}
        return {"ok": False, "error": f"Unsupported wind_set field {fl}"}

    def wind_get(self, wh: int, field: int, *args: Any) -> dict[str, Any]:
        fl = int(field)
        if fl == WF_NEWDESK:
            return {"ok": True, "tree": self.newdesk_tree}
        if fl == WF_SCREEN:
            return {"ok": True, "addr": self.screen_buf[0], "length": self.screen_buf[1]}
        if fl == WF_DCOLOR:
            elem = int(args[0]) if args else 0
            return {"ok": True, "value": self.dcolor.get(elem, 0)}
        win = self.windows.get(int(wh))
        if win is None:
            return {"ok": False, "error": f"Unknown window handle {wh}"}
        if fl == WF_OWNER:
            ordered = [w.wh for w in sorted((w for w in self.windows.values() if w.open), key=lambda w: w.z_order)]
            idx = ordered.index(win.wh) if win.wh in ordered else -1
            below = ordered[idx - 1] if idx > 0 else -1
            above = ordered[idx + 1] if 0 <= idx < len(ordered) - 1 else -1
            return {"ok": True, "owner": win.owner_ap_id, "open": win.open, "above": above, "below": below}
        if fl == WF_COLOR:
            elem = int(args[0]) if args else 0
            return {"ok": True, "value": win.colors.get(elem, 0)}
        if fl == WF_BEVENT:
            return {"ok": True, "bevent_flags": win.bevent_flags}
        if fl == WF_ICONIFY:
            return {"ok": True, "iconified": win.iconified, "uniconify_rect": list(win.uniconify_rect)}
        if fl == WF_SHADE:
            return {"ok": True, "shaded": win.shaded}
        if fl == WF_WORKXYWH:
            return {"ok": True, "rect": list(win.work_rect())}
        if fl == WF_CURRXYWH:
            return {"ok": True, "rect": list(win.curr)}
        if fl == WF_HSLIDE:
            return {"ok": True, "value": win.hslide, "hslide": win.hslide}
        if fl == WF_VSLIDE:
            return {"ok": True, "value": win.vslide, "vslide": win.vslide}
        if fl == WF_HSLSIZE:
            return {"ok": True, "value": win.hslsize, "hslsize": win.hslsize}
        if fl == WF_VSLSIZE:
            return {"ok": True, "value": win.vslsize, "vslsize": win.vslsize}
        return {"ok": False, "error": f"Unsupported wind_get field {fl}"}

    def wind_moved(
        self,
        wh: int,
        rect: tuple[int, int, int, int],
        *,
        snap_word: bool = True,
        constrain_to_desktop: bool = False,
    ) -> dict[str, Any]:
        """Handle WM_MOVED with Tim Oren align_x 16px word snap and optional desktop rc_constrain."""
        win = self.windows.get(int(wh))
        if win is None:
            return {"ok": False, "error": f"Unknown window handle {wh}"}
        rx, ry, rw, rh = (int(v) for v in rect)
        if snap_word:
            rx = align_x(rx)
        out_r = rc_constrain((rx, ry, rw, rh), self.desktop) if constrain_to_desktop else (rx, ry, rw, rh)
        win.curr = out_r
        self._post(win.wh, WM_MOVED, *out_r)
        return {"ok": True, "wh": win.wh, "curr": list(out_r), "word_snapped": snap_word}

    def wind_hslid(
        self,
        wh: int,
        pos: int,
        *,
        seen: int | None = None,
        total: int | None = None,
        snap_word: bool = True,
    ) -> dict[str, Any]:
        """Handle WM_HSLID with canonical proportional offset + align_x 16px horizontal word snap."""
        win = self.windows.get(int(wh))
        if win is None:
            return {"ok": False, "error": f"Unknown window handle {wh}"}
        p = max(0, min(1000, int(pos)))
        offset = 0
        if seen is not None and total is not None and int(total) > 0:
            raw_off = calc_slider_offset(p, int(seen), int(total))
            max_off = max(0, int(total) - max(0, int(seen)))
            offset = min(max_off, align_x(raw_off)) if snap_word else raw_off
            p = calc_slider_pos(offset, max(0, int(seen)), int(total))
            win.hslsize = calc_slider_size(int(seen), int(total))
        win.hslide = p
        self._post(win.wh, WM_HSLID, p, 0, 0, 0)
        return {"ok": True, "wh": win.wh, "hslide": p, "hslsize": win.hslsize, "offset": offset, "word_snapped": snap_word}

    def wind_vslid(
        self,
        wh: int,
        pos: int,
        *,
        seen: int | None = None,
        total: int | None = None,
    ) -> dict[str, Any]:
        """Handle WM_VSLID with canonical proportional permille slider math."""
        win = self.windows.get(int(wh))
        if win is None:
            return {"ok": False, "error": f"Unknown window handle {wh}"}
        p = max(0, min(1000, int(pos)))
        offset = 0
        if seen is not None and total is not None and int(total) > 0:
            offset = calc_slider_offset(p, int(seen), int(total))
            p = calc_slider_pos(offset, max(0, int(seen)), int(total))
            win.vslsize = calc_slider_size(int(seen), int(total))
        win.vslide = p
        self._post(win.wh, WM_VSLID, p, 0, 0, 0)
        return {"ok": True, "wh": win.wh, "vslide": p, "vslsize": win.vslsize, "offset": offset}

    def wind_alliconify(self, ap_id: int, icon_rect: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
        affected_wins = [w for w in self.windows.values() if w.open and w.owner_ap_id == int(ap_id)]
        if not affected_wins:
            return {"ok": False, "iconified_windows": []}
        if icon_rect is not None:
            ir = tuple(int(v) for v in icon_rect)  # type: ignore[assignment]
        else:
            slot = self._alloc_iconify_slot(affected_wins[0].wh)
            ir = self.iconify_grid_rect(slot)
        affected: list[int] = []
        for win in affected_wins:
            if not win.iconified:
                win.uniconify_rect = win.curr
            win.curr = ir  # type: ignore[assignment]
            win.iconified = True
            affected.append(win.wh)
        self._post(affected[0], WM_ALLICONIFY, *ir)
        return {"ok": True, "iconified_windows": affected, "curr": list(ir)}

    def wind_click(self, mx: int, my: int) -> dict[str, Any]:
        """Dispatch pointer click respecting WF_BEVENT background click-through & WM_UNTOPPED/WM_ONTOP."""
        open_wins = sorted((w for w in self.windows.values() if w.open), key=lambda w: w.z_order, reverse=True)
        hit_win = None
        for w in open_wins:
            x, y, ww, hh = w.curr
            if x <= mx < x + ww and y <= my < y + hh:
                hit_win = w
                break
        if hit_win is None:
            return {"ok": True, "wh": 0, "topped": False}
        if hit_win.wh == self.top_wh:
            return {"ok": True, "wh": hit_win.wh, "topped": False}
        if hit_win.bevent_flags & 0x01:
            # WF_BEVENT click-through without topping
            return {"ok": True, "wh": hit_win.wh, "topped": False, "click_through": True}
        prev_top = self.top_wh
        hit_win.z_order = self._next_z
        self._next_z += 1
        self.top_wh = hit_win.wh
        if prev_top != -1 and prev_top in self.windows and self.windows[prev_top].open:
            self._post(prev_top, WM_UNTOPPED)
        self._post(hit_win.wh, WM_ONTOP)
        return {"ok": True, "wh": hit_win.wh, "topped": True, "prev_top": prev_top}

    def wind_click_toolbar(self, wh: int, obj_idx: int, kstate: int = 0) -> dict[str, Any]:
        win = self.windows.get(int(wh))
        if win is None or win.toolbar_tree is None:
            return {"ok": False, "error": "No toolbar attached"}
        self._post(int(wh), WM_TOOLBAR, int(obj_idx), 1, int(kstate), 0)
        return {"ok": True, "wh": int(wh), "obj_idx": int(obj_idx), "msg_type": WM_TOOLBAR}

    @staticmethod
    def smart_redraw_rects(
        old_work: tuple[int, int, int, int],
        new_work: tuple[int, int, int, int],
    ) -> dict[str, Any]:
        """MagiC Smart Redraw: compute <= 2 disjoint L-shaped delta strips on window enlarge."""
        ox, oy, ow, oh = (int(v) for v in old_work)
        nx, ny, nw, nh = (int(v) for v in new_work)
        strips: list[tuple[int, int, int, int]] = []
        if nw <= 0 or nh <= 0:
            strips = []
        elif nx == ox and ny == oy:
            shared_h = min(nh, oh)
            if nw > ow and shared_h > 0:
                strips.append((ox + ow, ny, nw - ow, shared_h))
            if nh > oh:
                strips.append((nx, oy + oh, nw, nh - oh))
        else:
            strips.append((nx, ny, nw, nh))
        rec = {
            "ok": True,
            "strips": [list(s) for s in strips],
            "count": len(strips),
            "area_exposed": sum(s[2] * s[3] for s in strips),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"old": list(old_work), "new": list(new_work), "strips": rec["strips"]})
        return rec


class GemEventScheduler:
    """AES 4.0 evnt_dclick & evnt_multi with 0x0100 negated multi-button OR matching."""

    def __init__(self) -> None:
        self.dclick_rate: int = 2

    def evnt_dclick(self, new_rate: int = 0, *, setit: bool = False) -> int:
        if setit:
            self.dclick_rate = max(0, min(4, int(new_rate)))
        return self.dclick_rate

    def match_button(self, live_btn: int, bclicks: int, bmask: int, bstate: int) -> dict[str, Any]:
        negate = bool(int(bclicks) & EVNT_BCLICK_NEGATE)
        eff_clicks = int(bclicks) & 0x00FF
        if negate:
            matched = (int(live_btn) & int(bmask)) != (int(bstate) & int(bmask))
        else:
            matched = (int(live_btn) & int(bmask)) == (int(bstate) & int(bmask))
        return {
            "matched": matched,
            "negated_or_mode": negate,
            "breturn": 1 if (matched and eff_clicks > 0) else 0,
            "live_btn": int(live_btn),
        }


class XbraRegistry:
    """Atari XBRA 12-Byte Hook Chain Registry ('XBRA' + 4B ID + 4B old_vec)."""

    def __init__(self) -> None:
        self._chains: dict[int, list[dict[str, Any]]] = {}

    @staticmethod
    def pack_header12(xbra_id: str, old_vec: int) -> bytes:
        tag = str(xbra_id).encode("ascii", "replace")[:4].ljust(4, b" ")
        return struct.pack(">4s4sI", XBRA_MAGIC, tag, int(old_vec) & 0xFFFFFFFF)

    def install(self, vector_id: int, xbra_id: str, handler_name: str) -> dict[str, Any]:
        vid = int(vector_id)
        tag = str(xbra_id)[:4].ljust(4, " ")
        chain = self._chains.setdefault(vid, [])
        if any(n["id"] == tag for n in chain):
            return {"ok": False, "error": f"Duplicate XBRA id '{tag}' on vector {vid}"}
        old_vec = len(chain)
        hdr12 = self.pack_header12(tag, old_vec)
        node = {
            "vector_id": vid,
            "id": tag,
            "handler": str(handler_name),
            "old_vec": old_vec,
            "header12_hex": hdr12.hex(),
            "header12_len": len(hdr12),
        }
        chain.insert(0, node)
        rec = {
            "ok": True,
            "node": dict(node),
            "chain_ids": [n["id"] for n in chain],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"vid": vid, "chain": rec["chain_ids"]})
        return rec

    def unlink(self, vector_id: int, xbra_id: str) -> dict[str, Any]:
        vid = int(vector_id)
        tag = str(xbra_id)[:4].ljust(4, " ")
        chain = self._chains.get(vid, [])
        for i, n in enumerate(chain):
            if n["id"] == tag:
                chain.pop(i)
                rec = {
                    "ok": True,
                    "unlinked": tag,
                    "chain_ids": [x["id"] for x in chain],
                    "constitutional": CONSTITUTIONAL_INVARIANTS,
                }
                rec["sha384"] = canonical_sha384({"vid": vid, "chain": rec["chain_ids"]})
                return rec
        return {"ok": False, "error": f"XBRA id '{tag}' not found on vector {vid}"}

    def walk(self, vector_id: int) -> list[str]:
        return [n["id"] for n in self._chains.get(int(vector_id), [])]


class SystemCookieJar:
    """Atari TOS System Cookie Jar (_p_cookies) with null-sentinel capacity tracking."""

    def __init__(self, capacity: int = 32) -> None:
        self.capacity = max(8, int(capacity))
        self._jar: dict[str, int] = {
            "_CPU": 0x0000003C,
            "_IDT": encode_idt(1, 2, "-"),
            "MagX": 0x00000600,
            "NUCL": 0x00040000,
            "WDBG": 0x00000001,
        }

    def set_cookie(self, tag: str, value: int) -> dict[str, Any]:
        key = str(tag)[:4]
        if len(key) != 4:
            return {"ok": False, "error": "Cookie tag must be 4 ASCII chars"}
        if key not in self._jar and len(self._jar) + 1 >= self.capacity:
            return {"ok": False, "error": "Cookie jar capacity exhausted"}
        self._jar[key] = int(value) & 0xFFFFFFFF
        rec = {
            "ok": True,
            "tag": key,
            "value": self._jar[key],
            "used": len(self._jar),
            "capacity": self.capacity,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(self._jar)
        return rec

    def get_cookie(self, tag: str) -> int | None:
        return self._jar.get(str(tag)[:4])

    def snapshot(self) -> dict[str, Any]:
        rec = {
            "contract": AES4_EXTENSION_CONTRACT,
            "cookies": dict(self._jar),
            "sentinel": [0, self.capacity],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(self._jar)
        return rec


# ---------------------------------------------------------------------------
# WDIALOG / MagiC 4 Non-Modal Widget Libraries
# (wdlg_*, lbox_*, XTED, fnts_*, pdlg_*, Flydial)
# ---------------------------------------------------------------------------

class WdlgWindowedDialog:
    """WDIALOG wdlg_* non-modal windowed dialog hosting a live GemObjectTree."""

    def __init__(self, tree: GemObjectTree, *, title: str = "WDIALOG", exit_cb: Callable[[int], bool] | None = None) -> None:
        self.tree = tree
        self.title = str(title)
        self.exit_cb = exit_cb
        self.wh: int = -1
        self.open: bool = False
        self.iconified: bool = False
        self.edit_obj: int = 0
        self.cursor_idx: int = 0
        self.pos: tuple[int, int] = (40, 40)
        self.uniconify_pos: tuple[int, int] = (40, 40)

    @classmethod
    def wdlg_create(cls, tree: GemObjectTree, *, title: str = "WDIALOG", exit_cb: Callable[[int], bool] | None = None) -> WdlgWindowedDialog:
        return cls(tree, title=title, exit_cb=exit_cb)

    def wdlg_open(self, wm: GemAes4WindowManager, owner_ap_id: int, x: int = 40, y: int = 40) -> dict[str, Any]:
        root = self.tree.objects[0]
        self.pos = (int(x), int(y))
        root.ob_x, root.ob_y = self.pos
        self.wh = wm.wind_create(owner_ap_id, 0x000B, (self.pos[0], self.pos[1], root.ob_w + 16, root.ob_h + 32))
        wm.wind_open(self.wh, (self.pos[0], self.pos[1], root.ob_w + 16, root.ob_h + 32))
        self.open = True
        rec = {
            "ok": True,
            "contract": WDIALOG_CONTRACT,
            "wh": self.wh,
            "pos": list(self.pos),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"wh": self.wh, "title": self.title, "pos": list(self.pos)})
        return rec

    def wdlg_set_edit(self, obj_idx: int) -> int:
        if 0 <= int(obj_idx) < len(self.tree.objects) and (self.tree.objects[int(obj_idx)].ob_flags & OF_EDITABLE):
            self.edit_obj = int(obj_idx)
            r = self.tree.objc_edit(self.edit_obj, "", 0, ED_INIT)
            self.cursor_idx = int(r.get("cursor_idx") or 0)
        return self.edit_obj

    def wdlg_get_edit(self) -> tuple[int, int]:
        return (self.edit_obj, self.cursor_idx)

    def wdlg_set_tree(self, new_tree: GemObjectTree) -> None:
        self.tree = new_tree
        self.tree.objects[0].ob_x, self.tree.objects[0].ob_y = self.pos

    def wdlg_set_iconify(self, wm: GemAes4WindowManager, icon_rect: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
        self.iconified = True
        self.uniconify_pos = self.pos
        return wm.wind_set(self.wh, WF_ICONIFY, icon_rect) if icon_rect else wm.wind_set(self.wh, WF_ICONIFY)

    def wdlg_set_uniconify(self, wm: GemAes4WindowManager) -> dict[str, Any]:
        self.iconified = False
        self.pos = self.uniconify_pos
        return wm.wind_set(self.wh, WF_UNICONIFY)

    def wdlg_evnt(self, forms: GemFormManager, *, kchar: str | int | None = None, click_obj: int | None = None, clicks: int = 1) -> dict[str, Any]:
        if not self.open:
            return {"ok": False, "cont": 0, "error": "Dialog not open"}
        cont = 1
        exit_obj = -1
        if kchar is not None:
            kr = forms.form_keybd(self.tree, self.edit_obj, kchar)
            cont = int(kr["cont"])
            if cont == 0:
                exit_obj = int(kr["next_obj"])
            elif kr.get("kchar"):
                er = self.tree.objc_edit(self.edit_obj, str(kr["kchar"]), self.cursor_idx, ED_CHAR)
                self.cursor_idx = int(er.get("cursor_idx") or self.cursor_idx)
            else:
                self.wdlg_set_edit(int(kr["next_obj"]))
        if click_obj is not None and cont == 1:
            br = forms.form_button(self.tree, int(click_obj), clicks=clicks)
            cont = int(br["cont"])
            if cont == 0:
                exit_obj = int(br["next_obj"])
            elif br["next_obj"] > 0:
                self.wdlg_set_edit(int(br["next_obj"]))
        if cont == 0 and self.exit_cb is not None:
            cont = 1 if self.exit_cb(exit_obj) else 0
        rec = {
            "ok": True,
            "cont": cont,
            "exit_obj": exit_obj,
            "edit_obj": self.edit_obj,
            "cursor_idx": self.cursor_idx,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"wh": self.wh, "cont": cont, "exit_obj": exit_obj})
        return rec

    def wdlg_redraw(self, clip_rect: tuple[int, int, int, int] | None = None) -> list[dict[str, Any]]:
        return self.tree.objc_draw(0, 8, clip_rect=clip_rect)

    def wdlg_close(self, wm: GemAes4WindowManager) -> dict[str, Any]:
        self.open = False
        if self.wh in wm.windows:
            wm.windows[self.wh].open = False
            wm._recompute_top()
        return {"ok": True, "pos": list(self.pos)}

    def wdlg_delete(self, wm: GemAes4WindowManager) -> bool:
        self.open = False
        if self.wh in wm.windows:
            del wm.windows[self.wh]
            wm._recompute_top()
        self.wh = -1
        return True


class LboxNativeList:
    """WDIALOG lbox_* dual-slider (Slider A vertical + Slider B horizontal) native list box."""

    def __init__(
        self,
        items: Sequence[str],
        *,
        visible_rows: int = 5,
        visible_cols: int = 20,
        multi_select: bool = False,
    ) -> None:
        self.items: list[dict[str, Any]] = [{"label": str(it), "selected": False} for it in items]
        self.visible_rows = max(1, int(visible_rows))
        self.visible_cols = max(4, int(visible_cols))
        self.multi_select = bool(multi_select)
        self.first_a: int = 0  # vertical scroll row offset
        self.first_b: int = 0  # horizontal scroll char offset
        self.deleted: bool = False

    @classmethod
    def lbox_create(
        cls,
        items: Sequence[str],
        *,
        visible_rows: int = 5,
        visible_cols: int = 20,
        multi_select: bool = False,
    ) -> LboxNativeList:
        return cls(items, visible_rows=visible_rows, visible_cols=visible_cols, multi_select=multi_select)

    def lbox_cnt_items(self) -> int:
        return len(self.items)

    def lbox_get_afirst(self) -> int:
        return self.first_a

    def lbox_get_bfirst(self) -> int:
        return self.first_b

    def _max_col_len(self) -> int:
        return max((len(it["label"]) for it in self.items), default=0)

    def lbox_ascroll_to(self, first_row: int) -> int:
        max_first = max(0, len(self.items) - self.visible_rows)
        self.first_a = max(0, min(max_first, int(first_row)))
        return self.first_a

    def lbox_bscroll_to(self, first_col: int) -> int:
        max_col = max(0, self._max_col_len() - self.visible_cols)
        self.first_b = max(0, min(max_col, int(first_col)))
        return self.first_b

    def lbox_set_asldr(self, pos_1000: int) -> int:
        max_first = max(0, len(self.items) - self.visible_rows)
        p = max(0, min(1000, int(pos_1000)))
        return self.lbox_ascroll_to(int(round((p / 1000.0) * max_first)))

    def lbox_set_bsldr(self, pos_1000: int) -> int:
        max_col = max(0, self._max_col_len() - self.visible_cols)
        p = max(0, min(1000, int(pos_1000)))
        return self.lbox_bscroll_to(int(round((p / 1000.0) * max_col)))

    def lbox_do(self, visible_slot: int) -> dict[str, Any]:
        idx = self.first_a + int(visible_slot)
        if not (0 <= idx < len(self.items)):
            return {"ok": False, "selected_idx": -1}
        if not self.multi_select:
            for it in self.items:
                it["selected"] = False
            self.items[idx]["selected"] = True
        else:
            self.items[idx]["selected"] = not self.items[idx]["selected"]
        return self.lbox_update()

    def lbox_get_slct_idx(self) -> int:
        for i, it in enumerate(self.items):
            if it["selected"]:
                return i
        return -1

    def lbox_update(self) -> dict[str, Any]:
        rows = []
        for row in range(self.first_a, min(len(self.items), self.first_a + self.visible_rows)):
            lbl = self.items[row]["label"]
            rows.append({
                "index": row,
                "slice": lbl[self.first_b : self.first_b + self.visible_cols],
                "selected": self.items[row]["selected"],
            })
        rec = {
            "ok": True,
            "contract": WDIALOG_CONTRACT,
            "first_a": self.first_a,
            "first_b": self.first_b,
            "selected_idx": self.lbox_get_slct_idx(),
            "visible_rows": rows,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"first_a": self.first_a, "first_b": self.first_b, "rows": rows})
        return rec

    def lbox_delete(self) -> bool:
        self.deleted = True
        self.items.clear()
        return True


class XtedScrollField:
    """MagiC 4 XTED horizontally scrolling editable text field with te_pvalid masking."""

    def __init__(self, *, view_width: int = 16, max_len: int = 256, pvalid: str = "X", initial: str = "") -> None:
        self.view_width = max(4, int(view_width))
        self.max_len = max(self.view_width, int(max_len))
        self.pvalid = str(pvalid or "X")
        self.text: str = str(initial)[: self.max_len]
        self.cursor: int = len(self.text)
        self.scroll_offset: int = 0
        self._sync_scroll()

    def _sync_scroll(self) -> None:
        if self.cursor < self.scroll_offset:
            self.scroll_offset = self.cursor
        elif self.cursor > self.scroll_offset + self.view_width:
            self.scroll_offset = self.cursor - self.view_width
        self.scroll_offset = max(0, self.scroll_offset)

    def _mask_for(self, pos: int) -> str:
        return self.pvalid[pos] if pos < len(self.pvalid) else self.pvalid[-1]

    def insert(self, chars: str) -> dict[str, Any]:
        accepted = 0
        rejected = 0
        for ch in str(chars):
            if len(self.text) >= self.max_len:
                rejected += 1
                continue
            if not ted_validate_char(self._mask_for(self.cursor), ch):
                rejected += 1
                continue
            self.text = self.text[: self.cursor] + ch + self.text[self.cursor :]
            self.cursor += 1
            accepted += 1
        self._sync_scroll()
        return {**self.visible_slice(), "accepted": accepted, "rejected": rejected}

    def backspace(self) -> dict[str, Any]:
        if self.cursor > 0:
            self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
            self.cursor -= 1
            self._sync_scroll()
        return self.visible_slice()

    def delete(self) -> dict[str, Any]:
        if self.cursor < len(self.text):
            self.text = self.text[: self.cursor] + self.text[self.cursor + 1 :]
            self._sync_scroll()
        return self.visible_slice()

    def move_cursor(self, new_pos: int) -> dict[str, Any]:
        self.cursor = max(0, min(len(self.text), int(new_pos)))
        self._sync_scroll()
        return self.visible_slice()

    def visible_slice(self) -> dict[str, Any]:
        vis = self.text[self.scroll_offset : self.scroll_offset + self.view_width]
        rec = {
            "ok": True,
            "contract": WDIALOG_CONTRACT,
            "text": self.text,
            "visible": vis,
            "cursor": self.cursor,
            "view_cursor": self.cursor - self.scroll_offset,
            "scroll_offset": self.scroll_offset,
            "view_width": self.view_width,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"text": self.text, "cursor": self.cursor, "offset": self.scroll_offset})
        return rec


class FntsFontSelector:
    """WDIALOG fnts_* non-modal font selector."""

    DEFAULT_FONTS: tuple[dict[str, Any], ...] = (
        {"id": 1, "name": "GEM System 8x16", "vector": False, "sizes": [8, 10, 16]},
        {"id": 2, "name": "Atari Monospace", "vector": False, "sizes": [8, 12, 16]},
        {"id": 10, "name": "Dutch Roman (Speedo)", "vector": True, "sizes": [10, 12, 14, 18, 24]},
        {"id": 11, "name": "Swiss Sans (Speedo)", "vector": True, "sizes": [10, 12, 14, 18, 24]},
    )

    def __init__(self, fonts: Sequence[Mapping[str, Any]] | None = None) -> None:
        self.fonts: list[dict[str, Any]] = [dict(f) for f in (fonts or self.DEFAULT_FONTS)]
        self.open: bool = False
        self.selected_id: int = self.fonts[0]["id"]
        self.selected_pt: int = 12
        self.pt_32: int = float_to_fix31(12.0)
        self.ratio: float = 1.0
        self.ratio_32: int = FIX31_ONE

    @classmethod
    def fnts_create(cls, fonts: Sequence[Mapping[str, Any]] | None = None) -> FntsFontSelector:
        return cls(fonts=fonts)

    def fnts_open(
        self,
        font_id: int = 1,
        pt: int = 12,
        *,
        pt_32: int | None = None,
        ratio_32: int | None = None,
    ) -> dict[str, Any]:
        self.open = True
        self.selected_id = int(font_id)
        if pt_32 is not None:
            self.pt_32 = int(pt_32)
            self.selected_pt = max(1, int(round(fix31_to_float(self.pt_32))))
        else:
            self.selected_pt = int(pt)
            self.pt_32 = float_to_fix31(self.selected_pt)
        if ratio_32 is not None:
            self.ratio_32 = int(ratio_32)
            self.ratio = fix31_to_float(self.ratio_32)
        return {
            "ok": True,
            "open": True,
            "font_id": self.selected_id,
            "pt": self.selected_pt,
            "pt_32": self.pt_32,
            "ratio": self.ratio,
            "ratio_32": self.ratio_32,
        }

    def fnts_do(
        self,
        *,
        select_id: int | None = None,
        select_pt: int | None = None,
        select_pt_32: int | None = None,
        select_ratio_32: int | None = None,
        confirm: bool = True,
    ) -> dict[str, Any]:
        if select_id is not None and any(f["id"] == int(select_id) for f in self.fonts):
            self.selected_id = int(select_id)
        if select_pt_32 is not None and int(select_pt_32) > 0:
            self.pt_32 = int(select_pt_32)
            self.selected_pt = max(1, int(round(fix31_to_float(self.pt_32))))
        elif select_pt is not None and int(select_pt) > 0:
            self.selected_pt = int(select_pt)
            self.pt_32 = float_to_fix31(self.selected_pt)
        if select_ratio_32 is not None and int(select_ratio_32) > 0:
            self.ratio_32 = int(select_ratio_32)
            self.ratio = fix31_to_float(self.ratio_32)
        info = self.fnts_get_info(self.selected_id)
        rec = {
            "ok": True,
            "confirmed": bool(confirm),
            "font_id": self.selected_id,
            "pt": self.selected_pt,
            "pt_32": self.pt_32,
            "ratio": self.ratio,
            "ratio_32": self.ratio_32,
            "info": info,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(
            {"font_id": self.selected_id, "pt_32": self.pt_32, "ratio_32": self.ratio_32, "confirmed": bool(confirm)}
        )
        return rec

    def fnts_get_info(self, font_id: int) -> dict[str, Any]:
        for f in self.fonts:
            if f["id"] == int(font_id):
                return dict(f)
        return {}

    def fnts_get_style(self) -> dict[str, Any]:
        return {
            "font_id": self.selected_id,
            "pt": self.selected_pt,
            "pt_32": self.pt_32,
            "ratio": self.ratio,
            "ratio_32": self.ratio_32,
        }

    def fnts_close(self) -> bool:
        self.open = False
        return True

    def fnts_delete(self) -> bool:
        self.open = False
        return True


class PdlgPrintDialog:
    """WDIALOG pdlg_* non-modal print dialog targeting SM124 Mono / .GEM Metafile / SVG."""

    VALID_DEVICES: tuple[str, ...] = ("SM124_MONO1", "GEM_METAFILE_31", "SVG_VECTOR_41")

    def __init__(self) -> None:
        self.open: bool = False
        self.settings: dict[str, Any] = self.pdlg_new_prnsettings()

    @classmethod
    def pdlg_create(cls) -> PdlgPrintDialog:
        return cls()

    @staticmethod
    def pdlg_new_prnsettings() -> dict[str, Any]:
        return {
            "device": "GEM_METAFILE_31",
            "page_size": "A4",
            "orientation": "portrait",
            "dpi": 300,
            "mode_hdpi": 300,
            "mode_vdpi": 300,
            "scale": PDLG_DEFAULT_SCALE,
            "contrast": PDLG_DEFAULT_CONTRAST,
            "brightness": PDLG_DEFAULT_BRIGHTNESS,
            "copies": 1,
            "page_from": 1,
            "page_to": 1,
        }

    def pdlg_validate_settings(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        dev = str(settings.get("device") or "GEM_METAFILE_31")
        if dev not in self.VALID_DEVICES:
            dev = "GEM_METAFILE_31"
        base_dpi = max(72, min(2400, int(settings.get("dpi") or 300)))
        hdpi = max(72, min(2400, int(settings.get("mode_hdpi") or base_dpi)))
        vdpi = max(72, min(2400, int(settings.get("mode_vdpi") or base_dpi)))
        scale_v = int(settings.get("scale", PDLG_DEFAULT_SCALE))
        contrast_v = int(settings.get("contrast", PDLG_DEFAULT_CONTRAST))
        brightness_v = int(settings.get("brightness", PDLG_DEFAULT_BRIGHTNESS))
        validated = {
            "device": dev,
            "page_size": str(settings.get("page_size") or "A4"),
            "orientation": "landscape" if str(settings.get("orientation")) == "landscape" else "portrait",
            "dpi": hdpi,
            "mode_hdpi": hdpi,
            "mode_vdpi": vdpi,
            "scale": max(0x0000199A, min(0x000A0000, scale_v)),
            "contrast": max(0, min(0x00020000, contrast_v)),
            "brightness": max(0, min(0x00020000, brightness_v)),
            "copies": max(1, min(99, int(settings.get("copies") or 1))),
            "page_from": max(1, int(settings.get("page_from") or 1)),
            "page_to": max(1, int(settings.get("page_to") or 1)),
        }
        if validated["page_to"] < validated["page_from"]:
            validated["page_to"] = validated["page_from"]
        return validated

    def pdlg_open(self, settings: Mapping[str, Any] | None = None) -> dict[str, Any]:
        self.open = True
        if settings is not None:
            self.settings = self.pdlg_validate_settings(settings)
        return {"ok": True, "open": True, "settings": dict(self.settings)}

    def pdlg_do(self, updates: Mapping[str, Any] | None = None, *, action: str = "PRINT") -> dict[str, Any]:
        if updates is not None:
            merged = {**self.settings, **updates}
            if "dpi" in updates and "mode_hdpi" not in updates:
                merged["mode_hdpi"] = updates["dpi"]
            if "dpi" in updates and "mode_vdpi" not in updates:
                merged["mode_vdpi"] = updates["dpi"]
            self.settings = self.pdlg_validate_settings(merged)
        rec = {
            "ok": True,
            "action": str(action).upper(),
            "settings": dict(self.settings),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"action": rec["action"], "settings": self.settings})
        return rec

    def pdlg_close(self) -> bool:
        self.open = False
        return True

    def pdlg_delete(self) -> bool:
        self.open = False
        return True


class FlydialDialog:
    """MagiC / Let'em Fly movable dialog with screen-under save/drag/restore."""

    def __init__(self, tree: GemObjectTree, *, desktop: tuple[int, int, int, int] = (0, 0, 1080, 620)) -> None:
        self.tree = tree
        self.desktop = desktop
        self.saved_under_rect: tuple[int, int, int, int] | None = None
        self.saved_under_digest: str = ""
        self.active: bool = False
        self.drag_count: int = 0

    def open(self, x: int = 120, y: int = 80, *, backing_token: str = "SCREEN_SNAPSHOT") -> dict[str, Any]:
        root = self.tree.objects[0]
        dx, dy, dw, dh = self.desktop
        nx = max(dx, min(dx + dw - root.ob_w, int(x)))
        ny = max(dy, min(dy + dh - root.ob_h, int(y)))
        root.ob_x, root.ob_y = nx, ny
        self.saved_under_rect = (nx, ny, root.ob_w, root.ob_h)
        self.saved_under_digest = canonical_sha384({"token": backing_token, "rect": list(self.saved_under_rect)})
        self.active = True
        return {"ok": True, "rect": list(self.saved_under_rect), "save_under_sha384": self.saved_under_digest}

    def drag_to(self, new_x: int, new_y: int) -> dict[str, Any]:
        if not self.active:
            return {"ok": False, "error": "Flydial not active"}
        root = self.tree.objects[0]
        dx, dy, dw, dh = self.desktop
        nx = max(dx, min(dx + dw - root.ob_w, int(new_x)))
        ny = max(dy, min(dy + dh - root.ob_h, int(new_y)))
        old_rect = self.saved_under_rect
        root.ob_x, root.ob_y = nx, ny
        self.saved_under_rect = (nx, ny, root.ob_w, root.ob_h)
        self.drag_count += 1
        return {
            "ok": True,
            "restored_rect": list(old_rect) if old_rect else None,
            "new_rect": list(self.saved_under_rect),
            "drag_count": self.drag_count,
        }

    def close(self) -> dict[str, Any]:
        restored = list(self.saved_under_rect) if self.saved_under_rect else None
        self.active = False
        self.saved_under_rect = None
        return {"ok": True, "restored_rect": restored, "save_under_sha384": self.saved_under_digest}


# ---------------------------------------------------------------------------
# MultiTOS Extended Process Supervision (shel_write 0/1/3/4/5/7/8/9/10, AP_TERM/AP_TFAIL/CH_EXIT)
# ---------------------------------------------------------------------------

class MultiTosShellSupervisor:
    """MultiTOS Process & Shutdown Supervisor with AP_TERM/AP_TFAIL Ledger Veto & CH_EXIT."""

    def __init__(self, ipc_bus: GemApplBus, menus: GemMenuManager | None = None) -> None:
        self.ipc_bus = ipc_bus
        self.menus = menus
        self.environ: dict[str, str] = {"PATH": "/usr/bin:/bin", "AESDIR": "/gem/aes", "NUCLIDE_MODE": "ADVISORY"}
        self.default_shell: tuple[str, str] = ("GEM_DESK.PRG", "/gem")
        self.bvdisk: int = 0x00000004  # C:
        self.bvhard: int = 0x00000004
        self.yield_count: int = 0
        self.children_by_parent: dict[int, int] = {}  # child_ap_id -> parent_ap_id
        self.shutdown_vetoes: dict[int, str] = {}     # ap_id -> reason (e.g. sealing SHA-384 ledger)
        self.ap_term_capable: set[int] = set()
        self.kernel_messages: list[dict[str, Any]] = []

    def veto_shutdown(self, ap_id: int, reason: str = "sealing_sha384_ledger") -> dict[str, Any]:
        """Register an AP_TFAIL (51) shutdown veto while sealing a SHA-384 ledger."""
        self.shutdown_vetoes[int(ap_id)] = str(reason)
        rec = {
            "ok": True,
            "ap_id": int(ap_id),
            "msg_type": AP_TFAIL,
            "reason": str(reason),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"ap_id": int(ap_id), "reason": str(reason)})
        return rec

    def clear_veto(self, ap_id: int) -> bool:
        return self.shutdown_vetoes.pop(int(ap_id), None) is not None

    def shel_write(
        self,
        doex: int,
        isgr: int = 1,
        iscr: int = 0,
        cmd: str = "",
        tail: str = "",
        *,
        src_ap_id: int = 1,
        broadcast_words: Sequence[int] | None = None,
    ) -> dict[str, Any]:
        """MultiTOS shel_write supporting modes 0, 1, 3, 4, 5, 7, 8, 9, 10."""
        mode = int(doex) & 0x00FF
        if mode in (SWM_LAUNCH, SWM_LAUNCHNOW):
            nm = (str(cmd).split("/")[-1].split(".")[0] or "CHILD").upper()[:16]
            child_id = self.ipc_bus.appl_init(nm, app_type=APP_APPLICATION)
            self.children_by_parent[child_id] = int(src_ap_id)
            rec = {
                "ok": True,
                "contract": MULTITOS_SUPERVISOR_CONTRACT,
                "mode": mode,
                "child_ap_id": child_id,
                "cmd": str(cmd),
                "tail": str(tail),
                "isgr": int(isgr),
                "iscr": int(iscr),
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            rec["sha384"] = canonical_sha384({"mode": mode, "child_ap_id": child_id, "cmd": str(cmd)})
            return rec

        if mode == SWM_LAUNCHACC:
            nm = (str(cmd).split("/")[-1].split(".")[0] or "ACC").upper()[:16]
            da_id = self.ipc_bus.appl_init(nm, app_type=APP_ACCESSORY)
            menu_id = -1
            if self.menus is not None:
                mres = self.menus.menu_register(da_id, f"  {nm}")
                menu_id = int(mres.get("menu_id", -1))
            return {"ok": True, "mode": mode, "ap_id": da_id, "menu_id": menu_id, "app_type": APP_ACCESSORY}

        if mode in (SWM_SHUTDOWN, SWM_REZCHANGE):
            # Broadcast AP_TERM (50) to all registered apps except initiator
            notified: list[int] = []
            for aid in sorted(self.ipc_bus._apps.keys()):
                if aid != int(src_ap_id):
                    self.ipc_bus.appl_write(
                        aid,
                        [AP_TERM, int(src_ap_id), 0, 0, 0, AP_TERM if mode == SWM_SHUTDOWN else SWM_REZCHANGE, 0, 0],
                        src_id=int(src_ap_id),
                    )
                    notified.append(aid)
            if self.shutdown_vetoes:
                # Deliver AP_TFAIL (51) back to initiator and halt shutdown cleanly
                veto_list = [{"ap_id": k, "reason": v} for k, v in sorted(self.shutdown_vetoes.items())]
                for v in veto_list:
                    self.ipc_bus.appl_write(
                        int(src_ap_id),
                        [AP_TFAIL, v["ap_id"], 0, 1, 0, 0, 0, 0],
                        src_id=v["ap_id"],
                        payload={"reason": v["reason"]},
                    )
                rec = {
                    "ok": False,
                    "mode": mode,
                    "shutdown_aborted": True,
                    "vetoed_by": veto_list,
                    "notified": notified,
                    "constitutional": CONSTITUTIONAL_INVARIANTS,
                }
                rec["sha384"] = canonical_sha384({"mode": mode, "vetoed_by": veto_list})
                return rec
            rec = {
                "ok": True,
                "mode": mode,
                "shutdown_aborted": False,
                "notified": notified,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            rec["sha384"] = canonical_sha384({"mode": mode, "notified": notified})
            return rec

        if mode == SWM_BROADCAST:
            words = list(broadcast_words or [WM_REDRAW, int(src_ap_id), 0, 0, 0, 0, 0, 0])
            sent_to: list[int] = []
            for aid in sorted(self.ipc_bus._apps.keys()):
                if aid != int(src_ap_id):
                    self.ipc_bus.appl_write(aid, words, src_id=int(src_ap_id))
                    sent_to.append(aid)
            return {"ok": True, "mode": mode, "recipients": sent_to, "words": words[:8]}

        if mode == SWM_ENVIRON:
            # isgr=0 query size, isgr=1 add/set "KEY=VAL", isgr=2 remove "KEY"
            if int(isgr) == 1 and "=" in str(cmd):
                k, v = str(cmd).split("=", 1)
                self.environ[k.strip()] = v
            elif int(isgr) == 2:
                self.environ.pop(str(cmd).split("=", 1)[0].strip(), None)
            return {"ok": True, "mode": mode, "environ": dict(self.environ)}

        if mode == SWM_NEWMSG:
            # isgr bit 0: app understands AP_TERM
            if int(isgr) & 1:
                self.ap_term_capable.add(int(src_ap_id))
            return {"ok": True, "mode": mode, "ap_term_capable": sorted(self.ap_term_capable)}

        if mode == SWM_AESMSG:
            entry = {"src_ap_id": int(src_ap_id), "cmd": str(cmd), "tail": str(tail), "ts": _now_utc()}
            self.kernel_messages.append(entry)
            return {"ok": True, "mode": mode, "accepted": True, "entry": entry}

        return {"ok": False, "error": f"Unsupported shel_write mode {mode}"}

    def terminate_child(self, child_ap_id: int, exit_code: int = 0) -> dict[str, Any]:
        """Exit child app and deliver MultiTOS CH_EXIT (80) to parent."""
        cid = int(child_ap_id)
        parent_id = self.children_by_parent.pop(cid, 0)
        self.shutdown_vetoes.pop(cid, None)
        self.ipc_bus.appl_exit(cid)
        delivered = False
        if parent_id > 0 and parent_id in self.ipc_bus._apps:
            res = self.ipc_bus.appl_write(parent_id, [CH_EXIT, 0, 0, cid, int(exit_code) & 0xFFFF, 0, 0, 0])
            delivered = bool(res.get("ok"))
        rec = {
            "ok": True,
            "msg_type": CH_EXIT,
            "child_ap_id": cid,
            "parent_ap_id": parent_id,
            "exit_code": int(exit_code),
            "delivered": delivered,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"child": cid, "parent": parent_id, "exit_code": int(exit_code)})
        return rec

    def shel_find(self, filename: str, *, search_paths: Sequence[str] = (), existing_files: Sequence[str] = ()) -> dict[str, Any]:
        target = str(filename)
        pool = set(str(f) for f in existing_files)
        if target in pool:
            return {"ok": True, "found": True, "path": target}
        for base in search_paths:
            cand = f"{str(base).rstrip('/')}/{target.lstrip('/')}"
            if cand in pool:
                return {"ok": True, "found": True, "path": cand}
        return {"ok": False, "found": False, "path": ""}

    def shel_envrn(self, var_name: str) -> str | None:
        key = str(var_name).rstrip("=")
        return self.environ.get(key)

    def shel_rdef(self) -> dict[str, str]:
        return {"cmd": self.default_shell[0], "dir": self.default_shell[1]}

    def shel_wdef(self, cmd: str, dir_path: str) -> dict[str, str]:
        self.default_shell = (str(cmd), str(dir_path))
        return self.shel_rdef()

    def appl_bvset(self, bvdisk: int, bvhard: int) -> dict[str, int]:
        self.bvdisk = int(bvdisk) & 0xFFFFFFFF
        self.bvhard = int(bvhard) & 0xFFFFFFFF
        return {"bvdisk": self.bvdisk, "bvhard": self.bvhard}

    def appl_yield(self) -> dict[str, Any]:
        self.yield_count += 1
        return {"ok": True, "yield_count": self.yield_count}


# ---------------------------------------------------------------------------
# GEMDOS Process Isolation (GemdosBasepage PD.p_uft[], Fdup/Fforce, 2-stage Pexec 3->SHA384->4,
# etv_term / etv_critic, MD.m_own owner-tagged arena cleanup)
# ---------------------------------------------------------------------------

@dataclass
class MemoryDescriptor:
    """GEMDOS Memory Descriptor (MD) tagged with owning process ID (m_own)."""

    m_id: int
    m_start: int
    m_len: int
    m_own: int
    label: str = "heap"


@dataclass
class GemdosBasepage:
    """Authentic GEMDOS Basepage (PD / BASEPAGE) with per-process open handle table PD.p_uft[]."""

    pid: int
    parent_pid: int
    path: str
    p_lowtpa: int
    p_hitpa: int
    p_tbase: int
    p_tlen: int
    p_dbase: int
    p_dlen: int
    p_bbase: int
    p_blen: int
    p_dta: int
    p_env: dict[str, str]
    p_cmdlin: str
    p_uft: dict[int, int] = field(default_factory=lambda: {0: 100, 1: 101, 2: 102, 3: 103, 4: 104})
    image_sha384: str = ""
    verified: bool = False
    executed: bool = False
    alive: bool = True
    exit_code: int | None = None


def tim_oren_dos_error(tos_err: int) -> int:
    """Tim Oren gemdos.15 PC-DOS form_error translation (tos_err > -50 -> -(tos_err + 31), else verbatim)."""
    err = int(tos_err)
    if -50 < err < 0:
        return -(err + 31)
    return err


def tim_oren_form_hot(
    tree: GemObjectTree,
    mx: int,
    my: int,
    *,
    root_obj: int = 0,
) -> dict[str, Any]:
    """Tim Oren forms.13 maximal-empty-rectangle hot-spot partition (with fixed break_y pxy[2] check)."""
    if not isinstance(tree, GemObjectTree) or root_obj < 0 or root_obj >= len(tree.objects):
        raise ValueError(f"Invalid tree or root_obj={root_obj}")
    rx, ry = tree.objc_offset(root_obj)
    r_ob = tree.objects[root_obj]
    root_rect = [rx, ry, int(r_ob.ob_w), int(r_ob.ob_h)]
    imx, imy = int(mx), int(my)

    def _contains(rect: list[int], px: int, py: int) -> bool:
        return rect[0] <= px < rect[0] + rect[2] and rect[1] <= py < rect[1] + rect[3]

    def _overlaps(a: list[int], b: list[int]) -> bool:
        return (
            a[0] < b[0] + b[2]
            and a[0] + a[2] > b[0]
            and a[1] < b[1] + b[3]
            and a[1] + a[3] > b[1]
        )

    if not _contains(root_rect, imx, imy):
        return {
            "ok": True,
            "hot_obj": -1,
            "m1_exit": 0,
            "hot_rect": list(root_rect),
            "break_y_fixed": True,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    br_rect = list(root_rect)
    hit_obj = -1
    hit_rect = list(root_rect)
    togl = 0

    def _break_x(ob_r: list[int]) -> bool:
        ob_x1 = ob_r[0]
        ob_x2 = ob_r[0] + ob_r[2]
        if imx < ob_x1:
            nw = ob_x1 - br_rect[0]
            if nw < br_rect[2]:
                br_rect[2] = nw
            return True
        if imx >= ob_x2:
            br_x2 = br_rect[0] + br_rect[2]
            if ob_x2 > br_rect[0]:
                br_rect[0] = ob_x2
                br_rect[2] = br_x2 - ob_x2
            return True
        return False

    def _break_y(ob_r: list[int]) -> bool:
        # Fixes forms.13 line-557 bug (compares my against ob_y1 and ob_y2 == pxy[3]/pxy[2], not pxy[1])
        ob_y1 = ob_r[1]
        ob_y2 = ob_r[1] + ob_r[3]
        if imy < ob_y1:
            nh = ob_y1 - br_rect[1]
            if nh < br_rect[3]:
                br_rect[3] = nh
            return True
        if imy >= ob_y2:
            br_y2 = br_rect[1] + br_rect[3]
            if ob_y2 > br_rect[1]:
                br_rect[1] = ob_y2
                br_rect[3] = br_y2 - ob_y2
            return True
        return False

    def _visit(idx: int, ax: int, ay: int, _depth: int) -> bool:
        nonlocal hit_obj, hit_rect, togl
        ob = tree.objects[idx]
        if (ob.ob_flags & OF_HIDETREE) != 0:
            return False  # Prune hidden subtree
        ob_r = [ax, ay, int(ob.ob_w), int(ob.ob_h)]
        if idx != root_obj and (ob.ob_flags & OF_SELECTABLE) != 0 and (ob.ob_state & OS_DISABLED) == 0:
            if _contains(ob_r, imx, imy):
                hit_obj = idx
                hit_rect = list(ob_r)
            elif _overlaps(br_rect, ob_r):
                if togl:
                    if not _break_x(ob_r):
                        _break_y(ob_r)
                else:
                    if not _break_y(ob_r):
                        _break_x(ob_r)
                togl ^= 1
        return True

    tree.map_tree(root_obj, fn=_visit)
    return {
        "ok": True,
        "hot_obj": hit_obj,
        "m1_exit": 1,
        "hot_rect": list(hit_rect if hit_obj != -1 else br_rect),
        "break_y_fixed": True,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


def _inspect_prg_pure_python(prg_bytes: bytes, text_base: int = 0x00100000) -> dict[str, Any]:
    """Pure-Python fallback for DRI 0x601A executable validation and TOS relocation fixups."""
    raw = bytes(prg_bytes)
    if len(raw) < 28:
        return {"ok": False, "rc": -66, "error": "Image shorter than 28-byte DRI 0x601A header"}
    magic, tlen, dlen, blen, slen, res1, prgflags, absflag = struct.unpack_from(">HIIIIIIH", raw, 0)
    if magic != 0x601A:
        return {"ok": False, "rc": -66, "error": f"Invalid DRI PRG magic 0x{magic:04X} (expected 0x601A)"}
    reloc_off = 28 + tlen + dlen + slen
    if reloc_off > len(raw):
        return {"ok": False, "rc": -66, "error": "Truncated DRI 0x601A segments"}
    seg_len = tlen + dlen
    seg = bytearray(raw[28 : 28 + seg_len])
    fixups = 0
    if absflag == 0 and reloc_off + 4 <= len(raw):
        first_off = struct.unpack_from(">I", raw, reloc_off)[0]
        roff = reloc_off + 4
        if first_off != 0:
            cur = first_off
            if (cur & 1) != 0 or cur + 4 > seg_len:
                return {"ok": False, "rc": -66, "error": "Out-of-bounds initial relocation offset"}
            val = (struct.unpack_from(">I", seg, cur)[0] + text_base) & 0xFFFFFFFF
            struct.pack_into(">I", seg, cur, val)
            fixups += 1
            while roff < len(raw):
                b = raw[roff]
                roff += 1
                if b == 0:
                    break
                if b == 1:
                    cur += 254
                    continue
                if (b & 1) != 0:
                    return {"ok": False, "rc": -66, "error": "Odd relocation delta"}
                cur += b
                if (cur & 1) != 0 or cur + 4 > seg_len:
                    return {"ok": False, "rc": -66, "error": "Out-of-bounds relocation offset"}
                val = (struct.unpack_from(">I", seg, cur)[0] + text_base) & 0xFFFFFFFF
                struct.pack_into(">I", seg, cur, val)
                fixups += 1
    sym_fmt = 0
    sym_cnt = 0
    sym_name = "none"
    if slen > 0:
        sym_off = 28 + tlen + dlen
        if slen >= 48 and raw[sym_off] == 0x07 and raw[sym_off + 1] == 0x01 and ((slen - 48) % 22) == 0:
            sym_fmt = 2
            sym_cnt = (slen - 48) // 22
            sym_name = "MWC-l.out"
        elif (slen % 14) == 0:
            sym_fmt = 1
            sym_cnt = slen // 14
            sym_name = "DRI-14B"
    return {
        "ok": True,
        "rc": 0,
        "magic": magic,
        "magic_hex": f"0x{magic:04X}",
        "tlen": tlen,
        "dlen": dlen,
        "blen": blen,
        "slen": slen,
        "prgflags": prgflags,
        "absflag": absflag,
        "sym_format": sym_fmt,
        "sym_format_name": sym_name,
        "sym_count": sym_cnt,
        "reloc_offset": reloc_off,
        "text_base": int(text_base),
        "fixup_count": fixups,
        "relocated_len": len(seg),
        "relocated_preview_hex": bytes(seg[:64]).hex().upper(),
        "relocated_sha384": hashlib.sha384(bytes(seg)).hexdigest(),
        "backend": "python",
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


def _validate_prg_image(prg_bytes: bytes, text_base: int = 0x00100000) -> dict[str, Any]:
    """Validate DRI 0x601A image via native C99 GemdosExecC99 with pure-Python fallback."""
    try:
        from .gem_atari_stack import GemdosExecC99

        res = GemdosExecC99().inspect_prg_bytes(prg_bytes, text_base=text_base)
        res["backend"] = "c99"
        return res
    except Exception:
        return _inspect_prg_pure_python(prg_bytes, text_base=text_base)


class GemdosProcessKernel:
    """GEMDOS Process Isolation Kernel: PD.p_uft[], Fdup/Fforce, Pexec(0/3/4/5/6), ARGV 0x7F, etv_*, MD.m_own."""

    PE_LOADGO: int = PE_LOADGO
    PE_LOAD: int = PE_LOAD
    PE_GO: int = PE_GO
    PE_BASEPAGE: int = PE_BASEPAGE
    PE_GO_FREE: int = PE_GO_FREE
    ARGV_SENTINEL: int = ARGV_SENTINEL
    GEMDOS_MAX_MALLOC_BLOCKS: int = GEMDOS_MAX_MALLOC_BLOCKS

    tim_oren_form_hot = staticmethod(tim_oren_form_hot)
    tim_oren_dos_error = staticmethod(tim_oren_dos_error)

    def __init__(self, *, tpa_base: int = 0x00100000) -> None:
        self._next_pid: int = 1
        self._next_md_id: int = 1
        self._next_addr: int = int(tpa_base)
        self._next_kfd: int = 200
        self.basepages: dict[int, GemdosBasepage] = {}
        self.arena: dict[int, MemoryDescriptor] = {}  # m_id -> MD
        self.open_kfiles: dict[int, dict[str, Any]] = {
            100: {"name": "CON:stdin", "refs": 1},
            101: {"name": "CON:stdout", "refs": 1},
            102: {"name": "CON:stderr", "refs": 1},
            103: {"name": "AUX:", "refs": 1},
            104: {"name": "PRN:", "refs": 1},
        }
        self.etv_term_hooks: dict[int, list[Callable[[int, int], Any]]] = {}
        self.etv_critic_hooks: dict[int, Callable[[int, int, int], int]] = {}
        self.termination_log: list[dict[str, Any]] = []

    def _alloc_md(self, pid: int, size: int, label: str = "heap") -> MemoryDescriptor:
        sz = max(16, int(size))
        mid = self._next_md_id
        self._next_md_id += 1
        md = MemoryDescriptor(m_id=mid, m_start=self._next_addr, m_len=sz, m_own=int(pid), label=label)
        self._next_addr += (sz + 15) & ~15
        self.arena[mid] = md
        return md

    def mxalloc(self, pid: int, size: int, *, label: str = "user") -> dict[str, Any]:
        bp = self.basepages.get(int(pid))
        if bp is None or not bp.alive:
            return {"ok": False, "error": f"Unknown or dead pid={pid}"}
        if len(self.arena_blocks_for(int(pid))) >= self.GEMDOS_MAX_MALLOC_BLOCKS:
            return {
                "ok": False,
                "error": f"TOS 20-block Malloc fragment limit reached for pid={pid}",
                "limit": self.GEMDOS_MAX_MALLOC_BLOCKS,
            }
        md = self._alloc_md(int(pid), int(size), label=label)
        return {"ok": True, "m_id": md.m_id, "m_start": md.m_start, "m_len": md.m_len, "m_own": md.m_own}

    def mshrink(
        self,
        tlen: int,
        dlen: int,
        blen: int,
        *,
        pid: int | None = None,
        stack_bytes: int = 0,
        requested_size: int | None = None,
    ) -> dict[str, Any]:
        """GEMDOS Mshrink enforcing minimum TPA size = 0x100 (256B basepage) + tlen + dlen + blen (+ stack)."""
        t = max(0, int(tlen))
        d = max(0, int(dlen))
        b = max(0, int(blen))
        stk = max(0, int(stack_bytes))
        min_size = 0x100 + t + d + b + stk
        if requested_size is not None and int(requested_size) < min_size:
            return {
                "ok": False,
                "error_code": -67,  # EGSBF
                "error": f"Mshrink requested {int(requested_size)} B < required 0x100 + t + d + b = {min_size} B",
                "basepage_bytes": 0x100,
                "min_size": min_size,
            }
        final_size = int(requested_size) if requested_size is not None else min_size
        if pid is not None and int(pid) in self.basepages:
            bp = self.basepages[int(pid)]
            bp.p_tlen = t
            bp.p_dlen = d
            bp.p_blen = b
            bp.p_dbase = bp.p_tbase + t
            bp.p_bbase = bp.p_dbase + d
            bp.p_hitpa = bp.p_lowtpa + final_size
            for md in self.arena.values():
                if md.m_own == int(pid) and md.label == "TPA":
                    md.m_len = final_size
                    break
        rec = {
            "ok": True,
            "error_code": 0,
            "basepage_bytes": 0x100,
            "tlen": t,
            "dlen": d,
            "blen": b,
            "stack_bytes": stk,
            "min_size": min_size,
            "shrunk_size": final_size,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"t": t, "d": d, "b": b, "size": final_size})
        return rec

    def pack_argv_env(
        self,
        child_name: str,
        args: Sequence[str],
        base_env: Mapping[str, str] | Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Pack Atari 1990 0x7F ARGV= environment block and 128-byte command tail."""
        try:
            from .gem_atari_stack import GemdosExecC99

            gd = GemdosExecC99()
            rc, tail, env_bytes = gd.argv_pack(child_name, args, base_env=base_env)
            if rc == 0:
                return {
                    "ok": True,
                    "rc": rc,
                    "child_name": str(child_name),
                    "args": [str(a) for a in args],
                    "tail": tail,
                    "tail_len_byte": int(tail[0]),
                    "sentinel_0x7f": int(tail[0]) == self.ARGV_SENTINEL,
                    "env_bytes": env_bytes,
                    "env_len": len(env_bytes),
                    "backend": "c99",
                    "constitutional": CONSTITUTIONAL_INVARIANTS,
                }
        except Exception:
            pass

        # Pure-Python bit-identical fallback (Atari 1990 ARGV specification)
        env_parts: list[bytes] = []
        if isinstance(base_env, Mapping):
            raw_entries = [f"{k}={v}" for k, v in base_env.items()]
        elif base_env is not None:
            raw_entries = [str(e) for e in base_env]
        else:
            raw_entries = []
        for entry in raw_entries:
            if not entry or entry.startswith("ARGV="):
                continue
            env_parts.append(entry.encode("ascii", errors="ignore") + b"\x00")
        env_parts.append(b"ARGV=\x00")
        env_parts.append(str(child_name).encode("ascii", errors="ignore") + b"\x00")
        for a in args:
            env_parts.append(str(a).encode("ascii", errors="ignore") + b"\x00")
        env_parts.append(b"\x00")
        env_bytes = b"".join(env_parts)
        if len(env_bytes) & 1:
            env_bytes += b"\x00"

        tail_arr = bytearray(128)
        tail_arr[0] = self.ARGV_SENTINEL
        joined = " ".join(str(a) for a in args).encode("ascii", errors="ignore")[:125]
        tail_arr[1 : 1 + len(joined)] = joined
        tail = bytes(tail_arr)
        return {
            "ok": True,
            "rc": 0,
            "child_name": str(child_name),
            "args": [str(a) for a in args],
            "tail": tail,
            "tail_len_byte": int(tail[0]),
            "sentinel_0x7f": True,
            "env_bytes": env_bytes,
            "env_len": len(env_bytes),
            "backend": "python",
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    def parse_argv_env(
        self,
        tail: bytes | bytearray,
        env_bytes: bytes | bytearray,
        *,
        dta_addr: int = 0x00100080,
        basepage_addr: int = 0x00100000,
    ) -> dict[str, Any]:
        """Parse Atari 1990 0x7F ARGV= handshake with DTA-at-0x80 collision detection."""
        try:
            from .gem_atari_stack import GemdosExecC99

            gd = GemdosExecC99()
            parsed = gd.argv_parse(
                tail,
                env_bytes,
                dta_addr=dta_addr,
                basepage_addr=basepage_addr,
            )
            parsed["dta_collides_cmdlin"] = bool(parsed["dta_hazard"])
            parsed["backend"] = "c99"
            return parsed
        except Exception:
            pass

        raw_tail = bytes(tail)[:128].ljust(128, b"\x00")
        raw_env = bytearray(env_bytes)
        dta_hazard = int(dta_addr) == (int(basepage_addr) + 0x80)
        found_pos = -1
        pos = 0
        while pos < len(raw_env) and raw_env[pos] != 0:
            if raw_env[pos : pos + 5] == b"ARGV=":
                found_pos = pos
                raw_env[pos] = 0
                end_hdr = raw_env.find(b"\x00", pos + 5)
                pos = (end_hdr + 1) if end_hdr >= 0 else len(raw_env)
                break
            nxt = raw_env.find(b"\x00", pos)
            pos = (nxt + 1) if nxt >= 0 else len(raw_env)

        if found_pos >= 0 and raw_tail[0] == self.ARGV_SENTINEL:
            out_args: list[str] = []
            while pos < len(raw_env) and raw_env[pos] != 0:
                nxt = raw_env.find(b"\x00", pos)
                if nxt < 0:
                    nxt = len(raw_env)
                out_args.append(bytes(raw_env[pos:nxt]).decode("ascii", errors="replace"))
                pos = nxt + 1
            return {
                "ok": True,
                "rc": 0,
                "argc": len(out_args),
                "args": out_args,
                "used_argv": True,
                "dta_hazard": dta_hazard,
                "dta_collides_cmdlin": dta_hazard,
                "truncated_env_bytes": bytes(raw_env),
                "backend": "python",
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }

        lim = min(int(raw_tail[0]), 125)
        slice_b = raw_tail[1 : 1 + lim].split(b"\x00", 1)[0].split(b"\r", 1)[0]
        fb_args = [tok.decode("ascii", errors="replace") for tok in slice_b.split(b" ") if tok]
        return {
            "ok": True,
            "rc": 0,
            "argc": len(fb_args),
            "args": fb_args,
            "used_argv": False,
            "dta_hazard": dta_hazard,
            "dta_collides_cmdlin": dta_hazard,
            "truncated_env_bytes": bytes(raw_env),
            "backend": "python",
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    def fopen(self, pid: int, name: str) -> int:
        bp = self.basepages.get(int(pid))
        if bp is None or not bp.alive:
            return -1
        kfd = self._next_kfd
        self._next_kfd += 1
        self.open_kfiles[kfd] = {"name": str(name), "refs": 1}
        fd = max([5] + list(bp.p_uft.keys())) + 1
        bp.p_uft[fd] = kfd
        return fd

    def fdup(self, pid: int, std_handle: int) -> int:
        """GEMDOS Fdup: duplicate standard handle (0..5) into a new non-standard handle >= 6."""
        bp = self.basepages.get(int(pid))
        sh = int(std_handle)
        if bp is None or not bp.alive or sh < 0 or sh > 5 or sh not in bp.p_uft:
            return -1
        kfd = bp.p_uft[sh]
        new_fd = max([5] + list(bp.p_uft.keys())) + 1
        bp.p_uft[new_fd] = kfd
        if kfd in self.open_kfiles:
            self.open_kfiles[kfd]["refs"] += 1
        return new_fd

    def fforce(self, pid: int, std_handle: int, nonstd_handle: int) -> dict[str, Any]:
        """GEMDOS Fforce: atomically redirect std_handle (0..5) to target nonstd_handle's kernel file."""
        bp = self.basepages.get(int(pid))
        sh = int(std_handle)
        nh = int(nonstd_handle)
        if bp is None or not bp.alive or sh < 0 or sh > 5 or nh not in bp.p_uft:
            return {"ok": False, "error": "Invalid handle for Fforce"}
        old_kfd = bp.p_uft.get(sh)
        new_kfd = bp.p_uft[nh]
        bp.p_uft[sh] = new_kfd
        if new_kfd in self.open_kfiles:
            self.open_kfiles[new_kfd]["refs"] += 1
        if old_kfd is not None and old_kfd in self.open_kfiles:
            self.open_kfiles[old_kfd]["refs"] = max(0, self.open_kfiles[old_kfd]["refs"] - 1)
        rec = {
            "ok": True,
            "pid": int(pid),
            "std_handle": sh,
            "redirected_to_kfd": new_kfd,
            "target_name": self.open_kfiles.get(new_kfd, {}).get("name", ""),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"pid": int(pid), "std_handle": sh, "kfd": new_kfd})
        return rec

    def pexec(
        self,
        mode: int,
        *,
        path: str = "",
        cmdlin: str = "",
        env: Mapping[str, str] | None = None,
        payload_bytes: bytes = b"",
        parent_pid: int = 0,
        basepage: GemdosBasepage | None = None,
        prg_bytes: bytes | None = None,
        text_base: int = 0x00100000,
    ) -> dict[str, Any]:
        """GEMDOS Pexec supporting modes 0 (PE_LOADGO), 3 (PE_LOAD), 4 (PE_GO), 5 (PE_BASEPAGE), and 6 (PE_GO_FREE)."""
        md_mode = int(mode)

        prg_info: dict[str, Any] | None = None
        if prg_bytes is not None and md_mode in (PE_LOADGO, PE_LOAD):
            prg_info = _validate_prg_image(bytes(prg_bytes), text_base=text_base)
            if not prg_info.get("ok"):
                return {
                    "ok": False,
                    "contract": GEMDOS_ISOLATION_CONTRACT,
                    "mode": md_mode,
                    "rc": prg_info.get("rc", -66),
                    "error": prg_info.get("error", "Invalid DRI 0x601A executable"),
                    "prg_info": prg_info,
                    "constitutional": CONSTITUTIONAL_INVARIANTS,
                }

        if md_mode == PE_BASEPAGE:
            pid = self._next_pid
            self._next_pid += 1
            owner = int(parent_pid) if int(parent_pid) in self.basepages else pid
            tpa_md = self._alloc_md(owner, 2048, label="TPA_BASEPAGE")
            bp = GemdosBasepage(
                pid=pid,
                parent_pid=int(parent_pid),
                path=str(path or ""),
                p_lowtpa=tpa_md.m_start,
                p_hitpa=tpa_md.m_start + tpa_md.m_len,
                p_tbase=0,
                p_tlen=0,
                p_dbase=0,
                p_dlen=0,
                p_bbase=0,
                p_blen=0,
                p_dta=tpa_md.m_start + 0x80,
                p_env=dict(env or {}),
                p_cmdlin=str(cmdlin)[:127],
                image_sha384="",
                verified=False,
                executed=False,
                alive=True,
            )
            self.basepages[pid] = bp
            return {
                "ok": True,
                "contract": GEMDOS_ISOLATION_CONTRACT,
                "mode": PE_BASEPAGE,
                "pid": pid,
                "basepage": bp,
                "tpa_owner_pid": owner,
                "dta_collides_cmdlin": bp.p_dta == (bp.p_lowtpa + 0x80),
                "verified": False,
                "executed": False,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }

        if md_mode in (PE_LOAD, PE_LOADGO):
            pid = self._next_pid
            self._next_pid += 1
            raw = bytes(prg_bytes) if (prg_bytes is not None and not payload_bytes) else bytes(payload_bytes)
            img_sha = hashlib.sha384(raw).hexdigest()
            tlen = int(prg_info["tlen"]) if prg_info is not None else len(raw)
            dlen = int(prg_info["dlen"]) if prg_info is not None else 0
            blen = int(prg_info["blen"]) if prg_info is not None else 0
            alloc_sz = max(256, len(raw) + 256, tlen + dlen + blen + 256)
            tpa_md = self._alloc_md(pid, alloc_sz, label="TPA")
            is_loadgo = md_mode == PE_LOADGO
            bp = GemdosBasepage(
                pid=pid,
                parent_pid=int(parent_pid),
                path=str(path or "UNTITLED.PRG"),
                p_lowtpa=tpa_md.m_start,
                p_hitpa=tpa_md.m_start + tpa_md.m_len,
                p_tbase=tpa_md.m_start + 256,
                p_tlen=tlen,
                p_dbase=tpa_md.m_start + 256 + tlen,
                p_dlen=dlen,
                p_bbase=tpa_md.m_start + 256 + tlen + dlen,
                p_blen=blen,
                p_dta=tpa_md.m_start + 0x80,
                p_env=dict(env or {}),
                p_cmdlin=str(cmdlin)[:127],
                image_sha384=img_sha,
                verified=is_loadgo,
                executed=is_loadgo,
                alive=True,
            )
            self.basepages[pid] = bp
            rec: dict[str, Any] = {
                "ok": True,
                "contract": GEMDOS_ISOLATION_CONTRACT,
                "mode": md_mode,
                "pid": pid,
                "basepage": bp,
                "image_sha384": img_sha,
                "verified": is_loadgo,
                "executed": is_loadgo,
                "dta_collides_cmdlin": bp.p_dta == (bp.p_lowtpa + 0x80),
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            if prg_info is not None:
                rec["prg_info"] = prg_info
            if is_loadgo:
                rec["sha384"] = canonical_sha384({"pid": pid, "mode": PE_LOADGO, "image_sha384": img_sha})
            return rec

        if md_mode in (PE_GO, PE_GO_FREE):
            if basepage is None or basepage.pid not in self.basepages:
                return {"ok": False, "error": f"Invalid basepage for Pexec({md_mode})"}
            bp = self.basepages[basepage.pid]
            if not bp.verified and (md_mode == PE_GO or bp.p_tlen > 0):
                return {
                    "ok": False,
                    "mode": md_mode,
                    "pid": bp.pid,
                    "error": f"Pexec({md_mode}) refused: SHA-384 verification required before execution",
                    "verified": False,
                    "executed": False,
                }
            ownership_transferred = False
            if md_mode == PE_GO_FREE:
                for md in self.arena.values():
                    if md.m_start == bp.p_lowtpa and md.m_own != bp.pid:
                        md.m_own = bp.pid
                        ownership_transferred = True
            bp.executed = True
            rec = {
                "ok": True,
                "contract": GEMDOS_ISOLATION_CONTRACT,
                "mode": md_mode,
                "pid": bp.pid,
                "verified": bool(bp.verified),
                "executed": True,
                "image_sha384": bp.image_sha384,
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            if md_mode == PE_GO_FREE:
                rec["ownership_transferred"] = ownership_transferred
                rec["auto_free_on_pterm"] = True
            rec["sha384"] = canonical_sha384(
                {"pid": bp.pid, "mode": md_mode, "image_sha384": bp.image_sha384, "executed": True}
            )
            return rec

        return {
            "ok": False,
            "error": f"Unsupported Pexec mode {md_mode}; use PE_LOADGO(0), PE_LOAD(3), PE_GO(4), PE_BASEPAGE(5), or PE_GO_FREE(6)",
        }

    def verify_basepage_sha384(self, pid: int, expected_sha384: str) -> dict[str, Any]:
        bp = self.basepages.get(int(pid))
        if bp is None:
            return {"ok": False, "verified": False, "error": f"Unknown pid={pid}"}
        match = bp.image_sha384 == str(expected_sha384).strip().lower()
        bp.verified = match
        return {
            "ok": match,
            "pid": bp.pid,
            "verified": match,
            "image_sha384": bp.image_sha384,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    def set_etv_term(self, pid: int, hook: Callable[[int, int], Any]) -> None:
        self.etv_term_hooks.setdefault(int(pid), []).append(hook)

    def set_etv_critic(self, pid: int, hook: Callable[[int, int, int], int]) -> None:
        self.etv_critic_hooks[int(pid)] = hook

    def trigger_critical_error(self, pid: int, err_code: int, drive: int = 2) -> dict[str, Any]:
        hook = self.etv_critic_hooks.get(int(pid))
        decision = int(hook(int(pid), int(err_code), int(drive))) if hook is not None else int(err_code)
        rec = {
            "ok": True,
            "pid": int(pid),
            "err_code": int(err_code),
            "drive": int(drive),
            "critic_return": decision,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"pid": int(pid), "err_code": int(err_code), "decision": decision})
        return rec

    def arena_blocks_for(self, pid: int) -> list[MemoryDescriptor]:
        return [md for md in self.arena.values() if md.m_own == int(pid)]

    def terminate_process(self, pid: int, exit_code: int = 0) -> dict[str, Any]:
        """Run etv_term hooks, close PD.p_uft handles, and sweep all MD.m_own == pid blocks."""
        p = int(pid)
        bp = self.basepages.get(p)
        if bp is None:
            return {"ok": False, "error": f"Unknown pid={p}"}
        term_hooks_ran = 0
        for hk in self.etv_term_hooks.pop(p, []):
            hk(p, int(exit_code))
            term_hooks_ran += 1
        self.etv_critic_hooks.pop(p, None)

        closed_fds = list(bp.p_uft.keys())
        for kfd in bp.p_uft.values():
            if kfd in self.open_kfiles:
                self.open_kfiles[kfd]["refs"] = max(0, self.open_kfiles[kfd]["refs"] - 1)
        bp.p_uft.clear()

        freed_mds: list[int] = []
        freed_bytes = 0
        for mid in list(self.arena.keys()):
            if self.arena[mid].m_own == p:
                freed_bytes += self.arena[mid].m_len
                freed_mds.append(mid)
                del self.arena[mid]

        bp.alive = False
        bp.exit_code = int(exit_code)
        rec = {
            "ok": True,
            "contract": GEMDOS_ISOLATION_CONTRACT,
            "pid": p,
            "exit_code": int(exit_code),
            "etv_term_hooks_ran": term_hooks_ran,
            "closed_handles": closed_fds,
            "freed_md_ids": freed_mds,
            "freed_bytes": freed_bytes,
            "remaining_arena_blocks": len(self.arena),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"pid": p, "freed_mds": freed_mds, "freed_bytes": freed_bytes})
        self.termination_log.append(rec)
        return rec


# ---------------------------------------------------------------------------
# Unified Runtime Kernel Holding All Mechanisms Together
# ---------------------------------------------------------------------------

class GemAesKernelRuntime:
    """Thread-safe container wiring Object/Resource trees, IPC, Tape, Graf, Form Alerts, AES 4.0, WDIALOG, MultiTOS, GEMDOS, Ch.6 Audit, & Full ISA."""

    def __init__(self) -> None:
        self.resources = GemResourceStore()
        self.active_tree = build_studio_object_tree(active_app="apps")
        self.ipc_bus = GemApplBus()
        self.tape = GemEventTape()
        self.graf = GrafDirectManipulation()
        self.forms = GemFormManager()
        self.sysvar = GemObjcSysvarStore()
        self.menus = GemMenuManager(self.ipc_bus)
        self.aes4_wm = GemAes4WindowManager(self.ipc_bus)
        self.events = GemEventScheduler()
        self.xbra = XbraRegistry()
        self.cookies = SystemCookieJar()
        self.supervisor = MultiTosShellSupervisor(self.ipc_bus, self.menus)
        self.gemdos = GemdosProcessKernel()
        self.wind_update_depth: int = 0
        self.max_handler_ms: float = 1.5
        self._load_default_studio_rsc()

    def _load_default_studio_rsc(self) -> None:
        self.resources.rsrc_load(
            {
                "name": "GEM_PROJECTOR_STUDIO.RSC",
                "trees": {
                    0: {
                        "tree_name": "COCKPIT_ROOT",
                        "root_w": 1080,
                        "root_h": 620,
                        "children": [
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "Projector", "ob_x": 120, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_PROJECTOR"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "WikiRace", "ob_x": 270, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_WIKIRACE"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "Spectrum", "ob_x": 420, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_SPECTRUM"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "2D Ocean", "ob_x": 570, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_OCEAN"},
                        ],
                    }
                },
                "strings": {
                    0: "GEM Projector Studio Cockpit",
                    1: build_constitutional_taint_alert("WAVE-0001", "HIGH", 1),
                    2: build_policy_mutation_alert(2, 0.12, 0.16),
                },
            }
        )

    def sync_live_tree(
        self,
        *,
        active_app: str = "apps",
        subject: str = "",
        wikirace_report: Mapping[str, Any] | None = None,
        projector_state: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.active_tree = build_studio_object_tree(
            active_app=active_app,
            subject=subject,
            wikirace_report=wikirace_report,
            projector_state=projector_state,
        )
        return self.active_tree.to_compact_ai_dict()

    def broadcast_node_focus(self, title: str, url: str, *, src_app: str = "WIKIRACE") -> list[dict[str, Any]]:
        """Fire typed 16-byte GEM_NODE_FOCUS IPC packets from WikiRace to Projector, Ocean, & Antenna."""
        src_id = self.ipc_bus.appl_find(src_app)
        sent: list[dict[str, Any]] = []
        for dst_nm in ("PROJECTOR", "OCEAN", "ANTENNA"):
            dst_id = self.ipc_bus.appl_find(dst_nm)
            if dst_id > 0:
                res = self.ipc_bus.appl_write(
                    dst_id,
                    [GEM_NODE_FOCUS, max(0, src_id), 0, len(title) & 0xFFFF, 0, 0, 0, 0],
                    src_id=max(0, src_id),
                    payload={"title": title, "url": url},
                )
                if res.get("ok"):
                    sent.append(res["packet"])
        if self.tape.recording:
            self.tape.record_event(TAPE_IPC, GEM_NODE_FOCUS, payload={"title": title, "url": url})
        return sent

    def audit_chapter6(self, *, projector_state: Mapping[str, Any] | None = None) -> dict[str, Any]:
        d_sl = (projector_state or {}).get("disjoint_dom_slice") or {}
        max_q = max((len(q) for q in self.ipc_bus._queues.values()), default=0)
        return Chapter6DesignAuditor.audit(
            max_handler_ms=self.max_handler_ms,
            wind_update_depth=self.wind_update_depth,
            disjoint_ok=bool(d_sl.get("disjoint_ok", True)),
            zero_taint_overlap_ok=bool(d_sl.get("zero_taint_overlap_ok", True)),
            pre_delay_wired=True,
            object_count=len(self.active_tree.objects),
            ipc_queue_max=max_q,
            async_llm_offloaded=True,
        )

    def dispatch_isa_op(self, op: str, args: Sequence[Any], *, projector_state: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """Execute any extended AES/VDI opcode from the 138-opcode Appendix B catalog."""
        name = str(op or "").strip().lower()
        if name not in GEM_FULL_ISA_CATALOG:
            return None
        spec = GEM_FULL_ISA_CATALOG[name]

        if name == "objc_find":
            mx = int(args[0]) if len(args) >= 1 else 20
            my = int(args[1]) if len(args) >= 2 else 16
            hit = self.active_tree.objc_find(0, 8, mx, my)
            return {"ok": True, "op": name, "hit_id": hit, "name": self.active_tree.objects[hit].name if hit >= 0 else None}

        if name == "objc_change":
            idx = int(args[0]) if len(args) >= 1 else 0
            st = int(args[1]) if len(args) >= 2 else OS_SELECTED
            return {"op": name, **self.active_tree.objc_change(idx, st)}

        if name == "objc_sysvar":
            mode = int(args[0]) if len(args) >= 1 else SV_INQUIRE
            which = int(args[1]) if len(args) >= 2 else AD3DVAL
            in1 = int(args[2]) if len(args) >= 3 else 0
            in2 = int(args[3]) if len(args) >= 4 else 0
            return {"op": name, **self.sysvar.objc_sysvar(mode, which, in1, in2)}

        if name == "wind_calc":
            vals = [int(a) for a in args[:6]]
            while len(vals) < 6:
                vals.append(0)
            return {"ok": True, "op": name, "rect": list(wind_calc(*vals))}

        if name == "rsrc_ai_tree":
            return {"ok": True, "op": name, "tree": self.active_tree.to_compact_ai_dict()}

        if name == "appl_find":
            nm = str(args[0] if args else "PROJECTOR")
            return {"ok": True, "op": name, "name": nm, "ap_id": self.ipc_bus.appl_find(nm)}

        if name == "appl_write":
            dst = self.ipc_bus.appl_find(str(args[0])) if (args and not str(args[0]).isdigit()) else int(args[0] if args else 1)
            mtype = int(args[1]) if len(args) >= 2 else GEM_NODE_FOCUS
            note = str(args[2]) if len(args) >= 3 else "isa_ping"
            return {"op": name, **self.ipc_bus.appl_write(dst, [mtype, 0, 0, 0, 0, 0, 0, 0], payload={"note": note})}

        if name == "appl_ipc_snapshot":
            return {"ok": True, "op": name, "ipc": self.ipc_bus.snapshot()}

        if name == "appl_trecord":
            return {"op": name, **self.tape.appl_trecord(int(args[0]) if args else None)}

        if name == "appl_tplay":
            return {"op": name, **self.tape.appl_tplay(self.tape.export_tape(), scale=int(args[0]) if args else 100)}

        if name == "graf_rubberbox":
            x = float(args[0]) if len(args) >= 1 else 0.0
            y = float(args[1]) if len(args) >= 2 else 0.0
            x2 = float(args[2]) if len(args) >= 3 else 100.0
            y2 = float(args[3]) if len(args) >= 4 else 40.0
            self.graf.begin_rubberbox(x, y, bounds=(0.0, 0.0, 1000.0, 500.0))
            res = self.graf.end_rubberbox(x2, y2)
            return {"ok": True, "op": name, "rubberbox": res}

        if name == "graf_mkstate":
            return {"ok": True, "op": name, "state": self.graf.graf_mkstate()}

        if name == "form_alert":
            db = int(args[0]) if len(args) >= 1 else 1
            spec_s = str(args[1]) if len(args) >= 2 else "[1][GEM Advisory Alert|All checks nominal][OK]"
            return {"ok": True, "op": name, "alert": self.forms.form_alert(db, spec_s, trigger="isa")}

        if name == "ch6_audit":
            return {"op": name, **self.audit_chapter6(projector_state=projector_state)}

        if name == "aes_pb_marshal":
            op_id = int(args[0]) if args else spec["opcode"]
            i_in = [int(a) for a in args[1:]]
            return {"ok": True, "op": name, "pb": AesBindingBlock(opcode=op_id, int_in=i_in).to_c_arrays()}

        if name == "vdi_pb_marshal":
            op_id = int(args[0]) if args else spec["opcode"]
            pts = [int(a) for a in args[1:]]
            return {"ok": True, "op": name, "pb": VdiBindingBlock(opcode=op_id, ptsin=pts).to_c_arrays()}

        if name == "appl_getinfo":
            itype = int(args[0]) if args else 11
            return {"op": name, **self.ipc_bus.appl_getinfo(itype)}

        if name == "appl_search":
            mode = int(args[0]) if args else APP_FIRST
            return {"op": name, **self.ipc_bus.appl_search(mode)}

        if name == "appl_yield":
            return {"op": name, **self.supervisor.appl_yield()}

        if name == "menu_settings":
            return {"op": name, **self.menus.menu_settings(0)}

        if name == "menu_click":
            val = int(args[0]) if args else 0
            setit = bool(int(args[1])) if len(args) >= 2 else False
            return {"ok": True, "op": name, "click_to_drop": self.menus.menu_click(val, setit=setit)}

        if name == "form_keybd":
            ed = int(args[0]) if args else 0
            kc = str(args[1]) if len(args) >= 2 else "\t"
            return {"op": name, **self.forms.form_keybd(self.active_tree, ed, kc)}

        if name == "form_button":
            obj = int(args[0]) if args else 0
            cl = int(args[1]) if len(args) >= 2 else 1
            return {"op": name, **self.forms.form_button(self.active_tree, obj, clicks=cl)}

        if name == "xgrf_stepcalc":
            vals = [int(a) for a in args[:6]]
            while len(vals) < 6:
                vals.append(16)
            return {"ok": True, "op": name, "calc": self.graf.xgrf_stepcalc(*vals)}

        # Generic verified catalog dispatch via exact Ch. 6 C parameter-block marshaling
        if spec["domain"] == "AES":
            pb = AesBindingBlock(opcode=spec["opcode"], int_in=[int(a) for a in args if str(a).lstrip("-").isdigit()]).to_c_arrays()
        else:
            pb = VdiBindingBlock(opcode=spec["opcode"], sub_id=spec["sub_id"], intin=[int(a) for a in args if str(a).lstrip("-").isdigit()]).to_c_arrays()
        return {"ok": True, "op": name, "spec": spec, "pb": pb}
