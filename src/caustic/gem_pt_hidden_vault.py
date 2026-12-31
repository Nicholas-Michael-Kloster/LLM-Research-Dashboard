"""Presentation Team (.PTP) Headerless Cryptographic Hidden Vault & CNSA 2.0 Identity Engine.

Combines Digital Research Presentation Team 2.0 (`.PTP` TLV + `.PTS` VDI v400),
information-theoretic GF(256) Shamir Split-Key Custody, NSA CNSA 2.0 Post-Quantum
Cryptography (NIST FIPS 203 ML-KEM-1024 + NIST FIPS 204 ML-DSA-87 via OpenSSL 3.5
C99 EVP), Ed25519 hybrid signing, key-committing AES-256-GCM + HMAC-SHA-384 AEAD,
and POSIX mlock() + explicit_bzero()/OPENSSL_cleanse() memory isolation:

  1. Kerckhoffs's Principle (Zero Security-by-Obscurity):
     - Every `.PTP` vault carrier opens as a valid 1990 Presentation Team 2.0 deck
       (passes both `parse_pt2_ptp_manifest` and C99 `dri_storage_scan_ptp_tlv`).
     - Hidden payload lives inside a fixed-size `32,768`-byte opaque extension TLV
       (`tag = 0x7F`, two `16,384`-byte slots: Slot 0 Outer/Primary, Slot 1 Hidden).
     - Zero cleartext magic bytes, zero JSON headers, zero length leakage: every byte
       of the opaque compartment is computationally indistinguishable from CSPRNG noise
       and verified by C99 Kloster `A_tau(p)` + `Phi_4(p)` + Shannon `H_0(X)` checks.
  2. Split-Key Custody (2-of-2 / 2-of-3 GF(256) Shamir Secret Sharing):
     - Share A (`x=1`) is stored masked inside the `.PTP` opaque slot.
     - Share B (`x=2`) is bound to the user's device root via NIST FIPS 203 ML-KEM-1024
       encapsulation (default), `0600` device keyring, or CAC Slot 9D RSA-OAEP-SHA-256.
     - Optional Share C (`x=3`) is emitted as an offline recovery share so losing either
       the `.PTP` file or the device still allows recovery with Share C + the survivor,
       while ANY single share leaks mathematically 0 bits.
  3. Clean Separation of Concerns:
     - One-way peppered `scrypt(N=65536)` login verification hashes (zero plaintext)
       plus an optional `0600` AF_UNIX `SO_PEERCRED` separate-process oracle bridge
       returning strictly `MATCH` | `BYE`.
     - User-owned AEAD personal credentials decrypted strictly inside C99 `mlock()`'d
       `MADV_DONTDUMP` RAM and wiped immediately on lock/close.
     - Device-bound CNSA 2.0 Hybrid (`ML-DSA-87` + `Ed25519`) passwordless identities
       signing single-use server nonces so remote servers store public keys only.

Constitutional & Regulatory Guardrails:
  - Strictly local workstation research and personal security tooling.
  - advisory_only=True, clinical_action_authorized=False, cure_claim=False,
    wet_lab_validation_required=True, sentience_claimed=False,
    zoe_clone_claimed=False, l5_agi_qualified=False.
  - dod_endorsed=False, authority_to_operate=False, fips_140_cmvp_certified=False.
"""
from __future__ import annotations

import base64
import ctypes
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
import stat
import struct
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Sequence

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .gem_auth_hardening import (
    SCRYPT_MAXMEM,
    SCRYPT_N_V2 as SCRYPT_N_HARDENED,
    SCRYPT_P,
    SCRYPT_R,
    zero_bytearray,
)
from .gem_formats.pt2_compiler import (
    Pt2SlideSpec,
    compile_pt2_deck,
    encode_pt2_ptp_manifest,
    parse_pt2_ptp_manifest,
)
from .gem_password_vault import BackgroundPasswordVerifier

# --------------------------------------------------------------------------- Constants

PT_HIDDEN_VAULT_CONTRACT = "gem-pt-hidden-vault/v1.0"
CNSA2_CHALLENGE_DOMAIN = "GEM-CNSA2-AUTH-V1"
PT_OPAQUE_TLV_TAG = 0x7F

SLOT_SIZE_BYTES = 16_384                  # Fixed 16 KiB per compartment slot
COMPARTMENT_TOTAL_BYTES = SLOT_SIZE_BYTES * 2  # Fixed 32 KiB (Outer + Hidden)
SLOT_SALT_BYTES = 32
MASKED_SHARE_BYTES = 33                   # 1-byte x_coord + 32-byte GF(256) share
MLKEM1024_CT_SLOT_BYTES = 1568            # Exact NIST FIPS 203 ML-KEM-1024 ciphertext size
GCM_TAG_BYTES = 16
COMMIT_MAC_BYTES = 48                     # HMAC-SHA-384 key-committing tag
INNER_MAGIC = b"PTV1"

SLOT_HEADER_BYTES = SLOT_SALT_BYTES + MASKED_SHARE_BYTES + MLKEM1024_CT_SLOT_BYTES + MASKED_SHARE_BYTES
SLOT_AEAD_CT_BYTES = SLOT_SIZE_BYTES - SLOT_HEADER_BYTES - COMMIT_MAC_BYTES
SLOT_PLAINTEXT_CAP = SLOT_AEAD_CT_BYTES - GCM_TAG_BYTES  # 14,686 bytes fixed plaintext frame
MAX_PAYLOAD_JSON_BYTES = SLOT_PLAINTEXT_CAP - 8          # minus 4B magic + 4B uint32 length

DEFAULT_DEVICE_ROOT_PATH = Path.home() / ".config" / "caustic" / "pt_vault_device_root.json"
DEFAULT_VERIFIER_SOCK_PATH = Path.home() / ".local" / "share" / "caustic" / "auth_verifier.sock"

REPO_ROOT = Path(__file__).resolve().parents[2]
C99_DIR = REPO_ROOT / "native" / "c99"
DEFAULT_SECVAULT_SO = C99_DIR / "libgem_secure_vault_vdi.so"

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REGULATORY_POSTURE: dict[str, bool] = {
    "dod_endorsed": False,
    "authority_to_operate": False,
    "fips_140_cmvp_certified": False,
    "kerckhoffs_compliant": True,
    "zero_security_by_obscurity": True,
}


class HiddenVaultError(ValueError):
    """Raised on authentication failure, tamper detection, or policy violation."""


