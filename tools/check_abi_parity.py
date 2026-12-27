#!/usr/bin/env python3
"""Single-Source Bicameral OS ABI Parity Checker (wuppercodegen no-drift pattern).

Verifies zero constant/enum/header drift across:
  1. src/caustic/data/bicameral_abi.json (canonical schema)
  2. native/c99/dri_kernel.h & native/c99/dri_intel_ops.h
  3. Sibling Zoe/edge_core/c/{dri_kernel.h,dri_kernel.c,dri_intel_ops.h} (when present)
  4. src/caustic/ccpm_kernel.py (LockLevel)
  5. src/caustic/bnf_grammar.py (BICAMERAL_OS_ABI_SVCS)
  6. src/caustic/cern_interlock.py (FFTV, 10-source BUSY, Two-Key, TIM_plds precedence)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from caustic.bnf_grammar import BICAMERAL_OS_ABI_SVCS
from caustic.ccpm_kernel import LockLevel, RWEDMask
from caustic.cern_interlock import (
    BUSY_SOURCE_NAMES,
    FAST_CMD_PRECEDENCE,
    ResonantTriggerVeto,
    TWO_KEY_A_MAGIC,
    TWO_KEY_B_MAGIC,
)
from caustic.draughts_allocator import (
    DRI_DRAUGHTS_CROWNHEAD_MASK,
    DRI_DRAUGHTS_DOUBLE_CORNERS,
    DRI_DRAUGHTS_DRAW_LIMIT,
    DRI_DRAUGHTS_EVEN_RANKS,
    DRI_DRAUGHTS_ODD_RANKS,
    DRI_DRAUGHTS_SINGLE_CORNERS,
    DRI_DRAUGHTS_SQUARES,
)
from caustic.ccpm20_xios import (
    DRI_CCB_CSM_BACKGROUND,
    DRI_CCB_CSM_BUFFERED,
    DRI_CCB_CSM_CTRLO,
    DRI_CCB_CSM_CTRLP,
    DRI_CCB_CSM_CTRLS,
    DRI_CCB_CSM_NOSWITCH,
    DRI_CCB_CSM_PURGING,
    DRI_CCPM20_CMD_HDR_BYTES,
    DRI_CCPM20_LDR_SEG,
    DRI_CCPM20_MIN_MEM_KB,
    DRI_ERR_CCPM_HDR_INVALID,
    DRI_ERR_CCPM_MEM_LOW,
    DRI_ERR_CCPM_SEG_OVERLAP,
    DRI_ERR_DISK_RETRY_EXHAUSTED,
    DRI_ERR_DMA_64K_SPAN_UNBOUND,
    DRI_ERR_ISR_ILLEGAL_OS_CALL,
    DRI_ERR_ISR_STACK_CANARY,
    DRI_ERR_MDISK_ABSENT,
    DRI_ERR_STATLINE_BUSY,
    DRI_ERR_XIOS_ILL_FUNC,
    DRI_XIOS20_DMA_PAGE_BYTES,
    DRI_XIOS20_FLAG_BELL,
    DRI_XIOS20_FLAG_FDC,
    DRI_XIOS20_FLAG_KEY,
    DRI_XIOS20_FLAG_MIN,
    DRI_XIOS20_FLAG_SEC,
    DRI_XIOS20_FLAG_TICK,
    DRI_XIOS20_FUNC_COUNT,
    DRI_XIOS20_IRQ_CANARY,
    DRI_XIOS20_KB_BUF_LEN,
    DRI_XIOS20_MAX_MDS,
    DRI_XIOS20_MDISK_MAX_SEGS,
    DRI_XIOS20_MDISK_SEG_KB,
    DRI_XIOS20_SECTOR_BYTES,
    DRI_XIOS20_STATLINE_COLS,
    DRI_XIOS20_TICKS_PER_SEC,
)
from caustic.flexos_drivers import (
    DRI_DEFINE_MAX_DEPTH,
    DRI_ERR_ASR_CANNOT_WAIT,
    DRI_ERR_ASR_FULL,
    DRI_ERR_DEFINE_DEPTH,
    DRI_ERR_EVENT_CANCELLED,
    DRI_ERR_EVENT_NOCANCEL,
    DRI_ERR_MRANGE_FAULT,
    DRI_ERR_NEXTASR_REQUIRED,
    DRI_ERR_REDUCED_ACCESS,
    DRI_ERR_WX_VIOLATION,
    DRI_MAX_ASRS,
    DRI_MAX_EVENTS_PER_PROC,
    DRI_MAX_SEGMENTS,
    DRI_MRANGE_E_ERR,
    DRI_MRANGE_RD_ONLY,
    DRI_MRANGE_SYS_SPC,
)
from caustic.ccpm31_windows import (
    DRI_CCPM31_CRT_COLS,
    DRI_CCPM31_CRT_ROWS,
    DRI_CCPM31_MAX_VCS,
    DRI_DATBCB_SLOTS,
    DRI_DIRBCB_SLOTS,
    DRI_ERR_BCB_DIRTY_DIR,
    DRI_ERR_FCB_CHECKSUM,
    DRI_ERR_GFX_SWITCH_LOCKED,
    DRI_ERR_MEDIA_CHANGED,
    DRI_ERR_NDP_ABSENT,
    DRI_ERR_NDP_ORDER_FAULT,
    DRI_ERR_NDP_SEVERE_ABORT,
    DRI_ERR_SER_MX_UNOWNED,
    DRI_ERR_SER_PROTO_INVALID,
    DRI_ERR_SHARE_8080_FORBIDDEN,
    DRI_ERR_WIN_SEM_BUSY,
    DRI_ERR_XIOS_ESC_DENIED,
    DRI_NDP_NONSEVERE_MASK,
    DRI_NDP_SEVERE_MASK,
    DRI_POLL_LIST_CAP,
    DRI_SER_DATA_MAX,
    DRI_SER_IN_Q_CAP,
    DRI_SER_MSG_BYTES,
    DRI_SER_OUT_Q_CAP,
    DRI_SER_PORTS,
    DRI_SER_PROTO_DTR,
    DRI_SER_PROTO_RTS,
    DRI_SER_PROTO_XON,
    DRI_SER_RING_CAP,
    DRI_SHARED_CODE_SLOTS,
)
from caustic.dri_access_manager import (
    DRI_BTREE_KEY_LEN,
    DRI_BTREE_MAX_CHILDREN,
    DRI_BTREE_MAX_INDEXES,
    DRI_BTREE_MAX_KEYS,
    DRI_BTREE_MAX_NODES,
    DRI_BTREE_MAX_RECORDS,
    DRI_BTREE_ORDER,
    DRI_ERR_BTREE_DUP_LIMIT,
    DRI_ERR_BTREE_FULL,
    DRI_ERR_BTREE_LOCKED,
    DRI_ERR_BTREE_NOT_FOUND,
)
from caustic.dri_sid_debugger import (
    DRI_ERR_SID_EXPR_INVALID,
    DRI_ERR_SID_PP_FULL,
    DRI_ERR_SID_SYM_NOT_FOUND,
    DRI_SID_MAX_PASSPOINTS,
    DRI_SID_MAX_SYMBOLS,
    DRI_SID_TRACE_CAP,
)
from caustic.cdos_runtime import (
    DRI_EEMS_BANK_BYTES,
    DRI_EEMS_FRAME_SLOTS,
    DRI_EEMS_MAX_BANKS,
    DRI_EEMS_MAX_BOARDS,
    DRI_ERR_DRNET_AUTH,
    DRI_ERR_EEMS_BANK_FAULT,
    DRI_ERR_PERSONALITY_DENIED,
    DRI_ERR_V86_PAGE_FAULT,
    DRI_ERR_V86_TASK_LIMIT,
    DRI_MGE_MAX_WORKSTATIONS,
    DRI_V86_MAX_PAGES,
    DRI_V86_MAX_TASKS,
    DRI_V86_PAGE_BYTES,
)
from caustic.flexos_pillars_11_12 import (
    DRI_ERR_NET_CONFAIL,
    DRI_ERR_NET_LNAMESET,
    DRI_ERR_NET_MOREDATA,
    DRI_ERR_NET_NO_OIP,
    DRI_ERR_NET_REQTMO,
    DRI_ERR_SM_REMOTE_DENIED,
    DRI_ERR_SUBDRV_PERMANENT,
    DRI_ERR_V86_PRIV_TRAP,
    DRI_ERR_V86_RANGE_FAULT,
    DRI_ERR_WM_FULL,
    DRI_NET_MAX_CONNS,
    DRI_NET_MAX_DGRAM,
    DRI_NET_MAX_SOCKETS,
    DRI_NET_NAME_LEN,
    DRI_NET_NOIP_MAX,
    DRI_NET_OIP_BYTES,
    DRI_SM_BUF_BYTES,
    DRI_SM_MAX_REGIONS,
    DRI_SUBDRV_MAX_SLOTS,
    DRI_SUBDRV_REMOVABLE,
    DRI_SUBDRV_UNINSTALL,
    DRI_V86_DR_SLOTS,
    DRI_V86_MAX_ADDR,
    DRI_WM_MAX_WINDOWS,
)


def _parse_c_defines(header_text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    pat = re.compile(r"^\s*#define\s+(DRI_[A-Z0-9_]+)\s+([^\s/]+(?:\s*<<\s*\d+\)?)?)", re.MULTILINE)
    for m in pat.finditer(header_text):
        name, raw = m.group(1), m.group(2).strip()
        raw = raw.rstrip("uUL")
        try:
            if raw.startswith("(1u<<") or "<<" in raw:
                shift_m = re.search(r"1u?\s*<<\s*(\d+)", raw)
                if shift_m:
                    out[name] = 1 << int(shift_m.group(1))
                    continue
            if raw.startswith("0x") or raw.startswith("0X"):
                out[name] = int(raw, 16)
            else:
                out[name] = int(raw)
        except ValueError:
            continue
    return out


def run_abi_parity_audit() -> dict[str, Any]:
    schema_path = REPO_ROOT / "src" / "caustic" / "data" / "bicameral_abi.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    c99_dir = REPO_ROOT / "native" / "c99"
    h_path = c99_dir / "dri_kernel.h"
    defs = _parse_c_defines(h_path.read_text(encoding="utf-8"))

    # 1. Verify C99 header constants against schema
    for section in ("constitutional", "kernel_limits", "error_codes", "draughts_constants", "fftv_constants", "two_key_magics"):
        for k, expected in schema[section].items():
            got = defs.get(k)
            if got != expected:
                errors.append(f"C99_HEADER_DRIFT:{section}.{k}: expected={expected} got={got}")

    # 2. Verify LockLevel enum parity
    for name, expected in schema["lock_hierarchy"].items():
        if int(LockLevel[name]) != expected:
            errors.append(f"PYTHON_LOCKLEVEL_DRIFT:{name}: expected={expected} got={int(LockLevel[name])}")

    # 3. Verify BICAMERAL_OS_ABI_SVCS parity
    if list(BICAMERAL_OS_ABI_SVCS) != list(schema["bicameral_os_abi_svcs"]):
        errors.append("BNF_ABI_SVCS_DRIFT: BICAMERAL_OS_ABI_SVCS != schema")

    # 4. Verify CERN interlock Python constants parity
    fftv_map = {
        "DRI_FFTV_LOWER_CUT": ResonantTriggerVeto.LOWER_TIME_CUT,
        "DRI_FFTV_UPPER_CUT": ResonantTriggerVeto.UPPER_TIME_CUT,
        "DRI_FFTV_PERIOD_ROLLOVER": ResonantTriggerVeto.PERIOD_ROLLOVER,
        "DRI_FFTV_MATCH_TOL": ResonantTriggerVeto.MATCH_TOLERANCE,
        "DRI_FFTV_VETO_DURATION": ResonantTriggerVeto.VETO_DURATION,
        "DRI_FFTV_LEA_GRACE": ResonantTriggerVeto.LEA_GRACE_TICKS,
    }
    for k, got in fftv_map.items():
        if got != schema["fftv_constants"][k]:
            errors.append(f"PYTHON_FFTV_DRIFT:{k}: expected={schema['fftv_constants'][k]} got={got}")

    if TWO_KEY_A_MAGIC != schema["two_key_magics"]["DRI_TWO_KEY_A"]:
        errors.append("PYTHON_TWO_KEY_A_DRIFT")
    if TWO_KEY_B_MAGIC != schema["two_key_magics"]["DRI_TWO_KEY_B"]:
        errors.append("PYTHON_TWO_KEY_B_DRIFT")

    py_busy = {nm: bit for bit, nm in BUSY_SOURCE_NAMES.items()}
    if py_busy != schema["busy_sources_10b"]:
        errors.append(f"PYTHON_BUSY_10B_DRIFT: {py_busy} != {schema['busy_sources_10b']}")

    if list(FAST_CMD_PRECEDENCE) != list(schema["fast_cmd_precedence"]):
        errors.append("PYTHON_FAST_CMD_PRECEDENCE_DRIFT")

    # 4b. Verify Draughts 32-square bitboard constants parity
    draughts_map = {
        "DRI_DRAUGHTS_SQUARES": DRI_DRAUGHTS_SQUARES,
        "DRI_DRAUGHTS_EVEN_RANKS": DRI_DRAUGHTS_EVEN_RANKS,
        "DRI_DRAUGHTS_ODD_RANKS": DRI_DRAUGHTS_ODD_RANKS,
        "DRI_DRAUGHTS_DOUBLE_CORNERS": DRI_DRAUGHTS_DOUBLE_CORNERS,
        "DRI_DRAUGHTS_SINGLE_CORNERS": DRI_DRAUGHTS_SINGLE_CORNERS,
        "DRI_DRAUGHTS_CROWNHEAD_MASK": DRI_DRAUGHTS_CROWNHEAD_MASK,
        "DRI_DRAUGHTS_DRAW_LIMIT": DRI_DRAUGHTS_DRAW_LIMIT,
    }
    for k, got in draughts_map.items():
        if got != schema["draughts_constants"][k]:
            errors.append(f"PYTHON_DRAUGHTS_DRIFT:{k}: expected={schema['draughts_constants'][k]} got={got}")

    # 4c. Verify FlexOS Pillars 8-10 constants & RWEDMask wmex.h bit-order parity
    abi_h_path = c99_dir / "dri_kernel_abi.h"
    abi_defs = _parse_c_defines(abi_h_path.read_text(encoding="utf-8")) if abi_h_path.is_file() else {}
    flexos_py_map = {
        "DRI_MAX_ASRS": DRI_MAX_ASRS,
        "DRI_MAX_EVENTS_PER_PROC": DRI_MAX_EVENTS_PER_PROC,
        "DRI_DEFINE_MAX_DEPTH": DRI_DEFINE_MAX_DEPTH,
        "DRI_MAX_SEGMENTS": DRI_MAX_SEGMENTS,
        "DRI_MRANGE_RD_ONLY": DRI_MRANGE_RD_ONLY,
        "DRI_MRANGE_SYS_SPC": DRI_MRANGE_SYS_SPC,
        "DRI_MRANGE_E_ERR": DRI_MRANGE_E_ERR,
        "DRI_ERR_ASR_FULL": DRI_ERR_ASR_FULL,
        "DRI_ERR_ASR_CANNOT_WAIT": DRI_ERR_ASR_CANNOT_WAIT,
        "DRI_ERR_NEXTASR_REQUIRED": DRI_ERR_NEXTASR_REQUIRED,
        "DRI_ERR_EVENT_CANCELLED": DRI_ERR_EVENT_CANCELLED,
        "DRI_ERR_EVENT_NOCANCEL": DRI_ERR_EVENT_NOCANCEL,
        "DRI_ERR_WX_VIOLATION": DRI_ERR_WX_VIOLATION,
        "DRI_ERR_MRANGE_FAULT": DRI_ERR_MRANGE_FAULT,
        "DRI_ERR_REDUCED_ACCESS": DRI_ERR_REDUCED_ACCESS,
        "DRI_ERR_DEFINE_DEPTH": DRI_ERR_DEFINE_DEPTH,
    }
    for k, expected in schema.get("flexos_constants", {}).items():
        raw_c = abi_defs.get(k)
        # Parse parenthesized C literals like (-18) or (0x80000000u) directly if needed
        if raw_c is None and abi_h_path.is_file():
            m = re.search(rf"^\s*#define\s+{re.escape(k)}\s+\(([^)]+)\)", abi_h_path.read_text(encoding="utf-8"), re.MULTILINE)
            if m:
                tok = m.group(1).strip().rstrip("uUL")
                raw_c = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
        if raw_c != expected:
            errors.append(f"C99_FLEXOS_ABI_DRIFT:{k}: expected={expected} got={raw_c}")
        if flexos_py_map.get(k) != expected:
            errors.append(f"PYTHON_FLEXOS_DRIFT:{k}: expected={expected} got={flexos_py_map.get(k)}")

    if int(RWEDMask.OWNER_D) != 0x0001 or int(RWEDMask.OWNER_R) != 0x0008 or int(RWEDMask.WORLD_R) != 0x0800:
        errors.append("PYTHON_RWEDMASK_WMEX_BITORDER_DRIFT")

    # 4d. Verify Concurrent CP/M 3.1 + Windows Pillars (C1-C3) constants parity
    ccpm31_py_map = {
        "DRI_CCPM31_MAX_VCS": DRI_CCPM31_MAX_VCS,
        "DRI_CCPM31_CRT_ROWS": DRI_CCPM31_CRT_ROWS,
        "DRI_CCPM31_CRT_COLS": DRI_CCPM31_CRT_COLS,
        "DRI_SER_PORTS": DRI_SER_PORTS,
        "DRI_SER_MSG_BYTES": DRI_SER_MSG_BYTES,
        "DRI_SER_DATA_MAX": DRI_SER_DATA_MAX,
        "DRI_SER_IN_Q_CAP": DRI_SER_IN_Q_CAP,
        "DRI_SER_OUT_Q_CAP": DRI_SER_OUT_Q_CAP,
        "DRI_SER_RING_CAP": DRI_SER_RING_CAP,
        "DRI_SER_PROTO_DTR": DRI_SER_PROTO_DTR,
        "DRI_SER_PROTO_RTS": DRI_SER_PROTO_RTS,
        "DRI_SER_PROTO_XON": DRI_SER_PROTO_XON,
        "DRI_NDP_SEVERE_MASK": DRI_NDP_SEVERE_MASK,
        "DRI_NDP_NONSEVERE_MASK": DRI_NDP_NONSEVERE_MASK,
        "DRI_SHARED_CODE_SLOTS": DRI_SHARED_CODE_SLOTS,
        "DRI_POLL_LIST_CAP": DRI_POLL_LIST_CAP,
        "DRI_DIRBCB_SLOTS": DRI_DIRBCB_SLOTS,
        "DRI_DATBCB_SLOTS": DRI_DATBCB_SLOTS,
        "DRI_ERR_WIN_SEM_BUSY": DRI_ERR_WIN_SEM_BUSY,
        "DRI_ERR_XIOS_ESC_DENIED": DRI_ERR_XIOS_ESC_DENIED,
        "DRI_ERR_GFX_SWITCH_LOCKED": DRI_ERR_GFX_SWITCH_LOCKED,
        "DRI_ERR_SER_PROTO_INVALID": DRI_ERR_SER_PROTO_INVALID,
        "DRI_ERR_SER_MX_UNOWNED": DRI_ERR_SER_MX_UNOWNED,
        "DRI_ERR_NDP_ABSENT": DRI_ERR_NDP_ABSENT,
        "DRI_ERR_NDP_ORDER_FAULT": DRI_ERR_NDP_ORDER_FAULT,
        "DRI_ERR_NDP_SEVERE_ABORT": DRI_ERR_NDP_SEVERE_ABORT,
        "DRI_ERR_SHARE_8080_FORBIDDEN": DRI_ERR_SHARE_8080_FORBIDDEN,
        "DRI_ERR_MEDIA_CHANGED": DRI_ERR_MEDIA_CHANGED,
        "DRI_ERR_BCB_DIRTY_DIR": DRI_ERR_BCB_DIRTY_DIR,
        "DRI_ERR_FCB_CHECKSUM": DRI_ERR_FCB_CHECKSUM,
    }
    abi_h_text = abi_h_path.read_text(encoding="utf-8") if abi_h_path.is_file() else ""
    for k, expected in schema.get("ccpm31_constants", {}).items():
        raw_c = abi_defs.get(k)
        if raw_c is None and abi_h_text:
            m = re.search(rf"^\s*#define\s+{re.escape(k)}\s+\(([^)]+)\)", abi_h_text, re.MULTILINE)
            if m:
                tok = m.group(1).strip().rstrip("uUL")
                raw_c = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
        if raw_c != expected:
            errors.append(f"C99_CCPM31_ABI_DRIFT:{k}: expected={expected} got={raw_c}")
        if ccpm31_py_map.get(k) != expected:
            errors.append(f"PYTHON_CCPM31_DRIFT:{k}: expected={expected} got={ccpm31_py_map.get(k)}")

    # 4e. Verify Brochure Pillars 11-12 (Access B-Tree, SID, CDOS V86/EEMS/MGE) constants parity
    brochure_py_map = {
        "DRI_BTREE_ORDER": DRI_BTREE_ORDER,
        "DRI_BTREE_MAX_KEYS": DRI_BTREE_MAX_KEYS,
        "DRI_BTREE_MAX_CHILDREN": DRI_BTREE_MAX_CHILDREN,
        "DRI_BTREE_MAX_NODES": DRI_BTREE_MAX_NODES,
        "DRI_BTREE_MAX_RECORDS": DRI_BTREE_MAX_RECORDS,
        "DRI_BTREE_MAX_INDEXES": DRI_BTREE_MAX_INDEXES,
        "DRI_BTREE_KEY_LEN": DRI_BTREE_KEY_LEN,
        "DRI_SID_MAX_SYMBOLS": DRI_SID_MAX_SYMBOLS,
        "DRI_SID_MAX_PASSPOINTS": DRI_SID_MAX_PASSPOINTS,
        "DRI_SID_TRACE_CAP": DRI_SID_TRACE_CAP,
        "DRI_V86_MAX_TASKS": DRI_V86_MAX_TASKS,
        "DRI_V86_MAX_PAGES": DRI_V86_MAX_PAGES,
        "DRI_V86_PAGE_BYTES": DRI_V86_PAGE_BYTES,
        "DRI_EEMS_MAX_BOARDS": DRI_EEMS_MAX_BOARDS,
        "DRI_EEMS_MAX_BANKS": DRI_EEMS_MAX_BANKS,
        "DRI_EEMS_FRAME_SLOTS": DRI_EEMS_FRAME_SLOTS,
        "DRI_EEMS_BANK_BYTES": DRI_EEMS_BANK_BYTES,
        "DRI_MGE_MAX_WORKSTATIONS": DRI_MGE_MAX_WORKSTATIONS,
        "DRI_ERR_BTREE_FULL": DRI_ERR_BTREE_FULL,
        "DRI_ERR_BTREE_NOT_FOUND": DRI_ERR_BTREE_NOT_FOUND,
        "DRI_ERR_BTREE_LOCKED": DRI_ERR_BTREE_LOCKED,
        "DRI_ERR_BTREE_DUP_LIMIT": DRI_ERR_BTREE_DUP_LIMIT,
        "DRI_ERR_SID_SYM_NOT_FOUND": DRI_ERR_SID_SYM_NOT_FOUND,
        "DRI_ERR_SID_PP_FULL": DRI_ERR_SID_PP_FULL,
        "DRI_ERR_SID_EXPR_INVALID": DRI_ERR_SID_EXPR_INVALID,
        "DRI_ERR_V86_PAGE_FAULT": DRI_ERR_V86_PAGE_FAULT,
        "DRI_ERR_V86_TASK_LIMIT": DRI_ERR_V86_TASK_LIMIT,
        "DRI_ERR_EEMS_BANK_FAULT": DRI_ERR_EEMS_BANK_FAULT,
        "DRI_ERR_PERSONALITY_DENIED": DRI_ERR_PERSONALITY_DENIED,
        "DRI_ERR_DRNET_AUTH": DRI_ERR_DRNET_AUTH,
    }
    for k, expected in schema.get("brochure_pillars_constants", {}).items():
        raw_c = abi_defs.get(k)
        if raw_c is None and abi_h_text:
            m = re.search(rf"^\s*#define\s+{re.escape(k)}\s+\(([^)]+)\)", abi_h_text, re.MULTILINE)
            if m:
                tok = m.group(1).strip().rstrip("uUL")
                raw_c = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
        if raw_c != expected:
            errors.append(f"C99_BROCHURE_ABI_DRIFT:{k}: expected={expected} got={raw_c}")
        if brochure_py_map.get(k) != expected:
            errors.append(f"PYTHON_BROCHURE_DRIFT:{k}: expected={expected} got={brochure_py_map.get(k)}")

    # 4f. Verify FlexOS Pillars 11-12 (FlexNet NET:, sm:, Removable Subdrivers, 386 V86/DR0-7) parity
    flexos11_12_py_map = {
        "DRI_NET_MAX_CONNS": DRI_NET_MAX_CONNS,
        "DRI_NET_NOIP_MAX": DRI_NET_NOIP_MAX,
        "DRI_NET_OIP_BYTES": DRI_NET_OIP_BYTES,
        "DRI_NET_MAX_DGRAM": DRI_NET_MAX_DGRAM,
        "DRI_NET_MAX_SOCKETS": DRI_NET_MAX_SOCKETS,
        "DRI_NET_NAME_LEN": DRI_NET_NAME_LEN,
        "DRI_SM_MAX_REGIONS": DRI_SM_MAX_REGIONS,
        "DRI_SM_BUF_BYTES": DRI_SM_BUF_BYTES,
        "DRI_SUBDRV_MAX_SLOTS": DRI_SUBDRV_MAX_SLOTS,
        "DRI_SUBDRV_REMOVABLE": DRI_SUBDRV_REMOVABLE,
        "DRI_SUBDRV_UNINSTALL": DRI_SUBDRV_UNINSTALL,
        "DRI_WM_MAX_WINDOWS": DRI_WM_MAX_WINDOWS,
        "DRI_V86_MAX_ADDR": DRI_V86_MAX_ADDR,
        "DRI_V86_DR_SLOTS": DRI_V86_DR_SLOTS,
        "DRI_ERR_SM_REMOTE_DENIED": DRI_ERR_SM_REMOTE_DENIED,
        "DRI_ERR_NET_LNAMESET": DRI_ERR_NET_LNAMESET,
        "DRI_ERR_NET_NO_OIP": DRI_ERR_NET_NO_OIP,
        "DRI_ERR_NET_CONFAIL": DRI_ERR_NET_CONFAIL,
        "DRI_ERR_NET_MOREDATA": DRI_ERR_NET_MOREDATA,
        "DRI_ERR_NET_REQTMO": DRI_ERR_NET_REQTMO,
        "DRI_ERR_SUBDRV_PERMANENT": DRI_ERR_SUBDRV_PERMANENT,
        "DRI_ERR_V86_PRIV_TRAP": DRI_ERR_V86_PRIV_TRAP,
        "DRI_ERR_V86_RANGE_FAULT": DRI_ERR_V86_RANGE_FAULT,
        "DRI_ERR_WM_FULL": DRI_ERR_WM_FULL,
    }
    for k, expected in schema.get("flexos_pillars_11_12_constants", {}).items():
        raw_c = abi_defs.get(k)
        if raw_c is None and abi_h_text:
            m = re.search(rf"^\s*#define\s+{re.escape(k)}\s+\(([^)]+)\)", abi_h_text, re.MULTILINE)
            if m:
                tok = m.group(1).strip().rstrip("uUL")
                raw_c = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
        if raw_c != expected:
            errors.append(f"C99_FLEXOS11_12_ABI_DRIFT:{k}: expected={expected} got={raw_c}")
        if flexos11_12_py_map.get(k) != expected:
            errors.append(f"PYTHON_FLEXOS11_12_DRIFT:{k}: expected={expected} got={flexos11_12_py_map.get(k)}")

    # 4f. Verify Concurrent CP/M-86 2.0 (8-inch SSSD OEM Kit) XIOS constants parity
    ccpm20_py_map = {
        "DRI_XIOS20_FUNC_COUNT": DRI_XIOS20_FUNC_COUNT,
        "DRI_XIOS20_FLAG_TICK": DRI_XIOS20_FLAG_TICK,
        "DRI_XIOS20_FLAG_SEC": DRI_XIOS20_FLAG_SEC,
        "DRI_XIOS20_FLAG_MIN": DRI_XIOS20_FLAG_MIN,
        "DRI_XIOS20_FLAG_FDC": DRI_XIOS20_FLAG_FDC,
        "DRI_XIOS20_FLAG_KEY": DRI_XIOS20_FLAG_KEY,
        "DRI_XIOS20_FLAG_BELL": DRI_XIOS20_FLAG_BELL,
        "DRI_XIOS20_TICKS_PER_SEC": DRI_XIOS20_TICKS_PER_SEC,
        "DRI_XIOS20_KB_BUF_LEN": DRI_XIOS20_KB_BUF_LEN,
        "DRI_XIOS20_IRQ_CANARY": DRI_XIOS20_IRQ_CANARY,
        "DRI_XIOS20_DMA_PAGE_BYTES": DRI_XIOS20_DMA_PAGE_BYTES,
        "DRI_XIOS20_SECTOR_BYTES": DRI_XIOS20_SECTOR_BYTES,
        "DRI_XIOS20_MDISK_SEG_KB": DRI_XIOS20_MDISK_SEG_KB,
        "DRI_XIOS20_MDISK_MAX_SEGS": DRI_XIOS20_MDISK_MAX_SEGS,
        "DRI_XIOS20_MAX_MDS": DRI_XIOS20_MAX_MDS,
        "DRI_XIOS20_STATLINE_COLS": DRI_XIOS20_STATLINE_COLS,
        "DRI_CCPM20_MIN_MEM_KB": DRI_CCPM20_MIN_MEM_KB,
        "DRI_CCPM20_LDR_SEG": DRI_CCPM20_LDR_SEG,
        "DRI_CCPM20_CMD_HDR_BYTES": DRI_CCPM20_CMD_HDR_BYTES,
        "DRI_CCB_CSM_BUFFERED": DRI_CCB_CSM_BUFFERED,
        "DRI_CCB_CSM_BACKGROUND": DRI_CCB_CSM_BACKGROUND,
        "DRI_CCB_CSM_PURGING": DRI_CCB_CSM_PURGING,
        "DRI_CCB_CSM_NOSWITCH": DRI_CCB_CSM_NOSWITCH,
        "DRI_CCB_CSM_CTRLS": DRI_CCB_CSM_CTRLS,
        "DRI_CCB_CSM_CTRLO": DRI_CCB_CSM_CTRLO,
        "DRI_CCB_CSM_CTRLP": DRI_CCB_CSM_CTRLP,
        "DRI_ERR_XIOS_ILL_FUNC": DRI_ERR_XIOS_ILL_FUNC,
        "DRI_ERR_ISR_ILLEGAL_OS_CALL": DRI_ERR_ISR_ILLEGAL_OS_CALL,
        "DRI_ERR_ISR_STACK_CANARY": DRI_ERR_ISR_STACK_CANARY,
        "DRI_ERR_DMA_64K_SPAN_UNBOUND": DRI_ERR_DMA_64K_SPAN_UNBOUND,
        "DRI_ERR_DISK_RETRY_EXHAUSTED": DRI_ERR_DISK_RETRY_EXHAUSTED,
        "DRI_ERR_STATLINE_BUSY": DRI_ERR_STATLINE_BUSY,
        "DRI_ERR_MDISK_ABSENT": DRI_ERR_MDISK_ABSENT,
        "DRI_ERR_CCPM_HDR_INVALID": DRI_ERR_CCPM_HDR_INVALID,
        "DRI_ERR_CCPM_MEM_LOW": DRI_ERR_CCPM_MEM_LOW,
        "DRI_ERR_CCPM_SEG_OVERLAP": DRI_ERR_CCPM_SEG_OVERLAP,
    }
    for k, expected in schema.get("ccpm20_xios_constants", {}).items():
        raw_c = abi_defs.get(k)
        if raw_c is None and abi_h_text:
            m = re.search(rf"^\s*#define\s+{re.escape(k)}\s+\(([^)]+)\)", abi_h_text, re.MULTILINE)
            if m:
                tok = m.group(1).strip().rstrip("uUL")
                raw_c = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
        if raw_c != expected:
            errors.append(f"C99_CCPM20_ABI_DRIFT:{k}: expected={expected} got={raw_c}")
        if ccpm20_py_map.get(k) != expected:
            errors.append(f"PYTHON_CCPM20_DRIFT:{k}: expected={expected} got={ccpm20_py_map.get(k)}")

    # 5. Verify byte-exact mirror with Zoe/edge_core/c when sibling repo exists
    zoe_c_dir = REPO_ROOT.parent / "Zoe" / "edge_core" / "c"
    zoe_checked = False
    if zoe_c_dir.is_dir():
        zoe_checked = True
        for fname in (
            "dri_intel_ops.h",
            "dri_kernel.h",
            "dri_kernel.c",
            "test_dri_kernel.c",
            "dri_abi.yaml",
            "dri_kernel_abi.h",
            "dri_flexos_async.h",
            "dri_flexos_async.c",
            "test_dri_flexos_async.c",
            "dri_flexos_net_v86.h",
            "dri_flexos_net_v86.c",
            "test_dri_flexos_net_v86.c",
            "dri_ccpm31_xios.h",
            "dri_ccpm31_xios.c",
            "test_dri_ccpm31_xios.c",
            "dri_access_btree.h",
            "dri_access_btree.c",
            "test_dri_access_btree.c",
            "dri_sid_debug.h",
            "dri_sid_debug.c",
            "test_dri_sid_debug.c",
            "dri_cdos_vmm.h",
            "dri_cdos_vmm.c",
            "test_dri_cdos_vmm.c",
            "dri_ccpm20_xios.h",
            "dri_ccpm20_xios.c",
            "test_dri_ccpm20_xios.c",
        ):
            a = c99_dir / fname
            b = zoe_c_dir / fname
            if not a.is_file() or not b.is_file():
                errors.append(f"MIRROR_MISSING:{fname}")
            elif a.read_bytes() != b.read_bytes():
                errors.append(f"MIRROR_BYTE_DRIFT:{fname}")

    schema_sha256 = hashlib.sha256(schema_path.read_bytes()).hexdigest()[:24]
    return {
        "contract": schema["contract"],
        "parity_ok": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
        "zoe_mirror_checked": zoe_checked,
        "schema_sha256": schema_sha256,
        "svc_count": len(BICAMERAL_OS_ABI_SVCS),
        "c99_defines_parsed": len(defs),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify single-source Bicameral OS ABI parity.")
    ap.add_argument("--json", action="store_true", help="Emit JSON report")
    args = ap.parse_args()
    res = run_abi_parity_audit()
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        status = "PASS" if res["parity_ok"] else "FAIL"
        print(f"ABI Parity Check: {status} (errors={res['error_count']}, zoe_mirror={res['zoe_mirror_checked']}, sha256={res['schema_sha256']})")
        for e in res["errors"]:
            print(f"  - {e}")
    return 0 if res["parity_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
