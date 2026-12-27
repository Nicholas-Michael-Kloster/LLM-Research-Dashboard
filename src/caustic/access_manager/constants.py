"""Authentic Digital Research Access Manager (March 1983) constants, error codes, and formulas.

Clean-room specification constants for Pillar 11 of Unified Bicameral GEM OS, grounded in:
  - Digital Research, Access Manager Reference Manual (March 1983, First Edition)
  - Digital Research, Access Manager Programmer's Guide for the CP/M Family (March 1983, Third Edition)

Constitutional invariants enforced:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
import os
from enum import IntEnum
from pathlib import Path
from typing import Any

ACCESS_MANAGER_CONTRACT: str = "gem-access-manager-pillar11/v1.0"

# Fundamental architectural constants (Programmer's Guide Section 1.3 & Reference Manual Section 3)
SECTOR_BYTES: int = 128
DATA_HEADER_BYTES: int = 128
NODE_HEADER_BYTES: int = 10
KEY_DRN_BYTES: int = 4
MIN_RECLEN: int = 4
MAX_KEYLEN: int = 48
MIN_NUMERIC_KEYLEN: int = 2
MIN_DUPKEY_KEYLEN: int = 3
MIN_KEYS_PER_NODE: int = 4
MAX_KEYS_PER_NODE: int = 124
MIN_BUFFERS: int = 3
MAX_NODES_16BIT: int = 65535
DEFAULT_NNSEC: int = 4  # 512-byte index records (DRI compatibility standard)
DELETED_RECORD_FLAG: int = 0xFF

# Table 1-2: CP/M vs MP/M II Design Constraints
CPM_LIMITS: dict[str, int] = {
    "max_kv": 124,
    "max_idx": 10,
    "max_dat": 20,
    "max_bufs": 18,
    "max_users": 1,
    "max_idx_bytes": 8 * 1024 * 1024,
    "max_dat_bytes": 8 * 1024 * 1024,
}

MPM_LIMITS: dict[str, int] = {
    "max_kv": 124,
    "max_idx": 40,
    "max_dat": 40,
    "max_bufs": 60,
    "max_users": 8,
    "max_idx_bytes": 8 * 1024 * 1024,
    "max_dat_bytes": 32 * 1024 * 1024,
}

# Table 1-3: AM80x.RSP MP/M II Queue Space Requirements in common memory (bytes)
RSP_QUEUE_BYTES: dict[int, int] = {
    3: 768,
    4: 1024,
    6: 1280,
    8: 1792,
}


def constitutional_metadata() -> dict[str, Any]:
    """Return canonical non-clinical constitutional invariants for all Access Manager receipts."""
    return {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }


class KeyType(IntEnum):
    """Index key ordering mode (OPNIDX KEYTYP%)."""

    ALPHANUMERIC = 0
    SIGNED_INT = 1


class DLockCode(IntEnum):
    """Logical file/record lock request and release codes (Tables 3-12 and 3-35)."""

    NONE = 0
    SHARED_REC = 1
    EXCL_REC = 2
    SHARED_FILE = 3
    EXCL_FILE = 4
    FREE_ANY_REC = 5
    FREE_ALL_FILE = 6
    FREE_ALL_GE_FILE = 7


class LokCod(IntEnum):
    """Result codes returned by LOKCOD (Reference Manual Section 3, p. 3-51)."""

    OK = 0
    RECORD_CONFLICT = 1  # Record lock conflict, shared-file block on excl-file, or unlock not held
    EXCL_FILE_CONFLICT = 2  # Another user holds an exclusive file lock


class AddKeyResult(IntEnum):
    """Return values for ADDKEY (Table 3-1)."""

    DUP_SEQ_EXHAUSTED = 0
    OK = 1
    DUPLICATE_EXISTS = 2
    LOCK_DENIED = 4


class DelKeyResult(IntEnum):
    """Return values for DELKEY (Table 3-8)."""

    NOT_FOUND = 0
    OK = 1
    DRN_MISMATCH = 2
    LOCK_DENIED = 4


class UpdPtrResult(IntEnum):
    """Return values for UPDPTR (Table 3-38)."""

    NOT_FOUND = 0
    OK = 1
    LOCK_DENIED = 4


class AMError(IntEnum):
    """Complete Table 4-1 Access Manager User Error Codes (Reference Manual pp. 4-2 to 4-6)."""

    OK = 0
    AE_IDX_DISK_FULL = 21
    AG_IDX_NO_HEADER = 23
    AH_IDX_DIR_FULL = 24
    AI_IDX_CLOSE_MISSING = 25
    AN_KEY_OUT_OF_RANGE = 30
    AO_BAD_IDXNAME = 31
    BA_KEY_IN_USE = 33
    BB_KEYLEN_GT_48 = 34
    BC_IDXVAL_TOO_SHORT = 35
    BD_ZERO_DRN = 36
    BG_KEYLEN_TOO_LONG_FOR_NNSEC = 39
    BH_IDX_CORRUPT = 40
    BK_SAVIDX_REOPEN_FAIL = 43
    BL_IDX_INACTIVE = 44
    BN_IDX_NOT_OPEN = 46

    CC_DAT_DISK_FULL = 51
    CD_DRN_ZERO_OR_EOF = 52
    CE_DAT_READ_EOF_OR_NO_HDR = 53
    CF_DAT_DIR_FULL = 54
    CG_DAT_CLOSE_MISSING = 55
    CL_FILE_OUT_OF_RANGE = 60
    CM_BAD_FILNAME = 61
    CO_FILE_IN_USE = 63
    DE_DELETED_REC_NOT_FF = 69
    DF_DAT_CORRUPT = 70
    DI_SAVDAT_REOPEN_FAIL = 73
    DJ_DAT_INACTIVE = 74
    DL_DAT_NOT_OPEN = 76

    EC_IDX_PHYS_IO = 83
    ED_IDX_RO_DISK = 84
    EE_IDX_RO_FILE = 85
    EF_IDX_BAD_DRIVE = 86
    EG_IDX_OTHER_PROC = 87
    EH_IDX_FCB_CHECKSUM = 88
    EI_IDX_BAD_PASSWORD = 89
    EJ_IDX_DUP_CREATE = 90
    EK_IDX_WILDCARD = 91
    EL_IDX_OPEN_LIMIT = 92
    EM_IDX_LOCK_EXHAUSTED = 93

    GA_DAT_PHYS_IO = 113
    GB_DAT_RO_DISK = 114
    GC_DAT_RO_FILE = 115
    GD_DAT_BAD_DRIVE = 116
    GE_DAT_OTHER_PROC = 117
    GF_DAT_FCB_CHECKSUM = 118
    GG_DAT_BAD_PASSWORD = 119
    GH_DAT_DUP_CREATE = 120
    GI_DAT_WILDCARD = 121
    GJ_DAT_OPEN_LIMIT = 122
    GK_DAT_LOCK_EXHAUSTED = 123

    IA_ERAIDX_NOT_OPEN = 145
    IB_ERAIDX_NOT_FOUND = 146
    IC_IDX_BAD_DLOCK = 147
    II_IDX_BAD_PARAM = 153
    IJ_NO_INTUSR_IDX = 154
    IK_NODES_EXCEED_65535 = 155
    JA_PROGID_OUT_OF_RANGE = 161
    JB_INPUT_QUEUE_FAIL = 162
    JC_OUTPUT_QUEUE_FAIL = 163
    JO_ERADAT_NOT_OPEN = 175
    K_AT_ERADAT_NOT_FOUND = 176
    KA_DAT_BAD_DLOCK = 177
    KG_DAT_BAD_PARAM = 183
    KH_NO_INTUSR_DAT = 184
    MA_BAD_SETUP = 209


AM_ERROR_MNEMONICS: dict[int, str] = {
    0: "OK",
    21: "AE", 23: "AG", 24: "AH", 25: "AI", 30: "AN", 31: "AO", 33: "BA",
    34: "BB", 35: "BC", 36: "BD", 39: "BG", 40: "BH", 43: "BK", 44: "BL", 46: "BN",
    51: "CC", 52: "CD", 53: "CE", 54: "CF", 55: "CG", 60: "CL", 61: "CM",
    63: "CO", 69: "DE", 70: "DF", 73: "DI", 74: "DJ", 76: "DL",
    83: "EC", 84: "ED", 85: "EE", 86: "EF", 87: "EG", 88: "EH", 89: "EI",
    90: "EJ", 91: "EK", 92: "EL", 93: "EM",
    113: "GA", 114: "GB", 115: "GC", 116: "GD", 117: "GE", 118: "GF", 119: "GG",
    120: "GH", 121: "GI", 122: "GJ", 123: "GK",
    145: "IA", 146: "IB", 147: "IC", 153: "II", 154: "IJ", 155: "IK",
    161: "JA", 162: "JB", 163: "JC", 175: "JO", 176: "K@", 177: "KA",
    183: "KG", 184: "KH", 209: "MA",
}

AM_ERROR_DESCRIPTIONS: dict[int, str] = {
    0: "Success",
    21: "Cannot write index file record (disk or directory full)",
    23: "Cannot read index file record (corrupt or no header record)",
    24: "No more directory space for new index file",
    25: "Index filename not found in directory on close",
    30: "Index file number (KEY%) out of range (0 <= KEY% < NKEYS%)",
    31: "Illegal or null index filename (IDXNAME$)",
    33: "Index file number (KEY%) already in use",
    34: "Key length (KEYLEN%) exceeds 48 bytes",
    35: "IDXVAL$ output buffer too short for KEYLEN%",
    36: "Zero data record number passed to ADDKEY",
    39: "KEYLEN% too long for assigned sectors NNSEC% (MAXKV < 4)",
    40: "Index file is corrupted (not closed with CLSIDX/SAVIDX or seal mismatch)",
    43: "Could not reopen index file during SAVIDX",
    44: "Index file (KEY%) is inactive on close",
    46: "Index file (KEY%) is not currently open",
    51: "Cannot write data record (disk or directory full)",
    52: "Data record number (DRN%) is zero or beyond logical end-of-file",
    53: "Cannot read data record (no header record, past EOF, or unwritten)",
    54: "No more directory space for new data file",
    55: "Cannot close data file (filename missing in directory)",
    60: "Data file number (FILE%) out of range (0 <= FILE% < NDATF%)",
    61: "Illegal or null data filename (FILNAME$)",
    63: "Data file number (FILE%) already in use",
    69: "First byte of deleted data record is not 0xFF",
    70: "Data file is corrupted (not closed with CLSDAT/SAVDAT or seal mismatch)",
    73: "Could not reopen data file during SAVDAT",
    74: "Data file (FILE%) is inactive on close",
    76: "Data file (FILE%) is not currently open",
    83: "Physical I/O error on index file",
    84: "Attempt to update index file on read-only disk",
    85: "Attempt to update read-only index file",
    86: "Index filename references nonexistent drive or inactive FCB",
    87: "Index file opened by another process",
    88: "FCB checksum error on index file close",
    89: "Incorrect or missing password for index file",
    90: "OPNIDX duplicate create guard triggered",
    91: "Illegal wildcard character (?) in index filename",
    92: "Operating system open file limit exceeded on index open",
    93: "System lock list exhausted on index operation",
    113: "Physical I/O error on data file",
    114: "Attempt to update data file on read-only disk",
    115: "Attempt to update read-only data file",
    116: "Data filename references nonexistent drive or inactive FCB",
    117: "Data file opened by another process",
    118: "FCB checksum error on data file close",
    119: "Incorrect or missing password for data file",
    120: "OPNDAT duplicate create guard triggered",
    121: "Illegal wildcard character (?) in data filename",
    122: "Operating system open file limit exceeded on data open",
    123: "System lock list exhausted on data operation",
    145: "Attempt to erase index file (KEY%) that is not open",
    146: "Index filename not found in directory during ERAIDX",
    147: "Illegal lock code (DLOCK%) on index function",
    153: "Bad parameter value on index function",
    154: "INTUSR not called or invalid language interface (index)",
    155: "Number of B-Tree nodes in index file exceeds 65,535",
    161: "Program number (PROGID%) is out of range",
    162: "Cannot open Access Manager input queue",
    163: "Cannot open user output queue",
    175: "Attempt to erase data file (FILE%) that is not open",
    176: "Data filename not found in directory during ERADAT",
    177: "Illegal lock code (DLOCK%) on data function",
    183: "Bad parameter value on data function",
    184: "INTUSR not called or invalid language interface (data)",
    209: "Illegal SETUP parameter value or buffer area too small",
}


class AccessManagerError(RuntimeError):
    """Base exception for Access Manager failures."""


class AccessManagerUserError(AccessManagerError):
    """Raised when ERROPT% == 0 and a Table 4-1 user error occurs."""

    def __init__(self, code: AMError, detail: str = "") -> None:
        self.code = AMError(int(code))
        self.mnemonic = AM_ERROR_MNEMONICS.get(int(self.code), "??")
        self.detail = detail or AM_ERROR_DESCRIPTIONS.get(int(self.code), "Unknown error")
        super().__init__(
            f"USER ERROR ... {self.mnemonic} ({int(self.code)}) ... {self.detail}"
        )


class AccessManagerInternalError(AccessManagerError):
    """Raised on untrapable internal consistency violations (Section 4.1.1)."""

    def __init__(self, code: str, detail: str) -> None:
        self.internal_code = code
        self.detail = detail
        super().__init__(f"Access Manager Internal Error ... {code} ... {detail}")


# ---------------------------------------------------------------------------
# Exact Digital Research Mathematical Sizing & Layout Formulas
# ---------------------------------------------------------------------------


def compute_max_keys_per_node(nnsec: int, keylen: int, *, cap_max: int = MAX_KEYS_PER_NODE) -> int:
    """Compute MAXKV: largest even integer <= ((NNSEC% * 128) - 10) / (KEYLEN% + 4).

    Matches Reference Manual p. 3-68 and Table 1-2 (capped at 124).
    Example: NNSEC%=4 (512B), KEYLEN%=10 -> ((512 - 10) // 14) = 35 -> largest even = 34.
    """
    if nnsec < 1 or keylen < 1:
        return 0
    raw = ((int(nnsec) * SECTOR_BYTES) - NODE_HEADER_BYTES) // (int(keylen) + KEY_DRN_BYTES)
    even = raw - (raw % 2)
    return min(even, int(cap_max))


def compute_first_usable_drn(reclen: int) -> int:
    """Compute first usable 1-based data record number beginning at or after byte 128.

    Formula (Reference Manual p. 3-63): INT((128 + RECLEN% - 1) / RECLEN%) + 1.
    Examples: RECLEN=32 -> 5; RECLEN=128 -> 2; RECLEN=4 -> 33.
    """
    if reclen < MIN_RECLEN:
        raise ValueError(f"RECLEN% must be >= {MIN_RECLEN}, got {reclen}")
    return ((DATA_HEADER_BYTES + int(reclen) - 1) // int(reclen)) + 1


def compute_single_user_buffer_bytes(nkeys: int, ndatf: int, nbufs: int, nnsec: int) -> int:
    """Compute single-user AM80BUF size in bytes (Programmer's Guide p. 1-9).

    Formula: ((NKEYS% + NDATF%) * 44) + (NBUFS% * ((NNSEC% * 128) + 52))
    Witness: NKEYS=3, NDATF=1, NBUFS=6, NNSEC=4 -> 3,560 bytes.
    Witness (RECREATE): NKEYS=1, NDATF=1, NBUFS=8, NNSEC=4 -> 4,600 bytes.
    """
    return ((int(nkeys) + int(ndatf)) * 44) + (int(nbufs) * ((int(nnsec) * SECTOR_BYTES) + 52))


def compute_multiuser_buffer_bytes(nbufs: int, nnsec: int) -> int:
    """Compute AM80MBUF multiuser server buffer storage in bytes (Programmer's Guide p. 1-8).

    Formula: 2504 + (NBUFS% * ((128 * NNSEC%) + 52))
    """
    return 2504 + (int(nbufs) * ((SECTOR_BYTES * int(nnsec)) + 52))


def compute_index_size_bounds(entries: int, nnsec: int, keylen: int) -> dict[str, int]:
    """Compute min/max index file bytes per Reference Manual p. 3-69 algorithm."""
    maxkv = compute_max_keys_per_node(nnsec, keylen)
    if maxkv < MIN_KEYS_PER_NODE:
        raise ValueError(f"MAXKV={maxkv} < {MIN_KEYS_PER_NODE} for nnsec={nnsec}, keylen={keylen}")

    def _nodes_for_fanout(fill: int) -> int:
        if entries <= 0:
            return 0
        leaf_nodes = math.ceil(entries / fill)
        total = leaf_nodes
        idx_nodes = leaf_nodes
        while idx_nodes > 1:
            idx_nodes = math.ceil(idx_nodes / (fill + 1))
            total += idx_nodes
        return total

    min_nodes = _nodes_for_fanout(maxkv)
    max_nodes = _nodes_for_fanout(maxkv // 2)
    rec_bytes = int(nnsec) * SECTOR_BYTES
    return {
        "maxkv": maxkv,
        "min_nodes": min_nodes,
        "max_nodes": max_nodes,
        "min_bytes": (min_nodes + 1) * rec_bytes,
        "max_bytes": (max_nodes + 1) * rec_bytes,
    }


def parse_filename_and_password(
    spec: str,
    base_dir: Path,
    *,
    is_index: bool,
) -> tuple[str, Path, str | None]:
    """Parse an Access Manager file spec `FILENAME[;PASSWORD]` into `(canonical_key, disk_path, password)`.

    Handles authentic CP/M drive prefixes (e.g. `B:CUST.IDX;SCRAMBLE`), relative names,
    and absolute POSIX paths while blocking directory traversal in relative specs.
    """
    if not isinstance(spec, str):
        raise AccessManagerUserError(AMError.AO_BAD_IDXNAME if is_index else AMError.CM_BAD_FILNAME)
    raw = spec.strip()
    if not raw:
        raise AccessManagerUserError(AMError.AO_BAD_IDXNAME if is_index else AMError.CM_BAD_FILNAME)

    if ";" in raw:
        name_part, password = raw.split(";", 1)
        name_part = name_part.strip()
        password = password.strip()
        if not password:
            password = None
    else:
        name_part, password = raw, None

    if not name_part:
        raise AccessManagerUserError(AMError.AO_BAD_IDXNAME if is_index else AMError.CM_BAD_FILNAME)

    if "?" in name_part or "*" in name_part:
        raise AccessManagerUserError(AMError.EK_IDX_WILDCARD if is_index else AMError.GI_DAT_WILDCARD)

    # Absolute POSIX path: keep exact directory, normalize logical lookup key
    if os.path.isabs(name_part):
        disk_path = Path(name_part)
        canonical = str(disk_path).upper()
        return canonical, disk_path, password

    # Authentic CP/M single-letter drive prefix (e.g., B:CUST.IDX -> base_dir/B_CUST.IDX)
    if len(name_part) >= 3 and name_part[1] == ":" and name_part[0].isalpha():
        drive = name_part[0].upper()
        rest = name_part[2:].strip().replace("\\", "/")
        if not rest or ".." in Path(rest).parts or rest.startswith("/"):
            raise AccessManagerUserError(AMError.AO_BAD_IDXNAME if is_index else AMError.CM_BAD_FILNAME)
        clean_rest = rest.upper()
        canonical = f"{drive}:{clean_rest}"
        disk_path = Path(base_dir) / f"{drive}_{clean_rest.replace('/', '_')}"
        return canonical, disk_path, password

    # Relative filename inside base_dir (case-folded to uppercase per CP/M Manual p. 3-62)
    rel = name_part.replace("\\", "/")
    rel_path = Path(rel)
    if ".." in rel_path.parts or rel_path.is_absolute():
        raise AccessManagerUserError(AMError.AO_BAD_IDXNAME if is_index else AMError.CM_BAD_FILNAME)
    if len(rel_path.parts) == 1:
        upper_name = rel.upper()
        return upper_name, Path(base_dir) / upper_name, password
    disk_path = Path(base_dir) / rel_path
    return str(disk_path).upper(), disk_path, password