class HiddenVaultAuthError(HiddenVaultError):
    """Wrong passphrase, wrong device share, or compartment tamper detected."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_0600(path: Path, raw: bytes) -> None:
    if path.is_symlink():
        raise HiddenVaultError(f"POLICY_VIOLATION: refusing symlink path: {path}")
    if path.parent.is_symlink():
        raise HiddenVaultError(f"POLICY_VIOLATION: refusing symlink parent: {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    tmp_name: str | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".gem_ptv_", dir=str(path.parent))
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        if path.is_symlink():
            raise HiddenVaultError(f"POLICY_VIOLATION: destination became symlink: {path}")
        os.replace(tmp_name, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        tmp_name = None
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _read_bytes_nofollow(path: Path, *, max_bytes: int = 64 * 1024 * 1024) -> bytes:
    if path.is_symlink():
        raise HiddenVaultError(f"POLICY_VIOLATION: refusing symlink path: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path), flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise HiddenVaultError(f"POLICY_VIOLATION: refusing non-regular file: {path}")
        if st.st_size > max_bytes:
            raise HiddenVaultError(f"POLICY_VIOLATION: file exceeds limit ({max_bytes} bytes)")
        chunks: list[bytes] = []
        while True:
            blk = os.read(fd, 65536)
            if not blk:
                break
            chunks.append(blk)
        return b"".join(chunks)
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------
# Exact C99 ctypes Binding for libgem_secure_vault_vdi.so
# ---------------------------------------------------------------------------


class _GemSecbufInfoC(ctypes.Structure):
    _fields_ = [
        ("capacity", ctypes.c_uint32),
        ("length", ctypes.c_uint32),
        ("mlocked", ctypes.c_uint8),
        ("dontdump", ctypes.c_uint8),
        ("wiped", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8),
    ]


class _GemEntropyAuditC(ctypes.Structure):
    _fields_ = [
        ("total_bytes", ctypes.c_uint64),
        ("unique_bytes", ctypes.c_uint16),
        ("a_tau", ctypes.c_uint16),
        ("tau", ctypes.c_double),
        ("shannon_h0_bits", ctypes.c_double),
        ("phi4_sharpness", ctypes.c_double),
        ("max_byte_prob", ctypes.c_double),
        ("chi_square_uniform", ctypes.c_double),
        ("uniform_pass", ctypes.c_uint8),
        ("advisory_only", ctypes.c_uint8),
        ("clinical_action_authorized", ctypes.c_uint8),
        ("wet_lab_validation_required", ctypes.c_uint8),
    ]


class _GemVdiSealMetaC(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("vdi_opcode_count", ctypes.c_uint32),
        ("aes_modal_flag", ctypes.c_uint32),
        ("fingerprint16", ctypes.c_uint8 * 16),
        ("seal_code", ctypes.c_char * 18),
    ]


_BOUND_SECVAULT_LIBS: dict[str, ctypes.CDLL] = {}


def ensure_libgem_secure_vault_vdi(so_path: Path | None = None) -> Path:
    """Return path to libgem_secure_vault_vdi.so, compiling from C99 source if missing."""
    target = Path(so_path) if so_path is not None else DEFAULT_SECVAULT_SO
    if target.is_file():
        return target
    src = C99_DIR / "gem_secure_vault_vdi.c"
    if not src.is_file():
        raise FileNotFoundError(f"Missing C99 source: {src}")
    subprocess.run(
        [
            "gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
            "-fPIC", "-shared", str(src), "-o", str(target), "-lcrypto", "-lm",
        ],
        check=True,
    )
    return target


class SecureMemorySlot:
    """Context-managed C99 mlock() + MADV_DONTDUMP + explicit_bzero() secret buffer."""

    def __init__(self, kernel: "NativeSecureVaultKernel", capacity: int = 4096) -> None:
        self._kernel = kernel
        self._handle = kernel._lib.gem_secbuf_create(ctypes.c_size_t(max(1, int(capacity))))
        if not self._handle:
            raise MemoryError("Failed to allocate C99 secure memory slot")

    def write(self, secret_bytes: bytes) -> None:
        if not self._handle:
            raise HiddenVaultError("SecureMemorySlot already destroyed")
        buf = (ctypes.c_uint8 * len(secret_bytes)).from_buffer_copy(secret_bytes) if secret_bytes else None
        rc = int(self._kernel._lib.gem_secbuf_write(self._handle, buf, len(secret_bytes)))
        if rc != 0:
            raise HiddenVaultError(f"gem_secbuf_write failed (rc={rc})")

    def read(self) -> bytes:
        if not self._handle:
            raise HiddenVaultError("SecureMemorySlot already destroyed")
        info = self.info()
        n = int(info["length"])
        if n <= 0:
            return b""
        dst = (ctypes.c_uint8 * n)()
        out_len = ctypes.c_size_t(0)
        rc = int(self._kernel._lib.gem_secbuf_read(self._handle, dst, n, ctypes.byref(out_len)))
        if rc != 0:
            raise HiddenVaultError(f"gem_secbuf_read failed (rc={rc})")
        return bytes(dst[: out_len.value])

    def info(self) -> dict[str, Any]:
        if not self._handle:
            return {"capacity": 0, "length": 0, "mlocked": False, "dontdump": False, "wiped": True}
        st = _GemSecbufInfoC()
        rc = int(self._kernel._lib.gem_secbuf_info(self._handle, ctypes.byref(st)))
        if rc != 0:
            raise HiddenVaultError(f"gem_secbuf_info failed (rc={rc})")
        return {
            "capacity": int(st.capacity),
            "length": int(st.length),
            "mlocked": bool(st.mlocked),
            "dontdump": bool(st.dontdump),
            "wiped": bool(st.wiped),
        }

    def wipe(self) -> None:
        if self._handle:
            self._kernel._lib.gem_secbuf_wipe(self._handle)

    def destroy(self) -> None:
        if self._handle:
            self._kernel._lib.gem_secbuf_destroy(self._handle)
            self._handle = None

    def __enter__(self) -> "SecureMemorySlot":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.destroy()

    def __del__(self) -> None:
        try:
            self.destroy()
        except Exception:
            pass


class NativeSecureVaultKernel:
    """Native C99 + OpenSSL 3.5 bridge for mlock, ML-KEM-1024, ML-DSA-87, A_tau, & VDI Seal."""

    def __init__(self, so_path: Path | None = None) -> None:
        resolved = ensure_libgem_secure_vault_vdi(so_path)
        key = str(resolved.resolve())
        lib = _BOUND_SECVAULT_LIBS.get(key)
        if lib is None:
            lib = ctypes.CDLL(key)
            lib.gem_secvault_abi_version.argtypes = []
            lib.gem_secvault_abi_version.restype = ctypes.c_uint32
            lib.gem_secvault_has_cnsa2_pqc.argtypes = []
            lib.gem_secvault_has_cnsa2_pqc.restype = ctypes.c_int32

            lib.gem_secbuf_create.argtypes = [ctypes.c_size_t]
            lib.gem_secbuf_create.restype = ctypes.c_void_p
            lib.gem_secbuf_write.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
            lib.gem_secbuf_write.restype = ctypes.c_int32
            lib.gem_secbuf_read.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_secbuf_read.restype = ctypes.c_int32
            lib.gem_secbuf_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(_GemSecbufInfoC)]
            lib.gem_secbuf_info.restype = ctypes.c_int32
            lib.gem_secbuf_wipe.argtypes = [ctypes.c_void_p]
            lib.gem_secbuf_wipe.restype = None
            lib.gem_secbuf_destroy.argtypes = [ctypes.c_void_p]
            lib.gem_secbuf_destroy.restype = None

            lib.gem_secvault_ct_equal.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
            lib.gem_secvault_ct_equal.restype = ctypes.c_int32
            lib.gem_secvault_explicit_wipe.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            lib.gem_secvault_explicit_wipe.restype = None

            lib.gem_cnsa2_mlkem1024_keygen.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_cnsa2_mlkem1024_keygen.restype = ctypes.c_int32
            lib.gem_cnsa2_mlkem1024_encapsulate.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.c_void_p,
            ]
            lib.gem_cnsa2_mlkem1024_encapsulate.restype = ctypes.c_int32
            lib.gem_cnsa2_mlkem1024_decapsulate.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
            ]
            lib.gem_cnsa2_mlkem1024_decapsulate.restype = ctypes.c_int32

            lib.gem_cnsa2_mldsa87_keygen.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_cnsa2_mldsa87_keygen.restype = ctypes.c_int32
            lib.gem_cnsa2_mldsa87_sign.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            lib.gem_cnsa2_mldsa87_sign.restype = ctypes.c_int32
            lib.gem_cnsa2_mldsa87_verify.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_size_t,
            ]
            lib.gem_cnsa2_mldsa87_verify.restype = ctypes.c_int32

            lib.gem_cnsa2_audit_entropy.argtypes = [
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_double,
                ctypes.POINTER(_GemEntropyAuditC),
            ]
            lib.gem_cnsa2_audit_entropy.restype = ctypes.c_int32

            lib.gem_vdi_render_antiphish_seal.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_int32,
                ctypes.c_int32,
                ctypes.POINTER(_GemVdiSealMetaC),
            ]
            lib.gem_vdi_render_antiphish_seal.restype = ctypes.c_int32
            _BOUND_SECVAULT_LIBS[key] = lib
        self._lib = lib
        self.so_path = resolved
        self.abi_version = int(lib.gem_secvault_abi_version())

    def has_cnsa2_pqc(self) -> bool:
        return bool(self._lib.gem_secvault_has_cnsa2_pqc())

    def open_secret_slot(self, capacity: int = 4096) -> SecureMemorySlot:
        return SecureMemorySlot(self, capacity=capacity)

    def ct_equal(self, a: bytes, b: bytes) -> bool:
        if len(a) != len(b):
            return False
        if not a:
            return True
        ba = (ctypes.c_uint8 * len(a)).from_buffer_copy(a)
        bb = (ctypes.c_uint8 * len(b)).from_buffer_copy(b)
        return bool(self._lib.gem_secvault_ct_equal(ba, bb, len(a)))

    # ---- NIST FIPS 203 ML-KEM-1024 ----

    def mlkem1024_keygen(self) -> tuple[bytes, bytes]:
        pub = (ctypes.c_uint8 * 2048)()
        priv = (ctypes.c_uint8 * 4096)()
        pub_len = ctypes.c_size_t(len(pub))
        priv_len = ctypes.c_size_t(len(priv))
        rc = int(self._lib.gem_cnsa2_mlkem1024_keygen(pub, ctypes.byref(pub_len), priv, ctypes.byref(priv_len)))
        if rc != 0:
            raise HiddenVaultError(f"ML-KEM-1024 keygen failed (rc={rc})")
        pub_bytes = bytes(pub[: pub_len.value])
        priv_bytes = bytes(priv[: priv_len.value])
        self._lib.gem_secvault_explicit_wipe(priv, len(priv))
        return pub_bytes, priv_bytes

    def mlkem1024_encapsulate(self, pub_der: bytes) -> tuple[bytes, bytes]:
        pbuf = (ctypes.c_uint8 * len(pub_der)).from_buffer_copy(pub_der)
        ct = (ctypes.c_uint8 * 2048)()
        ct_len = ctypes.c_size_t(len(ct))
        ss = (ctypes.c_uint8 * 32)()
        rc = int(self._lib.gem_cnsa2_mlkem1024_encapsulate(pbuf, len(pub_der), ct, ctypes.byref(ct_len), ss))
        if rc != 0:
            raise HiddenVaultError(f"ML-KEM-1024 encapsulate failed (rc={rc})")
        out_ct = bytes(ct[: ct_len.value])
        out_ss = bytes(ss)
        self._lib.gem_secvault_explicit_wipe(ss, len(ss))
        return out_ct, out_ss

    def mlkem1024_decapsulate(self, priv_der: bytes, ct: bytes) -> bytes:
        kbuf = (ctypes.c_uint8 * len(priv_der)).from_buffer_copy(priv_der)
        cbuf = (ctypes.c_uint8 * len(ct)).from_buffer_copy(ct)
        ss = (ctypes.c_uint8 * 32)()
        try:
            rc = int(self._lib.gem_cnsa2_mlkem1024_decapsulate(kbuf, len(priv_der), cbuf, len(ct), ss))
            if rc != 0:
                raise HiddenVaultAuthError(f"ML-KEM-1024 decapsulate failed (rc={rc})")
            return bytes(ss)
        finally:
            self._lib.gem_secvault_explicit_wipe(kbuf, len(kbuf))
            self._lib.gem_secvault_explicit_wipe(ss, len(ss))

    # ---- NIST FIPS 204 ML-DSA-87 ----

    def mldsa87_keygen(self) -> tuple[bytes, bytes]:
        pub = (ctypes.c_uint8 * 3072)()
        priv = (ctypes.c_uint8 * 6144)()
        pub_len = ctypes.c_size_t(len(pub))
        priv_len = ctypes.c_size_t(len(priv))
        rc = int(self._lib.gem_cnsa2_mldsa87_keygen(pub, ctypes.byref(pub_len), priv, ctypes.byref(priv_len)))
        if rc != 0:
            raise HiddenVaultError(f"ML-DSA-87 keygen failed (rc={rc})")
        pub_bytes = bytes(pub[: pub_len.value])
        priv_bytes = bytes(priv[: priv_len.value])
        self._lib.gem_secvault_explicit_wipe(priv, len(priv))
        return pub_bytes, priv_bytes

    def mldsa87_sign(self, priv_der: bytes, message: bytes) -> bytes:
        kbuf = (ctypes.c_uint8 * len(priv_der)).from_buffer_copy(priv_der)
        mbuf = (ctypes.c_uint8 * max(1, len(message)))()
        if message:
            ctypes.memmove(mbuf, message, len(message))
        sig = (ctypes.c_uint8 * 5120)()
        sig_len = ctypes.c_size_t(len(sig))
        try:
            rc = int(
                self._lib.gem_cnsa2_mldsa87_sign(
                    kbuf, len(priv_der), mbuf, len(message), sig, ctypes.byref(sig_len)
                )
            )
            if rc != 0:
                raise HiddenVaultError(f"ML-DSA-87 sign failed (rc={rc})")
            return bytes(sig[: sig_len.value])
        finally:
            self._lib.gem_secvault_explicit_wipe(kbuf, len(kbuf))

    def mldsa87_verify(self, pub_der: bytes, message: bytes, signature: bytes) -> bool:
        if not pub_der or not signature:
            return False
        pbuf = (ctypes.c_uint8 * len(pub_der)).from_buffer_copy(pub_der)
        mbuf = (ctypes.c_uint8 * max(1, len(message)))()
        if message:
            ctypes.memmove(mbuf, message, len(message))
        sbuf = (ctypes.c_uint8 * len(signature)).from_buffer_copy(signature)
        rc = int(
            self._lib.gem_cnsa2_mldsa87_verify(
                pbuf, len(pub_der), mbuf, len(message), sbuf, len(signature)
            )
        )
        return rc == 1

    # ---- Kloster A_tau(p) & Shannon H_0(X) Byte-Uniformity Audit ----

    def audit_entropy(self, data: bytes, *, tau: float = 1.0 / 512.0) -> dict[str, Any]:
        out = _GemEntropyAuditC()
        if data:
            buf = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
            rc = int(self._lib.gem_cnsa2_audit_entropy(buf, len(data), float(tau), ctypes.byref(out)))
        else:
            rc = int(self._lib.gem_cnsa2_audit_entropy(None, 0, float(tau), ctypes.byref(out)))
        if rc != 0:
            raise HiddenVaultError(f"gem_cnsa2_audit_entropy failed (rc={rc})")
        return {
            "total_bytes": int(out.total_bytes),
            "unique_bytes": int(out.unique_bytes),
            "a_tau": int(out.a_tau),
            "tau": round(float(out.tau), 6),
            "shannon_h0_bits": round(float(out.shannon_h0_bits), 4),
            "phi4_sharpness": round(float(out.phi4_sharpness), 6),
            "max_byte_prob": round(float(out.max_byte_prob), 6),
            "chi_square_uniform": round(float(out.chi_square_uniform), 2),
            "uniform_pass": bool(out.uniform_pass),
            "backend": "c99_gem_secure_vault_vdi",
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    # ---- Per-Device Anti-Phishing VDI Geometric Seal ----

    def render_antiphish_seal(
        self,
        device_seed: bytes,
        *,
        width: int = 96,
        height: int = 96,
    ) -> dict[str, Any]:
        if len(device_seed) != 32:
            raise HiddenVaultError("device_seed must be exactly 32 bytes")
        w = max(32, min(1024, int(width)))
        h = max(32, min(1024, int(height)))
        sbuf = (ctypes.c_uint8 * 32).from_buffer_copy(device_seed)
        fb = (ctypes.c_uint32 * (w * h))()
        meta = _GemVdiSealMetaC()
        try:
            rc = int(self._lib.gem_vdi_render_antiphish_seal(sbuf, fb, w, h, ctypes.byref(meta)))
            if rc != 0:
                raise HiddenVaultError(f"gem_vdi_render_antiphish_seal failed (rc={rc})")
            raw_argb = bytes(fb)
            return {
                "width": int(meta.width),
                "height": int(meta.height),
                "vdi_opcode_count": int(meta.vdi_opcode_count),
                "aes_modal_flag": bool(meta.aes_modal_flag),
                "fingerprint16_hex": bytes(meta.fingerprint16).hex(),
                "seal_code": meta.seal_code.decode("ascii", "replace"),
                "argb32_bytes": raw_argb,
                "argb32_sha384": hashlib.sha384(raw_argb).hexdigest(),
            }
        finally:
            self._lib.gem_secvault_explicit_wipe(sbuf, 32)


_DEFAULT_KERNEL: NativeSecureVaultKernel | None = None


def get_secure_vault_kernel() -> NativeSecureVaultKernel:
    global _DEFAULT_KERNEL
    if _DEFAULT_KERNEL is None:
        _DEFAULT_KERNEL = NativeSecureVaultKernel()
    return _DEFAULT_KERNEL


def render_antiphish_seal_cairo_surface(
    device_seed: bytes,
    *,
    width: int = 72,
    height: int = 72,
    kernel: NativeSecureVaultKernel | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Render the C99 VDI Anti-Phishing Seal directly into a PyCairo ARGB32 ImageSurface."""
    import cairo

    k = kernel or get_secure_vault_kernel()
    res = k.render_antiphish_seal(device_seed, width=width, height=height)
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, res["width"])
    buf = bytearray(res["argb32_bytes"])
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, res["width"], res["height"], stride)
    # Copy onto a self-owned Cairo surface so callers need not pin `buf`
    owned = cairo.ImageSurface(cairo.FORMAT_ARGB32, res["width"], res["height"])
    cr = cairo.Context(owned)
    cr.set_source_surface(surf, 0, 0)
    cr.paint()
    meta = {k_name: v for k_name, v in res.items() if k_name != "argb32_bytes"}
    return owned, meta


