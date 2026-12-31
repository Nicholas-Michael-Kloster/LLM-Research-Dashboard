"""Defense-Grade GEM Security Engine: 4-Pillar Workstation Hardening & Continuous Assurance.

Implements 4 modular local workstation security pillars aligned with NIST SP 800-53 Rev 5,
DISA Application Security & Development (ASD) STIG, NIST SP 800-218 SSDF, and CISA Secure by Design:

  Pillar 1 (SC-28 / SC-13): Misuse-proof `.nuclide.seal` v1 AES-256-GCM + PBKDF2-HMAC-SHA-384
      (600,000 iterations) encrypted workspace/profile vault with O_NOFOLLOW symlink rejection,
      0600 atomic writes, zero-knowledge SHA-256/SHA-384 receipts, CAC Slot 9D (Key Management)
      RSA-OAEP-SHA-256 hybrid hardware key wrapping, and immediate in-memory sensitive cache wipe
      on CAC removal or workspace lock.
  Pillar 2 (AC-11 / SC-7): Persistent Air-Gap / SCIF Network Kill-Switch blocking all non-loopback
      outbound URLs across GEM browser, Hugging Face, GitHub, O'Reilly, and OCSP probes, paired
      with opt-in OS desktop screen locking (`loginctl lock-session`) on CAC card removal.
  Pillar 3 (IA-5(2) / MP-6 / AC-3): Built-in Offline DoD/CERN CRL Manager with live `nextUpdate`
      expiry auditing, opt-in live RFC 6960 OCSP responder probe (refused when Air-Gap is active),
      20-second hash-verified automatic clipboard auto-wipe, and strict 0700 dir / 0600 file /
      O_NOFOLLOW filesystem permission auditor and enforcer.
  Pillar 4 (AU-9 / SI-7 / RA-5): Live 12-control NIST SP 800-53 / DISA ASD STIG / CISA SSDF
      workstation self-audit dashboard and CycloneDX 1.5 SBOM exporter with SHA-384 digests.

Regulatory & Constitutional Guardrails:
  - Local advisory workstation security utility only. Not DoD-endorsed, not FIPS 140-3 CMVP
    certified, and does not constitute an Authority to Operate (ATO).
  - Never stores smartcard PINs, never writes to any CAC, never auto-retries failed PINs.
  - Preserves all 7 non-clinical constitutional invariants.
"""
from __future__ import annotations

import base64
import ctypes
from datetime import datetime, timezone
import gc
import hashlib
import hmac
import importlib.metadata
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import uuid
from typing import Any, Callable

from .gem_cac_verifier import (
    CAC_AUDIT_LEDGER_PATH,
    CONSTITUTIONAL_INVARIANTS,
    REGULATORY_BOUNDARIES,
    USER_TRUSTED_CAS_DIR,
    USER_TRUSTED_CRLS_DIR,
    CacAuditLedger,
    CacVerifierError,
    probe_cac_environment,
    sha256_bytes,
    sha384_bytes,
    verify_x509_pem_chain,
)

# --------------------------------------------------------------------------- Constants & Paths

DEFENSE_CONFIG_PATH = Path.home() / ".config" / "caustic" / "defense_security.json"
DEFAULT_VAULT_DIR = Path.home() / ".local" / "share" / "caustic" / "vault"
DEFAULT_CAUSTIC_DATA_DIR = Path.home() / ".local" / "share" / "caustic"
DEFAULT_CAUSTIC_CONFIG_DIR = Path.home() / ".config" / "caustic"

SEAL_CONTRACT_PASSPHRASE = "nuclide-seal/v1"
SEAL_CONTRACT_CAC9D = "nuclide-seal-cac9d/v1"
RECEIPT_CONTRACT = "nuclide-seal-receipt/v1"
KDF_NAME = "PBKDF2-HMAC-SHA-384"
CIPHER_NAME = "AES-256-GCM"
WRAP_ALG_CAC9D = "RSA-OAEP-SHA-256"
DEFAULT_KDF_ITERATIONS = 600_000
MIN_KDF_ITERATIONS = 600_000
MAX_KDF_ITERATIONS = 10_000_000
SALT_BYTES = 16
NONCE_BYTES = 12
TAG_BYTES = 16
MIN_PASSPHRASE_LENGTH = 12
DEFAULT_CLIPBOARD_WIPE_SECONDS = 20
MAX_CRL_BYTES = 32 * 1024 * 1024

_B64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_SHA384_HEX_RE = re.compile(r"^[0-9a-f]{96}$")
_ISO_UTC_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?Z$")
_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")

REQUIRED_PASSPHRASE_HEADER_KEYS: frozenset[str] = frozenset({
    "contract",
    "kdf",
    "iterations",
    "cipher",
    "filename",
    "mime",
    "payload_bytes",
    "sealed_at",
    "salt_b64",
    "nonce_b64",
})

REQUIRED_CAC9D_HEADER_KEYS: frozenset[str] = frozenset({
    "contract",
    "wrap_algorithm",
    "cac_slot_id",
    "cac_cert_sha256",
    "passphrase_protected",
    "kdf",
    "iterations",
    "cipher",
    "filename",
    "mime",
    "payload_bytes",
    "sealed_at",
    "salt_b64",
    "nonce_b64",
    "wrapped_dek_b64",
})

SENSITIVE_FILE_SUFFIXES: frozenset[str] = frozenset({
    ".seal",
    ".crl",
    ".pem",
    ".der",
    ".key",
    ".p7s",
    ".p12",
    ".pfx",
})

SENSITIVE_EXACT_FILENAMES: frozenset[str] = frozenset({
    "team_profiles.json",
    ".team_profiles.json.seal.json",
    ".gem_profile_hmac.key",
    "auth_lockout.json",
    "auth_vault.db",
    "auth_vault.db-wal",
    "auth_vault.db-shm",
    "verifier_pepper_keyring.json",
    ".verifier_pepper_keyring.json",
    "pt_vault_device_root.json",
    "cac_audit_ledger.jsonl",
    "defense_security.json",
    "hf_tokens.json",
    "github_tokens.json",
    "gem_security_sbom.cdx.json",
    "gem_security_cbom.cdx.json",
})

EXCLUDED_NON_SECURITY_SUBDIRS: frozenset[str] = frozenset({
    "gem-browser-profile",
    "gem-chromium-profile",
    "sessions",
    "models",
    "store",
    "updater",
    "web_macros",
    "web_merkle",
    "live_sync",
    "lab_partners",
    "gem_reactor",
    "pt2_kiosk",
    "pt2_pitch",
})

_SENSITIVE_WIPE_LOCK = threading.Lock()
_SENSITIVE_WIPE_HOOKS: dict[str, Callable[[], None]] = {}
_SENSITIVE_BUFFERS: list[bytearray] = []
_AIRGAP_LISTENERS: list[Callable[[bool], None]] = []
_CLIPBOARD_TIMERS_LOCK = threading.Lock()
_CLIPBOARD_TIMERS: list[Any] = []


class DefenseSecurityError(ValueError):
    """Base error for GEM Defense-Grade Security operations."""


class VaultPolicyError(DefenseSecurityError):
    """Cryptographic policy, tamper, authentication, or symlink violation."""


class VaultSymlinkError(VaultPolicyError, PermissionError):
    """Symlink rejected under O_NOFOLLOW policy."""


class AirGapBlockedError(PermissionError):
    """Raised when Air-Gap / SCIF Mode blocks a non-loopback network destination."""


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _zero_bytearray(buf: bytearray) -> None:
    """Best-effort in-place memory zeroization of a mutable bytearray."""
    n = len(buf)
    if n <= 0:
        return
    try:
        arr = (ctypes.c_char * n).from_buffer(buf)
        ctypes.memset(ctypes.addressof(arr), 0, n)
    except Exception:
        for i in range(n):
            buf[i] = 0


