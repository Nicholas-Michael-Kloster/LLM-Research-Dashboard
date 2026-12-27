"""Key normalization, alphanumeric/signed-integer comparison, duplicate-key suffixing, and IDXVAL$ buffers.

Implements exact Digital Research Access Manager Reference Manual Section 3 semantics:
  - Alphanumeric keys (KEYTYP%=0): right-padded with 0x20 (space) and truncated to KEYLEN%.
  - Signed integer keys (KEYTYP%=1): little-endian two's complement, exact KEYLEN% >= 2 required
    (LSB at byte 0, sign bit in MSB of final byte; negative precedes positive).
  - Unsigned compact integer helpers (big-endian bytes with KEYTYP%=0, Manual p. 3-7).
  - Automatic duplicate-key suffixing (DUPKEY%=1 with KEYTYP%=0): reserves the final 2 bytes
    of KEYLEN% for a 16-bit big-endian sequence number 0x0000..0xFFFF per duplicate prefix.
  - IDXVAL$ output buffer enforcing user error 35/BC when capacity < KEYLEN%.
"""
from __future__ import annotations

from typing import Union

from .constants import (
    AMError,
    AccessManagerUserError,
    KeyType,
    MAX_KEYLEN,
    MIN_DUPKEY_KEYLEN,
    MIN_NUMERIC_KEYLEN,
)

KeyInput = Union[bytes, bytearray, memoryview, str]


class KeyBuffer:
    """Mutable IDXVAL$ output buffer enforcing authentic length checks and space padding."""

    def __init__(self, size: int) -> None:
        if size < 0:
            raise ValueError("KeyBuffer size must be >= 0")
        self._buf = bytearray(b" " * int(size))

    def __len__(self) -> int:
        return len(self._buf)

    def __bytes__(self) -> bytes:
        return bytes(self._buf)

    @property
    def raw(self) -> bytearray:
        return self._buf

    def as_bytes(self, keylen: int | None = None) -> bytes:
        if keylen is None:
            return bytes(self._buf)
        return bytes(self._buf[: int(keylen)])

    def as_str(self, keylen: int | None = None, *, encoding: str = "latin-1") -> str:
        return self.as_bytes(keylen).decode(encoding)

    def fill_spaces(self) -> None:
        self._buf[:] = b" " * len(self._buf)

    def write_key(self, key_bytes: bytes, keylen: int) -> None:
        if len(self._buf) < keylen:
            raise AccessManagerUserError(
                AMError.BC_IDXVAL_TOO_SHORT,
                f"IDXVAL$ buffer length {len(self._buf)} < KEYLEN% {keylen}",
            )
        padded = key_bytes[:keylen].ljust(keylen, b" ")
        self._buf[:keylen] = padded
        if len(self._buf) > keylen:
            self._buf[keylen:] = b" " * (len(self._buf) - keylen)


def write_idxval_output(
    idxval: KeyBuffer | bytearray,
    key_bytes: bytes | None,
    keylen: int,
    *,
    keyval_obj: object | None = None,
) -> None:
    """Write found key (or all spaces if None) into IDXVAL$, validating length (35/BC) and aliasing."""
    if not isinstance(idxval, (KeyBuffer, bytearray)):
        raise AccessManagerUserError(
            AMError.II_IDX_BAD_PARAM,
            "IDXVAL$ must be a mutable KeyBuffer or bytearray",
        )
    if keyval_obj is not None and (idxval is keyval_obj or (isinstance(idxval, KeyBuffer) and idxval.raw is keyval_obj)):
        raise AccessManagerUserError(
            AMError.II_IDX_BAD_PARAM,
            "KEYVAL$ and IDXVAL$ must not reference the same buffer (Manual p. 3-88)",
        )
    if len(idxval) < keylen:
        raise AccessManagerUserError(
            AMError.BC_IDXVAL_TOO_SHORT,
            f"IDXVAL$ length {len(idxval)} < KEYLEN% {keylen}",
        )
    if isinstance(idxval, KeyBuffer):
        if key_bytes is None:
            idxval.fill_spaces()
        else:
            idxval.write_key(key_bytes, keylen)
        return

    # Plain bytearray
    if key_bytes is None:
        idxval[:] = b" " * len(idxval)
    else:
        padded = key_bytes[:keylen].ljust(keylen, b" ")
        idxval[:keylen] = padded
        if len(idxval) > keylen:
            idxval[keylen:] = b" " * (len(idxval) - keylen)


def to_raw_bytes(raw: KeyInput) -> bytes:
    """Convert string or bytes-like key input into raw bytes (1:1 latin-1 for 0x00..0xFF strings)."""
    if isinstance(raw, bytes):
        return raw
    if isinstance(raw, (bytearray, memoryview)):
        return bytes(raw)
    if isinstance(raw, str):
        try:
            return raw.encode("latin-1")
        except UnicodeEncodeError:
            return raw.encode("utf-8")
    raise AccessManagerUserError(AMError.II_IDX_BAD_PARAM, f"Unsupported key type: {type(raw).__name__}")


def is_null_key(raw: KeyInput) -> bool:
    """True iff KEYVAL$ is a zero-length string/bytes (triggers ADDKEY/DELKEY no-op rule)."""
    return len(to_raw_bytes(raw)) == 0