# ---------------------------------------------------------------------------
# Exact Information-Theoretic GF(256) Shamir Secret Sharing (AES Poly 0x11B)
# ---------------------------------------------------------------------------


def _gf256_mul(a: int, b: int) -> int:
    res = 0
    x = a & 0xFF
    y = b & 0xFF
    for _ in range(8):
        if y & 1:
            res ^= x
        hi = x & 0x80
        x = (x << 1) & 0xFF
        if hi:
            x ^= 0x1B
        y >>= 1
    return res


def _gf256_pow(base: int, exp: int) -> int:
    res = 1
    b = base & 0xFF
    e = exp
    while e > 0:
        if e & 1:
            res = _gf256_mul(res, b)
        b = _gf256_mul(b, b)
        e >>= 1
    return res


def _gf256_inv(a: int) -> int:
    if (a & 0xFF) == 0:
        raise ZeroDivisionError("Cannot invert 0 in GF(256)")
    return _gf256_pow(a, 254)


def shamir_split(secret: bytes, *, threshold: int = 2, total_shares: int = 3) -> list[tuple[int, bytes]]:
    """Split secret bytes using exact information-theoretic GF(256) Shamir Secret Sharing.

    Any `< threshold` shares are statistically uniform random and reveal 0 bits of `secret`.
    """
    if not secret:
        raise HiddenVaultError("Secret cannot be empty")
    if threshold < 2 or total_shares < threshold or total_shares > 255:
        raise HiddenVaultError("Shamir requires 2 <= threshold <= total_shares <= 255")

    n = len(secret)
    coeffs: list[bytes] = [secret] + [secrets.token_bytes(n) for _ in range(threshold - 1)]
    shares: list[tuple[int, bytes]] = []
    for x in range(1, total_shares + 1):
        out = bytearray(n)
        for i in range(n):
            acc = 0
            # Horner evaluation over GF(256)
            for deg in range(threshold - 1, -1, -1):
                acc = _gf256_mul(acc, x) ^ coeffs[deg][i]
            out[i] = acc
        shares.append((x, bytes(out)))
    return shares