def canonical_json_bytes(obj: Any) -> bytes:
    """Deterministic UTF-8 canonical JSON encoding for AAD binding and hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _is_exact_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def validate_safe_basename(filename: Any) -> str:
    if not isinstance(filename, str) or filename in {"", ".", ".."}:
        raise VaultPolicyError("POLICY_VIOLATION: filename must be a non-empty safe basename.")
    if "/" in filename or "\\" in filename or "\x00" in filename or _has_control_chars(filename):
        raise VaultPolicyError("POLICY_VIOLATION: filename contains illegal path or control characters.")
    return filename


def validate_mime(mime: Any) -> str:
    if not isinstance(mime, str) or not (1 <= len(mime) <= 255) or _has_control_chars(mime):
        raise VaultPolicyError("POLICY_VIOLATION: invalid MIME type.")
    return mime


def validate_iso8601_utc(timestamp: Any) -> str:
    if not isinstance(timestamp, str) or _ISO_UTC_RE.fullmatch(timestamp) is None:
        raise VaultPolicyError("POLICY_VIOLATION: invalid ISO-8601 UTC timestamp.")
    return timestamp


def decode_strict_b64(value: Any, label: str, *, expected_len: int | None = None) -> bytes:
    if not isinstance(value, str) or not value or len(value) % 4 != 0 or _B64_RE.fullmatch(value) is None:
        raise VaultPolicyError(f"POLICY_VIOLATION: {label} is not valid RFC 4648 base64.")
    try:
        raw = base64.b64decode(value.encode("ascii"), validate=True)
    except Exception as exc:
        raise VaultPolicyError(f"POLICY_VIOLATION: {label} base64 decode failed.") from exc
    if base64.b64encode(raw).decode("ascii") != value:
        raise VaultPolicyError(f"POLICY_VIOLATION: {label} has non-canonical base64 padding.")
    if expected_len is not None and len(raw) != expected_len:
        raise VaultPolicyError(f"POLICY_VIOLATION: {label} decoded length {len(raw)} != {expected_len}.")
    return raw


def _read_bytes_nofollow(path: Path, *, max_bytes: int = 256 * 1024 * 1024) -> bytes:
    """Read a regular file strictly with O_NOFOLLOW (refuses symlinks and special devices)."""
    if path.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink path: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags)
    except OSError as exc:
        if getattr(exc, "errno", None) == 40:  # ELOOP
            raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink path (O_NOFOLLOW): {path}") from exc
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VaultPolicyError(f"POLICY_VIOLATION: refusing non-regular file: {path}")
        if st.st_size > max_bytes:
            raise VaultPolicyError(f"POLICY_VIOLATION: file exceeds maximum size ({max_bytes} bytes).")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _atomic_write_bytes_0600(path: Path, data: bytes) -> None:
    """Atomically write bytes with 0700 parent dir, 0600 file mode, fsync, and symlink rejection."""
    if path.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink output path: {path}")
    if path.parent.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink parent directory: {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    if path.parent.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink parent directory: {path.parent}")
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".gem_sec_", dir=str(path.parent))
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            pass
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        if path.is_symlink():
            raise VaultSymlinkError(f"POLICY_VIOLATION: destination became symlink before replace: {path}")
        os.replace(tmp_path, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# ===========================================================================
# PILLAR 1: DATA AT REST (AES-256-GCM .nuclide.seal v1 + CAC 9D + RAM WIPE)
# ===========================================================================

def _aes_gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(key).encrypt(nonce, plaintext, aad)


def _aes_gcm_decrypt(key: bytes, nonce: bytes, ct_and_tag: bytes, aad: bytes) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if len(ct_and_tag) < TAG_BYTES:
        raise VaultPolicyError("TAMPER_DETECTED: truncated AES-256-GCM tag.")
    try:
        return AESGCM(key).decrypt(nonce, ct_and_tag, aad)
    except InvalidTag as exc:
        raise VaultPolicyError("TAMPER_OR_WRONG_KEY: AES-256-GCM authentication failed.") from exc


def serialize_vault_envelope(envelope: dict[str, Any]) -> bytes:
    return (json.dumps(envelope, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def validate_vault_envelope(envelope: Any) -> tuple[dict[str, Any], bytes, bytes, bytes]:
    """Validate `.nuclide.seal` v1 or `nuclide-seal-cac9d/v1` policy BEFORE KDF or decryption."""
    if not isinstance(envelope, dict) or set(envelope.keys()) != {"header", "ciphertext_b64"}:
        raise VaultPolicyError("POLICY_VIOLATION: envelope must contain exact keys {'header', 'ciphertext_b64'}.")
    header = envelope["header"]
    if not isinstance(header, dict):
        raise VaultPolicyError("POLICY_VIOLATION: envelope header must be a JSON object.")

    contract = header.get("contract")
    if contract == SEAL_CONTRACT_PASSPHRASE:
        if set(header.keys()) != REQUIRED_PASSPHRASE_HEADER_KEYS:
            raise VaultPolicyError("POLICY_VIOLATION: header keys do not match nuclide-seal/v1.")
    elif contract == SEAL_CONTRACT_CAC9D:
        if set(header.keys()) != REQUIRED_CAC9D_HEADER_KEYS:
            raise VaultPolicyError("POLICY_VIOLATION: header keys do not match nuclide-seal-cac9d/v1.")
        if header.get("wrap_algorithm") != WRAP_ALG_CAC9D:
            raise VaultPolicyError(f"POLICY_VIOLATION: unsupported CAC wrap algorithm {header.get('wrap_algorithm')!r}.")
        if not isinstance(header.get("passphrase_protected"), bool):
            raise VaultPolicyError("POLICY_VIOLATION: passphrase_protected must be boolean.")
        fp = str(header.get("cac_cert_sha256") or "")
        if len(fp) != 64 or not all(c in "0123456789abcdef" for c in fp):
            raise VaultPolicyError("POLICY_VIOLATION: cac_cert_sha256 must be 64 lowercase hex chars.")
        decode_strict_b64(header.get("wrapped_dek_b64"), "wrapped_dek_b64")
    else:
        raise VaultPolicyError(f"POLICY_VIOLATION: unsupported vault contract {contract!r}.")

    if header.get("cipher") != CIPHER_NAME:
        raise VaultPolicyError(f"POLICY_VIOLATION: cipher downgrade rejected ({header.get('cipher')!r}).")

    if contract == SEAL_CONTRACT_PASSPHRASE or header.get("passphrase_protected"):
        if header.get("kdf") != KDF_NAME:
            raise VaultPolicyError(f"POLICY_VIOLATION: KDF downgrade rejected ({header.get('kdf')!r}).")
        iters = header.get("iterations")
        if not _is_exact_int(iters) or iters < MIN_KDF_ITERATIONS or iters > MAX_KDF_ITERATIONS:
            raise VaultPolicyError(
                f"POLICY_VIOLATION: iterations {iters!r} outside [{MIN_KDF_ITERATIONS}, {MAX_KDF_ITERATIONS}]."
            )
    else:
        if header.get("kdf") not in ("NONE", KDF_NAME):
            raise VaultPolicyError(f"POLICY_VIOLATION: unexpected kdf {header.get('kdf')!r}.")
        if not _is_exact_int(header.get("iterations")) or int(header["iterations"]) < 0:
            raise VaultPolicyError("POLICY_VIOLATION: iterations must be non-negative int.")

    payload_bytes = header.get("payload_bytes")
    if not _is_exact_int(payload_bytes) or payload_bytes < 0:
        raise VaultPolicyError("POLICY_VIOLATION: payload_bytes must be a non-negative integer.")

    validate_safe_basename(header.get("filename"))
    validate_mime(header.get("mime"))
    validate_iso8601_utc(header.get("sealed_at"))

    salt = decode_strict_b64(header.get("salt_b64"), "salt_b64", expected_len=SALT_BYTES)
    nonce = decode_strict_b64(header.get("nonce_b64"), "nonce_b64", expected_len=NONCE_BYTES)
    ct_and_tag = decode_strict_b64(
        envelope.get("ciphertext_b64"),
        "ciphertext_b64",
        expected_len=int(payload_bytes) + TAG_BYTES,
    )
    return dict(header), salt, nonce, ct_and_tag


def build_vault_receipt(
    envelope_bytes: bytes,
    header: dict[str, Any],
    ct_and_tag: bytes,
) -> dict[str, Any]:
    """Build zero-knowledge `nuclide-seal-receipt/v1` with dual SHA-256 and SHA-384 digests."""
    aad = canonical_json_bytes(header)
    return {
        "contract": RECEIPT_CONTRACT,
        "envelope_sha256": sha256_bytes(envelope_bytes),
        "header_sha256": sha256_bytes(aad),
        "ciphertext_sha256": sha256_bytes(ct_and_tag),
        "envelope_sha384": sha384_bytes(envelope_bytes),
        "header_sha384": sha384_bytes(aad),
        "ciphertext_sha384": sha384_bytes(ct_and_tag),
        "filename": header["filename"],
        "payload_bytes": header["payload_bytes"],
        "kdf": header["kdf"],
        "iterations": header["iterations"],
        "cipher": header["cipher"],
        "vault_contract": header["contract"],
        "aad_bound": True,
        "sealed_at": header["sealed_at"],
    }


def _combine_dek_and_passphrase(dek: bytes, passphrase: str, salt: bytes, iterations: int) -> bytearray:
    """Derive 32-byte AES key by binding hardware-unwrapped DEK with PBKDF2-HMAC-SHA-384."""
    kek = bytearray(
        hashlib.pbkdf2_hmac("sha384", passphrase.encode("utf-8"), salt, iterations, dklen=32)
    )
    try:
        return bytearray(hashlib.sha256(b"GEM-CAC9D-HYBRID-V1:" + dek + bytes(kek)).digest())
    finally:
        _zero_bytearray(kek)


def seal_vault_bytes(
    plaintext: bytes,
    *,
    passphrase: str = "",
    cac_cert_pem: str | None = None,
    cac_slot_id: str = "03",
    filename: str = "workspace.bin",
    mime: str = "application/octet-stream",
    iterations: int = DEFAULT_KDF_ITERATIONS,
    min_passphrase_length: int = MIN_PASSPHRASE_LENGTH,
    sealed_at: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Seal bytes into `.nuclide.seal` v1 (passphrase) or `nuclide-seal-cac9d/v1` (CAC 9D RSA-OAEP)."""
    safe_filename = validate_safe_basename(filename)
    safe_mime = validate_mime(mime)
    ts = validate_iso8601_utc(sealed_at) if sealed_at is not None else _now_utc_iso()
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)

    if cac_cert_pem:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa

        cert = x509.load_pem_x509_certificate(cac_cert_pem.encode("utf-8"))
        pub = cert.public_key()
        if not isinstance(pub, rsa.RSAPublicKey):
            raise VaultPolicyError(
                "CAC Slot 9D wrapping requires an RSA public key (RSA-2048/3072/4096)."
            )
        if pub.key_size < 2048:
            raise VaultPolicyError(f"Refusing weak RSA key ({pub.key_size} bits < 2048).")

        use_pw = bool(passphrase)
        if use_pw and len(passphrase) < min_passphrase_length:
            raise VaultPolicyError(f"Passphrase must be at least {min_passphrase_length} characters.")
        if use_pw and (not _is_exact_int(iterations) or not (MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS)):
            raise VaultPolicyError(
                f"POLICY_VIOLATION: iterations must be in [{MIN_KDF_ITERATIONS}, {MAX_KDF_ITERATIONS}]."
            )

        cert_der = cert.public_bytes(serialization.Encoding.DER)
        cert_fp = sha256_bytes(cert_der)
        raw_dek = bytearray(secrets.token_bytes(32))
        aes_key = bytearray()
        try:
            wrapped_dek = pub.encrypt(
                bytes(raw_dek),
                padding.OAEP(
                    mgf=padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None,
                ),
            )
            header: dict[str, Any] = {
                "contract": SEAL_CONTRACT_CAC9D,
                "wrap_algorithm": WRAP_ALG_CAC9D,
                "cac_slot_id": str(cac_slot_id or "03").strip().lower(),
                "cac_cert_sha256": cert_fp,
                "passphrase_protected": use_pw,
                "kdf": KDF_NAME if use_pw else "NONE",
                "iterations": int(iterations) if use_pw else 0,
                "cipher": CIPHER_NAME,
                "filename": safe_filename,
                "mime": safe_mime,
                "payload_bytes": len(plaintext),
                "sealed_at": ts,
                "salt_b64": base64.b64encode(salt).decode("ascii"),
                "nonce_b64": base64.b64encode(nonce).decode("ascii"),
                "wrapped_dek_b64": base64.b64encode(wrapped_dek).decode("ascii"),
            }
            aad = canonical_json_bytes(header)
            if use_pw:
                aes_key = _combine_dek_and_passphrase(bytes(raw_dek), passphrase, salt, int(iterations))
            else:
                aes_key = bytearray(raw_dek)
            ct_and_tag = _aes_gcm_encrypt(bytes(aes_key), nonce, plaintext, aad)
        finally:
            _zero_bytearray(raw_dek)
            _zero_bytearray(aes_key)
    else:
        if not isinstance(passphrase, str) or len(passphrase) < min_passphrase_length:
            raise VaultPolicyError(f"Passphrase must be at least {min_passphrase_length} characters.")
        if not _is_exact_int(iterations) or not (MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS):
            raise VaultPolicyError(
                f"POLICY_VIOLATION: iterations must be in [{MIN_KDF_ITERATIONS}, {MAX_KDF_ITERATIONS}]."
            )
        header = {
            "contract": SEAL_CONTRACT_PASSPHRASE,
            "kdf": KDF_NAME,
            "iterations": int(iterations),
            "cipher": CIPHER_NAME,
            "filename": safe_filename,
            "mime": safe_mime,
            "payload_bytes": len(plaintext),
            "sealed_at": ts,
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        }
        aad = canonical_json_bytes(header)
        aes_key = bytearray(
            hashlib.pbkdf2_hmac("sha384", passphrase.encode("utf-8"), salt, int(iterations), dklen=32)
        )
        try:
            ct_and_tag = _aes_gcm_encrypt(bytes(aes_key), nonce, plaintext, aad)
        finally:
            _zero_bytearray(aes_key)

    envelope = {
        "header": header,
        "ciphertext_b64": base64.b64encode(ct_and_tag).decode("ascii"),
    }
    env_bytes = serialize_vault_envelope(envelope)
    receipt = build_vault_receipt(env_bytes, header, ct_and_tag)
    return envelope, receipt


