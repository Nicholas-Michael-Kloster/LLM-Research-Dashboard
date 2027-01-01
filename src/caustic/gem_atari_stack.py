"""Clean-Room Python ctypes FFI Stack for the Crawly Crypt 16-Manual Atari ST / GEM C99 Kernels.

Binds four zero-heap freestanding C99 shared libraries compiled under `native/c99/`:
  1. `AtariBlitterC99`  -> `libdri_atari_blitter.so` ($FF8A00..$FF8A3D BLiTTER hardware engine)
  2. `GemdosExecC99`    -> `libdri_gemdos_exec.so`   (256B BASEPAGE, ARGV= 0x7F, Pexec, 0x601A, BPB, CODEHeads)
  3. `XhdiUnixC99`      -> `libdri_xhdi_unix.so`     (XHDI 1.10 opcodes 0..14, $UNIXMODE, DESKTOP.INF)
  4. `ProGemErrataC99`  -> `libdri_gem_aes.so`       (Tim Oren ProGEM Parts 1-15 & Compendium Errata #1)

Foundational Axiom:
  measurement != evidence != belief update != action

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
from pathlib import Path
import struct
from typing import Any, Mapping, Sequence

ATARI_STACK_CONTRACT: str = "nuclide-atari-st-c99-stack/v1.0"

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
C99_DIR: Path = REPO_ROOT / "native" / "c99"

LIB_BLITTER_SO: Path = C99_DIR / "libdri_atari_blitter.so"
LIB_GEMDOS_SO: Path = C99_DIR / "libdri_gemdos_exec.so"
LIB_XHDI_SO: Path = C99_DIR / "libdri_xhdi_unix.so"
LIB_GEM_AES_SO: Path = C99_DIR / "libdri_gem_aes.so"

# ---------------------------------------------------------------------------
# Hardware & Protocol Constants (matching C99 headers 1:1)
# ---------------------------------------------------------------------------

# BLiTTER ($FF8A00..$FF8A3D)
DRI_BLIT_OK = 0
DRI_BLIT_ERR_INVAL = -1
DRI_BLIT_ERR_WIDTH = -2
DRI_BLIT_ERR_BOUNDS = -3
DRI_BLIT_ERR_BUSY = -4

DRI_BLIT_BASE_ADDR = 0x00FF8A00
DRI_BLIT_REG_HALFTONE = 0x00
DRI_BLIT_REG_SRC_XINC = 0x20
DRI_BLIT_REG_SRC_YINC = 0x22
DRI_BLIT_REG_SRC_ADDR = 0x24
DRI_BLIT_REG_ENDMASK1 = 0x28
DRI_BLIT_REG_ENDMASK2 = 0x2A
DRI_BLIT_REG_ENDMASK3 = 0x2C
DRI_BLIT_REG_DST_XINC = 0x2E
DRI_BLIT_REG_DST_YINC = 0x30
DRI_BLIT_REG_DST_ADDR = 0x32
DRI_BLIT_REG_X_COUNT = 0x36
DRI_BLIT_REG_Y_COUNT = 0x38
DRI_BLIT_REG_HOP = 0x3A
DRI_BLIT_REG_OP = 0x3B
DRI_BLIT_REG_LINE_CTRL = 0x3C
DRI_BLIT_REG_SKEW = 0x3D

DRI_BLIT_HOP_ONES = 0
DRI_BLIT_HOP_HALFTONE = 1
DRI_BLIT_HOP_SOURCE = 2
DRI_BLIT_HOP_SRC_AND_HT = 3

DRI_BLIT_LINE_SMUDGE = 0x20
DRI_BLIT_LINE_HOG = 0x40
DRI_BLIT_LINE_BUSY = 0x80

DRI_BLIT_SKEW_NFSR = 0x40
DRI_BLIT_SKEW_FXSR = 0x80

# GEMDOS Exec / Pexec / ARGV / PRG
DRI_GD_E_OK = 0
DRI_GD_EFILNF = -33
DRI_GD_EPTHNF = -34
DRI_GD_ENHNDL = -35
DRI_GD_EACCDN = -36
DRI_GD_EIHNDL = -37
DRI_GD_ENSMEM = -39
DRI_GD_EIMBA = -40
DRI_GD_ERANGE = -64
DRI_GD_EPLFMT = -66
DRI_GD_EGSBF = -67

DRI_PE_LOADGO = 0
DRI_PE_LOAD = 3
DRI_PE_GO = 4
DRI_PE_BASEPAGE = 5
DRI_PE_GO_FREE = 6

DRI_ARGV_SENTINEL = 0x7F
DRI_GEMDOS_MAX_BLOCKS = 20
DRI_PRG_MAGIC = 0x601A

# XHDI 1.10 opcodes 0..14 & flags
DRI_XHDI_COOKIE_ID = 0x58484449
DRI_XHDI_MAGIC = 0x27011992
DRI_XHDI_VERSION_110 = 0x0110

DRI_XH_GET_VERSION = 0
DRI_XH_INQ_TARGET = 1
DRI_XH_RESERVE = 2
DRI_XH_LOCK = 3
DRI_XH_STOP = 4
DRI_XH_EJECT = 5
DRI_XH_DRV_MAP = 6
DRI_XH_INQ_DEV = 7
DRI_XH_INQ_DRIVER = 8
DRI_XH_NEW_COOKIE = 9
DRI_XH_READ_WRITE = 10
DRI_XH_INQ_TARGET2 = 11
DRI_XH_INQ_DEV2 = 12
DRI_XH_DRIVER_SPECIAL = 13
DRI_XH_GET_CAPACITY = 14

DRI_XH_TARGET_STOPPABLE = 0x00000001
DRI_XH_TARGET_REMOVABLE = 0x00000002
DRI_XH_TARGET_LOCKABLE = 0x00000004
DRI_XH_TARGET_EJECTABLE = 0x00000008
DRI_XH_TARGET_RESERVED = 0x80000000

DRI_XH_OK = 0
DRI_XH_ERROR = -1
DRI_XH_EDRVNR = -2
DRI_XH_EUNDEV = -15
DRI_XH_EINVFN = -32
DRI_XH_EACCDN = -36
DRI_XH_EDRIVE = -46

# AES object constants for ProGEM tests
DRI_AES_OK = 0
DRI_AES_NIL = -1
DRI_G_BOX = 20
DRI_G_BUTTON = 26
DRI_G_BOXCHAR = 27
DRI_G_STRING = 28
DRI_OF_NONE = 0x0000
DRI_OF_SELECTABLE = 0x0001
DRI_OF_HIDETREE = 0x0080
DRI_OS_NORMAL = 0x0000
DRI_OS_DISABLED = 0x0008

# ---------------------------------------------------------------------------
# Atari Compendium Errata #1 Structured Reference Catalog (Nov 1, 1993)
# ---------------------------------------------------------------------------

COMPENDIUM_ERRATA_CATALOG: dict[str, dict[str, Any]] = {
    "FSMC_GDOS_INFO": {
        "id": "ERRATA1-01",
        "topic": "FSMC Cookie GDOS_INFO Structure",
        "subsystem": "gdos",
        "summary": (
            "The 'FSMC' system cookie points to a GDOS_INFO struct rather than a raw version word: "
            "uint32 gdos_type ('_FSM', '_FNT', or '_SPD'), uint16 gdos_version (hi=major, lo=minor), "
            "and int16 gdos_quality (-1 default, 0 draft, 1 final)."
        ),
        "constants": {
            "DRI_FSMC_TYPE_FSM": "0x5F46534D ('_FSM')",
            "DRI_FSMC_TYPE_FNT": "0x5F464E54 ('_FNT')",
            "DRI_FSMC_TYPE_SPD": "0x5F535044 ('_SPD')",
            "DRI_FSMC_QUAL_DEF": -1,
            "DRI_FSMC_QUAL_DRAFT": 0,
            "DRI_FSMC_QUAL_FINAL": 1,
        },
        "source": "errata1/errata1.txt",
    },
    "FCNTL_13_OPS": {
        "id": "ERRATA1-02",
        "topic": "13 Corrected/Added MiNT Fcntl Opcodes",
        "subsystem": "gemdos",
        "summary": (
            "Errata #1 corrects and defines 13 MiNT Fcntl opcodes covering file locking, shared memory "
            "blocks, process tracing, load info, process flags, and terminal stop/key mappings."
        ),
        "constants": {
            "F_SETLKW": 0x0007,
            "SHMGETBLK": 0x4E00,
            "SHMSETBLK": 0x4E01,
            "PTRACESFLAGS": 0x5006,
            "PTRACEGFLAGS": 0x5007,
            "PTRACEGO": 0x5008,
            "PTRACESTEP": 0x500A,
            "PLOADINFO": 0x500C,
            "PSETFLAGS": 0x5404,
            "PGETFLAGS": 0x5405,
            "TIOCSTOP": 0x5409,
            "TIOCGXKEY": 0x540D,
            "TIOCSXKEY": 0x540E,
        },
        "count": 13,
        "source": "errata1/errata1.txt",
    },
    "FORM_ALERT_30C_CAP": {
        "id": "ERRATA1-03",
        "topic": "form_alert 30-Character Line Cap on Atari ST",
        "subsystem": "aes",
        "summary": (
            "Atari ST AES form_alert enforces a maximum of 30 characters per line (up to 5 lines), "
            "not 40 characters as printed in some PC GEM drafts. Button labels remain capped at 20 chars."
        ),
        "constants": {
            "MAX_LINE_CHARS_ST": 30,
            "MAX_LINES": 5,
            "MAX_BUTTONS": 3,
            "MAX_BUTTON_CHARS": 20,
        },
        "source": "errata1/errata1.txt",
    },
    "MENU_MN_KEYSTATE": {
        "id": "ERRATA1-04",
        "topic": "MENU Structure 5th Field mn_keystate",
        "subsystem": "aes",
        "summary": (
            "The AES 3.3+/4.0 MENU structure passed to menu_popup includes a 5th uint16 field "
            "mn_keystate after mn_scroll, returning keyboard modifier bits held at selection time."
        ),
        "constants": {
            "FIELDS": ["mn_tree", "mn_menu", "mn_item", "mn_scroll", "mn_keystate"],
            "FIELD_COUNT": 5,
        },
        "source": "errata1/errata1.txt",
    },
    "AC_OPEN_MSG4": {
        "id": "ERRATA1-05",
        "topic": "AC_OPEN (40) Carries menu_id in msg[4]",
        "subsystem": "aes",
        "summary": (
            "AC_OPEN (message 40) delivers the Desk Accessory menu_id in msg[4], whereas AC_CLOSE (41) "
            "delivers the menu_id in msg[3]."
        ),
        "constants": {
            "AC_OPEN": 40,
            "AC_OPEN_MENU_ID_WORD": 4,
            "AC_CLOSE": 41,
            "AC_CLOSE_MENU_ID_WORD": 3,
        },
        "source": "errata1/errata1.txt",
    },
    "SMALLER_BIT14": {
        "id": "ERRATA1-06",
        "topic": "AES 4.1 SMALLER Iconifier Gadget Bit 14 (0x4000)",
        "subsystem": "aes",
        "summary": (
            "The AES 4.1 window iconifier gadget flag SMALLER occupies bit 14 (0x4000) of the "
            "wind_create kind bitmask."
        ),
        "constants": {
            "SMALLER_BIT": 14,
            "SMALLER_MASK": 0x4000,
        },
        "source": "errata1/errata1.txt",
    },
    "PEXEC_MODE_6": {
        "id": "ERRATA1-07",
        "topic": "GEMDOS 0.15 Pexec(6) PE_GO_FREE Mode",
        "subsystem": "gemdos",
        "summary": (
            "Pexec mode 6 (PE_GO_FREE, added in GEMDOS 0.15) executes a preloaded basepage like mode 4 "
            "while transferring TPA and environment block ownership to the child so Pterm frees them."
        ),
        "constants": {
            "PE_GO_FREE": 6,
            "MIN_GEMDOS_VERSION": "0.15",
        },
        "source": "errata1/errata1.txt",
    },
    "MEMORY_SYS_61": {
        "id": "ERRATA1-08",
        "topic": "GDOS Off-Screen Driver MEMORY.SYS Assigned Device #61",
        "subsystem": "gdos",
        "summary": (
            "The off-screen raster memory driver MEMORY.SYS is assigned GDOS workstation device ID 61 "
            "(inside the 61..70 memory driver band)."
        ),
        "constants": {
            "DEVICE_ID": 61,
            "DRIVER_NAME": "MEMORY.SYS",
            "BAND": "61..70 (memory)",
        },
        "source": "errata1/errata1.txt",
    },
    "SPEEDO_FONT_PLUS_5000": {
        "id": "ERRATA1-09",
        "topic": "SpeedoGDOS Outline Font IDs Use +5000 Offset",
        "subsystem": "gdos",
        "summary": (
            "SpeedoGDOS outline fonts start at Font ID offset +5000 to remain disjoint from legacy "
            "GDOS bitmap font IDs."
        ),
        "constants": {
            "SPEEDO_ID_OFFSET": 5000,
        },
        "source": "errata1/errata1.txt",
    },
}


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _xbra_id_to_u32(val: int | str | bytes) -> int:
    if isinstance(val, int):
        return val & 0xFFFFFFFF
    if isinstance(val, str):
        raw = val.encode("ascii", errors="ignore")[:4].ljust(4, b" ")
    elif isinstance(val, (bytes, bytearray)):
        raw = bytes(val)[:4].ljust(4, b" ")
    else:
        raise TypeError(f"Unsupported XBRA ID type: {type(val).__name__}")
    return struct.unpack(">I", raw)[0]


# ---------------------------------------------------------------------------
# ctypes Struct Definitions (verified against C99 sizeof at init)
# ---------------------------------------------------------------------------

class DriBlitItParams(ctypes.Structure):
    _fields_ = [
        ("src_form", ctypes.c_uint32),
        ("src_nxwd", ctypes.c_int16),
        ("src_nxln", ctypes.c_int16),
        ("src_nxpl", ctypes.c_int16),
        ("src_xmin", ctypes.c_int16),
        ("src_ymin", ctypes.c_int16),
        ("dst_form", ctypes.c_uint32),
        ("dst_nxwd", ctypes.c_int16),
        ("dst_nxln", ctypes.c_int16),
        ("dst_nxpl", ctypes.c_int16),
        ("dst_xmin", ctypes.c_int16),
        ("dst_ymin", ctypes.c_int16),
        ("width", ctypes.c_uint16),
        ("height", ctypes.c_uint16),
        ("planes", ctypes.c_uint16),
        ("hop", ctypes.c_uint8),
        ("op", ctypes.c_uint8),
        ("hog", ctypes.c_uint8),
        ("smudge", ctypes.c_uint8),
    ]


class DriBlitterState(ctypes.Structure):
    _fields_ = [
        ("halftone", ctypes.c_uint16 * 16),
        ("src_xinc", ctypes.c_int16),
        ("src_yinc", ctypes.c_int16),
        ("src_addr", ctypes.c_uint32),
        ("endmask1", ctypes.c_uint16),
        ("endmask2", ctypes.c_uint16),
        ("endmask3", ctypes.c_uint16),
        ("dst_xinc", ctypes.c_int16),
        ("dst_yinc", ctypes.c_int16),
        ("dst_addr", ctypes.c_uint32),
        ("x_count_reload", ctypes.c_uint16),
        ("x_count_cur", ctypes.c_uint16),
        ("y_count", ctypes.c_uint16),
        ("hop", ctypes.c_uint8),
        ("op", ctypes.c_uint8),
        ("line_ctrl", ctypes.c_uint8),
        ("skew", ctypes.c_uint8),
        ("latch_hi", ctypes.c_uint16),
        ("latch_lo", ctypes.c_uint16),
        ("line_started", ctypes.c_uint8),
        ("isr_paused", ctypes.c_uint8),
        ("isr_saved_busy", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8),
        ("cycles_total", ctypes.c_uint32),
        ("bus_yields", ctypes.c_uint32),
        ("src_reads", ctypes.c_uint32),
        ("dst_rmw_reads", ctypes.c_uint32),
        ("dst_writes", ctypes.c_uint32),
        ("advisory_only", ctypes.c_uint8),
        ("clinical_action_authorized", ctypes.c_uint8),
        ("cure_claim", ctypes.c_uint8),
        ("wet_lab_validation_required", ctypes.c_uint8),
        ("sentience_claimed", ctypes.c_uint8),
        ("zoe_clone_claimed", ctypes.c_uint8),
        ("l5_agi_qualified", ctypes.c_uint8),
        ("pad1", ctypes.c_uint8),
    ]


class DriBasepage(ctypes.Structure):
    _fields_ = [
        ("p_lowtpa", ctypes.c_uint32),
        ("p_hitpa", ctypes.c_uint32),
        ("p_tbase", ctypes.c_uint32),
        ("p_tlen", ctypes.c_uint32),
        ("p_dbase", ctypes.c_uint32),
        ("p_dlen", ctypes.c_uint32),
        ("p_bbase", ctypes.c_uint32),
        ("p_blen", ctypes.c_uint32),
        ("p_dta", ctypes.c_uint32),
        ("p_parent", ctypes.c_uint32),
        ("p_reserved", ctypes.c_uint32),
        ("p_env", ctypes.c_uint32),
        ("p_uft", ctypes.c_int8 * 6),
        ("p_undef_36", ctypes.c_uint8),
        ("p_curdrv", ctypes.c_uint8),
        ("p_undef_38", ctypes.c_uint8 * 8),
        ("p_cwd_handles", ctypes.c_uint8 * 16),
        ("p_undef_50", ctypes.c_uint8 * 24),
        ("p_regsave", ctypes.c_uint32 * 6),
        ("p_cmdlin", ctypes.c_uint8 * 128),
    ]


class DriDta(ctypes.Structure):
    _fields_ = [
        ("d_reserved", ctypes.c_uint8 * 21),
        ("d_attrib", ctypes.c_uint8),
        ("d_time", ctypes.c_uint16),
        ("d_date", ctypes.c_uint16),
        ("d_length_be", ctypes.c_uint8 * 4),
        ("d_fname", ctypes.c_char * 14),
    ]


class DriBpb(ctypes.Structure):
    _fields_ = [
        ("recsiz", ctypes.c_uint16),
        ("clsiz", ctypes.c_uint16),
        ("clsizb", ctypes.c_uint16),
        ("rdlen", ctypes.c_uint16),
        ("fsiz", ctypes.c_uint16),
        ("fatrec", ctypes.c_uint16),
        ("datrec", ctypes.c_uint16),
        ("numcl", ctypes.c_uint16),
        ("bflags", ctypes.c_uint16),
    ]


class DriPrgHdr(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint16),
        ("tlen", ctypes.c_uint32),
        ("dlen", ctypes.c_uint32),
        ("blen", ctypes.c_uint32),
        ("slen", ctypes.c_uint32),
        ("res1", ctypes.c_uint32),
        ("prgflags", ctypes.c_uint32),
        ("absflag", ctypes.c_uint16),
        ("sym_format", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8),
        ("sym_count", ctypes.c_uint16),
        ("reloc_offset", ctypes.c_uint32),
    ]


class DriMemDesc(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("is_ttram", ctypes.c_uint8),
        ("owner_pid", ctypes.c_uint16),
        ("base", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
    ]


class DriGemdosProc(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("state", ctypes.c_uint8),
        ("pid", ctypes.c_uint16),
        ("parent_pid", ctypes.c_uint16),
        ("exit_code", ctypes.c_uint16),
        ("keep_bytes", ctypes.c_uint32),
        ("dta_collides_cmdlin", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8 * 3),
        ("bp", DriBasepage),
    ]


class DriCmdmentsReport(ctypes.Structure):
    _fields_ = [
        ("xbra_valid", ctypes.c_uint8),
        ("no_duplicate_id", ctypes.c_uint8),
        ("no_self_loop", ctypes.c_uint8),
        ("trap13_guards_trap2", ctypes.c_uint8),
        ("vbi_slots_used", ctypes.c_uint8),
        ("longframe_mode", ctypes.c_uint8),
        ("violations", ctypes.c_uint16),
    ]


class DriGemdosCtx(ctypes.Structure):
    _fields_ = [
        ("tpa_total", ctypes.c_uint32),
        ("tpa_cursor", ctypes.c_uint32),
        ("sversion", ctypes.c_uint32),
        ("cur_pid", ctypes.c_uint16),
        ("cur_drv", ctypes.c_uint16),
        ("drv_mask", ctypes.c_uint32),
        ("dos_date", ctypes.c_uint16),
        ("dos_time", ctypes.c_uint16),
        ("etv_timer", ctypes.c_uint32),
        ("etv_critic", ctypes.c_uint32),
        ("etv_term", ctypes.c_uint32),
        ("shell_p", ctypes.c_uint32),
        ("sysbase", ctypes.c_uint32),
        ("longframe", ctypes.c_uint16),
        ("strict_20block_limit", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8),
        ("vbi_queue", ctypes.c_uint32 * 8),
        ("blocks", DriMemDesc * 20),
        ("procs", DriGemdosProc * 8),
        ("handle_map", ctypes.c_int16 * 16),
        ("handle_open", ctypes.c_uint8 * 16),
        ("advisory_only", ctypes.c_uint8),
        ("clinical_action_authorized", ctypes.c_uint8),
        ("cure_claim", ctypes.c_uint8),
        ("wet_lab_validation_required", ctypes.c_uint8),
        ("sentience_claimed", ctypes.c_uint8),
        ("zoe_clone_claimed", ctypes.c_uint8),
        ("l5_agi_qualified", ctypes.c_uint8),
        ("pad1", ctypes.c_uint8),
    ]


class DriXhdiTarget(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8),
        ("locked", ctypes.c_uint8),
        ("stopped", ctypes.c_uint8),
        ("major", ctypes.c_uint16),
        ("minor", ctypes.c_uint16),
        ("reserve_key", ctypes.c_uint16),
        ("pad0", ctypes.c_uint16),
        ("blocksize", ctypes.c_uint32),
        ("blocks", ctypes.c_uint32),
        ("device_flags", ctypes.c_uint32),
        ("product_name", ctypes.c_char * 41),
    ]


class DriXhdiDev(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("inaccessible", ctypes.c_uint8),
        ("bios_dev", ctypes.c_uint16),
        ("major", ctypes.c_uint16),
        ("minor", ctypes.c_uint16),
        ("start_sector", ctypes.c_uint32),
        ("blocks", ctypes.c_uint32),
        ("recsiz", ctypes.c_uint16),
        ("clsiz", ctypes.c_uint16),
        ("partid", ctypes.c_char * 4),
    ]


class DriXhdiCtx(ctypes.Structure):
    _fields_ = [
        ("magic_prefix", ctypes.c_uint32),
        ("version", ctypes.c_uint16),
        ("ahdi_version", ctypes.c_uint16),
        ("max_ipl", ctypes.c_uint16),
        ("next_key", ctypes.c_uint16),
        ("driver_name", ctypes.c_char * 17),
        ("driver_ver", ctypes.c_char * 7),
        ("company", ctypes.c_char * 17),
        ("chained_cookies", ctypes.c_uint32 * 4),
        ("chain_count", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8 * 3),
        ("targets", DriXhdiTarget * 8),
        ("devs", DriXhdiDev * 16),
        ("rw_reads", ctypes.c_uint32),
        ("rw_writes", ctypes.c_uint32),
        ("advisory_only", ctypes.c_uint8),
        ("clinical_action_authorized", ctypes.c_uint8),
        ("cure_claim", ctypes.c_uint8),
        ("wet_lab_validation_required", ctypes.c_uint8),
        ("sentience_claimed", ctypes.c_uint8),
        ("zoe_clone_claimed", ctypes.c_uint8),
        ("l5_agi_qualified", ctypes.c_uint8),
        ("pad1", ctypes.c_uint8),
    ]


class DriUmLink(ctypes.Structure):
    _fields_ = [
        ("user_name", ctypes.c_char * 32),
        ("dest_path", ctypes.c_char * 64),
        ("is_auto", ctypes.c_uint8),
        ("active", ctypes.c_uint8),
    ]


class DriUnixmode(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint16),
        ("dot_char", ctypes.c_char),
        ("root_drive", ctypes.c_char),
        ("links", DriUmLink * 16),
        ("link_count", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8 * 3),
    ]


class DriDinfWin(ctypes.Structure):
    _fields_ = [
        ("hs", ctypes.c_uint8),
        ("vs", ctypes.c_uint8),
        ("x", ctypes.c_uint8),
        ("y", ctypes.c_uint8),
        ("w", ctypes.c_uint8),
        ("h", ctypes.c_uint8),
        ("open_flag", ctypes.c_uint8),
        ("path", ctypes.c_char * 64),
    ]


class DriDinfRule(ctypes.Structure):
    _fields_ = [
        ("tag", ctypes.c_char),
        ("icon1", ctypes.c_uint8),
        ("icon2", ctypes.c_uint8),
        ("app", ctypes.c_char * 48),
        ("mask", ctypes.c_char * 24),
    ]


class DriDinf(ctypes.Structure):
    _fields_ = [
        ("pref_byte", ctypes.c_uint8),
        ("res_byte", ctypes.c_uint8),
        ("text_view", ctypes.c_uint8),
        ("sort_mode", ctypes.c_uint8),
        ("confirm_delete", ctypes.c_uint8),
        ("confirm_copy", ctypes.c_uint8),
        ("dclick_rate", ctypes.c_uint8),
        ("mouse_disabled_hazard", ctypes.c_uint8),
        ("active_win_index", ctypes.c_int16),
        ("win_count", ctypes.c_uint16),
        ("rule_count", ctypes.c_uint16),
        ("wins", DriDinfWin * 8),
        ("rules", DriDinfRule * 32),
    ]


class DriGrect(ctypes.Structure):
    _fields_ = [
        ("g_x", ctypes.c_int16),
        ("g_y", ctypes.c_int16),
        ("g_w", ctypes.c_int16),
        ("g_h", ctypes.c_int16),
    ]


class DriFormHot(ctypes.Structure):
    _fields_ = [
        ("hot_obj", ctypes.c_int16),
        ("m1_exit", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8),
        ("hot_rect", DriGrect),
    ]


class DriOrenColrwd(ctypes.Structure):
    _fields_ = [
        ("bgc", ctypes.c_uint8),
        ("fill_interior", ctypes.c_uint8),
        ("fill_style", ctypes.c_uint8),
        ("chc", ctypes.c_uint8),
        ("bdc", ctypes.c_uint8),
        ("border_width", ctypes.c_int8),
        ("pad0", ctypes.c_uint8 * 2),
    ]


class DriFormAlert(ctypes.Structure):
    _fields_ = [
        ("icon_id", ctypes.c_uint8),
        ("line_count", ctypes.c_uint8),
        ("button_count", ctypes.c_uint8),
        ("default_button", ctypes.c_uint8),
        ("lines", (ctypes.c_char * 41) * 5),
        ("buttons", (ctypes.c_char * 21) * 3),
    ]


class DriAesMenuEx(ctypes.Structure):
    _fields_ = [
        ("mn_tree_root", ctypes.c_int16),
        ("mn_menu", ctypes.c_int16),
        ("mn_item", ctypes.c_int16),
        ("mn_scroll", ctypes.c_int16),
        ("mn_keystate", ctypes.c_uint16),
    ]


# ---------------------------------------------------------------------------
# 1. AtariBlitterC99 -> libdri_atari_blitter.so
# ---------------------------------------------------------------------------

class AtariBlitterC99:
    """ctypes FFI wrapper for the zero-heap C99 Atari ST BLiTTER ($FF8A00..$FF8A3D)."""

    def __init__(self, so_path: Path | str | None = None) -> None:
        self.so_path = Path(so_path) if so_path is not None else LIB_BLITTER_SO
        if not self.so_path.is_file():
            raise FileNotFoundError(f"Missing C99 shared library: {self.so_path}")
        self._lib = ctypes.CDLL(str(self.so_path))
        self._bind()
        c_sz = int(self._lib.dri_blitter_size())
        py_sz = ctypes.sizeof(DriBlitterState)
        if c_sz != py_sz:
            raise RuntimeError(f"dri_blitter_t ABI mismatch: C={c_sz} != Python={py_sz}")
        self.state = DriBlitterState()
        self.init()

    def _bind(self) -> None:
        lib = self._lib
        blt_p = ctypes.POINTER(DriBlitterState)
        u16_p = ctypes.POINTER(ctypes.c_uint16)
        u32_p = ctypes.POINTER(ctypes.c_uint32)
        u8_p = ctypes.POINTER(ctypes.c_uint8)

        lib.dri_blitter_size.argtypes = []
        lib.dri_blitter_size.restype = ctypes.c_size_t

        lib.dri_blitter_init.argtypes = [blt_p]
        lib.dri_blitter_init.restype = ctypes.c_int32

        lib.dri_blitter_eval_hop.argtypes = [ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_blitter_eval_hop.restype = ctypes.c_uint16

        lib.dri_blitter_eval_op.argtypes = [ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_blitter_eval_op.restype = ctypes.c_uint16

        lib.dri_blitter_op_needs_dst.argtypes = [ctypes.c_uint8]
        lib.dri_blitter_op_needs_dst.restype = ctypes.c_int32

        lib.dri_blitter_skew_flags.argtypes = [
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.c_uint16,
            ctypes.c_uint16,
        ]
        lib.dri_blitter_skew_flags.restype = ctypes.c_uint8

        lib.dri_blitter_calc_endmasks.argtypes = [ctypes.c_uint16, ctypes.c_uint16, u16_p, u16_p, u16_p]
        lib.dri_blitter_calc_endmasks.restype = None

        lib.dri_blitter_write_u16.argtypes = [blt_p, ctypes.c_uint32, ctypes.c_uint16]
        lib.dri_blitter_write_u16.restype = ctypes.c_int32
        lib.dri_blitter_read_u16.argtypes = [blt_p, ctypes.c_uint32, u16_p]
        lib.dri_blitter_read_u16.restype = ctypes.c_int32

        lib.dri_blitter_write_u32.argtypes = [blt_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_blitter_write_u32.restype = ctypes.c_int32
        lib.dri_blitter_read_u32.argtypes = [blt_p, ctypes.c_uint32, u32_p]
        lib.dri_blitter_read_u32.restype = ctypes.c_int32

        lib.dri_blitter_write_u8.argtypes = [blt_p, ctypes.c_uint32, ctypes.c_uint8]
        lib.dri_blitter_write_u8.restype = ctypes.c_int32
        lib.dri_blitter_read_u8.argtypes = [blt_p, ctypes.c_uint32, u8_p]
        lib.dri_blitter_read_u8.restype = ctypes.c_int32

        lib.dri_blitter_isr_pause.argtypes = [blt_p]
        lib.dri_blitter_isr_pause.restype = ctypes.c_int32
        lib.dri_blitter_isr_restore.argtypes = [blt_p]
        lib.dri_blitter_isr_restore.restype = ctypes.c_int32

        lib.dri_blitter_step_word.argtypes = [blt_p, ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_blitter_step_word.restype = ctypes.c_int32

        lib.dri_blitter_run.argtypes = [blt_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_blitter_run.restype = ctypes.c_int32

        lib.dri_blitter_restart_7cycle.argtypes = [blt_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, u32_p]
        lib.dri_blitter_restart_7cycle.restype = ctypes.c_int32

        lib.dri_blitter_blit_it.argtypes = [
            blt_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(DriBlitItParams),
        ]
        lib.dri_blitter_blit_it.restype = ctypes.c_int32

    def size(self) -> int:
        return int(self._lib.dri_blitter_size())

    def init(self) -> int:
        return int(self._lib.dri_blitter_init(ctypes.byref(self.state)))

    def eval_hop(self, hop: int, src: int, halftone_word: int) -> int:
        return int(self._lib.dri_blitter_eval_hop(hop & 0xFF, src & 0xFFFF, halftone_word & 0xFFFF))

    def eval_op(self, op: int, hop_out: int, dst: int) -> int:
        return int(self._lib.dri_blitter_eval_op(op & 0xFF, hop_out & 0xFFFF, dst & 0xFFFF))

    def op_needs_dst(self, op: int) -> bool:
        return bool(self._lib.dri_blitter_op_needs_dst(op & 0xFF))

    def skew_flags(
        self,
        src_x_mod16: int,
        dst_x_mod16: int,
        src_span_words: int,
        dst_span_words: int,
    ) -> int:
        return int(
            self._lib.dri_blitter_skew_flags(
                src_x_mod16 & 0xFF,
                dst_x_mod16 & 0xFF,
                src_span_words & 0xFFFF,
                dst_span_words & 0xFFFF,
            )
        )

    def calc_endmasks(self, dst_xmin: int, width: int) -> tuple[int, int, int]:
        em1, em2, em3 = ctypes.c_uint16(0), ctypes.c_uint16(0), ctypes.c_uint16(0)
        self._lib.dri_blitter_calc_endmasks(
            dst_xmin & 0xFFFF,
            width & 0xFFFF,
            ctypes.byref(em1),
            ctypes.byref(em2),
            ctypes.byref(em3),
        )
        return (int(em1.value), int(em2.value), int(em3.value))

    def write_u16(self, offset: int, val: int) -> int:
        return int(self._lib.dri_blitter_write_u16(ctypes.byref(self.state), offset & 0xFFFFFFFF, val & 0xFFFF))

    def read_u16(self, offset: int) -> tuple[int, int]:
        out = ctypes.c_uint16(0)
        rc = int(self._lib.dri_blitter_read_u16(ctypes.byref(self.state), offset & 0xFFFFFFFF, ctypes.byref(out)))
        return (rc, int(out.value))

    def write_u32(self, offset: int, val: int) -> int:
        return int(self._lib.dri_blitter_write_u32(ctypes.byref(self.state), offset & 0xFFFFFFFF, val & 0xFFFFFFFF))

    def read_u32(self, offset: int) -> tuple[int, int]:
        out = ctypes.c_uint32(0)
        rc = int(self._lib.dri_blitter_read_u32(ctypes.byref(self.state), offset & 0xFFFFFFFF, ctypes.byref(out)))
        return (rc, int(out.value))

    def write_u8(self, offset: int, val: int) -> int:
        return int(self._lib.dri_blitter_write_u8(ctypes.byref(self.state), offset & 0xFFFFFFFF, val & 0xFF))

    def read_u8(self, offset: int) -> tuple[int, int]:
        out = ctypes.c_uint8(0)
        rc = int(self._lib.dri_blitter_read_u8(ctypes.byref(self.state), offset & 0xFFFFFFFF, ctypes.byref(out)))
        return (rc, int(out.value))

    def isr_pause(self) -> int:
        return int(self._lib.dri_blitter_isr_pause(ctypes.byref(self.state)))

    def isr_restore(self) -> int:
        return int(self._lib.dri_blitter_isr_restore(ctypes.byref(self.state)))

    def _ram_ptr(self, ram: bytearray) -> tuple[ctypes.Array[ctypes.c_uint8], int]:
        buf = (ctypes.c_uint8 * len(ram)).from_buffer(ram)
        return (buf, len(ram))

    def run(self, ram: bytearray, max_words: int = 0) -> int:
        buf, sz = self._ram_ptr(ram)
        return int(self._lib.dri_blitter_run(ctypes.byref(self.state), ctypes.addressof(buf), sz, max_words))

    def restart_7cycle(self, ram: bytearray, max_bursts: int = 0) -> tuple[int, int]:
        buf, sz = self._ram_ptr(ram)
        restarts = ctypes.c_uint32(0)
        rc = int(
            self._lib.dri_blitter_restart_7cycle(
                ctypes.byref(self.state),
                ctypes.addressof(buf),
                sz,
                max_bursts,
                ctypes.byref(restarts),
            )
        )
        return (rc, int(restarts.value))

    def blit_it(self, ram: bytearray, params: DriBlitItParams | Mapping[str, Any]) -> int:
        if isinstance(params, Mapping):
            p = DriBlitItParams(
                src_form=int(params.get("src_form", 0)),
                src_nxwd=int(params.get("src_nxwd", 2)),
                src_nxln=int(params.get("src_nxln", 8)),
                src_nxpl=int(params.get("src_nxpl", 2)),
                src_xmin=int(params.get("src_xmin", 0)),
                src_ymin=int(params.get("src_ymin", 0)),
                dst_form=int(params.get("dst_form", 0)),
                dst_nxwd=int(params.get("dst_nxwd", 2)),
                dst_nxln=int(params.get("dst_nxln", 8)),
                dst_nxpl=int(params.get("dst_nxpl", 2)),
                dst_xmin=int(params.get("dst_xmin", 0)),
                dst_ymin=int(params.get("dst_ymin", 0)),
                width=int(params.get("width", 16)),
                height=int(params.get("height", 1)),
                planes=int(params.get("planes", 1)),
                hop=int(params.get("hop", DRI_BLIT_HOP_SOURCE)),
                op=int(params.get("op", 3)),
                hog=int(params.get("hog", 1)),
                smudge=int(params.get("smudge", 0)),
            )
        else:
            p = params
        buf, sz = self._ram_ptr(ram)
        return int(self._lib.dri_blitter_blit_it(ctypes.byref(self.state), ctypes.addressof(buf), sz, ctypes.byref(p)))

    def telemetry(self) -> dict[str, Any]:
        st = self.state
        return {
            "src_reads": int(st.src_reads),
            "dst_rmw_reads": int(st.dst_rmw_reads),
            "dst_writes": int(st.dst_writes),
            "cycles_total": int(st.cycles_total),
            "bus_yields": int(st.bus_yields),
            "busy": bool(st.line_ctrl & DRI_BLIT_LINE_BUSY),
            "line_num": int(st.line_ctrl & 0x0F),
            "hop": int(st.hop),
            "op": int(st.op),
            "skew": int(st.skew),
            "constitutional": {
                "advisory_only": bool(st.advisory_only),
                "clinical_action_authorized": bool(st.clinical_action_authorized),
                "cure_claim": bool(st.cure_claim),
                "wet_lab_validation_required": bool(st.wet_lab_validation_required),
                "sentience_claimed": bool(st.sentience_claimed),
                "zoe_clone_claimed": bool(st.zoe_clone_claimed),
                "l5_agi_qualified": bool(st.l5_agi_qualified),
            },
        }

    def run_demo_blit(
        self,
        *,
        hop: int = DRI_BLIT_HOP_SRC_AND_HT,
        op: int = 3,
        skew: int = 4,
        fxsr: bool = False,
        nfsr: bool = True,
        hog: bool = False,
        smudge: bool = False,
        width_words: int = 4,
        lines: int = 4,
        endmask1: int = 0xFFFF,
        endmask2: int = 0xFFFF,
        endmask3: int = 0xFFFF,
        halftone_words: Sequence[int] | None = None,
        src_words: Sequence[int] | None = None,
        dst_words: Sequence[int] | None = None,
        use_restart_7cycle: bool = False,
    ) -> dict[str, Any]:
        """Run a deterministic Atari ST $FF8A00 BLiTTER transfer and return RAM hex + cycle telemetry."""
        self.init()
        w_cnt = max(1, min(16, int(width_words)))
        y_cnt = max(1, min(16, int(lines)))
        hop_v = int(hop) & 0x03
        op_v = int(op) & 0x0F
        skew_v = int(skew) & 0x0F

        ht = list(halftone_words) if halftone_words is not None else [
            0xAAAA if (i % 2 == 0) else 0x5555 for i in range(16)
        ]
        for idx in range(16):
            self.write_u16(idx * 2, int(ht[idx % len(ht)]) & 0xFFFF)

        words_per_region = max(32, (w_cnt + 2) * y_cnt)
        region_bytes = words_per_region * 2
        ram = bytearray(region_bytes * 2)
        src_base = 0
        dst_base = region_bytes

        s_pat = list(src_words) if src_words is not None else [
            ((0xF000 | ((i * 0x135) & 0x0FFF)) & 0xFFFF) for i in range(words_per_region)
        ]
        d_pat = list(dst_words) if dst_words is not None else [
            ((0x0F00 | ((i * 0x024) & 0x00FF)) & 0xFFFF) for i in range(words_per_region)
        ]
        for i in range(words_per_region):
            struct.pack_into(">H", ram, src_base + i * 2, int(s_pat[i % len(s_pat)]) & 0xFFFF)
            struct.pack_into(">H", ram, dst_base + i * 2, int(d_pat[i % len(d_pat)]) & 0xFFFF)

        active_bytes = w_cnt * y_cnt * 2
        before_ram_hex = ram[dst_base : dst_base + active_bytes].hex().upper()
        src_ram_hex = ram[src_base : src_base + active_bytes].hex().upper()

        self.write_u16(DRI_BLIT_REG_SRC_XINC, 2)
        self.write_u16(DRI_BLIT_REG_SRC_YINC, 2)
        self.write_u32(DRI_BLIT_REG_SRC_ADDR, src_base)
        self.write_u16(DRI_BLIT_REG_ENDMASK1, endmask1 & 0xFFFF)
        self.write_u16(DRI_BLIT_REG_ENDMASK2, endmask2 & 0xFFFF)
        self.write_u16(DRI_BLIT_REG_ENDMASK3, endmask3 & 0xFFFF)
        self.write_u16(DRI_BLIT_REG_DST_XINC, 2)
        self.write_u16(DRI_BLIT_REG_DST_YINC, 2)
        self.write_u32(DRI_BLIT_REG_DST_ADDR, dst_base)
        self.write_u16(DRI_BLIT_REG_X_COUNT, w_cnt)
        self.write_u16(DRI_BLIT_REG_Y_COUNT, y_cnt)
        self.write_u8(DRI_BLIT_REG_HOP, hop_v)
        self.write_u8(DRI_BLIT_REG_OP, op_v)

        skew_reg = skew_v | (DRI_BLIT_SKEW_FXSR if fxsr else 0) | (DRI_BLIT_SKEW_NFSR if nfsr else 0)
        self.write_u8(DRI_BLIT_REG_SKEW, skew_reg)

        line_ctrl = DRI_BLIT_LINE_BUSY | (DRI_BLIT_LINE_HOG if hog else 0) | (DRI_BLIT_LINE_SMUDGE if smudge else 0)
        self.write_u8(DRI_BLIT_REG_LINE_CTRL, line_ctrl)

        restarts_7cycle = 0
        if use_restart_7cycle:
            rc, restarts_7cycle = self.restart_7cycle(ram)
        else:
            rc = self.run(ram)

        after_ram_hex = ram[dst_base : dst_base + active_bytes].hex().upper()
        tel = self.telemetry()
        out: dict[str, Any] = {
            "ok": rc == DRI_BLIT_OK,
            "rc": rc,
            "sizeof_bytes": self.size(),
            "config": {
                "hop": hop_v,
                "op": op_v,
                "skew": skew_v,
                "fxsr": bool(fxsr),
                "nfsr": bool(nfsr),
                "hog": bool(hog),
                "smudge": bool(smudge),
                "width_words": w_cnt,
                "lines": y_cnt,
                "endmasks": [endmask1 & 0xFFFF, endmask2 & 0xFFFF, endmask3 & 0xFFFF],
                "use_restart_7cycle": bool(use_restart_7cycle),
            },
            "src_ram_hex": src_ram_hex,
            "before_ram_hex": before_ram_hex,
            "after_ram_hex": after_ram_hex,
            "src_reads": tel["src_reads"],
            "dst_rmw_reads": tel["dst_rmw_reads"],
            "dst_writes": tel["dst_writes"],
            "cycles_total": tel["cycles_total"],
            "bus_yields": tel["bus_yields"],
            "restarts_7cycle": restarts_7cycle,
            "busy": tel["busy"],
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }
        out["sha384"] = _canonical_sha384(out)
        return out


# ---------------------------------------------------------------------------
# 2. GemdosExecC99 -> libdri_gemdos_exec.so
# ---------------------------------------------------------------------------

class GemdosExecC99:
    """ctypes FFI wrapper for the zero-heap C99 GEMDOS/ARGV/Pexec/0x601A/BPB/CODEHeads kernel."""

    def __init__(self, so_path: Path | str | None = None, *, tpa_bytes: int = 1048576) -> None:
        self.so_path = Path(so_path) if so_path is not None else LIB_GEMDOS_SO
        if not self.so_path.is_file():
            raise FileNotFoundError(f"Missing C99 shared library: {self.so_path}")
        self._lib = ctypes.CDLL(str(self.so_path))
        self._bind()
        c_sz = int(self._lib.dri_gemdos_ctx_size())
        py_sz = ctypes.sizeof(DriGemdosCtx)
        if c_sz != py_sz:
            raise RuntimeError(f"dri_gemdos_ctx_t ABI mismatch: C={c_sz} != Python={py_sz}")
        self.ctx = DriGemdosCtx()
        self.init(tpa_bytes)

    def _bind(self) -> None:
        lib = self._lib
        ctx_p = ctypes.POINTER(DriGemdosCtx)
        u8_p = ctypes.POINTER(ctypes.c_uint8)
        u16_p = ctypes.POINTER(ctypes.c_uint16)
        u32_p = ctypes.POINTER(ctypes.c_uint32)
        i16_p = ctypes.POINTER(ctypes.c_int16)
        char_pp = ctypes.POINTER(ctypes.c_char_p)

        lib.dri_gemdos_ctx_size.argtypes = []
        lib.dri_gemdos_ctx_size.restype = ctypes.c_size_t

        lib.dri_gemdos_init.argtypes = [ctx_p, ctypes.c_uint32]
        lib.dri_gemdos_init.restype = ctypes.c_int32

        lib.dri_gemdos_malloc.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_int32, u32_p]
        lib.dri_gemdos_malloc.restype = ctypes.c_int32

        lib.dri_gemdos_mfree.argtypes = [ctx_p, ctypes.c_uint32]
        lib.dri_gemdos_mfree.restype = ctypes.c_int32

        lib.dri_gemdos_mshrink.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint32]
        lib.dri_gemdos_mshrink.restype = ctypes.c_int32

        lib.dri_gemdos_free_bytes.argtypes = [ctx_p]
        lib.dri_gemdos_free_bytes.restype = ctypes.c_uint32

        lib.dri_gemdos_owner_block_count.argtypes = [ctx_p, ctypes.c_uint16]
        lib.dri_gemdos_owner_block_count.restype = ctypes.c_uint32

        lib.dri_gemdos_fdup.argtypes = [ctx_p, ctypes.c_int16, i16_p]
        lib.dri_gemdos_fdup.restype = ctypes.c_int32

        lib.dri_gemdos_fforce.argtypes = [ctx_p, ctypes.c_int16, ctypes.c_int16]
        lib.dri_gemdos_fforce.restype = ctypes.c_int32

        lib.dri_gemdos_pexec.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            ctypes.c_char_p,
            u8_p,
            u8_p,
            ctypes.c_uint16,
            u16_p,
        ]
        lib.dri_gemdos_pexec.restype = ctypes.c_int32

        lib.dri_gemdos_pterm.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_gemdos_pterm.restype = ctypes.c_int32

        lib.dri_gemdos_ptermres.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint16]
        lib.dri_gemdos_ptermres.restype = ctypes.c_int32

        lib.dri_argv_pack.argtypes = [
            ctypes.c_char_p,
            char_pp,
            ctypes.c_uint16,
            char_pp,
            ctypes.c_uint16,
            u8_p,
            u8_p,
            ctypes.c_uint32,
            u32_p,
        ]
        lib.dri_argv_pack.restype = ctypes.c_int32

        lib.dri_argv_parse.argtypes = [
            u8_p,
            u8_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            u32_p,
            ctypes.c_uint16,
            u16_p,
            u8_p,
            u8_p,
        ]
        lib.dri_argv_parse.restype = ctypes.c_int32

        lib.dri_prg_parse_header.argtypes = [u8_p, ctypes.c_uint32, ctypes.POINTER(DriPrgHdr)]
        lib.dri_prg_parse_header.restype = ctypes.c_int32

        lib.dri_prg_relocate.argtypes = [u8_p, ctypes.c_uint32, ctypes.c_uint32, u8_p, ctypes.c_uint32, u32_p]
        lib.dri_prg_relocate.restype = ctypes.c_int32

        lib.dri_bpb_cluster_to_lsn.argtypes = [ctypes.POINTER(DriBpb), ctypes.c_uint16]
        lib.dri_bpb_cluster_to_lsn.restype = ctypes.c_uint32

        lib.dri_bpb_first_fat_sector.argtypes = [ctypes.POINTER(DriBpb)]
        lib.dri_bpb_first_fat_sector.restype = ctypes.c_uint16

        lib.dri_bpb_root_dir_sector.argtypes = [ctypes.POINTER(DriBpb)]
        lib.dri_bpb_root_dir_sector.restype = ctypes.c_uint16

        lib.dri_fat_is_eof.argtypes = [ctypes.c_uint16, ctypes.c_uint8]
        lib.dri_fat_is_eof.restype = ctypes.c_int32

        lib.dri_vbi_install.argtypes = [ctx_p, ctypes.c_uint32, u8_p]
        lib.dri_vbi_install.restype = ctypes.c_int32

        lib.dri_vbi_remove.argtypes = [ctx_p, ctypes.c_uint32]
        lib.dri_vbi_remove.restype = ctypes.c_int32

        lib.dri_cmdments_audit.argtypes = [
            ctx_p,
            u32_p,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(DriCmdmentsReport),
        ]
        lib.dri_cmdments_audit.restype = ctypes.c_int32

    def size(self) -> int:
        return int(self._lib.dri_gemdos_ctx_size())

    def init(self, tpa_bytes: int = 1048576) -> int:
        return int(self._lib.dri_gemdos_init(ctypes.byref(self.ctx), int(tpa_bytes)))

    def malloc(self, owner_pid: int, amount: int) -> tuple[int, int]:
        out = ctypes.c_uint32(0)
        rc = int(self._lib.dri_gemdos_malloc(ctypes.byref(self.ctx), owner_pid & 0xFFFF, int(amount), ctypes.byref(out)))
        return (rc, int(out.value))

    def mfree(self, addr: int) -> int:
        return int(self._lib.dri_gemdos_mfree(ctypes.byref(self.ctx), addr & 0xFFFFFFFF))

    def mshrink(self, addr: int, new_size: int, zero_pad: int = 0) -> int:
        return int(
            self._lib.dri_gemdos_mshrink(
                ctypes.byref(self.ctx),
                zero_pad & 0xFFFF,
                addr & 0xFFFFFFFF,
                new_size & 0xFFFFFFFF,
            )
        )

    def free_bytes(self) -> int:
        return int(self._lib.dri_gemdos_free_bytes(ctypes.byref(self.ctx)))

    def owner_block_count(self, owner_pid: int) -> int:
        return int(self._lib.dri_gemdos_owner_block_count(ctypes.byref(self.ctx), owner_pid & 0xFFFF))

    def fdup(self, stdh: int) -> tuple[int, int]:
        out = ctypes.c_int16(-1)
        rc = int(self._lib.dri_gemdos_fdup(ctypes.byref(self.ctx), int(stdh), ctypes.byref(out)))
        return (rc, int(out.value))

    def fforce(self, stdh: int, nonstdh: int) -> int:
        return int(self._lib.dri_gemdos_fforce(ctypes.byref(self.ctx), int(stdh), int(nonstdh)))

    def pexec(
        self,
        mode: int,
        path: str = "",
        cmdlin: bytes | bytearray | None = None,
        env: bytes | bytearray | None = None,
        existing_pid: int = 0,
    ) -> tuple[int, int]:
        out_pid = ctypes.c_uint16(0)
        c_path = path.encode("ascii", errors="ignore") if path else None
        cmd_ptr = None
        if cmdlin is not None:
            padded = bytes(cmdlin)[:128].ljust(128, b"\x00")
            cmd_buf = (ctypes.c_uint8 * 128).from_buffer_copy(padded)
            cmd_ptr = ctypes.cast(cmd_buf, ctypes.POINTER(ctypes.c_uint8))
        env_ptr = None
        if env is not None and len(env) > 0:
            env_buf = (ctypes.c_uint8 * len(env)).from_buffer_copy(bytes(env))
            env_ptr = ctypes.cast(env_buf, ctypes.POINTER(ctypes.c_uint8))
        rc = int(
            self._lib.dri_gemdos_pexec(
                ctypes.byref(self.ctx),
                mode & 0xFFFF,
                c_path,
                cmd_ptr,
                env_ptr,
                existing_pid & 0xFFFF,
                ctypes.byref(out_pid),
            )
        )
        return (rc, int(out_pid.value))

    def pterm(self, pid: int, exit_code: int = 0) -> int:
        return int(self._lib.dri_gemdos_pterm(ctypes.byref(self.ctx), pid & 0xFFFF, exit_code & 0xFFFF))

    def ptermres(self, pid: int, keep_bytes: int, exit_code: int = 0) -> int:
        return int(
            self._lib.dri_gemdos_ptermres(
                ctypes.byref(self.ctx),
                pid & 0xFFFF,
                keep_bytes & 0xFFFFFFFF,
                exit_code & 0xFFFF,
            )
        )

    def argv_pack(
        self,
        child_name: str,
        args: Sequence[str],
        base_env: Sequence[str] | Mapping[str, str] | None = None,
        env_cap: int = 4096,
    ) -> tuple[int, bytes, bytes]:
        c_child = child_name.encode("ascii", errors="ignore")
        enc_args = [str(a).encode("ascii", errors="ignore") for a in args]
        argc = len(enc_args)
        argv_arr = (ctypes.c_char_p * max(1, argc))(*enc_args) if argc > 0 else None

        env_list: list[bytes] = []
        if isinstance(base_env, Mapping):
            env_list = [f"{k}={v}".encode("ascii", errors="ignore") for k, v in base_env.items()]
        elif base_env is not None:
            env_list = [str(e).encode("ascii", errors="ignore") for e in base_env]
        env_cnt = len(env_list)
        env_arr = (ctypes.c_char_p * max(1, env_cnt))(*env_list) if env_cnt > 0 else None

        tail_buf = (ctypes.c_uint8 * 128)()
        env_buf = (ctypes.c_uint8 * env_cap)()
        out_len = ctypes.c_uint32(0)

        rc = int(
            self._lib.dri_argv_pack(
                c_child,
                argv_arr,
                argc,
                env_arr,
                env_cnt,
                tail_buf,
                env_buf,
                env_cap,
                ctypes.byref(out_len),
            )
        )
        return (rc, bytes(tail_buf), bytes(env_buf[: int(out_len.value)]))

    def argv_parse(
        self,
        tail: bytes | bytearray,
        env_bytes: bytes | bytearray,
        *,
        dta_addr: int = 0x00100080,
        basepage_addr: int = 0x00100000,
        max_args: int = 64,
    ) -> dict[str, Any]:
        padded_tail = bytes(tail)[:128].ljust(128, b"\x00")
        tail_buf = (ctypes.c_uint8 * 128).from_buffer_copy(padded_tail)
        raw_env = bytes(env_bytes)
        env_len = len(raw_env)
        env_buf = (ctypes.c_uint8 * max(1, env_len)).from_buffer_copy(raw_env if env_len > 0 else b"\x00")
        env_ptr = env_buf if env_len > 0 else None

        offsets = (ctypes.c_uint32 * max_args)()
        out_argc = ctypes.c_uint16(0)
        out_used = ctypes.c_uint8(0)
        out_dta = ctypes.c_uint8(0)

        rc = int(
            self._lib.dri_argv_parse(
                tail_buf,
                env_ptr,
                env_len,
                dta_addr & 0xFFFFFFFF,
                basepage_addr & 0xFFFFFFFF,
                offsets,
                max_args,
                ctypes.byref(out_argc),
                ctypes.byref(out_used),
                ctypes.byref(out_dta),
            )
        )
        argc_v = int(out_argc.value)
        used_argv = bool(out_used.value)
        dta_hazard = bool(out_dta.value)
        trunc_env = bytes(env_buf[:env_len]) if env_len > 0 else b""
        off_list = [int(offsets[i]) for i in range(min(argc_v, max_args))]

        parsed_args: list[str] = []
        if used_argv:
            for off in off_list:
                end = raw_env.find(b"\x00", off)
                if end < 0:
                    end = env_len
                parsed_args.append(raw_env[off:end].decode("ascii", errors="replace"))
        else:
            lim = min(padded_tail[0], 125)
            for off in off_list:
                end = off
                while end <= lim and padded_tail[end] not in (0, ord("\r"), ord(" ")):
                    end += 1
                parsed_args.append(padded_tail[off:end].decode("ascii", errors="replace"))

        return {
            "ok": rc == DRI_GD_E_OK,
            "rc": rc,
            "argc": argc_v,
            "args": parsed_args,
            "arg_offsets": off_list,
            "used_argv": used_argv,
            "dta_hazard": dta_hazard,
            "truncated_env_bytes": trunc_env,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }

    def pack_and_parse_argv(
        self,
        child_name: str,
        args: Sequence[str],
        base_env: Sequence[str] | Mapping[str, str] | None = None,
        *,
        dta_addr: int = 0x00100080,
        basepage_addr: int = 0x00100000,
    ) -> dict[str, Any]:
        """Pack an Atari 1990 0x7F ARGV= block and verify round-trip decoding + DTA hazard flag."""
        rc, tail, env_bytes = self.argv_pack(child_name, args, base_env=base_env)
        if rc != DRI_GD_E_OK:
            return {
                "ok": False,
                "rc": rc,
                "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                **CONSTITUTIONAL_INVARIANTS,
            }
        parsed = self.argv_parse(tail, env_bytes, dta_addr=dta_addr, basepage_addr=basepage_addr)
        tail_preview = tail[1 : tail.find(b"\x00", 1)].decode("ascii", errors="replace")
        # Extract surviving pre-ARGV env strings after in-place truncation
        trunc_raw = parsed["truncated_env_bytes"]
        pre_env: list[str] = []
        pos = 0
        while pos < len(trunc_raw) and trunc_raw[pos] != 0:
            nxt = trunc_raw.find(b"\x00", pos)
            if nxt < 0:
                break
            pre_env.append(trunc_raw[pos:nxt].decode("ascii", errors="replace"))
            pos = nxt + 1

        return {
            "ok": bool(parsed["ok"]),
            "rc": parsed["rc"],
            "child_name": child_name,
            "tail_len_byte": int(tail[0]),
            "sentinel_0x7f": int(tail[0]) == DRI_ARGV_SENTINEL,
            "tail_preview": tail_preview,
            "env_len": len(env_bytes),
            "argc": parsed["argc"],
            "args": parsed["args"],
            "used_argv": parsed["used_argv"],
            "dta_hazard": parsed["dta_hazard"],
            "base_env_preserved": pre_env,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }

    def prg_parse_header(self, data: bytes) -> tuple[int, dict[str, Any]]:
        raw = bytes(data)
        buf = (ctypes.c_uint8 * max(1, len(raw))).from_buffer_copy(raw if raw else b"\x00")
        hdr = DriPrgHdr()
        rc = int(self._lib.dri_prg_parse_header(buf, len(raw), ctypes.byref(hdr)))
        sym_names = {0: "none", 1: "DRI-14B", 2: "MWC-l.out"}
        info = {
            "magic": int(hdr.magic),
            "magic_hex": f"0x{int(hdr.magic):04X}",
            "tlen": int(hdr.tlen),
            "dlen": int(hdr.dlen),
            "blen": int(hdr.blen),
            "slen": int(hdr.slen),
            "res1": int(hdr.res1),
            "prgflags": int(hdr.prgflags),
            "absflag": int(hdr.absflag),
            "sym_format": int(hdr.sym_format),
            "sym_format_name": sym_names.get(int(hdr.sym_format), "unknown"),
            "sym_count": int(hdr.sym_count),
            "reloc_offset": int(hdr.reloc_offset),
        }
        return (rc, info)

    def prg_relocate(self, data: bytes, text_base: int = 0x00100000) -> tuple[int, bytes, int]:
        rc_h, hdr = self.prg_parse_header(data)
        if rc_h != DRI_GD_E_OK:
            return (rc_h, b"", 0)
        seg_len = hdr["tlen"] + hdr["dlen"]
        raw = bytes(data)
        in_buf = (ctypes.c_uint8 * max(1, len(raw))).from_buffer_copy(raw)
        out_buf = (ctypes.c_uint8 * max(1, seg_len))()
        fixups = ctypes.c_uint32(0)
        rc = int(
            self._lib.dri_prg_relocate(
                in_buf,
                len(raw),
                text_base & 0xFFFFFFFF,
                out_buf,
                seg_len,
                ctypes.byref(fixups),
            )
        )
        return (rc, bytes(out_buf[:seg_len]), int(fixups.value))

    def inspect_prg_bytes(self, data: bytes, text_base: int = 0x00100000) -> dict[str, Any]:
        """Parse a DRI 0x601A executable image and apply TOS relocation fixups via C99."""
        rc_h, hdr = self.prg_parse_header(data)
        if rc_h != DRI_GD_E_OK:
            return {
                "ok": False,
                "rc": rc_h,
                "error": f"Invalid DRI 0x601A executable (rc={rc_h})",
                "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                **CONSTITUTIONAL_INVARIANTS,
            }
        rc_r, relocated, fixup_count = self.prg_relocate(data, text_base=text_base)
        out: dict[str, Any] = {
            "ok": rc_r == DRI_GD_E_OK,
            "rc": rc_r,
            "header": hdr,
            **hdr,
            "text_base": int(text_base),
            "text_base_hex": f"0x{int(text_base):08X}",
            "fixup_count": fixup_count,
            "relocated_len": len(relocated),
            "relocated_preview_hex": relocated[:64].hex().upper(),
            "relocated_sha384": hashlib.sha384(relocated).hexdigest(),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }
        return out

    def bpb_cluster_to_lsn(self, bpb: DriBpb, cluster: int) -> int:
        return int(self._lib.dri_bpb_cluster_to_lsn(ctypes.byref(bpb), cluster & 0xFFFF))

    def bpb_first_fat_sector(self, bpb: DriBpb) -> int:
        return int(self._lib.dri_bpb_first_fat_sector(ctypes.byref(bpb)))

    def bpb_root_dir_sector(self, bpb: DriBpb) -> int:
        return int(self._lib.dri_bpb_root_dir_sector(ctypes.byref(bpb)))

    def fat_is_eof(self, entry: int, is_fat16: bool) -> bool:
        return bool(self._lib.dri_fat_is_eof(entry & 0xFFFF, 1 if is_fat16 else 0))

    def vbi_install(self, handler_addr: int) -> tuple[int, int]:
        slot = ctypes.c_uint8(0)
        rc = int(self._lib.dri_vbi_install(ctypes.byref(self.ctx), handler_addr & 0xFFFFFFFF, ctypes.byref(slot)))
        return (rc, int(slot.value))

    def vbi_remove(self, handler_addr: int) -> int:
        return int(self._lib.dri_vbi_remove(ctypes.byref(self.ctx), handler_addr & 0xFFFFFFFF))

    def cmdments_audit(
        self,
        xbra_ids: Sequence[int | str | bytes],
        *,
        trap13_target: int = 0x00FC1234,
        os_beg: int = 0x00FC0000,
        os_end: int = 0x00FF0000,
    ) -> tuple[int, DriCmdmentsReport]:
        u32_ids = [_xbra_id_to_u32(x) for x in xbra_ids]
        arr = (ctypes.c_uint32 * max(1, len(u32_ids)))(*u32_ids) if u32_ids else None
        rep = DriCmdmentsReport()
        rc = int(
            self._lib.dri_cmdments_audit(
                ctypes.byref(self.ctx),
                arr,
                len(u32_ids),
                trap13_target & 0xFFFFFFFF,
                os_beg & 0xFFFFFFFF,
                os_end & 0xFFFFFFFF,
                ctypes.byref(rep),
            )
        )
        return (rc, rep)

    def audit_codeheads(
        self,
        xbra_ids: Sequence[int | str | bytes] = ("ZOE1", "GEM4", "XHDI"),
        *,
        trap13_target: int = 0x00FC1234,
        os_beg: int = 0x00FC0000,
        os_end: int = 0x00FF0000,
        longframe: int = 0,
        vbi_handlers: Sequence[int] | None = None,
    ) -> dict[str, Any]:
        """Run CODEHeads 11 Commandments audit over XBRA IDs, VBI 8-slot queue, and Trap #13 ROM bounds."""
        self.ctx.longframe = int(longframe) & 0xFFFF
        installed_slots: list[int] = []
        if vbi_handlers is not None:
            for idx in range(8):
                self.ctx.vbi_queue[idx] = 0
            for h_addr in vbi_handlers:
                rc_v, sl = self.vbi_install(int(h_addr))
                if rc_v == DRI_GD_E_OK:
                    installed_slots.append(sl)
        rc, rep = self.cmdments_audit(
            xbra_ids,
            trap13_target=trap13_target,
            os_beg=os_beg,
            os_end=os_end,
        )
        out: dict[str, Any] = {
            "ok": rc == DRI_GD_E_OK,
            "rc": rc,
            "xbra_ids": [str(x) for x in xbra_ids],
            "xbra_valid": bool(rep.xbra_valid),
            "no_duplicate_id": bool(rep.no_duplicate_id),
            "no_self_loop": bool(rep.no_self_loop),
            "trap13_guards_trap2": bool(rep.trap13_guards_trap2),
            "vbi_slots_used": int(rep.vbi_slots_used),
            "installed_vbi_slots": installed_slots,
            "longframe_mode": int(rep.longframe_mode),
            "violations": int(rep.violations),
            "compliant": (
                rc == DRI_GD_E_OK
                and bool(rep.xbra_valid)
                and bool(rep.no_duplicate_id)
                and bool(rep.no_self_loop)
                and bool(rep.trap13_guards_trap2)
                and int(rep.violations) == 0
            ),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }
        return out