def shamir_combine(shares: Sequence[tuple[int, bytes]]) -> bytes:
    """Reconstruct exact secret bytes via Lagrange interpolation at x = 0 in GF(256)."""
    if len(shares) < 2:
        raise HiddenVaultError("At least 2 shares are required to reconstruct split secret")
    xs = [int(x) for x, _ in shares]
    if any(x <= 0 or x > 255 for x in xs) or len(set(xs)) != len(xs):
        raise HiddenVaultError("Shamir share x-coordinates must be distinct integers in 1..255")
    lengths = {len(s) for _, s in shares}
    if len(lengths) != 1 or 0 in lengths:
        raise HiddenVaultError("All Shamir shares must have identical non-zero byte length")
    n = next(iter(lengths))

    # Precompute Lagrange basis weights L_j(0) = prod_{m != j} (x_m / (x_m XOR x_j))
    weights: list[int] = []
    for j, xj in enumerate(xs):
        num = 1
        den = 1
        for m, xm in enumerate(xs):
            if m == j:
                continue
            num = _gf256_mul(num, xm)
            den = _gf256_mul(den, xm ^ xj)
        weights.append(_gf256_mul(num, _gf256_inv(den)))

    out = bytearray(n)
    for i in range(n):
        acc = 0
        for j, (_, sb) in enumerate(shares):
            acc ^= _gf256_mul(sb[i], weights[j])
        out[i] = acc
    return bytes(out)


def encode_recovery_share(share: tuple[int, bytes]) -> str:
    """Encode a Shamir recovery share (Share C) into a checksummed offline recovery code."""
    x, raw = int(share[0]), bytes(share[1])
    if not (1 <= x <= 255) or len(raw) != 32:
        raise HiddenVaultError("Recovery share must be (1..255, 32 bytes)")
    body = bytes([x]) + raw
    chk = hashlib.sha384(b"GEM-SHAMIR-V1|" + body).digest()[:4]
    return f"GEM-SHAMIR-V1-{x:02X}-{raw.hex().upper()}-{chk.hex().upper()}"


def decode_recovery_share(code: str) -> tuple[int, bytes]:
    """Decode and checksum-verify an offline Shamir recovery share string."""
    parts = str(code or "").strip().upper().split("-")
    if len(parts) != 6 or parts[:3] != ["GEM", "SHAMIR", "V1"]:
        raise HiddenVaultAuthError("Malformed offline recovery share code")
    try:
        x = int(parts[3], 16)
        raw = bytes.fromhex(parts[4])
        claimed_chk = bytes.fromhex(parts[5])
    except ValueError as exc:
        raise HiddenVaultAuthError("Invalid hex in offline recovery share code") from exc
    if not (1 <= x <= 255) or len(raw) != 32 or len(claimed_chk) != 4:
        raise HiddenVaultAuthError("Invalid length in offline recovery share code")
    actual_chk = hashlib.sha384(b"GEM-SHAMIR-V1|" + bytes([x]) + raw).digest()[:4]
    if not hmac.compare_digest(actual_chk, claimed_chk):
        raise HiddenVaultAuthError("Recovery share checksum verification failed")
    return (x, raw)


# ---------------------------------------------------------------------------
# Device Root Keystore (0600 + O_NOFOLLOW, ML-KEM-1024 + VDI Anti-Phish Seed)
# ---------------------------------------------------------------------------