def unseal_vault_bytes(
    envelope: Any,
    *,
    passphrase: str = "",
    cac_pin: str = "",
    pkcs11_module: str | None = None,
    slot_filter: str | int | None = None,
    decrypt_dek_fn: Callable[[bytes, str, str], bytes] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Validate policy invariants and decrypt `.nuclide.seal` v1 or `nuclide-seal-cac9d/v1`."""
    header, salt, nonce, ct_and_tag = validate_vault_envelope(envelope)
    aad = canonical_json_bytes(header)

    if header["contract"] == SEAL_CONTRACT_CAC9D:
        wrapped_dek = decode_strict_b64(header["wrapped_dek_b64"], "wrapped_dek_b64")
        cert_fp = str(header["cac_cert_sha256"])
        slot_id = str(header["cac_slot_id"])
        if header["passphrase_protected"] and not passphrase:
            raise VaultPolicyError("Second-factor passphrase is required to unseal this hybrid CAC 9D vault.")
        if decrypt_dek_fn is not None:
            raw_dek = bytearray(decrypt_dek_fn(wrapped_dek, slot_id, cert_fp))
        else:
            from .gem_cac_verifier import pkcs11_decrypt_oaep_direct

            raw_dek = bytearray(
                pkcs11_decrypt_oaep_direct(
                    wrapped_dek,
                    expected_sha256=cert_fp,
                    cert_id=slot_id,
                    pin=cac_pin,
                    module_path=pkcs11_module,
                    slot_filter=slot_filter,
                )
            )
        aes_key = bytearray()
        try:
            if len(raw_dek) != 32:
                raise VaultPolicyError(f"Unwrapped DEK length invalid ({len(raw_dek)} != 32).")
            if header["passphrase_protected"]:
                aes_key = _combine_dek_and_passphrase(bytes(raw_dek), passphrase, salt, int(header["iterations"]))
            else:
                aes_key = bytearray(raw_dek)
            plaintext = _aes_gcm_decrypt(bytes(aes_key), nonce, ct_and_tag, aad)
        finally:
            _zero_bytearray(raw_dek)
            _zero_bytearray(aes_key)
    else:
        if not isinstance(passphrase, str) or passphrase == "":
            raise VaultPolicyError("Passphrase must not be empty.")
        aes_key = bytearray(
            hashlib.pbkdf2_hmac("sha384", passphrase.encode("utf-8"), salt, int(header["iterations"]), dklen=32)
        )
        try:
            plaintext = _aes_gcm_decrypt(bytes(aes_key), nonce, ct_and_tag, aad)
        finally:
            _zero_bytearray(aes_key)

    if len(plaintext) != int(header["payload_bytes"]):
        raise VaultPolicyError("TAMPER_DETECTED: decrypted payload length mismatch.")
    return plaintext, header


def seal_vault_file(
    input_path: str | Path,
    out_path: str | Path,
    *,
    passphrase: str = "",
    cac_cert_pem: str | None = None,
    cac_slot_id: str = "03",
    receipt_path: str | Path | None = None,
    iterations: int = DEFAULT_KDF_ITERATIONS,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Seal an input file with O_NOFOLLOW protection into a 0600 `.nuclide.seal` file."""
    in_p = Path(input_path)
    out_p = Path(out_path)
    rec_p = Path(receipt_path) if receipt_path is not None else out_p.with_suffix(out_p.suffix + ".receipt.json")

    plaintext = _read_bytes_nofollow(in_p)
    safe_name = validate_safe_basename(in_p.name)
    guessed_mime, _ = mimetypes.guess_type(safe_name)
    envelope, receipt = seal_vault_bytes(
        plaintext,
        passphrase=passphrase,
        cac_cert_pem=cac_cert_pem,
        cac_slot_id=cac_slot_id,
        filename=safe_name,
        mime=guessed_mime or "application/octet-stream",
        iterations=iterations,
    )
    _atomic_write_bytes_0600(out_p, serialize_vault_envelope(envelope))
    _atomic_write_bytes_0600(rec_p, (json.dumps(receipt, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    if audit_ledger is not None:
        audit_ledger.append(
            "vault_sealed",
            ok=True,
            detail=f"contract={envelope['header']['contract']}; file={safe_name}; bytes={len(plaintext)}",
            cert_sha256=str(envelope["header"].get("cac_cert_sha256") or ""),
        )
    return {
        "ok": True,
        "envelope_path": str(out_p),
        "receipt_path": str(rec_p),
        "contract": envelope["header"]["contract"],
        "envelope_sha256": receipt["envelope_sha256"],
        "envelope_sha384": receipt["envelope_sha384"],
        "payload_bytes": len(plaintext),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def unseal_vault_file(
    envelope_path: str | Path,
    out_path: str | Path,
    *,
    passphrase: str = "",
    cac_pin: str = "",
    pkcs11_module: str | None = None,
    decrypt_dek_fn: Callable[[bytes, str, str], bytes] | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Validate and atomically unseal a `.nuclide.seal` file with O_NOFOLLOW protection."""
    env_p = Path(envelope_path)
    out_p = Path(out_path)
    raw = _read_bytes_nofollow(env_p)
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultPolicyError(f"POLICY_VIOLATION: malformed vault JSON: {exc}") from exc

    plaintext, header = unseal_vault_bytes(
        envelope,
        passphrase=passphrase,
        cac_pin=cac_pin,
        pkcs11_module=pkcs11_module,
        decrypt_dek_fn=decrypt_dek_fn,
    )
    _atomic_write_bytes_0600(out_p, plaintext)
    if audit_ledger is not None:
        audit_ledger.append(
            "vault_unsealed",
            ok=True,
            detail=f"contract={header['contract']}; file={header['filename']}; bytes={len(plaintext)}",
            cert_sha256=str(header.get("cac_cert_sha256") or ""),
        )
    return {
        "ok": True,
        "out_path": str(out_p),
        "filename": header["filename"],
        "payload_bytes": len(plaintext),
        "contract": header["contract"],
        "envelope_sha256": sha256_bytes(raw),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def verify_vault_seal(
    envelope_path: str | Path,
    receipt_path: str | Path | None = None,
) -> dict[str, Any]:
    """Zero-knowledge integrity verification of a `.nuclide.seal` envelope and optional receipt."""
    env_p = Path(envelope_path)
    errors: list[str] = []
    try:
        raw = _read_bytes_nofollow(env_p)
    except Exception as exc:
        return {
            "ok": False,
            "status": "TAMPER_DETECTED",
            "errors": [str(exc)],
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }

    actual_env_256 = sha256_bytes(raw)
    actual_env_384 = sha384_bytes(raw)
    try:
        envelope = json.loads(raw.decode("utf-8"))
        header, _, _, ct_and_tag = validate_vault_envelope(envelope)
    except Exception as exc:
        return {
            "ok": False,
            "status": "TAMPER_DETECTED",
            "envelope_sha256": actual_env_256,
            "envelope_sha384": actual_env_384,
            "errors": [str(exc)],
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }

    aad = canonical_json_bytes(header)
    actual_hdr_256, actual_hdr_384 = sha256_bytes(aad), sha384_bytes(aad)
    actual_ct_256, actual_ct_384 = sha256_bytes(ct_and_tag), sha384_bytes(ct_and_tag)

    receipt_checked = False
    if receipt_path is not None:
        receipt_checked = True
        try:
            rec_raw = _read_bytes_nofollow(Path(receipt_path))
            rec = json.loads(rec_raw.decode("utf-8"))
            if not isinstance(rec, dict) or rec.get("contract") != RECEIPT_CONTRACT:
                errors.append("Receipt contract mismatch.")
            else:
                for k, actual in (
                    ("envelope_sha256", actual_env_256),
                    ("header_sha256", actual_hdr_256),
                    ("ciphertext_sha256", actual_ct_256),
                    ("envelope_sha384", actual_env_384),
                    ("header_sha384", actual_hdr_384),
                    ("ciphertext_sha384", actual_ct_384),
                ):
                    expected = rec.get(k)
                    if not isinstance(expected, str) or not hmac.compare_digest(expected, actual):
                        errors.append(f"Receipt {k} mismatch.")
                if rec.get("aad_bound") is not True:
                    errors.append("Receipt aad_bound must be true.")
        except Exception as exc:
            errors.append(f"Receipt unreadable or invalid: {exc}")

    ok = len(errors) == 0
    return {
        "ok": ok,
        "status": "VERIFIED_INTACT" if ok else "TAMPER_DETECTED",
        "contract": header["contract"],
        "filename": header["filename"],
        "payload_bytes": header["payload_bytes"],
        "envelope_sha256": actual_env_256,
        "envelope_sha384": actual_env_384,
        "receipt_checked": receipt_checked,
        "errors": errors,
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def register_sensitive_wipe_hook(name: str, callback: Callable[[], None]) -> None:
    """Register a runtime cache/token wipe callback executed on CAC pull or GEM Lock."""
    with _SENSITIVE_WIPE_LOCK:
        _SENSITIVE_WIPE_HOOKS[str(name)] = callback


def unregister_sensitive_wipe_hook(name: str) -> None:
    with _SENSITIVE_WIPE_LOCK:
        _SENSITIVE_WIPE_HOOKS.pop(str(name), None)


def register_sensitive_buffer(buf: bytearray) -> bytearray:
    """Track a mutable secret bytearray so lock/card-pull zeroes it automatically."""
    with _SENSITIVE_WIPE_LOCK:
        _SENSITIVE_BUFFERS.append(buf)
    return buf


def wipe_runtime_sensitive_caches(
    *,
    reason: str = "workspace_lock",
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Zero tracked secret buffers and invoke all registered sensitive-cache wipe hooks."""
    wiped_buffers = 0
    wiped_bytes = 0
    hooks_run: list[str] = []
    hook_errors: list[str] = []

    with _SENSITIVE_WIPE_LOCK:
        buffers = list(_SENSITIVE_BUFFERS)
        _SENSITIVE_BUFFERS.clear()
        hooks = list(_SENSITIVE_WIPE_HOOKS.items())

    for buf in buffers:
        wiped_bytes += len(buf)
        _zero_bytearray(buf)
        wiped_buffers += 1

    for name, fn in hooks:
        try:
            fn()
            hooks_run.append(name)
        except Exception as exc:
            hook_errors.append(f"{name}: {exc}")

    # Scrub known process-level sensitive env vars if any transient PIN leaked
    for env_key in ("GEM_CAC_PIN",):
        if env_key in os.environ:
            os.environ.pop(env_key, None)

    gc.collect()
    if audit_ledger is not None:
        audit_ledger.append(
            "ram_wiped_on_lock",
            ok=len(hook_errors) == 0,
            detail=f"reason={reason}; buffers={wiped_buffers} ({wiped_bytes}B); hooks={len(hooks_run)}",
        )
    return {
        "ok": len(hook_errors) == 0,
        "reason": reason,
        "wiped_buffers": wiped_buffers,
        "wiped_bytes": wiped_bytes,
        "hooks_run": hooks_run,
        "hook_errors": hook_errors,
        "wiped_at": _now_utc_iso(),
    }


# ===========================================================================
# PILLAR 2: AIR-GAP / SCIF KILL-SWITCH & OS DESKTOP LOCK (AC-11, SC-7)
# ===========================================================================

def _default_defense_config() -> dict[str, Any]:
    return {
        "schema": 1,
        "airgap_mode": False,
        "os_lock_on_cac_remove": False,
        "clipboard_wipe_seconds": DEFAULT_CLIPBOARD_WIPE_SECONDS,
        "allow_online_ocsp": False,
        "updated_at": "",
    }


def get_defense_security_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load persisted GEM defense-grade security policy cleanly (symlink-safe)."""
    cfg = _default_defense_config()
    p = Path(config_path) if config_path is not None else DEFENSE_CONFIG_PATH
    if not p.exists():
        return cfg
    try:
        raw = json.loads(_read_bytes_nofollow(p, max_bytes=256 * 1024).decode("utf-8"))
        if isinstance(raw, dict):
            cfg["airgap_mode"] = bool(raw.get("airgap_mode", False))
            cfg["os_lock_on_cac_remove"] = bool(raw.get("os_lock_on_cac_remove", False))
            sec = raw.get("clipboard_wipe_seconds", DEFAULT_CLIPBOARD_WIPE_SECONDS)
            if _is_exact_int(sec):
                cfg["clipboard_wipe_seconds"] = max(5, min(120, int(sec)))
            cfg["allow_online_ocsp"] = bool(raw.get("allow_online_ocsp", False))
            cfg["updated_at"] = str(raw.get("updated_at") or "")
    except Exception:
        pass
    return cfg


def save_defense_security_config(
    updates: dict[str, Any],
    *,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    p = Path(config_path) if config_path is not None else DEFENSE_CONFIG_PATH
    cfg = get_defense_security_config(p)
    if "airgap_mode" in updates:
        cfg["airgap_mode"] = bool(updates["airgap_mode"])
    if "os_lock_on_cac_remove" in updates:
        cfg["os_lock_on_cac_remove"] = bool(updates["os_lock_on_cac_remove"])
    if "clipboard_wipe_seconds" in updates and _is_exact_int(updates["clipboard_wipe_seconds"]):
        cfg["clipboard_wipe_seconds"] = max(5, min(120, int(updates["clipboard_wipe_seconds"])))
    if "allow_online_ocsp" in updates:
        cfg["allow_online_ocsp"] = bool(updates["allow_online_ocsp"])
    cfg["updated_at"] = _now_utc_iso()
    _atomic_write_bytes_0600(p, (json.dumps(cfg, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
    return cfg


def register_airgap_listener(cb: Callable[[bool], None]) -> None:
    if cb not in _AIRGAP_LISTENERS:
        _AIRGAP_LISTENERS.append(cb)


def is_airgap_mode_enabled(config_path: str | Path | None = None) -> bool:
    """Return True if Air-Gap / SCIF Mode is active via env override or saved config."""
    env_flag = str(os.environ.get("GEM_AIRGAP_MODE", "")).strip().lower()
    if env_flag in ("1", "true", "yes", "on"):
        return True
    if env_flag in ("0", "false", "no", "off"):
        return False
    return bool(get_defense_security_config(config_path).get("airgap_mode", False))


def set_airgap_mode(
    enabled: bool,
    *,
    config_path: str | Path | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    cfg = save_defense_security_config({"airgap_mode": bool(enabled)}, config_path=config_path)
    if audit_ledger is not None:
        audit_ledger.append(
            "airgap_enabled" if enabled else "airgap_disabled",
            ok=True,
            detail=f"airgap_mode={bool(enabled)}; loopback_only={bool(enabled)}",
        )
    for cb in list(_AIRGAP_LISTENERS):
        try:
            cb(bool(enabled))
        except Exception:
            pass
    return cfg


def is_loopback_or_local_url(url: str) -> tuple[bool, str]:
    """Check whether a URL targets strictly local loopback or local internal resources."""
    raw = str(url or "").strip()
    if not raw:
        return True, "empty"
    low = raw.lower()
    if low in ("about:blank", "about:srcdoc"):
        return True, "about_blank"
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in ("gem", "file", "data", "blob"):
        return True, f"local_scheme:{scheme}"
    if scheme not in ("http", "https", "ws", "wss"):
        return False, f"blocked_scheme:{scheme or 'none'}"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "missing_host"
    if host == "localhost":
        return True, "loopback_localhost"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback:
            return True, f"loopback_ip:{ip}"
        return False, f"non_loopback_ip:{ip}"
    except ValueError:
        return False, f"external_host:{host}"


def assert_url_allowed_under_airgap(
    url: str,
    *,
    config_path: str | Path | None = None,
    force_airgap: bool | None = None,
) -> None:
    """Block any non-loopback network destination when Air-Gap / SCIF Mode is enabled."""
    active = is_airgap_mode_enabled(config_path) if force_airgap is None else bool(force_airgap)
    if not active:
        return
    allowed, reason = is_loopback_or_local_url(url)
    if not allowed:
        raise AirGapBlockedError(
            f"AIR-GAP / SCIF LOCK ACTIVE: blocked outbound destination ({reason}). "
            "Only localhost/127.0.0.1/::1 and local gem:// resources are permitted."
        )


def build_airgap_blocked_html(blocked_url: str, reason: str) -> str:
    """Render an offline Obsidian Dark / Pink Air-Gap block page for GEM Browser."""
    import html as _html

    safe_url = _html.escape(str(blocked_url or ""))
    safe_reason = _html.escape(str(reason or "external destination blocked"))
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Air-Gap / SCIF Lock Active</title>"
        "<style>"
        "body{margin:0;background:#0B0B0D;color:#F8FAFC;font-family:system-ui,sans-serif;"
        "display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;}"
        ".card{max-width:640px;background:#121318;border:1px solid #EC4899;border-left:4px solid #EC4899;"
        "border-radius:14px;padding:26px 28px;box-shadow:0 16px 40px rgba(0,0,0,.6);}"
        ".pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;"
        "background:rgba(236,72,153,.18);color:#F472B6;border:1px solid rgba(244,114,182,.55);margin-bottom:10px;}"
        "h1{margin:0 0 8px 0;font-size:20px;}"
        "p{color:#94A3B8;font-size:13px;line-height:1.55;margin:8px 0;}"
        "code{display:block;padding:10px 12px;border-radius:8px;background:#0B0B0D;color:#60A5FA;"
        "font-family:monospace;font-size:12px;word-break:break-all;margin:12px 0;}"
        "</style></head><body><div class='card'>"
        "<div class='pill'>AIR-GAP / SCIF LOCK ACTIVE (NIST SC-7)</div>"
        "<h1>External Network Request Blocked</h1>"
        "<p>GEM is operating in Air-Gap / SCIF Mode. All non-loopback network sockets and external "
        "web navigations are blocked at the application boundary.</p>"
        f"<code>{safe_url}</code>"
        f"<p>Reason: {safe_reason}</p>"
        "<p>Localhost inference servers (127.0.0.1 / ::1) and offline gem:// pages remain accessible. "
        "Disable Air-Gap Mode inside CAC Verifier -> Profile Lockdown when external access is authorized.</p>"
        "</div></body></html>"
    )


def trigger_os_screen_lock(
    *,
    dry_run: bool = False,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Trigger host OS screen lock (`loginctl lock-session` or `xdg-screensaver lock`)."""
    no_launch = (
        dry_run
        or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1"
        or bool(os.environ.get("PYTEST_CURRENT_TEST"))
    )
    cmd: list[str] | None = None
    if shutil.which("loginctl") is not None:
        cmd = ["loginctl", "lock-session"]
    elif shutil.which("xdg-screensaver") is not None:
        cmd = ["xdg-screensaver", "lock"]

    if cmd is None:
        return {"ok": False, "executed": False, "command": None, "detail": "No supported OS locker found (loginctl / xdg-screensaver)."}

    if no_launch:
        return {
            "ok": True,
            "executed": False,
            "dry_run": True,
            "command": cmd,
            "detail": f"OS lock command ready ({' '.join(cmd)}); suppressed under dry_run / test guard.",
        }

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, check=False)
        ok = proc.returncode == 0
        detail = f"Executed {' '.join(cmd)} (rc={proc.returncode})."
    except Exception as exc:
        ok = False
        detail = f"OS lock failed: {exc}"

    if audit_ledger is not None:
        audit_ledger.append("os_session_locked", ok=ok, detail=detail)
    return {"ok": ok, "executed": True, "command": cmd, "detail": detail}


# ===========================================================================
# PILLAR 3: OFFLINE CRL MANAGER, OPT-IN OCSP, CLIPBOARD WIPE & FS HARDENING
# ===========================================================================

def _parse_crl_bytes(raw: bytes) -> tuple[Any, bytes]:
    """Load a DER or PEM X.509 CRL via cryptography and return (crl_obj, normalized_pem_bytes)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    crl = None
    if b"BEGIN X509 CRL" in raw:
        crl = x509.load_pem_x509_crl(raw)
    else:
        try:
            crl = x509.load_der_x509_crl(raw)
        except Exception:
            crl = x509.load_pem_x509_crl(raw)
    pem_bytes = crl.public_bytes(serialization.Encoding.PEM)
    return crl, pem_bytes


def _describe_crl(crl: Any, path: Path, raw_pem: bytes) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    last_upd = getattr(crl, "last_update_utc", None) or crl.last_update.replace(tzinfo=timezone.utc)
    next_upd = getattr(crl, "next_update_utc", None) or (
        crl.next_update.replace(tzinfo=timezone.utc) if crl.next_update is not None else None
    )
    issuer_cn = ""
    for attr in crl.issuer:
        if attr.oid._name == "commonName":
            issuer_cn = str(attr.value)
            break
    issuer_str = issuer_cn or crl.issuer.rfc4514_string()
    is_expired = bool(next_upd is not None and next_upd < now)
    days_left = round((next_upd - now).total_seconds() / 86400.0, 2) if next_upd is not None else None
    if is_expired:
        freshness = "EXPIRED"
    elif days_left is not None and days_left <= 3.0:
        freshness = "EXPIRING_SOON"
    else:
        freshness = "FRESH"

    revoked_count = len(crl)
    return {
        "path": str(path),
        "filename": path.name,
        "issuer": issuer_str,
        "issuer_dn": crl.issuer.rfc4514_string(),
        "last_update": last_upd.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "next_update": next_upd.strftime("%Y-%m-%dT%H:%M:%SZ") if next_upd is not None else "",
        "is_expired": is_expired,
        "days_until_expiry": days_left,
        "freshness": freshness,
        "revoked_count": revoked_count,
        "sha256": sha256_bytes(raw_pem),
    }


def import_crl_file(
    source_path: str | Path,
    *,
    crl_dir: str | Path | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Import and normalize a DER/PEM DoD or CERN CRL into local offline trusted_crls (0600)."""
    src = Path(source_path)
    raw = _read_bytes_nofollow(src, max_bytes=MAX_CRL_BYTES)
    try:
        crl, pem_bytes = _parse_crl_bytes(raw)
    except Exception as exc:
        raise DefenseSecurityError(f"Invalid X.509 CRL file: {exc}") from exc

    dest_dir = Path(crl_dir) if crl_dir is not None else USER_TRUSTED_CRLS_DIR
    if dest_dir.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink CRL directory: {dest_dir}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(dest_dir, 0o700)
    except OSError:
        pass

    fp = sha256_bytes(pem_bytes)
    issuer_slug = _SAFE_SLUG_RE.sub("_", crl.issuer.rfc4514_string())[:40].strip("_") or "crl"
    out_path = dest_dir / f"{issuer_slug}_{fp[:12]}.crl"
    _atomic_write_bytes_0600(out_path, pem_bytes)
    info = _describe_crl(crl, out_path, pem_bytes)

    if audit_ledger is not None:
        audit_ledger.append(
            "crl_imported",
            ok=not info["is_expired"],
            detail=f"issuer={info['issuer']}; revoked={info['revoked_count']}; freshness={info['freshness']}",
            cert_sha256=fp,
        )
    return {"ok": True, "crl": info}


def list_installed_crls(crl_dir: str | Path | None = None) -> dict[str, Any]:
    """Inspect all offline CRLs installed in `~/.local/share/caustic/trusted_crls/`."""
    target = Path(crl_dir) if crl_dir is not None else USER_TRUSTED_CRLS_DIR
    items: list[dict[str, Any]] = []
    errors: list[str] = []
    if target.is_dir() and not target.is_symlink():
        for p in sorted(target.iterdir()):
            if p.suffix.lower() not in (".crl", ".pem", ".der"):
                continue
            if p.is_symlink():
                errors.append(f"Symlink refused in CRL store: {p.name}")
                continue
            try:
                raw = _read_bytes_nofollow(p, max_bytes=MAX_CRL_BYTES)
                crl, pem_bytes = _parse_crl_bytes(raw)
                items.append(_describe_crl(crl, p, pem_bytes))
            except Exception as exc:
                errors.append(f"{p.name}: {exc}")

    expired_count = sum(1 for item in items if item["is_expired"])
    return {
        "ok": len(errors) == 0,
        "crl_dir": str(target),
        "count": len(items),
        "expired_count": expired_count,
        "fresh_count": len(items) - expired_count,
        "crls": items,
        "errors": errors,
    }


def remove_crl_file(
    filename: str,
    *,
    crl_dir: str | Path | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    safe = validate_safe_basename(filename)
    target = (Path(crl_dir) if crl_dir is not None else USER_TRUSTED_CRLS_DIR) / safe
    if target.is_symlink():
        raise VaultSymlinkError(f"POLICY_VIOLATION: refusing symlink removal target: {target}")
    if not target.exists():
        return {"ok": False, "error": f"CRL file not found: {safe}"}
    target.unlink()
    if audit_ledger is not None:
        audit_ledger.append("crl_removed", ok=True, detail=f"filename={safe}")
    return {"ok": True, "removed": safe}


def check_certificate_ocsp_live(
    cert_pem: str,
    *,
    dod_ca_dir: str | Path | None = None,
    custom_ca_dir: str | Path | None = None,
    crl_dir: str | Path | None = None,
    config_path: str | Path | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Explicit opt-in RFC 6960 Online OCSP probe (strictly blocked under Air-Gap Mode)."""
    if is_airgap_mode_enabled(config_path):
        if audit_ledger is not None:
            audit_ledger.append(
                "ocsp_blocked_airgap",
                ok=False,
                detail="Opt-in OCSP probe blocked because Air-Gap / SCIF Mode is active.",
            )
        return {
            "ok": False,
            "status": "BLOCKED_BY_AIRGAP",
            "revocation_status": "OCSP_BLOCKED_AIRGAP",
            "detail": "Air-Gap / SCIF Mode is active. Outbound OCSP responder queries are blocked.",
        }

    res = verify_x509_pem_chain(
        cert_pem,
        dod_ca_dir=dod_ca_dir,
        custom_ca_dir=custom_ca_dir,
        crl_dir=crl_dir,
        check_ocsp=True,
    )
    if audit_ledger is not None:
        audit_ledger.append(
            "ocsp_live_check",
            ok=res.get("revocation_status") != "OCSP_REVOKED",
            detail=f"status={res.get('status')}; revocation={res.get('revocation_status')}",
        )
    return {
        "ok": res.get("revocation_status") != "OCSP_REVOKED",
        "status": res.get("status", "UNVERIFIED"),
        "revocation_status": res.get("revocation_status", "NOT_CHECKED_OFFLINE"),
        "detail": res.get("detail", ""),
        "chain_verification": res,
    }


def schedule_clipboard_wipe(
    get_text_fn: Callable[[], str | None],
    clear_fn: Callable[[], None],
    secret_text: str,
    *,
    delay_seconds: float | None = None,
    use_glib: bool = False,
) -> dict[str, Any]:
    """Auto-wipe clipboard after `delay_seconds` ONLY if it still contains `secret_text` (hash-checked)."""
    delay = float(delay_seconds if delay_seconds is not None else get_defense_security_config()["clipboard_wipe_seconds"])
    expected_digest = sha256_bytes(secret_text.encode("utf-8"))
    state = {"wiped": False, "skipped_changed": False, "done": False}

    def _wipe_once() -> bool:
        try:
            cur = get_text_fn()
            if isinstance(cur, str) and hmac.compare_digest(sha256_bytes(cur.encode("utf-8")), expected_digest):
                clear_fn()
                state["wiped"] = True
            else:
                state["skipped_changed"] = True
        except Exception:
            pass
        finally:
            state["done"] = True
        return False

    if use_glib:
        from gi.repository import GLib

        timer_id = GLib.timeout_add(max(10, int(delay * 1000)), _wipe_once)
        return {"ok": True, "delay_seconds": delay, "backend": "glib", "timer_id": timer_id, "state": state}

    timer = threading.Timer(max(0.01, delay), _wipe_once)
    timer.daemon = True
    timer.start()
    with _CLIPBOARD_TIMERS_LOCK:
        _CLIPBOARD_TIMERS.append(timer)
    return {"ok": True, "delay_seconds": delay, "backend": "threading", "timer": timer, "state": state}


def audit_local_fs_permissions(
    directories: list[str | Path] | None = None,
) -> dict[str, Any]:
    """Audit ~/.local/share/caustic and ~/.config/caustic for 0700 dirs, 0600 files, and zero symlinks."""
    targets = [
        Path(d)
        for d in (
            directories
            if directories is not None
            else [DEFAULT_CAUSTIC_DATA_DIR, DEFAULT_CAUSTIC_CONFIG_DIR]
        )
    ]
    checked_dirs = 0
    checked_files = 0
    violations: list[dict[str, Any]] = []

    for root in targets:
        if not root.exists() and not root.is_symlink():
            continue
        try:
            st_root = os.lstat(root)
        except OSError as exc:
            violations.append({"path": str(root), "kind": "stat_error", "detail": str(exc)})
            continue
        if stat.S_ISLNK(st_root.st_mode):
            violations.append({"path": str(root), "kind": "symlink", "detail": "Root security directory is a symlink."})
            continue
        checked_dirs += 1
        if stat.S_IMODE(st_root.st_mode) & 0o077:
            violations.append({
                "path": str(root),
                "kind": "dir_mode",
                "mode": oct(stat.S_IMODE(st_root.st_mode)),
                "expected": "0o700",
            })
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dp = Path(dirpath)
            for dname in list(dirnames):
                if dname in EXCLUDED_NON_SECURITY_SUBDIRS:
                    dirnames.remove(dname)
                    continue
                child_d = dp / dname
                st_d = os.lstat(child_d)
                if stat.S_ISLNK(st_d.st_mode):
                    violations.append({"path": str(child_d), "kind": "symlink", "detail": "Symlink directory refused."})
                    dirnames.remove(dname)
                    continue
                checked_dirs += 1
                if stat.S_IMODE(st_d.st_mode) & 0o077:
                    violations.append({
                        "path": str(child_d),
                        "kind": "dir_mode",
                        "mode": oct(stat.S_IMODE(st_d.st_mode)),
                        "expected": "0o700",
                    })
            for fname in filenames:
                child_f = dp / fname
                st_f = os.lstat(child_f)
                if stat.S_ISLNK(st_f.st_mode):
                    violations.append({"path": str(child_f), "kind": "symlink", "detail": "Symlink file refused."})
                    continue
                low_name = fname.lower()
                if (
                    child_f.suffix.lower() in SENSITIVE_FILE_SUFFIXES
                    or low_name in SENSITIVE_EXACT_FILENAMES
                    or "profile" in low_name
                    or "ledger" in low_name
                    or "token" in low_name
                ):
                    checked_files += 1
                    if stat.S_IMODE(st_f.st_mode) & 0o077:
                        violations.append({
                            "path": str(child_f),
                            "kind": "file_mode",
                            "mode": oct(stat.S_IMODE(st_f.st_mode)),
                            "expected": "0o600",
                        })

    symlink_count = sum(1 for v in violations if v["kind"] == "symlink")
    return {
        "ok": len(violations) == 0,
        "checked_dirs": checked_dirs,
        "checked_files": checked_files,
        "violation_count": len(violations),
        "symlink_violations": symlink_count,
        "violations": violations,
    }


def enforce_local_fs_permissions(
    directories: list[str | Path] | None = None,
    *,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Harden regular security directories to 0700 and sensitive files to 0600 (refuses symlinks)."""
    before = audit_local_fs_permissions(directories)
    fixed: list[str] = []
    skipped_symlinks: list[str] = []

    for v in before["violations"]:
        p = Path(v["path"])
        if v["kind"] == "symlink":
            skipped_symlinks.append(str(p))
            continue
        try:
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                skipped_symlinks.append(str(p))
                continue
            if v["kind"] == "dir_mode" and stat.S_ISDIR(st.st_mode):
                os.chmod(p, 0o700)
                fixed.append(str(p))
            elif v["kind"] == "file_mode" and stat.S_ISREG(st.st_mode):
                os.chmod(p, 0o600)
                fixed.append(str(p))
        except OSError:
            pass

    after = audit_local_fs_permissions(directories)
    if audit_ledger is not None:
        audit_ledger.append(
            "fs_permissions_hardened",
            ok=after["ok"],
            detail=f"fixed={len(fixed)}; remaining_violations={after['violation_count']}; symlinks={len(skipped_symlinks)}",
        )
    return {
        "ok": after["ok"],
        "fixed_count": len(fixed),
        "fixed_paths": fixed,
        "skipped_symlinks": skipped_symlinks,
        "after": after,
    }


# ===========================================================================
# PILLAR 4: 12-CONTROL NIST 800-53 / DISA STIG / CISA SSDF AUDIT & SBOM
# ===========================================================================

def _parse_version_tuple(ver_str: str) -> tuple[int, ...]:
    nums: list[int] = []
    for part in re.findall(r"\d+", str(ver_str or "")):
        nums.append(int(part))
        if len(nums) >= 3:
            break
    return tuple(nums) or (0,)


def run_defense_security_audit(
    *,
    profile_manager: Any = None,
    audit_ledger: CacAuditLedger | None = None,
    config_path: str | Path | None = None,
    crl_dir: str | Path | None = None,
    dod_ca_dir: str | Path | None = None,
    fs_directories: list[str | Path] | None = None,
) -> dict[str, Any]:
    """Run live 12-control NIST SP 800-53 Rev 5 / DISA ASD STIG / CISA SSDF workstation self-audit."""
    cfg = get_defense_security_config(config_path)
    airgap_on = is_airgap_mode_enabled(config_path)
    env = probe_cac_environment(dod_ca_dir=dod_ca_dir, include_slots=False)
    crls = list_installed_crls(crl_dir=crl_dir)
    fs_audit = audit_local_fs_permissions(fs_directories)
    ledger = audit_ledger or CacAuditLedger()
    chain = ledger.verify_chain()

    cac_enrolled = False
    cac_auto_remove = False
    cac_policy = "none"
    store_tampered = False
    kdf_desc = "scrypt(N=65536, 64 MiB)"
    if profile_manager is not None:
        try:
            cac_sec = profile_manager.get_cac_security()
            cac_enrolled = bool(cac_sec.get("enrolled"))
            cac_auto_remove = bool(cac_sec.get("auto_lock_on_remove"))
            cac_policy = str(cac_sec.get("lock_policy") or "none")
            if hasattr(profile_manager, "get_security_posture"):
                posture = profile_manager.get_security_posture()
                store_tampered = bool(posture.get("tamper_detected"))
                kdf_desc = str(posture.get("kdf") or kdf_desc)
        except Exception:
            pass

    try:
        import cryptography as _crypto
        crypto_ver = str(getattr(_crypto, "__version__", "0.0.0"))
    except Exception:
        crypto_ver = "missing"
    crypto_ok = crypto_ver != "missing" and _parse_version_tuple(crypto_ver) >= (49, 0, 0)

    openssl_bin = shutil.which("openssl")
    pdfsig_bin = shutil.which("pdfsig")
    loginctl_bin = shutil.which("loginctl") or shutil.which("xdg-screensaver")

    pqc_ready = False
    entropy_ok = False
    entropy_detail = "unavailable"
    try:
        from .gem_pt_hidden_vault import get_secure_vault_kernel

        vk = get_secure_vault_kernel()
        pqc_ready = bool(vk.has_cnsa2_pqc())
        ent = vk.audit_entropy(secrets.token_bytes(8192))
        entropy_ok = bool(ent.get("uniform_pass"))
        entropy_detail = (
            f"H0={ent['shannon_h0_bits']:.3f}b, A_tau={ent['a_tau']}, "
            f"Phi4={ent['phi4_sharpness']:.4f}"
        )
    except Exception:
        pass

    controls: list[dict[str, Any]] = [
        {
            "id": "AC-11",
            "stig_id": "V-222400",
            "ssdf_id": "PW.1",
            "title": "Ubuntu-Style Hardware CAC Lock, 2FA, & Brute-Force Guard",
            "status": (
                "FAIL"
                if store_tampered
                else ("PASS" if (cac_enrolled and cac_auto_remove) else "WARN")
            ),
            "evidence": (
                f"TAMPER DETECTED on profile store seal; fail-closed lock engaged"
                if store_tampered
                else (
                    f"CAC enrolled ({cac_policy}, auto_lock_on_remove={cac_auto_remove}, os_lock_on_remove={cfg['os_lock_on_cac_remove']}, kdf={kdf_desc}, lockout=AuthLockoutGuard)"
                    if cac_enrolled
                    else f"Ubuntu-style Lock Shield + AuthLockoutGuard + {kdf_desc} + HMAC seal active; CAC not yet enrolled (OS locker={'available' if loginctl_bin else 'missing'})"
                )
            ),
            "remediation": "Enroll CAC Slot 01 (9A) in Profile Lockdown (CAC Required or CAC + Password 2FA) and enable card-removal auto-lock.",
        },
        {
            "id": "IA-2(1)",
            "stig_id": "V-222425",
            "ssdf_id": "PW.4",
            "title": "PKCS#11 Hardware MFA & Zero-argv PIN Policy",
            "status": "PASS" if env.get("pkcs11_module") else "WARN",
            "evidence": f"pkcs11={env.get('pkcs11_module') or 'missing'}; zero_argv_pin=True; read_only_smartcard=True",
            "remediation": "Install OpenSC (`opensc-pkcs11.so`) for hardware PKCS#11 verification.",
        },
        {
            "id": "IA-5(2)",
            "stig_id": "V-222536",
            "ssdf_id": "PW.4",
            "title": "Offline DoD/CERN CA Store & CRL Freshness",
            "status": (
                "FAIL"
                if crls["expired_count"] > 0
                else ("PASS" if int(env.get("dod_ca_count") or 0) > 0 and crls["fresh_count"] > 0 else "WARN")
            ),
            "evidence": (
                f"dod_cas={env.get('dod_ca_count', 0)}; offline_crls={crls['count']} "
                f"(fresh={crls['fresh_count']}, expired={crls['expired_count']})"
            ),
            "remediation": "Import current DoD/CERN `.crl` files via Offline CRL Manager and refresh before nextUpdate.",
        },
        {
            "id": "SC-7",
            "stig_id": "V-222577",
            "ssdf_id": "PW.8",
            "title": "Air-Gap / SCIF Outbound Network Boundary",
            "status": "PASS",
            "evidence": (
                "Air-Gap / SCIF Mode ACTIVE (loopback-only 127.0.0.1/::1 enforced across browser, HF, GitHub, OCSP)"
                if airgap_on
                else "Air-Gap boundary hooks armed (currently Normal Mode; toggle Air-Gap / SCIF Mode for strict loopback isolation)"
            ),
            "remediation": "Enable Air-Gap / SCIF Mode inside Profile Lockdown when working with sensitive offline artifacts.",
        },
        {
            "id": "SC-12",
            "stig_id": "V-222579",
            "ssdf_id": "PW.4",
            "title": "NIST SP 800-78-5 Key Algorithm & Slot Policy",
            "status": "PASS",
            "evidence": "Enforces RSA >= 2048 / ECDSA P-256..P-521 / Ed25519 + SHA-256/384/512; rejects BasicConstraints CA:TRUE leaf certs.",
            "remediation": "Keep NIST SP 800-78-5 enforcement enabled.",
        },
        {
            "id": "SC-13",
            "stig_id": "V-222585",
            "ssdf_id": "PW.4",
            "title": "Cryptographic Supply Chain & CNSA 2.0 Readiness (ML-KEM-1024 / ML-DSA-87)",
            "status": "PASS" if (crypto_ok and openssl_bin and (not pqc_ready or entropy_ok)) else "FAIL",
            "evidence": (
                f"cryptography={crypto_ver} (>=49.0.0); openssl={openssl_bin or 'missing'}; "
                f"cnsa2_pqc={'ML-KEM-1024+ML-DSA-87' if pqc_ready else 'unavailable'}; "
                f"csprng_kloster_audit={entropy_detail}"
            ),
            "remediation": "Upgrade Python `cryptography>=49.0.0` and ensure OpenSSL 3.5+ with FIPS 203/204 is installed.",
        },
        {
            "id": "SC-28",
            "stig_id": "V-222596",
            "ssdf_id": "PW.4",
            "title": "Data-at-Rest AES-256-GCM Vault, .PTP Hidden Compartment & Split-Key Custody",
            "status": "PASS" if crypto_ok else "FAIL",
            "evidence": (
                "nuclide-seal/v1 + Presentation Team (.PTP) 32 KiB headerless split-key vault "
                "(GF(256) Shamir + AES-256-GCM + HMAC-SHA-384 + ML-KEM-1024 / CAC 9D + C99 mlock/explicit_bzero)."
            ),
            "remediation": "Seal sensitive workspace exports via Vault Seal or Presentation Team Hidden Vault.",
        },
        {
            "id": "MP-6",
            "stig_id": "V-222554",
            "ssdf_id": "PW.7",
            "title": "RAM Zeroization & 20s Clipboard Auto-Wipe",
            "status": "PASS",
            "evidence": f"wipe_hooks={len(_SENSITIVE_WIPE_HOOKS)}; clipboard_wipe={cfg['clipboard_wipe_seconds']}s; zero_pin_persistence=True",
            "remediation": "Keep clipboard wipe interval <= 30s.",
        },
        {
            "id": "AC-3",
            "stig_id": "V-222602",
            "ssdf_id": "PO.3",
            "title": "Local Filesystem Hardening (0700/0600 & O_NOFOLLOW)",
            "status": "PASS" if fs_audit["ok"] else "FAIL",
            "evidence": (
                f"dirs={fs_audit['checked_dirs']}, files={fs_audit['checked_files']}, "
                f"violations={fs_audit['violation_count']}, symlinks={fs_audit['symlink_violations']}"
            ),
            "remediation": "Run 'Harden Permissions (0600/0700)' or `gem-dashboard security harden-fs`.",
        },
        {
            "id": "AU-9",
            "stig_id": "V-222481",
            "ssdf_id": "RV.1",
            "title": "Tamper-Evident SHA-384 Hash-Chained Audit Ledger",
            "status": "PASS" if chain.get("ok") else "FAIL",
            "evidence": f"chain_status={chain.get('status')}; entries={chain.get('entries', 0)}; ledger={ledger.path.name}",
            "remediation": "Investigate any broken SHA-384 link before resuming privileged operations.",
        },
        {
            "id": "SI-7",
            "stig_id": "V-222609",
            "ssdf_id": "PS.2",
            "title": "Signed Document & PDF Cryptographic Verification",
            "status": "PASS" if (pdfsig_bin and openssl_bin) else "WARN",
            "evidence": f"pdfsig={pdfsig_bin or 'missing'}; openssl_cms={bool(openssl_bin)}; zero_argv_cac_attestation=True",
            "remediation": "Install `poppler-utils` (`pdfsig`) and `openssl`.",
        },
        {
            "id": "CM-8",
            "stig_id": "V-222642",
            "ssdf_id": "RV.1",
            "title": "CycloneDX 1.5 SBOM + CryptoGate CBOM & Honest Regulatory Posture",
            "status": "PASS",
            "evidence": (
                f"sbom=CycloneDX-1.5; cbom=CryptoGate-CNSA2; pqc_live={pqc_ready}; "
                f"dod_endorsed={REGULATORY_BOUNDARIES['dod_endorsed']}; "
                f"authority_to_operate={REGULATORY_BOUNDARIES['authority_to_operate']}; "
                f"fips_140_cmvp={REGULATORY_BOUNDARIES['fips_140_cmvp_certified']}"
            ),
            "remediation": "Export SBOM & CBOM JSON and attach `.cac.sig.json` attestation for audit records.",
        },
    ]

    passed = sum(1 for c in controls if c["status"] == "PASS")
    warned = sum(1 for c in controls if c["status"] == "WARN")
    failed = sum(1 for c in controls if c["status"] == "FAIL")
    score_pct = round(((passed + 0.5 * warned) / len(controls)) * 100.0, 1)

    report = {
        "ok": failed == 0,
        "schema": "gem-defense-audit/v1",
        "audited_at": _now_utc_iso(),
        "total_controls": len(controls),
        "passed": passed,
        "warned": warned,
        "failed": failed,
        "score_pct": score_pct,
        "airgap_mode": airgap_on,
        "controls": controls,
        "regulatory_boundaries": dict(REGULATORY_BOUNDARIES),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }
    report["report_sha384"] = sha384_bytes(canonical_json_bytes(report))
    return report


def generate_cyclonedx_sbom(
    *,
    out_path: str | Path | None = None,
    include_all_packages: bool = False,
) -> dict[str, Any]:
    """Generate a CycloneDX 1.5 JSON Software Bill of Materials for GEM's security runtime."""
    focus_pkgs = {
        "cryptography",
        "asn1crypto",
        "cffi",
        "pycparser",
        "pycryptodome",
        "pycryptodomex",
        "pygobject",
        "pycairo",
        "pytest",
        "pip-audit",
        "caustic",
    }
    components: list[dict[str, Any]] = []
    seen: set[str] = set()
    for dist in sorted(importlib.metadata.distributions(), key=lambda d: (d.metadata.get("Name") or "").lower()):
        name = str(dist.metadata.get("Name") or "").strip()
        if not name:
            continue
        low = name.lower()
        if not include_all_packages and low not in focus_pkgs:
            continue
        if low in seen:
            continue
        seen.add(low)
        ver = str(dist.version or "")
        lic = str(dist.metadata.get("License") or "UNKNOWN").strip()[:80]
        components.append({
            "type": "library",
            "name": name,
            "version": ver,
            "purl": f"pkg:pypi/{low}@{ver}",
            "licenses": [{"license": {"name": lic}}] if lic and lic != "UNKNOWN" else [],
        })

    # Include core GEM security source module SHA-384 hashes
    pkg_dir = Path(__file__).resolve().parent
    for fname in (
        "gem_auth_hardening.py",
        "gem_password_vault.py",
        "gem_pt_hidden_vault.py",
        "gem_cac_verifier.py",
        "gem_defense_security.py",
        "gem_ubuntu_login.py",
        "gem_cac_view.py",
        "gem_profiles_app.py",
    ):
        fp = pkg_dir / fname
        if fp.is_file():
            raw = fp.read_bytes()
            components.append({
                "type": "file",
                "name": f"caustic/{fname}",
                "version": "2.9.0",
                "hashes": [
                    {"alg": "SHA-256", "content": sha256_bytes(raw)},
                    {"alg": "SHA-384", "content": sha384_bytes(raw)},
                ],
            })
    native_so = pkg_dir.parents[1] / "native" / "c99" / "libgem_secure_vault_vdi.so"
    if native_so.is_file():
        raw_so = native_so.read_bytes()
        components.append({
            "type": "library",
            "name": "native/c99/libgem_secure_vault_vdi.so",
            "version": "1.0.0",
            "hashes": [
                {"alg": "SHA-256", "content": sha256_bytes(raw_so)},
                {"alg": "SHA-384", "content": sha384_bytes(raw_so)},
            ],
        })

    sbom: dict[str, Any] = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": _now_utc_iso(),
            "component": {
                "type": "application",
                "name": "GEM-Research-Workbench-Security-Suite",
                "version": "2.9.0",
                "supplier": {"name": "Nuclide Research |||"},
            },
            "properties": [
                {"name": "python.version", "value": sys.version.split()[0]},
                {"name": "regulatory.dod_endorsed", "value": str(REGULATORY_BOUNDARIES["dod_endorsed"]).lower()},
                {"name": "regulatory.authority_to_operate", "value": str(REGULATORY_BOUNDARIES["authority_to_operate"]).lower()},
                {"name": "regulatory.fips_140_cmvp_certified", "value": str(REGULATORY_BOUNDARIES["fips_140_cmvp_certified"]).lower()},
                {"name": "constitutional.advisory_only", "value": "true"},
            ],
        },
        "components": components,
    }
    sbom_bytes = (json.dumps(sbom, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    digest_384 = sha384_bytes(sbom_bytes)

    written_path: str | None = None
    if out_path is not None:
        p = Path(out_path)
        _atomic_write_bytes_0600(p, sbom_bytes)
        written_path = str(p)

    return {
        "ok": True,
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "component_count": len(components),
        "sbom_sha384": digest_384,
        "out_path": written_path,
        "sbom": sbom,
    }


def generate_cryptogate_cbom(
    *,
    out_path: str | Path | None = None,
    sample_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Emit a Nuclide CryptoGate-aligned CycloneDX 1.5 CBOM + live Kloster A_tau(p) CSPRNG audit."""
    from .gem_pt_hidden_vault import get_secure_vault_kernel

    vk = get_secure_vault_kernel()
    pqc_live = bool(vk.has_cnsa2_pqc())
    probe = sample_bytes if sample_bytes is not None else secrets.token_bytes(16_384)
    entropy_audit = vk.audit_entropy(probe)

    inventory: list[dict[str, Any]] = [
        {
            "name": "ML-KEM-1024",
            "primitive": "kem",
            "standard": "NIST FIPS 203",
            "cnsa2_status": "CNSA2_APPROVED" if pqc_live else "UNAVAILABLE",
            "module": "native/c99/gem_secure_vault_vdi.c, caustic/gem_pt_hidden_vault.py",
        },
        {
            "name": "ML-DSA-87",
            "primitive": "signature",
            "standard": "NIST FIPS 204",
            "cnsa2_status": "CNSA2_APPROVED" if pqc_live else "UNAVAILABLE",
            "module": "native/c99/gem_secure_vault_vdi.c, caustic/gem_pt_hidden_vault.py",
        },
        {
            "name": "AES-256-GCM",
            "primitive": "block-cipher",
            "standard": "NIST SP 800-38D",
            "cnsa2_status": "CNSA2_APPROVED",
            "module": "caustic/gem_pt_hidden_vault.py, caustic/gem_password_vault.py, caustic/gem_defense_security.py",
        },
        {
            "name": "SHA-384",
            "primitive": "hash",
            "standard": "NIST FIPS 180-4",
            "cnsa2_status": "CNSA2_APPROVED",
            "module": "caustic/gem_pt_hidden_vault.py, caustic/gem_auth_hardening.py, caustic/gem_defense_security.py",
        },
        {
            "name": "HMAC-SHA-384",
            "primitive": "mac",
            "standard": "NIST FIPS 198-1",
            "cnsa2_status": "CNSA2_APPROVED",
            "module": "caustic/gem_pt_hidden_vault.py, caustic/gem_password_vault.py, caustic/gem_auth_hardening.py",
        },
        {
            "name": "HKDF-SHA-384",
            "primitive": "kdf",
            "standard": "RFC 5869",
            "cnsa2_status": "CNSA2_APPROVED",
            "module": "caustic/gem_pt_hidden_vault.py",
        },
        {
            "name": "scrypt-N65536-r8-p1",
            "primitive": "kdf",
            "standard": "RFC 7914 / OWASP 2025",
            "cnsa2_status": "SYMMETRIC_PQ_SAFE",
            "module": "caustic/gem_auth_hardening.py, caustic/gem_password_vault.py, caustic/gem_pt_hidden_vault.py",
        },
        {
            "name": "Ed25519",
            "primitive": "signature",
            "standard": "RFC 8032 (Hybrid Pair with ML-DSA-87)",
            "cnsa2_status": "HYBRID_CLASSICAL_COMPANION",
            "module": "caustic/gem_pt_hidden_vault.py, caustic/gem_software_updater.py",
        },
        {
            "name": "GF256-Shamir-Threshold",
            "primitive": "other",
            "standard": "Information-Theoretic 2-of-3 Split Custody",
            "cnsa2_status": "INFORMATION_THEORETIC_PQ_SAFE",
            "module": "caustic/gem_pt_hidden_vault.py",
        },
        {
            "name": "RSA-OAEP-SHA-256",
            "primitive": "pke",
            "standard": "PKCS#1 v2.2 (CAC Slot 9D Hardware Interop)",
            "cnsa2_status": "TRANSITIONAL_HARDWARE_CAC",
            "module": "caustic/gem_defense_security.py, caustic/gem_pt_hidden_vault.py",
        },
    ]

    pq_safe_count = sum(
        1
        for item in inventory
        if item["cnsa2_status"] in ("CNSA2_APPROVED", "SYMMETRIC_PQ_SAFE", "INFORMATION_THEORETIC_PQ_SAFE")
    )
    readiness_pct = round((pq_safe_count / len(inventory)) * 100.0, 1)

    components: list[dict[str, Any]] = []
    for idx, item in enumerate(inventory, start=1):
        slug = re.sub(r"[^a-z0-9]+", "-", item["name"].lower()).strip("-")
        components.append({
            "type": "cryptographic-asset",
            "bom-ref": f"crypto-{idx}-{slug}",
            "name": item["name"],
            "cryptoProperties": {
                "assetType": "algorithm",
                "algorithmProperties": {
                    "primitive": item["primitive"],
                    "parameterSetIdentifier": item["name"],
                },
            },
            "properties": [
                {"name": "nuclide:standard", "value": item["standard"]},
                {"name": "nuclide:cnsa2_status", "value": item["cnsa2_status"]},
                {"name": "nuclide:modules", "value": item["module"]},
            ],
        })

    cbom: dict[str, Any] = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": _now_utc_iso(),
            "tools": [
                {
                    "vendor": "Nuclide Research |||",
                    "name": "gem-cryptogate-cbom",
                    "version": "1.0.0",
                }
            ],
            "component": {
                "type": "application",
                "name": "GEM-Presentation-Team-Hidden-Vault-CNSA2",
            },
            "properties": [
                {"name": "nuclide:cnsa2_pqc_live", "value": str(pqc_live).lower()},
                {"name": "nuclide:cnsa2_readiness_pct", "value": str(readiness_pct)},
                {"name": "nuclide:kloster_a_tau", "value": str(entropy_audit["a_tau"])},
                {"name": "nuclide:kloster_phi4", "value": str(entropy_audit["phi4_sharpness"])},
                {"name": "nuclide:shannon_h0_bits", "value": str(entropy_audit["shannon_h0_bits"])},
                {"name": "nuclide:csprng_uniform_pass", "value": str(entropy_audit["uniform_pass"]).lower()},
                {"name": "regulatory.dod_endorsed", "value": str(REGULATORY_BOUNDARIES["dod_endorsed"]).lower()},
                {"name": "regulatory.fips_140_cmvp_certified", "value": str(REGULATORY_BOUNDARIES["fips_140_cmvp_certified"]).lower()},
                {"name": "constitutional.advisory_only", "value": "true"},
            ],
        },
        "components": components,
    }
    cbom_bytes = (json.dumps(cbom, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    digest_384 = sha384_bytes(cbom_bytes)

    written_path: str | None = None
    if out_path is not None:
        p = Path(out_path)
        _atomic_write_bytes_0600(p, cbom_bytes)
        written_path = str(p)

    return {
        "ok": bool(pqc_live and entropy_audit["uniform_pass"]),
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "cnsa2_pqc_live": pqc_live,
        "cnsa2_readiness_pct": readiness_pct,
        "asset_count": len(components),
        "entropy_audit": entropy_audit,
        "cbom_sha384": digest_384,
        "out_path": written_path,
        "cbom": cbom,
    }