def validate_index_key_spec(keylen: int, keytyp: int, dupkey: int) -> None:
    """Validate OPNIDX KEYLEN%, KEYTYP%, and DUPKEY% constraints."""
    if keylen > MAX_KEYLEN:
        raise AccessManagerUserError(
            AMError.BB_KEYLEN_GT_48,
            f"KEYLEN%={keylen} exceeds maximum {MAX_KEYLEN}",
        )
    if keylen < 1 or keytyp not in (KeyType.ALPHANUMERIC, KeyType.SIGNED_INT) or dupkey not in (0, 1):
        raise AccessManagerUserError(
            AMError.II_IDX_BAD_PARAM,
            f"Invalid OPNIDX key spec: keylen={keylen}, keytyp={keytyp}, dupkey={dupkey}",
        )
    if keytyp == KeyType.SIGNED_INT and keylen < MIN_NUMERIC_KEYLEN:
        raise AccessManagerUserError(
            AMError.II_IDX_BAD_PARAM,
            f"Numeric keylen must be >= {MIN_NUMERIC_KEYLEN}, got {keylen}",
        )
    if keytyp == KeyType.ALPHANUMERIC and dupkey == 1 and keylen < MIN_DUPKEY_KEYLEN:
        raise AccessManagerUserError(
            AMError.II_IDX_BAD_PARAM,
            f"DUPKEY%=1 requires KEYLEN% >= {MIN_DUPKEY_KEYLEN} (prefix + 2B sequence), got {keylen}",
        )


def normalize_key(raw: KeyInput, keylen: int, keytyp: int) -> bytes:
    """Normalize a key according to Access Manager padding/truncation rules (Manual p. 3-5)."""
    b = to_raw_bytes(raw)
    if keytyp == KeyType.SIGNED_INT:
        if len(b) != keylen:
            raise AccessManagerUserError(
                AMError.II_IDX_BAD_PARAM,
                f"Numeric key must have exact length KEYLEN%={keylen}, got {len(b)}",
            )
        return b
    if len(b) < keylen:
        return b + (b" " * (keylen - len(b)))
    return b[:keylen]


def encode_dup_prefix(raw: KeyInput, keylen: int) -> bytes:
    """Pad/truncate a base key to KEYLEN% - 2 bytes for DUPKEY%=1 auto-suffixing."""
    base_len = keylen - 2
    b = to_raw_bytes(raw)
    if len(b) < keylen:
        b = b + (b" " * (keylen - len(b)))
    return b[:base_len]


def attach_dup_seq(prefix: bytes, seq: int) -> bytes:
    """Append big-endian 16-bit sequence number to a (KEYLEN% - 2)-byte prefix."""
    if not (0 <= seq <= 0xFFFF):
        raise ValueError(f"Duplicate sequence out of 16-bit range: {seq}")
    return prefix + seq.to_bytes(2, "big", signed=False)


def extract_dup_seq(full_key: bytes) -> int:
    """Extract the trailing 2-byte big-endian sequence number from a DUPKEY%=1 key."""
    return int.from_bytes(full_key[-2:], "big", signed=False)


def key_sort_value(key_bytes: bytes, keytyp: int) -> bytes | int:
    """Return a totally ordered Python comparison key matching KEYTYP%."""
    if keytyp == KeyType.SIGNED_INT:
        return int.from_bytes(key_bytes, "little", signed=True)
    return key_bytes


def compare_keys(a: bytes, b: bytes, keytyp: int) -> int:
    """Compare two normalized keys (-1 if a < b, 0 if a == b, +1 if a > b)."""
    ka = key_sort_value(a, keytyp)
    kb = key_sort_value(b, keytyp)
    if ka < kb:
        return -1
    if ka > kb:
        return 1
    return 0


# ---------------------------------------------------------------------------
# Numeric Key Codecs (Reference Manual pp. 3-7 to 3-8, 3-45)
# ---------------------------------------------------------------------------


def encode_unsigned_int_key(value: int, keylen: int) -> bytes:
    """Encode unsigned integer as big-endian bytes for KEYTYP%=0 (UNSIGNED.INT.KEY$, p. 3-7)."""
    if keylen < 1 or keylen > MAX_KEYLEN:
        raise ValueError(f"keylen must be in [1, {MAX_KEYLEN}]")
    if value < 0 or value >= (1 << (8 * keylen)):
        raise OverflowError(f"Unsigned value {value} does not fit in {keylen} bytes")
    return int(value).to_bytes(keylen, "big", signed=False)


def decode_unsigned_int_key(raw: KeyInput) -> int:
    """Decode big-endian unsigned integer key (UNPACK.UNSIGNED.INT, p. 3-8)."""
    return int.from_bytes(to_raw_bytes(raw), "big", signed=False)


def encode_signed_int_key(value: int, keylen: int) -> bytes:
    """Encode signed two's complement integer LSB-first for KEYTYP%=1 (Manual pp. 3-8, 3-67)."""
    if keylen < MIN_NUMERIC_KEYLEN or keylen > MAX_KEYLEN:
        raise ValueError(f"Signed numeric keylen must be in [{MIN_NUMERIC_KEYLEN}, {MAX_KEYLEN}]")
    limit = 1 << (8 * keylen - 1)
    if value < -limit or value >= limit:
        raise OverflowError(f"Signed value {value} out of range for {keylen} bytes")
    return int(value).to_bytes(keylen, "little", signed=True)


def decode_signed_int_key(raw: KeyInput) -> int:
    """Decode little-endian two's complement signed integer key (KEYTYP%=1)."""
    return int.from_bytes(to_raw_bytes(raw), "little", signed=True)