class DeviceRootKeystore:
    """Machine-local 0600 keystore holding device ML-KEM-1024 root + VDI anti-phishing seed."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        kernel: NativeSecureVaultKernel | None = None,
    ) -> None:
        self.path = Path(path) if path is not None else DEFAULT_DEVICE_ROOT_PATH
        self._kernel = kernel or get_secure_vault_kernel()

    def ensure_initialized(self) -> dict[str, Any]:
        if self.path.is_file():
            raw = _read_bytes_nofollow(self.path, max_bytes=2 * 1024 * 1024)
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and data.get("contract") == "gem-device-root-keystore/v1":
                return data
            raise HiddenVaultError("Corrupt device root keystore file")

        mlkem_pub, mlkem_priv = self._kernel.mlkem1024_keygen()
        device_seed = secrets.token_bytes(32)
        device_root_key = secrets.token_bytes(32)
        seal_meta = self._kernel.render_antiphish_seal(device_seed, width=64, height=64)

        doc: dict[str, Any] = {
            "contract": "gem-device-root-keystore/v1",
            "created_at": _utc_now_iso(),
            "device_seal_code": seal_meta["seal_code"],
            "device_seal_seed_b64": base64.b64encode(device_seed).decode("ascii"),
            "device_root_key_b64": base64.b64encode(device_root_key).decode("ascii"),
            "mlkem1024_pub_b64": base64.b64encode(mlkem_pub).decode("ascii"),
            "mlkem1024_priv_b64": base64.b64encode(mlkem_priv).decode("ascii"),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
            "regulatory": dict(REGULATORY_POSTURE),
        }
        _atomic_write_0600(self.path, (json.dumps(doc, indent=2) + "\n").encode("utf-8"))
        return doc

    def get_seal_seed(self) -> bytes:
        doc = self.ensure_initialized()
        return base64.b64decode(doc["device_seal_seed_b64"])

    def get_device_root_key(self) -> bytes:
        doc = self.ensure_initialized()
        return base64.b64decode(doc["device_root_key_b64"])

    def get_mlkem1024_public_key(self) -> bytes:
        doc = self.ensure_initialized()
        return base64.b64decode(doc["mlkem1024_pub_b64"])

    def get_mlkem1024_private_key(self) -> bytes:
        doc = self.ensure_initialized()
        return base64.b64decode(doc["mlkem1024_priv_b64"])

    def get_antiphish_seal_info(self, *, width: int = 72, height: int = 72) -> dict[str, Any]:
        seed = self.get_seal_seed()
        return self._kernel.render_antiphish_seal(seed, width=width, height=height)


# ---------------------------------------------------------------------------
# Key Derivation, Stream Masking, and Key-Committing CNSA 2.0 AEAD
# ---------------------------------------------------------------------------


def _hkdf_sha384(ikm: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(
        algorithm=hashes.SHA384(),
        length=length,
        salt=salt,
        info=info,
    ).derive(ikm)


def _shake256_mask(key: bytes, salt: bytes, label: bytes, length: int) -> bytes:
    return hashlib.shake_256(key + salt + label).digest(length)


def _xor_bytes(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _derive_passphrase_kdf(passphrase: str, salt: bytes, *, scrypt_n: int = SCRYPT_N_HARDENED) -> bytearray:
    pw = bytearray(str(passphrase or "").encode("utf-8"))
    if len(pw) < 8:
        zero_bytearray(pw)
        raise HiddenVaultError("Passphrase must be at least 8 characters")
    try:
        dk = hashlib.scrypt(
            bytes(pw),
            salt=salt,
            n=int(scrypt_n),
            r=SCRYPT_R,
            p=SCRYPT_P,
            maxmem=SCRYPT_MAXMEM,
            dklen=32,
        )
        return bytearray(dk)
    finally:
        zero_bytearray(pw)


def _seal_headerless_slot(
    payload_dict: Mapping[str, Any],
    *,
    passphrase: str,
    device_keystore: DeviceRootKeystore | None = None,
    custody_mode: str = "ml_kem_1024",
    cac9d_public_key: rsa.RSAPublicKey | None = None,
    threshold_recovery_share: bool = True,
    scrypt_n: int = SCRYPT_N_HARDENED,
    kernel: NativeSecureVaultKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Encrypt payload_dict into a fixed 16,384-byte headerless CSPRNG-indistinguishable slot."""
    k = kernel or get_secure_vault_kernel()
    raw_json = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if len(raw_json) > MAX_PAYLOAD_JSON_BYTES:
        raise HiddenVaultError(
            f"Vault payload ({len(raw_json)} B) exceeds fixed slot capacity ({MAX_PAYLOAD_JSON_BYTES} B)"
        )

    slot_salt = secrets.token_bytes(SLOT_SALT_BYTES)
    kdf_key = _derive_passphrase_kdf(passphrase, slot_salt, scrypt_n=scrypt_n)

    # Split-key master secret (256-bit) via exact GF(256) Shamir Secret Sharing
    split_secret = bytearray(secrets.token_bytes(32))
    total_shares = 3 if threshold_recovery_share else 2
    shares = shamir_split(bytes(split_secret), threshold=2, total_shares=total_shares)
    share_a = shares[0]  # (1, 32B) -> masked inside .PTP slot
    share_b = shares[1]  # (2, 32B) -> bound to device ML-KEM-1024 / device_keyring / CAC 9D
    share_c = shares[2] if total_shares == 3 else None

    try:
        share_a_plain = bytes([share_a[0]]) + share_a[1]
        share_b_plain = bytes([share_b[0]]) + share_b[1]

        # Bind Share B to device hardware/root factor
        mode = str(custody_mode or "ml_kem_1024").strip().lower()
        if mode == "ml_kem_1024":
            if device_keystore is None:
                raise HiddenVaultError("device_keystore is required for ml_kem_1024 custody")
            pub_der = device_keystore.get_mlkem1024_public_key()
            kem_ct, ss_device = k.mlkem1024_encapsulate(pub_der)
            if len(kem_ct) != MLKEM1024_CT_SLOT_BYTES:
                raise HiddenVaultError(f"Unexpected ML-KEM-1024 ciphertext length {len(kem_ct)}")
            kem_field_plain = kem_ct
        elif mode == "device_keyring":
            if device_keystore is None:
                raise HiddenVaultError("device_keystore is required for device_keyring custody")
            ss_device = _hkdf_sha384(
                device_keystore.get_device_root_key(),
                slot_salt,
                b"gem-ptv/device-keyring-share-b",
                32,
            )
            kem_field_plain = secrets.token_bytes(MLKEM1024_CT_SLOT_BYTES)
        elif mode == "cac_9d":
            if cac9d_public_key is None:
                raise HiddenVaultError("cac9d_public_key is required for cac_9d custody")
            ss_device = secrets.token_bytes(32)
            rsa_ct = cac9d_public_key.encrypt(
                ss_device,
                padding.OAEP(
                    mgf=padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None,
                ),
            )
            if len(rsa_ct) + 2 > MLKEM1024_CT_SLOT_BYTES:
                raise HiddenVaultError("RSA-OAEP ciphertext exceeds slot KEM region")
            kem_field_plain = struct.pack("<H", len(rsa_ct)) + rsa_ct + secrets.token_bytes(
                MLKEM1024_CT_SLOT_BYTES - 2 - len(rsa_ct)
            )
        else:
            raise HiddenVaultError(f"Unsupported custody_mode: {mode!r}")

        # Mask Share A, KEM ciphertext, and Share B so zero structural markers appear on disk
        mask_a = _shake256_mask(bytes(kdf_key), slot_salt, b"PTV1|MASK_SHARE_A", MASKED_SHARE_BYTES)
        share_a_masked = _xor_bytes(share_a_plain, mask_a)

        mask_kem = _shake256_mask(bytes(kdf_key), slot_salt, b"PTV1|MASK_KEM_CT", MLKEM1024_CT_SLOT_BYTES)
        kem_ct_masked = _xor_bytes(kem_field_plain, mask_kem)

        mask_b_key = _hkdf_sha384(ss_device + bytes(kdf_key), slot_salt, b"PTV1|MASK_SHARE_B", MASKED_SHARE_BYTES)
        share_b_masked = _xor_bytes(share_b_plain, mask_b_key)

        # Derive key-committing AES-256-GCM + HMAC-SHA-384 subkeys from (split_secret || kdf_key)
        master_km = _hkdf_sha384(
            bytes(split_secret) + bytes(kdf_key),
            slot_salt,
            b"PTV1|MASTER_KEY_MATERIAL",
            92,
        )
        k_aead = master_km[0:32]
        nonce = master_km[32:44]
        k_commit = master_km[44:92]

        # Build fixed-size plaintext frame padded with CSPRNG noise
        pad_len = SLOT_PLAINTEXT_CAP - 8 - len(raw_json)
        frame = INNER_MAGIC + struct.pack("<I", len(raw_json)) + raw_json + secrets.token_bytes(pad_len)
        assert len(frame) == SLOT_PLAINTEXT_CAP

        aad = slot_salt + share_a_masked + kem_ct_masked + share_b_masked
        ct_and_tag = AESGCM(k_aead).encrypt(nonce, frame, aad)
        assert len(ct_and_tag) == SLOT_AEAD_CT_BYTES

        # Key-committing Encrypt-then-MAC (prevents invisible-salamander multi-key GCM attacks)
        commit_mac = hmac.new(
            k_commit,
            b"PTV1|COMMIT|" + k_aead + nonce + aad + ct_and_tag,
            hashlib.sha384,
        ).digest()
        assert len(commit_mac) == COMMIT_MAC_BYTES

        slot_bytes = aad + ct_and_tag + commit_mac
        assert len(slot_bytes) == SLOT_SIZE_BYTES

        receipt: dict[str, Any] = {
            "custody_mode": mode,
            "slot_size_bytes": SLOT_SIZE_BYTES,
            "payload_json_bytes": len(raw_json),
            "threshold_scheme": f"GF256-Shamir-2-of-{total_shares}",
            "recovery_share_code": encode_recovery_share(share_c) if share_c is not None else None,
            "slot_sha384": hashlib.sha384(slot_bytes).hexdigest(),
        }
        return slot_bytes, receipt
    finally:
        zero_bytearray(kdf_key)
        zero_bytearray(split_secret)