# ---------------------------------------------------------------------------
# 3. XhdiUnixC99 -> libdri_xhdi_unix.so
# ---------------------------------------------------------------------------

class XhdiUnixC99:
    """ctypes FFI wrapper for the zero-heap C99 XHDI 1.10, $UNIXMODE, and DESKTOP.INF kernel."""

    def __init__(self, so_path: Path | str | None = None) -> None:
        self.so_path = Path(so_path) if so_path is not None else LIB_XHDI_SO
        if not self.so_path.is_file():
            raise FileNotFoundError(f"Missing C99 shared library: {self.so_path}")
        self._lib = ctypes.CDLL(str(self.so_path))
        self._bind()
        c_sz = int(self._lib.dri_xhdi_ctx_size())
        py_sz = ctypes.sizeof(DriXhdiCtx)
        if c_sz != py_sz:
            raise RuntimeError(f"dri_xhdi_ctx_t ABI mismatch: C={c_sz} != Python={py_sz}")
        self.ctx = DriXhdiCtx()
        self.init()

    def _bind(self) -> None:
        lib = self._lib
        ctx_p = ctypes.POINTER(DriXhdiCtx)
        u16_p = ctypes.POINTER(ctypes.c_uint16)
        u32_p = ctypes.POINTER(ctypes.c_uint32)
        i16_p = ctypes.POINTER(ctypes.c_int16)

        lib.dri_xhdi_ctx_size.argtypes = []
        lib.dri_xhdi_ctx_size.restype = ctypes.c_size_t

        lib.dri_xhdi_init.argtypes = [ctx_p]
        lib.dri_xhdi_init.restype = ctypes.c_int32

        lib.dri_xhdi_add_target.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_char_p,
        ]
        lib.dri_xhdi_add_target.restype = ctypes.c_int32

        lib.dri_xhdi_add_dev.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_char_p,
        ]
        lib.dri_xhdi_add_dev.restype = ctypes.c_int32

        lib.dri_xhdi_get_version.argtypes = [ctx_p]
        lib.dri_xhdi_get_version.restype = ctypes.c_uint16

        lib.dri_xhdi_drv_map.argtypes = [ctx_p]
        lib.dri_xhdi_drv_map.restype = ctypes.c_uint32

        lib.dri_xhdi_inq_target2.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            u32_p,
            u32_p,
            ctypes.c_char_p,
            ctypes.c_uint16,
        ]
        lib.dri_xhdi_inq_target2.restype = ctypes.c_int32

        lib.dri_xhdi_reserve.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xhdi_reserve.restype = ctypes.c_int32

        lib.dri_xhdi_lock.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xhdi_lock.restype = ctypes.c_int32

        lib.dri_xhdi_stop.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xhdi_stop.restype = ctypes.c_int32

        lib.dri_xhdi_eject.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_xhdi_eject.restype = ctypes.c_int32

        lib.dri_xhdi_inq_dev2.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            u16_p,
            u16_p,
            u32_p,
            u32_p,
            ctypes.c_char_p,
        ]
        lib.dri_xhdi_inq_dev2.restype = ctypes.c_int32

        lib.dri_xhdi_new_cookie.argtypes = [ctx_p, ctypes.c_uint32]
        lib.dri_xhdi_new_cookie.restype = ctypes.c_int32

        lib.dri_xhdi_read_write.argtypes = [
            ctx_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_uint16,
        ]
        lib.dri_xhdi_read_write.restype = ctypes.c_int32

        lib.dri_xhdi_get_capacity.argtypes = [ctx_p, ctypes.c_uint16, ctypes.c_uint16, u32_p, u32_p]
        lib.dri_xhdi_get_capacity.restype = ctypes.c_int32

        lib.dri_xhdi_make_name.argtypes = [
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        lib.dri_xhdi_make_name.restype = ctypes.c_int32

        lib.dri_xhdi_map_ide_error.argtypes = [ctypes.c_uint8]
        lib.dri_xhdi_map_ide_error.restype = ctypes.c_int32

        lib.dri_unixmode_parse_env.argtypes = [ctypes.POINTER(DriUnixmode), ctypes.c_char_p]
        lib.dri_unixmode_parse_env.restype = ctypes.c_int32

        lib.dri_unixmode_add_dir_entry.argtypes = [ctypes.POINTER(DriUnixmode), ctypes.c_char_p]
        lib.dri_unixmode_add_dir_entry.restype = ctypes.c_int32

        lib.dri_unixmode_to_gemdos.argtypes = [
            ctypes.POINTER(DriUnixmode),
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        lib.dri_unixmode_to_gemdos.restype = ctypes.c_int32

        lib.dri_dinf_parse.argtypes = [ctypes.POINTER(DriDinf), ctypes.c_char_p, ctypes.c_size_t]
        lib.dri_dinf_parse.restype = ctypes.c_int32

        lib.dri_dinf_match_file.argtypes = [
            ctypes.POINTER(DriDinf),
            ctypes.c_char_p,
            i16_p,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        lib.dri_dinf_match_file.restype = ctypes.c_int32

    def size(self) -> int:
        return int(self._lib.dri_xhdi_ctx_size())

    def init(self) -> int:
        return int(self._lib.dri_xhdi_init(ctypes.byref(self.ctx)))

    def add_target(
        self,
        major: int,
        minor: int,
        blocksize: int,
        blocks: int,
        flags: int,
        product_name: str,
    ) -> int:
        return int(
            self._lib.dri_xhdi_add_target(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                blocksize & 0xFFFFFFFF,
                blocks & 0xFFFFFFFF,
                flags & 0xFFFFFFFF,
                product_name.encode("ascii", errors="ignore"),
            )
        )

    def add_dev(
        self,
        bios_dev: int,
        major: int,
        minor: int,
        start_sector: int,
        blocks: int,
        partid: str = "BGM",
    ) -> int:
        pid = partid.encode("ascii", errors="ignore")[:3].ljust(3, b" ")
        return int(
            self._lib.dri_xhdi_add_dev(
                ctypes.byref(self.ctx),
                bios_dev & 0xFFFF,
                major & 0xFFFF,
                minor & 0xFFFF,
                start_sector & 0xFFFFFFFF,
                blocks & 0xFFFFFFFF,
                pid,
            )
        )

    def get_version(self) -> int:
        return int(self._lib.dri_xhdi_get_version(ctypes.byref(self.ctx)))

    def drv_map(self) -> int:
        return int(self._lib.dri_xhdi_drv_map(ctypes.byref(self.ctx)))

    def inq_target2(self, major: int, minor: int, str_len: int = 41) -> dict[str, Any]:
        bs = ctypes.c_uint32(0)
        fl = ctypes.c_uint32(0)
        prod = ctypes.create_string_buffer(max(1, str_len))
        rc = int(
            self._lib.dri_xhdi_inq_target2(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                ctypes.byref(bs),
                ctypes.byref(fl),
                prod,
                max(1, str_len),
            )
        )
        return {
            "ok": rc == DRI_XH_OK,
            "rc": rc,
            "major": int(major),
            "minor": int(minor),
            "blocksize": int(bs.value),
            "device_flags": int(fl.value),
            "product_name": prod.value.decode("ascii", errors="replace"),
        }

    def reserve(self, major: int, minor: int, do_reserve: int, key: int = 0) -> int:
        return int(
            self._lib.dri_xhdi_reserve(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                do_reserve & 0xFFFF,
                key & 0xFFFF,
            )
        )

    def lock(self, major: int, minor: int, do_lock: int, key: int = 0) -> int:
        return int(
            self._lib.dri_xhdi_lock(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                do_lock & 0xFFFF,
                key & 0xFFFF,
            )
        )

    def stop(self, major: int, minor: int, do_stop: int, key: int = 0) -> int:
        return int(
            self._lib.dri_xhdi_stop(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                do_stop & 0xFFFF,
                key & 0xFFFF,
            )
        )

    def eject(self, major: int, minor: int, do_eject: int, key: int = 0) -> int:
        return int(
            self._lib.dri_xhdi_eject(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                do_eject & 0xFFFF,
                key & 0xFFFF,
            )
        )

    def inq_dev2(self, bios_dev: int) -> dict[str, Any]:
        maj = ctypes.c_uint16(0)
        mn = ctypes.c_uint16(0)
        start = ctypes.c_uint32(0)
        blks = ctypes.c_uint32(0)
        pid = ctypes.create_string_buffer(4)
        rc = int(
            self._lib.dri_xhdi_inq_dev2(
                ctypes.byref(self.ctx),
                bios_dev & 0xFFFF,
                ctypes.byref(maj),
                ctypes.byref(mn),
                ctypes.byref(start),
                ctypes.byref(blks),
                pid,
            )
        )
        return {
            "ok": rc == DRI_XH_OK,
            "rc": rc,
            "bios_dev": int(bios_dev),
            "major": int(maj.value),
            "minor": int(mn.value),
            "start_sector": int(start.value),
            "blocks": int(blks.value),
            "partid": pid.value.decode("ascii", errors="replace"),
        }

    def inq_driver(self) -> dict[str, Any]:
        """Opcode 8 (XHInqDriver) metadata directly from the C99 XHDI context."""
        return {
            "ok": int(self.ctx.magic_prefix) == DRI_XHDI_MAGIC,
            "driver_name": self.ctx.driver_name.decode("ascii", errors="replace"),
            "driver_ver": self.ctx.driver_ver.decode("ascii", errors="replace"),
            "company": self.ctx.company.decode("ascii", errors="replace"),
            "ahdi_version": f"0x{int(self.ctx.ahdi_version):04X}",
            "max_ipl": int(self.ctx.max_ipl),
        }

    def new_cookie(self, new_cookie: int) -> int:
        return int(self._lib.dri_xhdi_new_cookie(ctypes.byref(self.ctx), new_cookie & 0xFFFFFFFF))

    def read_write(self, major: int, minor: int, rwflag: int, recno: int, count: int) -> int:
        return int(
            self._lib.dri_xhdi_read_write(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                rwflag & 0xFFFF,
                recno & 0xFFFFFFFF,
                count & 0xFFFF,
            )
        )

    def get_capacity(self, major: int, minor: int) -> dict[str, Any]:
        blks = ctypes.c_uint32(0)
        bs = ctypes.c_uint32(0)
        rc = int(
            self._lib.dri_xhdi_get_capacity(
                ctypes.byref(self.ctx),
                major & 0xFFFF,
                minor & 0xFFFF,
                ctypes.byref(blks),
                ctypes.byref(bs),
            )
        )
        return {
            "ok": rc == DRI_XH_OK,
            "rc": rc,
            "blocks": int(blks.value),
            "blocksize": int(bs.value),
        }

    def make_name(self, major: int, minor: int, start_sector: int) -> str:
        buf = ctypes.create_string_buffer(64)
        rc = int(
            self._lib.dri_xhdi_make_name(
                major & 0xFFFF,
                minor & 0xFFFF,
                start_sector & 0xFFFFFFFF,
                buf,
                64,
            )
        )
        if rc != DRI_XH_OK:
            return ""
        return buf.value.decode("ascii", errors="replace")

    def map_ide_error(self, ide_err_reg: int) -> int:
        return int(self._lib.dri_xhdi_map_ide_error(ide_err_reg & 0xFF))

    def dispatch_opcode(self, opcode: int, **kwargs: Any) -> dict[str, Any]:
        """Dispatch any XHDI 1.10 opcode 0..14 uniformly."""
        op = int(opcode)
        if op == DRI_XH_GET_VERSION:
            v = self.get_version()
            return {"opcode": op, "name": "XHGetVersion", "ok": v == DRI_XHDI_VERSION_110, "version": v, "version_hex": f"0x{v:04X}"}
        if op == DRI_XH_INQ_TARGET:
            res = self.inq_target2(int(kwargs.get("major", 8)), int(kwargs.get("minor", 0)), str_len=33)
            return {"opcode": op, "name": "XHInqTarget", **res}
        if op == DRI_XH_RESERVE:
            rc = self.reserve(
                int(kwargs.get("major", 8)),
                int(kwargs.get("minor", 0)),
                int(kwargs.get("do_reserve", 1)),
                int(kwargs.get("key", 0)),
            )
            return {"opcode": op, "name": "XHReserve", "ok": rc >= 0, "rc": rc}
        if op == DRI_XH_LOCK:
            rc = self.lock(
                int(kwargs.get("major", 8)),
                int(kwargs.get("minor", 0)),
                int(kwargs.get("do_lock", 1)),
                int(kwargs.get("key", 0)),
            )
            return {"opcode": op, "name": "XHLock", "ok": rc == DRI_XH_OK, "rc": rc}
        if op == DRI_XH_STOP:
            rc = self.stop(
                int(kwargs.get("major", 8)),
                int(kwargs.get("minor", 0)),
                int(kwargs.get("do_stop", 1)),
                int(kwargs.get("key", 0)),
            )
            return {"opcode": op, "name": "XHStop", "ok": rc == DRI_XH_OK, "rc": rc}
        if op == DRI_XH_EJECT:
            rc = self.eject(
                int(kwargs.get("major", 8)),
                int(kwargs.get("minor", 0)),
                int(kwargs.get("do_eject", 1)),
                int(kwargs.get("key", 0)),
            )
            return {"opcode": op, "name": "XHEject", "ok": rc == DRI_XH_OK, "rc": rc}
        if op == DRI_XH_DRV_MAP:
            m = self.drv_map()
            return {"opcode": op, "name": "XHDrvMap", "ok": True, "drv_map": m, "drv_map_hex": f"0x{m:08X}"}
        if op == DRI_XH_INQ_DEV:
            res = self.inq_dev2(int(kwargs.get("bios_dev", 2)))
            return {"opcode": op, "name": "XHInqDev", **res}
        if op == DRI_XH_INQ_DRIVER:
            return {"opcode": op, "name": "XHInqDriver", **self.inq_driver()}
        if op == DRI_XH_NEW_COOKIE:
            ck = int(kwargs.get("new_cookie", 0x5A4F4531))
            rc = self.new_cookie(ck)
            return {
                "opcode": op,
                "name": "XHNewCookie",
                "ok": rc == DRI_XH_OK,
                "rc": rc,
                "chain_count": int(self.ctx.chain_count),
            }
        if op == DRI_XH_READ_WRITE:
            rc = self.read_write(
                int(kwargs.get("major", 8)),
                int(kwargs.get("minor", 0)),
                int(kwargs.get("rwflag", 0)),
                int(kwargs.get("recno", 0)),
                int(kwargs.get("count", 1)),
            )
            return {
                "opcode": op,
                "name": "XHReadWrite",
                "ok": rc == DRI_XH_OK,
                "rc": rc,
                "rw_reads": int(self.ctx.rw_reads),
                "rw_writes": int(self.ctx.rw_writes),
            }
        if op == DRI_XH_INQ_TARGET2:
            res = self.inq_target2(int(kwargs.get("major", 8)), int(kwargs.get("minor", 0)), str_len=41)
            return {"opcode": op, "name": "XHInqTarget2", **res}
        if op == DRI_XH_INQ_DEV2:
            res = self.inq_dev2(int(kwargs.get("bios_dev", 2)))
            return {"opcode": op, "name": "XHInqDev2", **res}
        if op == DRI_XH_DRIVER_SPECIAL:
            return {"opcode": op, "name": "XHDriverSpecial", "ok": True, "rc": DRI_XH_EINVFN, "note": "Standard EINVFN for unimplemented vendor special"}
        if op == DRI_XH_GET_CAPACITY:
            res = self.get_capacity(int(kwargs.get("major", 8)), int(kwargs.get("minor", 0)))
            return {"opcode": op, "name": "XHGetCapacity", **res}
        return {"opcode": op, "name": "UNKNOWN", "ok": False, "rc": DRI_XH_EINVFN}

    # --- UNIXMODE helpers ---

    def unixmode_parse_env(self, env_val: str) -> DriUnixmode:
        um = DriUnixmode()
        self._lib.dri_unixmode_parse_env(ctypes.byref(um), env_val.encode("ascii", errors="ignore"))
        return um

    def unixmode_add_dir_entry(self, um: DriUnixmode, line: str) -> int:
        return int(self._lib.dri_unixmode_add_dir_entry(ctypes.byref(um), line.encode("ascii", errors="ignore")))

    def unixmode_to_gemdos(self, um: DriUnixmode, unix_path: str, cap: int = 256) -> tuple[int, str]:
        out = ctypes.create_string_buffer(max(16, cap))
        rc = int(
            self._lib.dri_unixmode_to_gemdos(
                ctypes.byref(um),
                unix_path.encode("ascii", errors="ignore"),
                out,
                max(16, cap),
            )
        )
        return (rc, out.value.decode("ascii", errors="replace"))

    # --- DESKTOP.INF helpers ---

    def dinf_parse(self, text: str) -> tuple[int, DriDinf, dict[str, Any]]:
        raw = text.encode("ascii", errors="ignore")
        dinf = DriDinf()
        rc = int(self._lib.dri_dinf_parse(ctypes.byref(dinf), raw, len(raw)))
        wins: list[dict[str, Any]] = []
        for i in range(int(dinf.win_count)):
            w = dinf.wins[i]
            wins.append(
                {
                    "index": i,
                    "x": int(w.x),
                    "y": int(w.y),
                    "w": int(w.w),
                    "h": int(w.h),
                    "open_flag": int(w.open_flag),
                    "path": w.path.decode("ascii", errors="replace"),
                }
            )
        rules: list[dict[str, Any]] = []
        for i in range(int(dinf.rule_count)):
            r = dinf.rules[i]
            rules.append(
                {
                    "index": i,
                    "tag": r.tag.decode("ascii", errors="replace"),
                    "icon1": int(r.icon1),
                    "icon2": int(r.icon2),
                    "app": r.app.decode("ascii", errors="replace"),
                    "mask": r.mask.decode("ascii", errors="replace"),
                }
            )
        parsed = {
            "ok": rc == DRI_XH_OK,
            "rc": rc,
            "pref_byte": int(dinf.pref_byte),
            "pref_hex": f"0x{int(dinf.pref_byte):02X}",
            "res_byte": int(dinf.res_byte),
            "text_view": bool(dinf.text_view),
            "sort_mode": int(dinf.sort_mode),
            "confirm_delete": bool(dinf.confirm_delete),
            "confirm_copy": bool(dinf.confirm_copy),
            "dclick_rate": int(dinf.dclick_rate),
            "mouse_disabled_hazard": bool(dinf.mouse_disabled_hazard),
            "active_win_index": int(dinf.active_win_index),
            "win_count": int(dinf.win_count),
            "rule_count": int(dinf.rule_count),
            "wins": wins,
            "rules": rules,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }
        return (rc, dinf, parsed)

    def dinf_match_file(self, dinf: DriDinf, filename: str) -> dict[str, Any]:
        idx = ctypes.c_int16(-1)
        app = ctypes.create_string_buffer(64)
        rc = int(
            self._lib.dri_dinf_match_file(
                ctypes.byref(dinf),
                filename.encode("ascii", errors="ignore"),
                ctypes.byref(idx),
                app,
                64,
            )
        )
        return {
            "ok": rc == DRI_XH_OK,
            "rc": rc,
            "filename": filename,
            "rule_idx": int(idx.value),
            "app": app.value.decode("ascii", errors="replace"),
        }


# ---------------------------------------------------------------------------
# 4. ProGemErrataC99 -> libdri_gem_aes.so
# ---------------------------------------------------------------------------

class ProGemErrataC99:
    """ctypes FFI wrapper for Tim Oren Professional GEM (Parts 1-15) & Compendium Errata #1 in libdri_gem_aes.so."""

    COMPENDIUM_ERRATA_CATALOG = COMPENDIUM_ERRATA_CATALOG

    def __init__(
        self,
        so_path: Path | str | None = None,
        *,
        desk_w: int = 640,
        desk_h: int = 400,
        char_w: int = 8,
        char_h: int = 16,
    ) -> None:
        self.so_path = Path(so_path) if so_path is not None else LIB_GEM_AES_SO
        if not self.so_path.is_file():
            raise FileNotFoundError(f"Missing C99 shared library: {self.so_path}")
        self._lib = ctypes.CDLL(str(self.so_path))
        self._bind()
        ctx_bytes = int(self._lib.dri_aes_ctx_size())
        self._ctx_bytes = ctx_bytes
        self._ctx_buf = (ctypes.c_uint64 * ((ctx_bytes + 7) // 8))()
        self._ctx_ptr = ctypes.cast(self._ctx_buf, ctypes.c_void_p)
        self.init(desk_w=desk_w, desk_h=desk_h, char_w=char_w, char_h=char_h)

    def _bind(self) -> None:
        lib = self._lib
        i16_p = ctypes.POINTER(ctypes.c_int16)

        lib.dri_aes_ctx_size.argtypes = []
        lib.dri_aes_ctx_size.restype = ctypes.c_size_t

        lib.dri_aes_init.argtypes = [ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16]
        lib.dri_aes_init.restype = ctypes.c_int32

        lib.dri_aes_obj_reset.argtypes = [ctypes.c_void_p]
        lib.dri_aes_obj_reset.restype = ctypes.c_int32

        lib.dri_aes_obj_alloc.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint32,
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.c_int16,
            i16_p,
        ]
        lib.dri_aes_obj_alloc.restype = ctypes.c_int32

        lib.dri_aes_objc_add.argtypes = [ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16]
        lib.dri_aes_objc_add.restype = ctypes.c_int32

        lib.dri_aes_inject_key.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
        lib.dri_aes_inject_key.restype = ctypes.c_int32

        lib.dri_aes_form_hot.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.POINTER(DriFormHot),
        ]
        lib.dri_aes_form_hot.restype = ctypes.c_int32

        lib.dri_aes_dos_error.argtypes = [ctypes.c_int32]
        lib.dri_aes_dos_error.restype = ctypes.c_int32

        lib.dri_aes_align_x.argtypes = [ctypes.c_int16]
        lib.dri_aes_align_x.restype = ctypes.c_int16

        lib.dri_aes_decode_colrwd.argtypes = [ctypes.c_uint32, ctypes.POINTER(DriOrenColrwd)]
        lib.dri_aes_decode_colrwd.restype = None

        lib.dri_aes_parse_form_alert_st.argtypes = [ctypes.c_int32, ctypes.c_char_p, ctypes.POINTER(DriFormAlert)]
        lib.dri_aes_parse_form_alert_st.restype = ctypes.c_int32

        lib.dri_aes_menu_popup_ex.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(DriAesMenuEx),
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.c_int16,
            ctypes.POINTER(DriAesMenuEx),
        ]
        lib.dri_aes_menu_popup_ex.restype = ctypes.c_int32

    def size(self) -> int:
        return int(self._lib.dri_aes_ctx_size())

    def init(self, *, desk_w: int = 640, desk_h: int = 400, char_w: int = 8, char_h: int = 16) -> int:
        return int(self._lib.dri_aes_init(self._ctx_ptr, desk_w, desk_h, char_w, char_h))

    def obj_reset(self) -> int:
        return int(self._lib.dri_aes_obj_reset(self._ctx_ptr))

    def obj_alloc(
        self,
        ob_type: int,
        ob_flags: int,
        ob_state: int,
        ob_spec: int,
        x: int,
        y: int,
        w: int,
        h: int,
    ) -> tuple[int, int]:
        idx = ctypes.c_int16(-1)
        rc = int(
            self._lib.dri_aes_obj_alloc(
                self._ctx_ptr,
                ob_type & 0xFFFF,
                ob_flags & 0xFFFF,
                ob_state & 0xFFFF,
                ob_spec & 0xFFFFFFFF,
                int(x),
                int(y),
                int(w),
                int(h),
                ctypes.byref(idx),
            )
        )
        return (rc, int(idx.value))

    def objc_add(self, parent: int, child: int) -> int:
        return int(self._lib.dri_aes_objc_add(self._ctx_ptr, int(parent), int(child)))

    def inject_key(self, keycode: int, kstate: int) -> int:
        return int(self._lib.dri_aes_inject_key(self._ctx_ptr, keycode & 0xFFFF, kstate & 0xFFFF))

    def form_hot(self, root_obj: int, mx: int, my: int) -> dict[str, Any]:
        out = DriFormHot()
        rc = int(self._lib.dri_aes_form_hot(self._ctx_ptr, int(root_obj), int(mx), int(my), ctypes.byref(out)))
        return {
            "ok": rc == DRI_AES_OK,
            "rc": rc,
            "hot_obj": int(out.hot_obj),
            "m1_exit": int(out.m1_exit),
            "hot_rect": [
                int(out.hot_rect.g_x),
                int(out.hot_rect.g_y),
                int(out.hot_rect.g_w),
                int(out.hot_rect.g_h),
            ],
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            **CONSTITUTIONAL_INVARIANTS,
        }

    def dos_error(self, tos_err: int) -> int:
        return int(self._lib.dri_aes_dos_error(int(tos_err)))

    def align_x(self, x: int) -> int:
        return int(self._lib.dri_aes_align_x(int(x)))

    def decode_colrwd(self, ob_spec: int) -> dict[str, Any]:
        cw = DriOrenColrwd()
        self._lib.dri_aes_decode_colrwd(ob_spec & 0xFFFFFFFF, ctypes.byref(cw))
        interior_names = {0: "hollow", 1: "solid", 2: "pattern", 3: "hatch"}
        return {
            "ob_spec_hex": f"0x{ob_spec & 0xFFFFFFFF:08X}",
            "bgc": int(cw.bgc),
            "fill_interior": int(cw.fill_interior),
            "fill_interior_name": interior_names.get(int(cw.fill_interior), "unknown"),
            "fill_style": int(cw.fill_style),
            "chc": int(cw.chc),
            "bdc": int(cw.bdc),
            "border_width": int(cw.border_width),
        }

    def parse_form_alert_st(self, def_button: int, spec: str) -> dict[str, Any]:
        out = DriFormAlert()
        rc = int(
            self._lib.dri_aes_parse_form_alert_st(
                int(def_button),
                spec.encode("ascii", errors="ignore"),
                ctypes.byref(out),
            )
        )
        lines = [
            out.lines[i].value.decode("ascii", errors="replace")
            for i in range(min(5, int(out.line_count)))
        ]
        buttons = [
            out.buttons[i].value.decode("ascii", errors="replace")
            for i in range(min(3, int(out.button_count)))
        ]
        return {
            "ok": rc == DRI_AES_OK,
            "rc": rc,
            "icon_id": int(out.icon_id),
            "line_count": int(out.line_count),
            "button_count": int(out.button_count),
            "default_button": int(out.default_button),
            "lines": lines,
            "buttons": buttons,
        }

    def menu_popup_ex(
        self,
        mn_tree_root: int,
        xpos: int,
        ypos: int,
        click_obj: int,
        *,
        mn_menu: int = 0,
        mn_item: int = 0,
        mn_scroll: int = 0,
        mn_keystate: int = 0,
    ) -> dict[str, Any]:
        in_m = DriAesMenuEx(
            mn_tree_root=int(mn_tree_root),
            mn_menu=int(mn_menu),
            mn_item=int(mn_item),
            mn_scroll=int(mn_scroll),
            mn_keystate=mn_keystate & 0xFFFF,
        )
        out_m = DriAesMenuEx()
        rc = int(
            self._lib.dri_aes_menu_popup_ex(
                self._ctx_ptr,
                ctypes.byref(in_m),
                int(xpos),
                int(ypos),
                int(click_obj),
                ctypes.byref(out_m),
            )
        )
        return {
            "ok": rc == DRI_AES_OK,
            "rc": rc,
            "mn_tree_root": int(out_m.mn_tree_root),
            "mn_menu": int(out_m.mn_menu),
            "mn_item": int(out_m.mn_item),
            "mn_scroll": int(out_m.mn_scroll),
            "mn_keystate": int(out_m.mn_keystate),
        }

    @classmethod
    def errata_catalog(cls) -> dict[str, dict[str, Any]]:
        return dict(COMPENDIUM_ERRATA_CATALOG)


# ---------------------------------------------------------------------------
# Unified Status Probe
# ---------------------------------------------------------------------------

def get_atari_stack_status() -> dict[str, Any]:
    """Probe availability and sizeof() of all 4 Crawly Crypt C99 shared libraries."""
    libs: dict[str, dict[str, Any]] = {}
    specs = (
        ("atari_blitter", LIB_BLITTER_SO, AtariBlitterC99),
        ("gemdos_exec", LIB_GEMDOS_SO, GemdosExecC99),
        ("xhdi_unix", LIB_XHDI_SO, XhdiUnixC99),
        ("progem_errata", LIB_GEM_AES_SO, ProGemErrataC99),
    )
    sizeof_map: dict[str, int] = {}
    for key, path, cls in specs:
        entry: dict[str, Any] = {
            "so_name": path.name,
            "path": str(path),
            "exists": path.is_file(),
            "available": False,
            "sizeof_bytes": 0,
        }
        if path.is_file():
            try:
                inst = cls(path)
                sz = int(inst.size())
                entry["available"] = True
                entry["sizeof_bytes"] = sz
                sizeof_map[key] = sz
            except Exception as exc:
                entry["error"] = str(exc)
        libs[key] = entry

    all_ok = all(v["available"] for v in libs.values())
    out: dict[str, Any] = {
        "ok": all_ok,
        "contract": ATARI_STACK_CONTRACT,
        "all_available": all_ok,
        "libraries": libs,
        "sizeof": sizeof_map,
        "errata_count": len(COMPENDIUM_ERRATA_CATALOG),
        "errata_keys": sorted(COMPENDIUM_ERRATA_CATALOG.keys()),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        **CONSTITUTIONAL_INVARIANTS,
    }
    out["sha384"] = _canonical_sha384(out)
    return out


__all__ = [
    "ATARI_STACK_CONTRACT",
    "COMPENDIUM_ERRATA_CATALOG",
    "CONSTITUTIONAL_INVARIANTS",
    "DRI_AES_NIL",
    "DRI_AES_OK",
    "DRI_ARGV_SENTINEL",
    "DRI_BLIT_BASE_ADDR",
    "DRI_BLIT_ERR_BOUNDS",
    "DRI_BLIT_ERR_BUSY",
    "DRI_BLIT_ERR_INVAL",
    "DRI_BLIT_ERR_WIDTH",
    "DRI_BLIT_HOP_HALFTONE",
    "DRI_BLIT_HOP_ONES",
    "DRI_BLIT_HOP_SOURCE",
    "DRI_BLIT_HOP_SRC_AND_HT",
    "DRI_BLIT_LINE_BUSY",
    "DRI_BLIT_LINE_HOG",
    "DRI_BLIT_LINE_SMUDGE",
    "DRI_BLIT_OK",
    "DRI_BLIT_REG_DST_ADDR",
    "DRI_BLIT_REG_DST_XINC",
    "DRI_BLIT_REG_DST_YINC",
    "DRI_BLIT_REG_ENDMASK1",
    "DRI_BLIT_REG_ENDMASK2",
    "DRI_BLIT_REG_ENDMASK3",
    "DRI_BLIT_REG_HALFTONE",
    "DRI_BLIT_REG_HOP",
    "DRI_BLIT_REG_LINE_CTRL",
    "DRI_BLIT_REG_OP",
    "DRI_BLIT_REG_SKEW",
    "DRI_BLIT_REG_SRC_ADDR",
    "DRI_BLIT_REG_SRC_XINC",
    "DRI_BLIT_REG_SRC_YINC",
    "DRI_BLIT_REG_X_COUNT",
    "DRI_BLIT_REG_Y_COUNT",
    "DRI_BLIT_SKEW_FXSR",
    "DRI_BLIT_SKEW_NFSR",
    "DRI_G_BOX",
    "DRI_G_BOXCHAR",
    "DRI_G_BUTTON",
    "DRI_G_STRING",
    "DRI_GD_E_OK",
    "DRI_GD_EGSBF",
    "DRI_GD_ENSMEM",
    "DRI_GD_EPLFMT",
    "DRI_GEMDOS_MAX_BLOCKS",
    "DRI_OF_HIDETREE",
    "DRI_OF_NONE",
    "DRI_OF_SELECTABLE",
    "DRI_OS_DISABLED",
    "DRI_OS_NORMAL",
    "DRI_PE_BASEPAGE",
    "DRI_PE_GO",
    "DRI_PE_GO_FREE",
    "DRI_PE_LOAD",
    "DRI_PE_LOADGO",
    "DRI_PRG_MAGIC",
    "DRI_XH_DRIVER_SPECIAL",
    "DRI_XH_DRV_MAP",
    "DRI_XH_EACCDN",
    "DRI_XH_EDRIVE",
    "DRI_XH_EDRVNR",
    "DRI_XH_EINVFN",
    "DRI_XH_EJECT",
    "DRI_XH_ERROR",
    "DRI_XH_EUNDEV",
    "DRI_XH_GET_CAPACITY",
    "DRI_XH_GET_VERSION",
    "DRI_XH_INQ_DEV",
    "DRI_XH_INQ_DEV2",
    "DRI_XH_INQ_DRIVER",
    "DRI_XH_INQ_TARGET",
    "DRI_XH_INQ_TARGET2",
    "DRI_XH_LOCK",
    "DRI_XH_NEW_COOKIE",
    "DRI_XH_OK",
    "DRI_XH_READ_WRITE",
    "DRI_XH_RESERVE",
    "DRI_XH_STOP",
    "DRI_XH_TARGET_EJECTABLE",
    "DRI_XH_TARGET_LOCKABLE",
    "DRI_XH_TARGET_REMOVABLE",
    "DRI_XH_TARGET_RESERVED",
    "DRI_XH_TARGET_STOPPABLE",
    "DRI_XHDI_COOKIE_ID",
    "DRI_XHDI_MAGIC",
    "DRI_XHDI_VERSION_110",
    "AtariBlitterC99",
    "DriAesMenuEx",
    "DriBasepage",
    "DriBlitItParams",
    "DriBlitterState",
    "DriBpb",
    "DriCmdmentsReport",
    "DriDinf",
    "DriDinfRule",
    "DriDinfWin",
    "DriDta",
    "DriFormAlert",
    "DriFormHot",
    "DriGemdosCtx",
    "DriGemdosProc",
    "DriGrect",
    "DriMemDesc",
    "DriOrenColrwd",
    "DriPrgHdr",
    "DriUmLink",
    "DriUnixmode",
    "DriXhdiCtx",
    "DriXhdiDev",
    "DriXhdiTarget",
    "GemdosExecC99",
    "ProGemErrataC99",
    "XhdiUnixC99",
    "get_atari_stack_status",
]