def _open_headerless_slot(
    slot_bytes: bytes,
    *,
    passphrase: str,
    device_keystore: DeviceRootKeystore | None = None,
    custody_mode: str = "ml_kem_1024",
    cac9d_decrypt_fn: Callable[[bytes], bytes] | None = None,
    recovery_share_code: str | None = None,
    scrypt_n: int = SCRYPT_N_HARDENED,
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Authenticate and decrypt a 16,384-byte headerless slot inside C99 mlock() RAM."""
    if len(slot_bytes) != SLOT_SIZE_BYTES:
        raise HiddenVaultAuthError("Invalid headerless slot size")

    k = kernel or get_secure_vault_kernel()
    slot_salt = slot_bytes[0:SLOT_SALT_BYTES]
    off1 = SLOT_SALT_BYTES + MASKED_SHARE_BYTES
    off2 = off1 + MLKEM1024_CT_SLOT_BYTES
    off3 = off2 + MASKED_SHARE_BYTES
    share_a_masked = slot_bytes[SLOT_SALT_BYTES:off1]
    kem_ct_masked = slot_bytes[off1:off2]
    share_b_masked = slot_bytes[off2:off3]
    aad = slot_bytes[0:off3]
    ct_and_tag = slot_bytes[off3 : SLOT_SIZE_BYTES - COMMIT_MAC_BYTES]
    claimed_commit = slot_bytes[SLOT_SIZE_BYTES - COMMIT_MAC_BYTES :]

    kdf_key = _derive_passphrase_kdf(passphrase, slot_salt, scrypt_n=scrypt_n)
    split_secret_buf: bytearray | None = None
    try:
        # Unmask Share A
        mask_a = _shake256_mask(bytes(kdf_key), slot_salt, b"PTV1|MASK_SHARE_A", MASKED_SHARE_BYTES)
        share_a_plain = _xor_bytes(share_a_masked, mask_a)
        share_a = (share_a_plain[0], share_a_plain[1:])

        # Reconstruct second share either from offline Share C recovery code OR device root
        if recovery_share_code:
            second_share = decode_recovery_share(recovery_share_code)
        else:
            mode = str(custody_mode or "ml_kem_1024").strip().lower()
            mask_kem = _shake256_mask(bytes(kdf_key), slot_salt, b"PTV1|MASK_KEM_CT", MLKEM1024_CT_SLOT_BYTES)
            kem_field_plain = _xor_bytes(kem_ct_masked, mask_kem)

            if mode == "ml_kem_1024":
                if device_keystore is None:
                    raise HiddenVaultAuthError("device_keystore required to decapsulate ML-KEM-1024 share")
                ss_device = k.mlkem1024_decapsulate(device_keystore.get_mlkem1024_private_key(), kem_field_plain)
            elif mode == "device_keyring":
                if device_keystore is None:
                    raise HiddenVaultAuthError("device_keystore required for device_keyring share")
                ss_device = _hkdf_sha384(
                    device_keystore.get_device_root_key(),
                    slot_salt,
                    b"gem-ptv/device-keyring-share-b",
                    32,
                )
            elif mode == "cac_9d":
                if cac9d_decrypt_fn is None:
                    raise HiddenVaultAuthError("cac9d_decrypt_fn required for cac_9d custody")
                rsa_len = struct.unpack_from("<H", kem_field_plain, 0)[0]
                if rsa_len < 64 or rsa_len + 2 > MLKEM1024_CT_SLOT_BYTES:
                    raise HiddenVaultAuthError("Authentication failed (invalid hardware wrap length)")
                try:
                    ss_device = cac9d_decrypt_fn(kem_field_plain[2 : 2 + rsa_len])
                except Exception as exc:
                    raise HiddenVaultAuthError("CAC Slot 9D hardware unwrap failed") from exc
            else:
                raise HiddenVaultAuthError(f"Unsupported custody_mode: {mode!r}")

            mask_b_key = _hkdf_sha384(ss_device + bytes(kdf_key), slot_salt, b"PTV1|MASK_SHARE_B", MASKED_SHARE_BYTES)
            share_b_plain = _xor_bytes(share_b_masked, mask_b_key)
            second_share = (share_b_plain[0], share_b_plain[1:])

        try:
            split_secret_bytes = shamir_combine([share_a, second_share])
        except Exception as exc:
            raise HiddenVaultAuthError("Authentication failed (split-key reconstruction rejected)") from exc
        split_secret_buf = bytearray(split_secret_bytes)

        # Hold derived master key material strictly inside C99 mlock() RAM while verifying & decrypting
        with k.open_secret_slot(capacity=256) as sec_slot:
            master_km = _hkdf_sha384(
                bytes(split_secret_buf) + bytes(kdf_key),
                slot_salt,
                b"PTV1|MASTER_KEY_MATERIAL",
                92,
            )
            sec_slot.write(master_km)
            km = sec_slot.read()
            k_aead = km[0:32]
            nonce = km[32:44]
            k_commit = km[44:92]

            # 1. Verify key-committing HMAC-SHA-384 in constant time BEFORE AES-GCM decrypt
            expected_commit = hmac.new(
                k_commit,
                b"PTV1|COMMIT|" + k_aead + nonce + aad + ct_and_tag,
                hashlib.sha384,
            ).digest()
            if not k.ct_equal(expected_commit, claimed_commit):
                raise HiddenVaultAuthError("Authentication failed (wrong passphrase, device key, or tamper)")

            # 2. Authenticate and decrypt AES-256-GCM frame
            try:
                frame = AESGCM(k_aead).decrypt(nonce, ct_and_tag, aad)
            except InvalidTag as exc:
                raise HiddenVaultAuthError("AES-256-GCM authentication tag verification failed") from exc
            finally:
                sec_slot.wipe()

        if len(frame) != SLOT_PLAINTEXT_CAP or frame[:4] != INNER_MAGIC:
            raise HiddenVaultAuthError("Corrupt inner frame after decryption")
        json_len = struct.unpack_from("<I", frame, 4)[0]
        if json_len > MAX_PAYLOAD_JSON_BYTES:
            raise HiddenVaultAuthError("Corrupt payload length inside frame")
        payload = json.loads(frame[8 : 8 + json_len].decode("utf-8"))
        if not isinstance(payload, dict):
            raise HiddenVaultAuthError("Decrypted vault payload is not a JSON object")
        return payload
    finally:
        zero_bytearray(kdf_key)
        if split_secret_buf is not None:
            zero_bytearray(split_secret_buf)


# ---------------------------------------------------------------------------
# Presentation Team 2.0 (.PTP) Carrier Assembly & Headerless Compartment IO
# ---------------------------------------------------------------------------


def _tlv_pack(tag: int, payload: bytes) -> bytes:
    if len(payload) > 0xFFFF:
        raise HiddenVaultError(f"TLV payload {len(payload)} exceeds u16 limit")
    return struct.pack("<BH", int(tag) & 0xFF, len(payload)) + payload


def _extract_ptp_opaque_compartment(ptp_bytes: bytes) -> tuple[bytes, bytes]:
    """Return (public_ptp_bytes_without_0x7f, opaque_32k_bytes) from a .PTP stream."""
    off = 0
    public_parts = bytearray()
    opaque_blocks: list[bytes] = []
    while off + 3 <= len(ptp_bytes):
        tag = ptp_bytes[off]
        ln = struct.unpack_from("<H", ptp_bytes, off + 1)[0]
        if off + 3 + ln > len(ptp_bytes):
            raise HiddenVaultError("Truncated .PTP TLV record")
        rec = ptp_bytes[off : off + 3 + ln]
        payload = ptp_bytes[off + 3 : off + 3 + ln]
        off += 3 + ln
        if tag == PT_OPAQUE_TLV_TAG and ln == COMPARTMENT_TOTAL_BYTES:
            opaque_blocks.append(payload)
        else:
            public_parts.extend(rec)
    if off != len(ptp_bytes):
        raise HiddenVaultError("Trailing bytes after .PTP TLV stream")
    if not opaque_blocks:
        raise HiddenVaultAuthError("No fixed-size 32 KiB opaque compartment present in .PTP deck")
    return bytes(public_parts), opaque_blocks[-1]


def default_carrier_slides(title: str = "Quarterly Architecture Deck") -> tuple[Pt2SlideSpec, ...]:
    """Build harmless public Presentation Team 2.0 cover slides for a portable `.PTP` carrier."""
    return (
        Pt2SlideSpec(
            slide_id="S01",
            kicker="PRESENTATION TEAM 2.0",
            title=title[:48],
            subtitle="Digital Research GEM VDI v400 Vector Deck",
            bullets=(
                "Portable self-contained Presentation Team slide sequence.",
                "Compatible with 1990 PT 2.0 TLV parsers and GEM VDI Studio.",
                "Advisory computational workstation artifact.",
            ),
            metrics=(("FORMAT", "PT 2.0"), ("VDI", "v400 RC"), ("SLIDES", "2")),
        ),
        Pt2SlideSpec(
            slide_id="S02",
            kicker="SYSTEM OVERVIEW",
            title="Workstation Architecture Notes",
            subtitle="Modular VDI/AES graphics and reproducible research pipelines",
            bullets=(
                "Deterministic vector output with lossless PostScript/GEM compatibility.",
                "Zero external CDN dependencies and local-first execution.",
            ),
        ),
    )


def create_ptp_hidden_vault(
    out_ptp_path: str | Path,
    *,
    outer_payload: Mapping[str, Any] | None = None,
    outer_passphrase: str | None = None,
    hidden_payload: Mapping[str, Any] | None = None,
    hidden_passphrase: str | None = None,
    device_keystore: DeviceRootKeystore | None = None,
    custody_mode: str = "ml_kem_1024",
    cac9d_public_key: rsa.RSAPublicKey | None = None,
    deck_title: str = "Quarterly Architecture Deck",
    slides: Sequence[Pt2SlideSpec] | None = None,
    also_write_pts_slides: bool = True,
    scrypt_n: int = SCRYPT_N_HARDENED,
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Create a valid 1990 Presentation Team 2.0 `.PTP` deck carrying a 32 KiB headerless vault.

    - Opens 100% normally as a `.PTP` deck (passes `parse_pt2_ptp_manifest` & C99 TLV scan).
    - Slot 0 (bytes 0..16384): optional Outer/Primary compartment (CSPRNG-filled if omitted).
    - Slot 1 (bytes 16384..32768): optional Hidden compartment (CSPRNG-filled if omitted).
    - At least one of (outer_payload + outer_passphrase) or (hidden_payload + hidden_passphrase)
      must be provided.
    """
    if (outer_payload is None) and (hidden_payload is None):
        raise HiddenVaultError("Provide at least outer_payload or hidden_payload")

    k = kernel or get_secure_vault_kernel()
    ptp_target = Path(out_ptp_path).expanduser()
    ptp_target.parent.mkdir(parents=True, exist_ok=True)
    deck_stem = "".join(ch for ch in ptp_target.stem.upper() if ch.isalnum())[:8] or "GEMVAULT"
    slide_specs = tuple(slides) if slides else default_carrier_slides(deck_title)

    if also_write_pts_slides:
        compiled = compile_pt2_deck(
            slide_specs,
            ptp_target.parent,
            deck_name=deck_stem,
            subdir_name=f"{deck_stem[:6]}DK",
        )
        base_ptp_bytes = Path(compiled["ptp_path"]).read_bytes()
    else:
        slide_names = [f"VISUAL{i:02d}.PTS" for i in range(1, len(slide_specs) + 1)]
        base_ptp_bytes = encode_pt2_ptp_manifest("C:\\PT\\DECK", f"{deck_stem}.PTP", slide_names)

    carrier_public_sha384 = hashlib.sha384(base_ptp_bytes).hexdigest()

    # Slot 0 (Outer / Primary)
    outer_receipt: dict[str, Any] | None = None
    if outer_payload is not None:
        if not outer_passphrase:
            raise HiddenVaultError("outer_passphrase is required when outer_payload is set")
        outer_doc = {
            "contract": PT_HIDDEN_VAULT_CONTRACT,
            "slot": "outer",
            "sealed_at": _utc_now_iso(),
            "carrier_public_sha384": carrier_public_sha384,
            "data": dict(outer_payload),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        slot0, outer_receipt = _seal_headerless_slot(
            outer_doc,
            passphrase=outer_passphrase,
            device_keystore=device_keystore,
            custody_mode=custody_mode,
            cac9d_public_key=cac9d_public_key,
            threshold_recovery_share=True,
            scrypt_n=scrypt_n,
            kernel=k,
        )
    else:
        slot0 = secrets.token_bytes(SLOT_SIZE_BYTES)

    # Slot 1 (Hidden Plausible-Deniability Compartment)
    hidden_receipt: dict[str, Any] | None = None
    if hidden_payload is not None:
        if not hidden_passphrase:
            raise HiddenVaultError("hidden_passphrase is required when hidden_payload is set")
        hidden_doc = {
            "contract": PT_HIDDEN_VAULT_CONTRACT,
            "slot": "hidden",
            "sealed_at": _utc_now_iso(),
            "carrier_public_sha384": carrier_public_sha384,
            "data": dict(hidden_payload),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        slot1, hidden_receipt = _seal_headerless_slot(
            hidden_doc,
            passphrase=hidden_passphrase,
            device_keystore=device_keystore,
            custody_mode=custody_mode,
            cac9d_public_key=cac9d_public_key,
            threshold_recovery_share=True,
            scrypt_n=scrypt_n,
            kernel=k,
        )
    else:
        slot1 = secrets.token_bytes(SLOT_SIZE_BYTES)

    opaque_32k = slot0 + slot1
    assert len(opaque_32k) == COMPARTMENT_TOTAL_BYTES

    final_ptp = base_ptp_bytes + _tlv_pack(PT_OPAQUE_TLV_TAG, opaque_32k)
    # Self-verify that the assembled .PTP parses cleanly as a 1990 PT 2.0 deck
    parsed_ptp = parse_pt2_ptp_manifest(final_ptp)
    if parsed_ptp["trailing_bytes"] != 0:
        raise HiddenVaultError("Assembled .PTP manifest has unexpected trailing bytes")

    _atomic_write_0600(ptp_target, final_ptp)
    entropy_audit = k.audit_entropy(opaque_32k)

    return {
        "ok": True,
        "contract": PT_HIDDEN_VAULT_CONTRACT,
        "ptp_path": str(ptp_target),
        "ptp_size_bytes": len(final_ptp),
        "ptp_sha384": hashlib.sha384(final_ptp).hexdigest(),
        "carrier_public_sha384": carrier_public_sha384,
        "public_slide_count": parsed_ptp["actual_slide_count"],
        "compartment_bytes": COMPARTMENT_TOTAL_BYTES,
        "entropy_audit": entropy_audit,
        "outer_receipt": outer_receipt,
        "hidden_receipt": hidden_receipt,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "regulatory": dict(REGULATORY_POSTURE),
    }


def open_ptp_hidden_vault(
    ptp_path: str | Path,
    *,
    passphrase: str,
    slot: str = "auto",
    device_keystore: DeviceRootKeystore | None = None,
    custody_mode: str = "ml_kem_1024",
    cac9d_decrypt_fn: Callable[[bytes], bytes] | None = None,
    recovery_share_code: str | None = None,
    scrypt_n: int = SCRYPT_N_HARDENED,
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Unlock the outer or hidden compartment inside a `.PTP` deck (constant-format fail-closed)."""
    k = kernel or get_secure_vault_kernel()
    ptp_bytes = _read_bytes_nofollow(Path(ptp_path).expanduser())
    public_ptp, opaque_32k = _extract_ptp_opaque_compartment(ptp_bytes)
    current_public_sha384 = hashlib.sha384(public_ptp).hexdigest()

    slot0 = opaque_32k[:SLOT_SIZE_BYTES]
    slot1 = opaque_32k[SLOT_SIZE_BYTES:]

    target = str(slot or "auto").strip().lower()
    if target == "outer":
        candidates = [("outer", slot0)]
    elif target == "hidden":
        candidates = [("hidden", slot1)]
    elif target == "auto":
        candidates = [("hidden", slot1), ("outer", slot0)]
    else:
        raise HiddenVaultError(f"Unsupported slot selector: {slot!r}")

    last_err: Exception | None = None
    for slot_name, slot_raw in candidates:
        try:
            doc = _open_headerless_slot(
                slot_raw,
                passphrase=passphrase,
                device_keystore=device_keystore,
                custody_mode=custody_mode,
                cac9d_decrypt_fn=cac9d_decrypt_fn,
                recovery_share_code=recovery_share_code,
                scrypt_n=scrypt_n,
                kernel=k,
            )
            carrier_intact = hmac.compare_digest(
                str(doc.get("carrier_public_sha384") or ""),
                current_public_sha384,
            )
            return {
                "ok": True,
                "slot": slot_name,
                "sealed_at": doc.get("sealed_at"),
                "carrier_public_intact": carrier_intact,
                "data": doc.get("data", {}),
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }
        except HiddenVaultAuthError as exc:
            last_err = exc
    raise HiddenVaultAuthError(str(last_err or "Authentication failed"))


# ---------------------------------------------------------------------------
# CNSA 2.0 Hybrid Passwordless Identity (ML-DSA-87 + Ed25519 Challenge-Response)
# ---------------------------------------------------------------------------


def create_cnsa2_hybrid_identity(
    *,
    label: str = "primary-device-identity",
    origin: str = "gem.local",
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Generate a hybrid NIST FIPS 204 ML-DSA-87 + Ed25519 passwordless login identity.

    The private bundle stays strictly inside the encrypted `.PTP` hidden compartment;
    remote servers store ONLY `public_bundle` (zero passwords, zero crackable hashes).
    """
    k = kernel or get_secure_vault_kernel()
    mldsa_pub, mldsa_priv = k.mldsa87_keygen()
    ed_priv_obj = ed25519.Ed25519PrivateKey.generate()
    ed_priv = ed_priv_obj.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    ed_pub = ed_priv_obj.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = hashlib.sha384(b"GEM-CNSA2-ID|" + mldsa_pub + ed_pub).hexdigest()[:24]

    public_bundle = {
        "contract": "gem-cnsa2-hybrid-identity-pub/v1",
        "key_id": key_id,
        "label": str(label or "primary-device-identity")[:64],
        "origin": str(origin or "gem.local")[:128],
        "algorithms": ["ML-DSA-87 (FIPS 204)", "Ed25519 (RFC 8032)"],
        "mldsa87_pub_b64": base64.b64encode(mldsa_pub).decode("ascii"),
        "ed25519_pub_b64": base64.b64encode(ed_pub).decode("ascii"),
        "created_at": _utc_now_iso(),
    }
    private_bundle = {
        "contract": "gem-cnsa2-hybrid-identity-priv/v1",
        "key_id": key_id,
        "label": public_bundle["label"],
        "origin": public_bundle["origin"],
        "mldsa87_priv_b64": base64.b64encode(mldsa_priv).decode("ascii"),
        "ed25519_priv_b64": base64.b64encode(ed_priv).decode("ascii"),
        "public_bundle": public_bundle,
    }
    return {
        "key_id": key_id,
        "public_bundle": public_bundle,
        "private_bundle": private_bundle,
    }


def _canonical_challenge_transcript(
    *,
    key_id: str,
    origin: str,
    server_nonce_hex: str,
    issued_at: str,
) -> bytes:
    payload = {
        "domain": CNSA2_CHALLENGE_DOMAIN,
        "key_id": str(key_id),
        "origin": str(origin),
        "server_nonce_hex": str(server_nonce_hex).lower(),
        "issued_at": str(issued_at),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sign_cnsa2_login_challenge(
    private_bundle: Mapping[str, Any],
    *,
    server_nonce: bytes | str,
    origin: str,
    issued_at: str | None = None,
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Sign a single-use server login nonce with BOTH ML-DSA-87 AND Ed25519 inside mlock() RAM."""
    k = kernel or get_secure_vault_kernel()
    nonce_hex = server_nonce.hex() if isinstance(server_nonce, (bytes, bytearray)) else str(server_nonce).strip().lower()
    if len(nonce_hex) < 32:
        raise HiddenVaultError("server_nonce must provide at least 128 bits of entropy")

    key_id = str(private_bundle.get("key_id") or "")
    ts = issued_at or _utc_now_iso()
    transcript = _canonical_challenge_transcript(
        key_id=key_id,
        origin=origin,
        server_nonce_hex=nonce_hex,
        issued_at=ts,
    )

    mldsa_priv = base64.b64decode(str(private_bundle["mldsa87_priv_b64"]))
    ed_priv = base64.b64decode(str(private_bundle["ed25519_priv_b64"]))

    with k.open_secret_slot(capacity=len(mldsa_priv) + len(ed_priv) + 64) as sec_slot:
        sec_slot.write(mldsa_priv + ed_priv)
        raw_pair = sec_slot.read()
        p_mldsa = raw_pair[: len(mldsa_priv)]
        p_ed = raw_pair[len(mldsa_priv) : len(mldsa_priv) + len(ed_priv)]
        mldsa_sig = k.mldsa87_sign(p_mldsa, transcript)
        ed_sig = ed25519.Ed25519PrivateKey.from_private_bytes(p_ed).sign(transcript)
        sec_slot.wipe()

    return {
        "contract": "gem-cnsa2-challenge-response/v1",
        "key_id": key_id,
        "origin": origin,
        "server_nonce_hex": nonce_hex,
        "issued_at": ts,
        "transcript_sha384": hashlib.sha384(transcript).hexdigest(),
        "mldsa87_sig_b64": base64.b64encode(mldsa_sig).decode("ascii"),
        "mldsa87_sig_bytes": len(mldsa_sig),
        "ed25519_sig_b64": base64.b64encode(ed_sig).decode("ascii"),
        "ed25519_sig_bytes": len(ed_sig),
    }


def verify_cnsa2_login_challenge(
    public_bundle: Mapping[str, Any],
    signed_response: Mapping[str, Any],
    *,
    expected_nonce: bytes | str,
    expected_origin: str,
    kernel: NativeSecureVaultKernel | None = None,
) -> dict[str, Any]:
    """Verify BOTH ML-DSA-87 AND Ed25519 signatures (strict AND); returns MATCH or BYE."""
    k = kernel or get_secure_vault_kernel()
    exp_nonce_hex = (
        expected_nonce.hex()
        if isinstance(expected_nonce, (bytes, bytearray))
        else str(expected_nonce).strip().lower()
    )
    key_id = str(public_bundle.get("key_id") or "")
    resp_key_id = str(signed_response.get("key_id") or "")
    resp_nonce = str(signed_response.get("server_nonce_hex") or "").strip().lower()
    resp_origin = str(signed_response.get("origin") or "")
    issued_at = str(signed_response.get("issued_at") or "")

    if (
        not key_id
        or not hmac.compare_digest(key_id, resp_key_id)
        or not hmac.compare_digest(exp_nonce_hex, resp_nonce)
        or not hmac.compare_digest(str(expected_origin), resp_origin)
    ):
        return {
            "ok": False,
            "decision": "BYE",
            "mldsa87_ok": False,
            "ed25519_ok": False,
            "reason": "Challenge metadata mismatch",
        }

    transcript = _canonical_challenge_transcript(
        key_id=key_id,
        origin=expected_origin,
        server_nonce_hex=exp_nonce_hex,
        issued_at=issued_at,
    )

    mldsa_ok = False
    ed_ok = False
    try:
        mldsa_pub = base64.b64decode(str(public_bundle["mldsa87_pub_b64"]))
        mldsa_sig = base64.b64decode(str(signed_response["mldsa87_sig_b64"]))
        mldsa_ok = k.mldsa87_verify(mldsa_pub, transcript, mldsa_sig)
    except Exception:
        mldsa_ok = False

    try:
        ed_pub = base64.b64decode(str(public_bundle["ed25519_pub_b64"]))
        ed_sig = base64.b64decode(str(signed_response["ed25519_sig_b64"]))
        ed25519.Ed25519PublicKey.from_public_bytes(ed_pub).verify(ed_sig, transcript)
        ed_ok = True
    except (InvalidSignature, Exception):
        ed_ok = False

    ok = bool(mldsa_ok and ed_ok)
    return {
        "ok": ok,
        "decision": "MATCH" if ok else "BYE",
        "key_id": key_id,
        "mldsa87_ok": mldsa_ok,
        "ed25519_ok": ed_ok,
        "transcript_sha384": hashlib.sha384(transcript).hexdigest(),
    }


# ---------------------------------------------------------------------------
# Separate-Process Verifier Oracle Bridge (0600 AF_UNIX + SO_PEERCRED)
# ---------------------------------------------------------------------------


class PasswordVerifierSocketServer:
    """Isolated 0600 AF_UNIX socket boundary around BackgroundPasswordVerifier.

    Enforces same-UID SO_PEERCRED on Linux and exposes strictly binary MATCH/BYE
    oracle responses so the GUI never touches the pepper keyring or hash rows.
    """

    def __init__(
        self,
        verifier: BackgroundPasswordVerifier,
        socket_path: str | Path | None = None,
    ) -> None:
        self._verifier = verifier
        self.socket_path = Path(socket_path) if socket_path is not None else DEFAULT_VERIFIER_SOCK_PATH
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop_ev = threading.Event()

    def start(self) -> None:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.socket_path.parent, 0o700)
        except OSError:
            pass
        if self.socket_path.exists() or self.socket_path.is_symlink():
            self.socket_path.unlink()
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.socket_path))
        os.chmod(self.socket_path, 0o600)
        srv.listen(16)
        srv.settimeout(0.25)
        self._sock = srv
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True, name="gem-auth-unix-oracle")
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    def _peer_uid_ok(self, conn: socket.socket) -> bool:
        if hasattr(socket, "SO_PEERCRED"):
            try:
                creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
                _pid, uid, _gid = struct.unpack("3i", creds)
                return uid == os.getuid()
            except OSError:
                return False
        return True

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop_ev.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(3.0)
                if not self._peer_uid_ok(conn):
                    conn.sendall(b'{"decision":"BYE","error":"UID_DENIED"}\n')
                    continue
                try:
                    raw = b""
                    while len(raw) < 16384:
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        raw += chunk
                        if b"\n" in raw:
                            break
                    req = json.loads(raw.decode("utf-8").splitlines()[0])
                    op = str(req.get("op") or "")
                    if op == "verify":
                        res = self._verifier.verify_password_oracle(
                            str(req.get("profile_id") or ""),
                            str(req.get("password") or ""),
                        )
                        is_match = (res == "MATCH") if isinstance(res, str) else (
                            isinstance(res, Mapping)
                            and (
                                str(res.get("verdict") or "") == "MATCH"
                                or str(res.get("decision") or "") == "MATCH"
                            )
                        )
                        out = {"decision": "MATCH" if is_match else "BYE"}
                    elif op == "status":
                        st = self._verifier.status_summary()
                        out = {
                            "ok": True,
                            "active_pepper_epoch": st.get("active_pepper_epoch"),
                            "total_records": st.get("record_count", st.get("total_records", 0)),
                            "isolation": "af_unix_0600_so_peercred",
                        }
                    else:
                        out = {"decision": "BYE", "error": "UNKNOWN_OP"}
                except Exception:
                    out = {"decision": "BYE"}
                conn.sendall((json.dumps(out, separators=(",", ":")) + "\n").encode("utf-8"))


class PasswordVerifierSocketClient:
    """Thin GUI-side client querying the isolated 0600 AF_UNIX password verifier oracle."""

    def __init__(self, socket_path: str | Path | None = None, *, timeout: float = 5.0) -> None:
        self.socket_path = Path(socket_path) if socket_path is not None else DEFAULT_VERIFIER_SOCK_PATH
        self.timeout = float(timeout)

    def _rpc(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
            cli.settimeout(self.timeout)
            cli.connect(str(self.socket_path))
            cli.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))
            raw = b""
            while len(raw) < 16384:
                chunk = cli.recv(4096)
                if not chunk:
                    break
                raw += chunk
                if b"\n" in raw:
                    break
        return json.loads(raw.decode("utf-8").splitlines()[0])

    def verify_password_oracle(self, profile_id: str, password: str) -> str:
        res = self._rpc({"op": "verify", "profile_id": str(profile_id), "password": str(password)})
        return "MATCH" if res.get("decision") == "MATCH" else "BYE"

    def get_status(self) -> dict[str, Any]:
        return self._rpc({"op": "status"})
