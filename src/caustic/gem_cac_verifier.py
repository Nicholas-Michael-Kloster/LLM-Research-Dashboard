"""CAC / PIV Smartcard Verifier, Hardware Profile Lock Engine, & Ablation PDF Signature Toolkit Bridge.

Provides read-only PKCS#11 / PC/SC smartcard discovery, two-axis offline X.509 DoD CA chain
verification, live hardware proof-of-possession challenge-response authentication (OpenSC PKCS#11),
Ablation-compatible adbe.pkcs7.detached PDF & LaTeX source signature verification/signing, single-use
scrypt emergency recovery codes, and a SHA-384 hash-chained local security audit ledger.

Security, Smartcard & Constitutional Guardrails:
  - NEVER writes to, initializes, formats, or flashes any physical smartcard or CAC.
  - NEVER stores or caches any smartcard PIN on disk, in logs, or in process argv (`ps`).
    PINs are passed exclusively via an isolated child process env var (`--pin env:GEM_CAC_PIN`)
    or an ephemeral 0600 temp file immediately unlinked inside a `finally` block.
  - NEVER auto-retries a failed smartcard PIN (CAC/PIV cards lock after 3 consecutive bad PINs).
  - Separates cryptographic CA chain verification from temporal certificate expiration honestly.
  - All outputs remain strictly local advisory/workflow security tooling; preserves all 7
    non-clinical constitutional invariants.
"""
from __future__ import annotations

from datetime import datetime, timezone
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

REGULATORY_BOUNDARIES: dict[str, Any] = {
    "dod_endorsed": False,
    "authority_to_operate": False,
    "fips_140_cmvp_certified": False,
    "read_only_smartcard_access": True,
    "zero_pin_persistence": True,
    "zero_argv_pin_exposure": True,
    "no_cac_visual_reproduction": True,
    "standards_aligned": [
        "FIPS 201-3",
        "NIST SP 800-73-5",
        "NIST SP 800-78-5",
        "NIST SP 800-63B",
        "RFC 5280",
        "RFC 6960",
        "NIST SP 800-218 SSDF",
        "CISA Secure by Design",
        "DoDI/DoDM 1000.13",
        "18 U.S.C. 701",
    ],
    "notice": (
        "Local workstation hardware lock and offline PKI verification utility only. "
        "Not DoD-endorsed, not FIPS 140-3 CMVP certified, and does not constitute an Authority to Operate (ATO)."
    ),
}

CAC_AUDIT_LEDGER_PATH = Path.home() / ".local" / "share" / "caustic" / "cac_audit_ledger.jsonl"
USER_TRUSTED_CAS_DIR = Path.home() / ".local" / "share" / "caustic" / "trusted_cas"
USER_TRUSTED_CRLS_DIR = Path.home() / ".local" / "share" / "caustic" / "trusted_crls"

KNOWN_PKI_POLICY_OIDS: dict[str, str] = {
    "2.16.840.1.101.2.1.11.9": "DoD Medium Hardware",
    "2.16.840.1.101.2.1.11.19": "DoD Medium Hardware (2048)",
    "2.16.840.1.101.2.1.11.20": "DoD PIV-Authentication Hardware",
    "2.16.840.1.101.2.1.11.39": "DoD Medium Hardware (Key Management)",
    "2.16.840.1.101.2.1.11.42": "DoD Medium Hardware (PIV-Auth / Signature)",
    "2.16.840.1.101.3.2.1.3.13": "Federal Common Policy PIV Authentication",
    "2.16.840.1.101.3.2.1.3.17": "Federal Common Policy Card Authentication",
    "2.16.840.1.101.3.2.1.3.18": "Federal Common Policy Content Signing",
    "1.3.6.1.4.1.96.1.1.1": "CERN Certification Authority Policy",
    "1.2.840.113612.5.2.2.1": "IGTF Classic X.509 (CERN / Scientific Grid)",
    "1.2.840.113612.5.2.2.2": "IGTF SLCS (Scientific Grid)",
    "1.2.840.113612.5.2.2.5": "IGTF MICS (CERN / Research Institutions)",
}

APPROVED_SIG_HASHES: frozenset[str] = frozenset({"sha256", "sha384", "sha512"})
APPROVED_EC_CURVES: frozenset[str] = frozenset({"secp256r1", "secp384r1", "secp521r1"})

DEFAULT_PKCS11_CANDIDATES: tuple[str, ...] = (
    "/usr/lib/x86_64-linux-gnu/opensc-pkcs11.so",
    "/usr/lib/x86_64-linux-gnu/onepin-opensc-pkcs11.so",
    "/usr/lib/x86_64-linux-gnu/pkcs11/opensc-pkcs11.so",
    "/usr/lib/aarch64-linux-gnu/opensc-pkcs11.so",
    "/usr/lib64/opensc-pkcs11.so",
    "/usr/lib/opensc-pkcs11.so",
    "/usr/local/lib/opensc-pkcs11.so",
    "/Library/OpenSC/lib/opensc-pkcs11.so",
    "/opt/homebrew/lib/opensc-pkcs11.so",
    r"C:\Program Files\OpenSC Project\OpenSC\pkcs11\opensc-pkcs11.dll",
)

DEFAULT_DOD_CA_DIRS: tuple[str, ...] = (
    "/usr/local/share/ca-certificates/dod",
    "/etc/ssl/certs/dod",
    "/usr/share/ca-certificates/dod",
)

PIV_SLOT_ROLES: dict[str, str] = {
    "01": "PIV Authentication (9A)",
    "02": "Digital Signature (9C)",
    "03": "Key Management (9D)",
    "04": "Card Authentication (9E)",
}

RECOVERY_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MAX_PIN_LEN = 16
MIN_PIN_LEN = 4

SOURCE_SECTION_RE = re.compile(rb"(?m)^\\section\{Source signature\}[ \t]*$")
PAYLOAD_SCOPE = "UTF-8 LaTeX source preceding \\section{Source signature}"


class CacVerifierError(RuntimeError):
    """Raised when a CAC smartcard, X.509 chain, or PDF signature operation fails."""


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha384_file(path: str | Path) -> str:
    h = hashlib.sha384()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def mask_sensitive_id(text: str) -> str:
    """Redact 10-digit DoD EDIPI numbers in log/telemetry strings while preserving structure."""
    if not text:
        return ""
    return re.sub(r"(?<!\d)(\d{2})\d{5}(\d{3})(?!\d)", r"\1*****\2", str(text))


def detect_pkcs11_module(override: str | Path | None = None) -> str | None:
    """Locate the system OpenSC PKCS#11 shared library cleanly."""
    candidates: list[str] = []
    if override:
        candidates.append(str(override))
    env_mod = os.environ.get("GEM_PKCS11_MODULE", "").strip()
    if env_mod:
        candidates.append(env_mod)
    candidates.extend(DEFAULT_PKCS11_CANDIDATES)
    for cand in candidates:
        try:
            p = Path(cand)
            if p.is_file():
                return str(p)
        except OSError:
            continue
    return None


def detect_dod_ca_dir(override: str | Path | None = None) -> str | None:
    """Locate a local directory of DoD / Federal CA certificates if installed."""
    if override is not None:
        try:
            p = Path(str(override))
            if p.is_dir() and (any(p.glob("*.crt")) or any(p.glob("*.pem")) or any(p.glob("*.cer"))):
                return str(p)
        except OSError:
            pass
        return None
    candidates: list[str] = []
    env_dir = os.environ.get("GEM_DOD_CA_DIR", "").strip()
    if env_dir:
        candidates.append(env_dir)
    candidates.extend(DEFAULT_DOD_CA_DIRS)
    for cand in candidates:
        try:
            p = Path(cand)
            if p.is_dir() and (any(p.glob("*.crt")) or any(p.glob("*.pem")) or any(p.glob("*.cer"))):
                return str(p)
        except OSError:
            continue
    return None


def _run_cmd(
    cmd: list[str],
    *,
    cwd: str | Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            [str(c) for c in cmd],
            cwd=str(cwd) if cwd else None,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError:
        return 127, "", f"Tool not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Command timed out after {timeout:.0f}s: {cmd[0]}"
    except OSError as exc:
        return 1, "", str(exc)


def _collect_ca_pem_bundle(
    *,
    dod_ca_dir: str | Path | None = None,
    extra_ca_pem: str | None = None,
    extra_ca_dirs: list[str | Path] | None = None,
    include_user_trusted_cas: bool = True,
    include_system_ca: bool = False,
) -> tuple[str, int, str]:
    """Assemble an in-memory PEM CA bundle from DoD CAs, CERN/Lab trusted_cas, and/or custom PEM."""
    chunks: list[str] = []
    sources: list[str] = []

    def _load_dir(dpath: Path, tag: str) -> int:
        if not dpath.is_dir():
            return 0
        loaded = 0
        files = sorted(list(dpath.glob("*.crt")) + list(dpath.glob("*.pem")) + list(dpath.glob("*.cer")))
        for fp in files:
            try:
                raw = fp.read_bytes()
            except OSError:
                continue
            if b"BEGIN CERTIFICATE" in raw:
                text = raw.decode("utf-8", errors="ignore").strip()
                if text:
                    chunks.append(text)
                    loaded += 1
            else:
                try:
                    from cryptography import x509
                    from cryptography.hazmat.primitives.serialization import Encoding
                    cert = x509.load_der_x509_certificate(raw)
                    chunks.append(cert.public_bytes(Encoding.PEM).decode("ascii").strip())
                    loaded += 1
                except Exception:
                    continue
        if loaded:
            sources.append(f"{tag}:{dpath}")
        return loaded

    resolved_dod = detect_dod_ca_dir(dod_ca_dir)
    if resolved_dod:
        _load_dir(Path(resolved_dod), "dod")

    # Include user-managed CERN / Federal / Research Lab CAs when not overridden to an isolated dir
    if include_user_trusted_cas and dod_ca_dir is None:
        _load_dir(USER_TRUSTED_CAS_DIR, "user_ca")

    for ed in (extra_ca_dirs or []):
        _load_dir(Path(ed), "extra_ca")

    if extra_ca_pem and "BEGIN CERTIFICATE" in extra_ca_pem:
        chunks.append(extra_ca_pem.strip())
        sources.append("custom_pem")

    if include_system_ca:
        for sys_ca in ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
            sp = Path(sys_ca)
            if sp.is_file():
                try:
                    chunks.append(sp.read_text(encoding="utf-8", errors="ignore").strip())
                    sources.append(f"system:{sys_ca}")
                    break
                except OSError:
                    continue

    bundle = ("\n".join(chunks) + "\n") if chunks else ""
    cert_count = bundle.count("BEGIN CERTIFICATE")
    source_label = "+".join(sources) if sources else "none"
    return bundle, cert_count, source_label


def _collect_crl_pem_bundle(*, crl_dir: str | Path | None = None) -> tuple[str, int]:
    """Load local offline X.509 CRL files (.crl / .pem) for RFC 5280 offline revocation checking."""
    target = Path(crl_dir) if crl_dir is not None else USER_TRUSTED_CRLS_DIR
    if not target.is_dir():
        return "", 0
    chunks: list[str] = []
    for fp in sorted(list(target.glob("*.crl")) + list(target.glob("*.pem"))):
        try:
            raw = fp.read_bytes()
        except OSError:
            continue
        if b"BEGIN X509 CRL" in raw:
            chunks.append(raw.decode("utf-8", errors="ignore").strip())
        else:
            try:
                from cryptography import x509
                from cryptography.hazmat.primitives.serialization import Encoding
                crl = x509.load_der_x509_crl(raw)
                chunks.append(crl.public_bytes(Encoding.PEM).decode("ascii").strip())
            except Exception:
                continue
    bundle = ("\n".join(chunks) + "\n") if chunks else ""
    return bundle, bundle.count("BEGIN X509 CRL")


def parse_x509_certificate(cert_bytes: bytes, *, slot_id: str = "", label: str = "") -> dict[str, Any]:
    """Parse PEM or DER X.509 certificate into structured metadata (no network, no PIN)."""
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    from cryptography.hazmat.primitives.serialization import Encoding

    if b"BEGIN CERTIFICATE" in cert_bytes:
        cert = x509.load_pem_x509_certificate(cert_bytes)
    else:
        cert = x509.load_der_x509_certificate(cert_bytes)

    der = cert.public_bytes(Encoding.DER)
    pem = cert.public_bytes(Encoding.PEM).decode("ascii")
    fp256 = sha256_bytes(der)
    fp384 = sha384_bytes(der)

    def _attr(name: x509.Name, oid: x509.ObjectIdentifier) -> str:
        vals = name.get_attributes_for_oid(oid)
        return str(vals[0].value) if vals else ""

    cn = _attr(cert.subject, x509.NameOID.COMMON_NAME)
    serial_attr = _attr(cert.subject, x509.NameOID.SERIAL_NUMBER)
    org = _attr(cert.subject, x509.NameOID.ORGANIZATION_NAME)
    issuer_cn = _attr(cert.issuer, x509.NameOID.COMMON_NAME)

    nb = getattr(cert, "not_valid_before_utc", None) or cert.not_valid_before.replace(tzinfo=timezone.utc)
    na = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    is_expired = now > na
    is_not_yet_valid = now < nb

    pub = cert.public_key()
    if isinstance(pub, rsa.RSAPublicKey):
        key_algo = "RSA"
        key_bits = int(pub.key_size)
    elif isinstance(pub, ec.EllipticCurvePublicKey):
        key_algo = f"ECDSA ({pub.curve.name})"
        key_bits = int(pub.key_size)
    elif isinstance(pub, ed25519.Ed25519PublicKey):
        key_algo = "Ed25519"
        key_bits = 256
    else:
        key_algo = type(pub).__name__
        key_bits = int(getattr(pub, "key_size", 0) or 0)

    key_usages: list[str] = []
    try:
        ku = cert.extensions.get_extension_for_class(x509.KeyUsage).value
        for flag, fname in (
            ("digital_signature", "digitalSignature"),
            ("content_commitment", "nonRepudiation"),
            ("key_encipherment", "keyEncipherment"),
            ("key_agreement", "keyAgreement"),
            ("key_cert_sign", "keyCertSign"),
        ):
            if getattr(ku, flag, False):
                key_usages.append(fname)
    except Exception:
        pass

    ext_key_usages: list[str] = []
    try:
        eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        for oid in eku:
            ext_key_usages.append(oid._name if oid._name != "Unknown OID" else oid.dotted_string)
    except Exception:
        pass

    emails: list[str] = []
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        emails = list(san.get_values_for_type(x509.RFC822Name))
    except Exception:
        pass

    # RFC 5280 BasicConstraints, Certificate Policies, AIA OCSP, CRL Distribution Points
    basic_constraints_ca: bool | None = None
    try:
        basic_constraints_ca = bool(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
    except Exception:
        basic_constraints_ca = None

    policy_oids: list[str] = []
    policy_names: list[str] = []
    try:
        for cp in cert.extensions.get_extension_for_class(x509.CertificatePolicies).value:
            oid_s = cp.policy_identifier.dotted_string
            policy_oids.append(oid_s)
            if oid_s in KNOWN_PKI_POLICY_OIDS:
                policy_names.append(KNOWN_PKI_POLICY_OIDS[oid_s])
    except Exception:
        pass

    aia_ocsp_urls: list[str] = []
    try:
        for ad in cert.extensions.get_extension_for_class(x509.AuthorityInformationAccess).value:
            if ad.access_method == x509.oid.AuthorityInformationAccessOID.OCSP:
                aia_ocsp_urls.append(str(ad.access_location.value))
    except Exception:
        pass

    crl_urls: list[str] = []
    try:
        for dp in cert.extensions.get_extension_for_class(x509.CRLDistributionPoints).value:
            if dp.full_name:
                for gn in dp.full_name:
                    crl_urls.append(str(gn.value))
    except Exception:
        pass

    sig_hash = ""
    try:
        if cert.signature_hash_algorithm is not None:
            sig_hash = str(cert.signature_hash_algorithm.name).lower()
    except Exception:
        sig_hash = ""

    # NIST SP 800-78-5 cryptographic algorithm & RFC 5280 leaf compliance check
    nist_issues: list[str] = []
    if basic_constraints_ca is True:
        nist_issues.append("RFC 5280 violation: leaf certificate has BasicConstraints CA:TRUE.")
    if isinstance(pub, rsa.RSAPublicKey):
        if key_bits < 2048:
            nist_issues.append(f"NIST SP 800-78-5 violation: RSA key size {key_bits} < 2048 bits.")
    elif isinstance(pub, ec.EllipticCurvePublicKey):
        if pub.curve.name.lower() not in APPROVED_EC_CURVES:
            nist_issues.append(f"NIST SP 800-78-5 warning: EC curve {pub.curve.name} is outside P-256/P-384/P-521.")
    elif not isinstance(pub, ed25519.Ed25519PublicKey):
        nist_issues.append(f"Unrecognized public key algorithm: {key_algo}.")
    if sig_hash and sig_hash not in APPROVED_SIG_HASHES:
        nist_issues.append(f"NIST SP 800-78-5 violation: weak signature hash algorithm '{sig_hash}' (require SHA-256/384/512).")
    nist_800_78_compliant = len(nist_issues) == 0

    # Classify PKI organization / trust domain (DoD Military, Federal PIV, CERN Scientific Grid, Enterprise)
    issuer_upper = cert.issuer.rfc4514_string().upper()
    subject_upper = cert.subject.rfc4514_string().upper()
    is_self_signed = cert.subject == cert.issuer
    if any(o.startswith("2.16.840.1.101.2.1.11.") for o in policy_oids) or "OU=DOD" in issuer_upper:
        pki_domain = "DOD_PKI"
    elif any(o.startswith("2.16.840.1.101.3.2.1.") for o in policy_oids) or "FEDERAL COMMON POLICY" in issuer_upper:
        pki_domain = "FEDERAL_PIV"
    elif (
        any(o.startswith(("1.3.6.1.4.1.96.", "1.2.840.113612.5.2.2.")) for o in policy_oids)
        or "CERN" in issuer_upper
        or "DC=CERN" in subject_upper
    ):
        pki_domain = "CERN_GRID_PKI"
    elif is_self_signed:
        pki_domain = "SELF_SIGNED"
    else:
        pki_domain = "CUSTOM_ENTERPRISE_CA"

    sid_clean = str(slot_id or "").strip().lower()
    role_name = PIV_SLOT_ROLES.get(sid_clean, label or "Smartcard Certificate")

    # NIST SP 800-73-5 / RFC 5280 PIV slot purpose check
    slot_purpose_ok = True
    if sid_clean == "01" and key_usages and "digitalSignature" not in key_usages:
        slot_purpose_ok = False
    elif sid_clean == "02" and key_usages and not ({"digitalSignature", "nonRepudiation"} & set(key_usages)):
        slot_purpose_ok = False

    return {
        "slot_id": sid_clean,
        "role": role_name,
        "label": label or role_name,
        "common_name": cn or serial_attr or "(no CN)",
        "common_name_masked": mask_sensitive_id(cn or serial_attr or "(no CN)"),
        "subject_dn": cert.subject.rfc4514_string(),
        "subject_dn_masked": mask_sensitive_id(cert.subject.rfc4514_string()),
        "issuer_cn": issuer_cn or cert.issuer.rfc4514_string(),
        "issuer_dn": cert.issuer.rfc4514_string(),
        "organization": org,
        "pki_domain": pki_domain,
        "serial_hex": format(cert.serial_number, "X"),
        "not_before": nb.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "not_after": na.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "is_expired": is_expired,
        "is_not_yet_valid": is_not_yet_valid,
        "is_self_signed": is_self_signed,
        "basic_constraints_ca": basic_constraints_ca,
        "key_algorithm": key_algo,
        "key_bits": key_bits,
        "signature_hash_algorithm": sig_hash or "unknown",
        "key_usages": key_usages,
        "extended_key_usages": ext_key_usages,
        "certificate_policy_oids": policy_oids,
        "certificate_policies": policy_names,
        "aia_ocsp_urls": aia_ocsp_urls,
        "crl_distribution_points": crl_urls,
        "nist_800_78_compliant": nist_800_78_compliant,
        "nist_800_78_issues": nist_issues,
        "slot_purpose_compliant": slot_purpose_ok,
        "emails": emails,
        "sha256_fingerprint": fp256,
        "sha384_fingerprint": fp384,
        "pem": pem,
    }


def verify_x509_pem_chain(
    cert_pem: str,
    *,
    dod_ca_dir: str | Path | None = None,
    extra_ca_pem: str | None = None,
    crl_dir: str | Path | None = None,
    check_ocsp: bool = False,
    include_system_ca: bool = False,
) -> dict[str, Any]:
    """Two-axis offline RFC 5280 X.509 verification with local CRL & opt-in OCSP revocation reporting."""
    info = parse_x509_certificate(cert_pem.encode("utf-8"))
    bundle_pem, ca_count, bundle_src = _collect_ca_pem_bundle(
        dod_ca_dir=dod_ca_dir,
        extra_ca_pem=extra_ca_pem,
        include_user_trusted_cas=(dod_ca_dir is None),
        include_system_ca=include_system_ca,
    )
    crl_pem, crl_count = _collect_crl_pem_bundle(crl_dir=crl_dir)
    result: dict[str, Any] = {
        "ca_bundle_source": bundle_src,
        "ca_bundle_certs": ca_count,
        "crl_count": crl_count,
        "chain_signature_valid": False,
        "time_valid": (not info["is_expired"]) and (not info["is_not_yet_valid"]),
        "is_expired": info["is_expired"],
        "is_not_yet_valid": info["is_not_yet_valid"],
        "is_self_signed": info["is_self_signed"],
        "nist_800_78_compliant": info["nist_800_78_compliant"],
        "nist_800_78_issues": list(info["nist_800_78_issues"]),
        "pki_domain": info["pki_domain"],
        "revocation_status": "NOT_CHECKED_OFFLINE",
        "status": "UNVERIFIED_NO_CA_BUNDLE",
        "detail": "",
    }
    if not info["nist_800_78_compliant"]:
        result["status"] = "ALGORITHM_NON_COMPLIANT"
        result["detail"] = "; ".join(info["nist_800_78_issues"])
        return result

    if not bundle_pem:
        if info["is_self_signed"]:
            result["status"] = "SELF_SIGNED_UNTRUSTED"
            result["detail"] = "Self-signed certificate; no trusted CA bundle supplied."
        else:
            result["detail"] = "No local DoD, CERN, or custom CA trust bundle detected."
        return result

    if shutil.which("openssl") is None:
        result["status"] = "OPENSSL_MISSING"
        result["detail"] = "openssl CLI not found for X.509 chain verification."
        return result

    with tempfile.TemporaryDirectory(prefix="gem-cac-x509-") as td:
        work = Path(td)
        ca_file = work / "ca_bundle.pem"
        leaf_file = work / "leaf.pem"
        ca_file.write_text(bundle_pem, encoding="utf-8")
        leaf_file.write_text(cert_pem, encoding="utf-8")

        # 1. Pure cryptographic chain signature check ignoring wall-clock expiry
        rc_sig, out_sig, err_sig = _run_cmd(["openssl", "verify", "-no_check_time", "-CAfile", str(ca_file), str(leaf_file)])
        sig_ok = rc_sig == 0 and ": OK" in out_sig
        result["chain_signature_valid"] = sig_ok

        # 2. Full wall-clock verification (+ local offline CRL check if CRL files are loaded)
        full_cmd = ["openssl", "verify", "-CAfile", str(ca_file)]
        if crl_pem:
            crl_file = work / "crl_bundle.pem"
            crl_file.write_text(crl_pem, encoding="utf-8")
            full_cmd.extend(["-CRLfile", str(crl_file), "-crl_check"])
        full_cmd.append(str(leaf_file))
        rc_full, out_full, err_full = _run_cmd(full_cmd)
        full_ok = rc_full == 0 and ": OK" in out_full
        combined_full = (out_full + "\n" + err_full)

        if crl_pem:
            if "certificate revoked" in combined_full.lower():
                result["revocation_status"] = "REVOKED_BY_CRL"
                result["status"] = "REVOKED_CERTIFICATE"
                result["detail"] = "Certificate is REVOKED according to local offline CRL."
                return result
            elif full_ok:
                result["revocation_status"] = "CRL_VALID_OFFLINE"
            elif "unable to get certificate crl" in combined_full.lower():
                result["revocation_status"] = "CRL_NOT_FOUND_FOR_ISSUER"
            else:
                result["revocation_status"] = "CRL_CHECK_INCONCLUSIVE"

        # 3. Opt-in RFC 6960 Online OCSP check (never runs unless explicitly requested; blocked in Air-Gap Mode)
        if check_ocsp and sig_ok and info.get("aia_ocsp_urls"):
            airgap_blocked = False
            try:
                from .gem_defense_security import is_airgap_mode_enabled

                airgap_blocked = is_airgap_mode_enabled()
            except Exception:
                airgap_blocked = False
            if airgap_blocked:
                result["revocation_status"] = "OCSP_BLOCKED_AIRGAP"
            else:
                ocsp_url = str(info["aia_ocsp_urls"][0])
                if ocsp_url.startswith(("http://", "https://")):
                    rc_o, out_o, err_o = _run_cmd(
                        [
                            "openssl", "ocsp",
                            "-issuer", str(ca_file),
                            "-cert", str(leaf_file),
                            "-url", ocsp_url,
                            "-CAfile", str(ca_file),
                            "-timeout", "8",
                        ],
                        timeout=10.0,
                    )
                    o_comb = (out_o + "\n" + err_o).lower()
                    if ": revoked" in o_comb:
                        result["revocation_status"] = "OCSP_REVOKED"
                        result["status"] = "REVOKED_CERTIFICATE"
                        result["detail"] = f"Online OCSP responder ({ocsp_url}) reported certificate REVOKED."
                        return result
                    elif ": good" in o_comb:
                        result["revocation_status"] = "OCSP_GOOD"
                    elif rc_o == 0:
                        result["revocation_status"] = "OCSP_UNKNOWN"
                    else:
                        result["revocation_status"] = "OCSP_UNREACHABLE"

        is_dod = "dod:" in bundle_src and info["pki_domain"] == "DOD_PKI"
        is_cern = info["pki_domain"] == "CERN_GRID_PKI"

        if full_ok:
            if is_dod:
                result["status"] = "VALID_DOD_CHAIN"
            elif is_cern:
                result["status"] = "VALID_CERN_CHAIN"
            else:
                result["status"] = "VALID_CUSTOM_CA_CHAIN"
            result["detail"] = (
                f"Trusted RFC 5280 chain verified ({ca_count} CA certs, within validity dates; "
                f"revocation={result['revocation_status']})."
            )
        elif sig_ok and info["is_expired"]:
            if is_dod:
                result["status"] = "EXPIRED_DOD_CHAIN"
            elif is_cern:
                result["status"] = "EXPIRED_CERN_CHAIN"
            else:
                result["status"] = "EXPIRED_CUSTOM_CA_CHAIN"
            result["detail"] = (
                f"CA chain signature verified ({bundle_src}), but certificate expired on {info['not_after']} "
                f"(revocation={result['revocation_status']})."
            )
        elif sig_ok and info["is_not_yet_valid"]:
            result["status"] = "NOT_YET_VALID_DOD_CHAIN" if is_dod else "NOT_YET_VALID_CUSTOM_CA_CHAIN"
            result["detail"] = f"CA chain signature verified, but certificate is not valid until {info['not_before']}."
        elif info["is_self_signed"]:
            result["status"] = "SELF_SIGNED_UNTRUSTED"
            result["detail"] = "Self-signed certificate (not issued by trusted DoD, CERN, or custom CA)."
        else:
            raw_err = (err_full or out_full or err_sig or out_sig).strip()
            result["status"] = "UNTRUSTED_CHAIN"
            result["detail"] = mask_sensitive_id(raw_err.splitlines()[-1] if raw_err else "Chain validation failed.")
    return result


def probe_cac_environment(
    *,
    pkcs11_module: str | Path | None = None,
    dod_ca_dir: str | Path | None = None,
    include_slots: bool = True,
) -> dict[str, Any]:
    """Read-only zero-PIN probe of local PC/SC readers, PKCS#11 slots, DoD CAs, and PDF tools."""
    mod = detect_pkcs11_module(pkcs11_module)
    dod_dir = detect_dod_ca_dir(dod_ca_dir)
    tools = {
        name: shutil.which(name) is not None
        for name in ("pkcs11-tool", "opensc-tool", "openssl", "pdfsig", "pdfdetach", "certutil", "pk12util", "modutil")
    }

    readers: list[dict[str, Any]] = []
    if tools["opensc-tool"]:
        rc, out, _ = _run_cmd(["opensc-tool", "--list-readers"], timeout=6.0)
        if rc == 0:
            for line in out.splitlines():
                m = re.match(r"^\s*(\d+)\s+(Yes|No)\s+(.*)$", line)
                if m:
                    readers.append({
                        "index": int(m.group(1)),
                        "card_present": m.group(2) == "Yes",
                        "name": m.group(3).strip(),
                    })

    slots: list[dict[str, Any]] = []
    if include_slots and tools["pkcs11-tool"] and mod:
        rc, out, _ = _run_cmd(["pkcs11-tool", "--module", mod, "--list-slots"], timeout=8.0)
        if rc == 0:
            cur: dict[str, Any] | None = None
            for line in out.splitlines():
                sm = re.match(r"^Slot\s+(\d+)\s+\((0x[0-9a-fA-F]+)\):\s*(.+)$", line.strip())
                if sm:
                    if cur is not None:
                        slots.append(cur)
                    cur = {
                        "slot_index": int(sm.group(1)),
                        "slot_hex": sm.group(2),
                        "reader": sm.group(3).strip(),
                        "token_present": False,
                        "token_label": "",
                        "token_label_masked": "",
                        "manufacturer": "",
                        "model": "",
                        "serial": "",
                        "pin_min_max": "",
                    }
                    continue
                if cur is None:
                    continue
                s = line.strip()
                if s.startswith("token label"):
                    lbl = s.split(":", 1)[1].strip()
                    cur["token_present"] = True
                    cur["token_label"] = lbl
                    cur["token_label_masked"] = mask_sensitive_id(lbl)
                elif s.startswith("token manufacturer"):
                    cur["manufacturer"] = s.split(":", 1)[1].strip()
                elif s.startswith("token model"):
                    cur["model"] = s.split(":", 1)[1].strip()
                elif s.startswith("serial num"):
                    cur["serial"] = s.split(":", 1)[1].strip()
                elif s.startswith("pin min/max"):
                    cur["pin_min_max"] = s.split(":", 1)[1].strip()
            if cur is not None:
                slots.append(cur)

    dod_count = 0
    if dod_dir:
        _, dod_count, _ = _collect_ca_pem_bundle(dod_ca_dir=dod_dir)

    active_slots = [s for s in slots if s.get("token_present")]
    return {
        "ok": True,
        "checked_at": _now_utc_iso(),
        "pkcs11_module": mod or "",
        "dod_ca_dir": dod_dir or "",
        "dod_ca_count": dod_count,
        "tools": tools,
        "readers": readers,
        "slots": slots,
        "card_present": bool(active_slots or any(r.get("card_present") for r in readers)),
        "token_count": len(active_slots),
        "user_trusted_cas_dir": str(USER_TRUSTED_CAS_DIR),
        "user_trusted_crls_dir": str(USER_TRUSTED_CRLS_DIR),
        "regulatory": dict(REGULATORY_BOUNDARIES),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


_PKCS11_LOCK = threading.Lock()

# OASIS PKCS#11 v2.40 constants
_CKR_OK = 0x00000000
_CKR_CRYPTOKI_ALREADY_INITIALIZED = 0x00000191
_CKR_USER_ALREADY_LOGGED_IN = 0x00000100
_CKR_PIN_INCORRECT = 0x000000A0
_CKR_PIN_LOCKED = 0x000000A4
_CKR_TOKEN_NOT_PRESENT = 0x000000E0
_CKR_MECHANISM_INVALID = 0x00000070
_CKF_SERIAL_SESSION = 0x00000004
_CKU_USER = 1
_CKO_CERTIFICATE = 0x00000001
_CKO_PRIVATE_KEY = 0x00000003
_CKA_CLASS = 0x00000000
_CKA_LABEL = 0x00000003
_CKA_VALUE = 0x00000011
_CKA_ID = 0x00000102
_CKM_RSA_PKCS = 0x00000001
_CKM_RSA_PKCS_OAEP = 0x00000009
_CKM_SHA256_RSA_PKCS = 0x00000040
_CKM_SHA256 = 0x00000250
_CKG_MGF1_SHA256 = 0x00000002
_CKZ_DATA_SPECIFIED = 0x00000001
_CKM_ECDSA_SHA256 = 0x00001042

# SHA-256 DigestInfo ASN.1 DER prefix for RFC 8017 RSASSA-PKCS1-v1_5 fallback
_SHA256_DIGEST_INFO_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


class _CKRsaPkcsOaepParams(ctypes.Structure):
    if sys.platform == "win32":
        _pack_ = 1
    _fields_ = [
        ("hashAlg", ctypes.c_ulong),
        ("mgf", ctypes.c_ulong),
        ("source", ctypes.c_ulong),
        ("pSourceData", ctypes.c_void_p),
        ("ulSourceDataLen", ctypes.c_ulong),
    ]


class _CKAttribute(ctypes.Structure):
    if sys.platform == "win32":
        _pack_ = 1
    _fields_ = [
        ("type", ctypes.c_ulong),
        ("pValue", ctypes.c_void_p),
        ("ulValueLen", ctypes.c_ulong),
    ]


class _CKMechanism(ctypes.Structure):
    if sys.platform == "win32":
        _pack_ = 1
    _fields_ = [
        ("mechanism", ctypes.c_ulong),
        ("pParameter", ctypes.c_void_p),
        ("ulParameterLen", ctypes.c_ulong),
    ]


class _CKTokenInfo(ctypes.Structure):
    if sys.platform == "win32":
        _pack_ = 1
    _fields_ = [
        ("label", ctypes.c_ubyte * 32),
        ("manufacturerID", ctypes.c_ubyte * 32),
        ("model", ctypes.c_ubyte * 16),
        ("serialNumber", ctypes.c_ubyte * 16),
        ("flags", ctypes.c_ulong),
        ("ulMaxSessionCount", ctypes.c_ulong),
        ("ulSessionCount", ctypes.c_ulong),
        ("ulMaxRwSessionCount", ctypes.c_ulong),
        ("ulRwSessionCount", ctypes.c_ulong),
        ("ulMaxPinLen", ctypes.c_ulong),
        ("ulMinPinLen", ctypes.c_ulong),
        ("ulTotalPublicMemory", ctypes.c_ulong),
        ("ulFreePublicMemory", ctypes.c_ulong),
        ("ulTotalPrivateMemory", ctypes.c_ulong),
        ("ulFreePrivateMemory", ctypes.c_ulong),
        ("hardwareVersion", ctypes.c_ubyte * 2),
        ("firmwareVersion", ctypes.c_ubyte * 2),
        ("utcTime", ctypes.c_ubyte * 16),
    ]


def _bind_pkcs11_lib(module_path: str) -> ctypes.CDLL:
    lib = ctypes.CDLL(module_path)
    ul = ctypes.c_ulong
    vp = ctypes.c_void_p
    lib.C_Initialize.argtypes = [vp]
    lib.C_Initialize.restype = ul
    lib.C_Finalize.argtypes = [vp]
    lib.C_Finalize.restype = ul
    lib.C_GetSlotList.argtypes = [ctypes.c_ubyte, ctypes.POINTER(ul), ctypes.POINTER(ul)]
    lib.C_GetSlotList.restype = ul
    lib.C_GetTokenInfo.argtypes = [ul, ctypes.POINTER(_CKTokenInfo)]
    lib.C_GetTokenInfo.restype = ul
    lib.C_OpenSession.argtypes = [ul, ul, vp, vp, ctypes.POINTER(ul)]
    lib.C_OpenSession.restype = ul
    lib.C_CloseSession.argtypes = [ul]
    lib.C_CloseSession.restype = ul
    lib.C_Login.argtypes = [ul, ul, ctypes.c_char_p, ul]
    lib.C_Login.restype = ul
    lib.C_Logout.argtypes = [ul]
    lib.C_Logout.restype = ul
    lib.C_FindObjectsInit.argtypes = [ul, ctypes.POINTER(_CKAttribute), ul]
    lib.C_FindObjectsInit.restype = ul
    lib.C_FindObjects.argtypes = [ul, ctypes.POINTER(ul), ul, ctypes.POINTER(ul)]
    lib.C_FindObjects.restype = ul
    lib.C_FindObjectsFinal.argtypes = [ul]
    lib.C_FindObjectsFinal.restype = ul
    lib.C_GetAttributeValue.argtypes = [ul, ul, ctypes.POINTER(_CKAttribute), ul]
    lib.C_GetAttributeValue.restype = ul
    lib.C_SignInit.argtypes = [ul, ctypes.POINTER(_CKMechanism), ul]
    lib.C_SignInit.restype = ul
    lib.C_Sign.argtypes = [ul, ctypes.c_char_p, ul, ctypes.c_char_p, ctypes.POINTER(ul)]
    lib.C_Sign.restype = ul
    lib.C_DecryptInit.argtypes = [ul, ctypes.POINTER(_CKMechanism), ul]
    lib.C_DecryptInit.restype = ul
    lib.C_Decrypt.argtypes = [ul, ctypes.c_char_p, ul, ctypes.c_char_p, ctypes.POINTER(ul)]
    lib.C_Decrypt.restype = ul
    return lib


def _has_any_pcsc_reader() -> bool:
    """Return True if at least one PC/SC smartcard reader hardware device is attached."""
    if shutil.which("opensc-tool") is not None:
        rc, out, _ = _run_cmd(["opensc-tool", "--list-readers"], timeout=4.0)
        if rc == 0:
            return any(re.match(r"^\s*\d+\s+(Yes|No)\b", ln) for ln in out.splitlines())
    return False


def _pkcs11_read_certs_direct(module_path: str, slot_filter: str | int | None = None) -> list[tuple[str, str, bytes]]:
    """Read all public X.509 certificate objects in ONE PC/SC session via ctypes PKCS#11 (zero PIN)."""
    with _PKCS11_LOCK:
        lib = _bind_pkcs11_lib(module_path)
        for attempt in range(2):
            rv = lib.C_Initialize(None)
            need_finalize = rv == _CKR_OK
            if rv not in (_CKR_OK, _CKR_CRYPTOKI_ALREADY_INITIALIZED):
                raise CacVerifierError(f"PKCS#11 C_Initialize failed (rv=0x{rv:x}).")
            out: list[tuple[str, str, bytes]] = []
            try:
                cnt = ctypes.c_ulong(0)
                rv = lib.C_GetSlotList(1, None, ctypes.byref(cnt))
                if rv != _CKR_OK or cnt.value == 0:
                    # USB CCID readers (e.g. Alcor Micro AU9540) need ~1.4s to settle after a prior PC/SC close
                    if attempt == 0 and _has_any_pcsc_reader():
                        if need_finalize:
                            lib.C_Finalize(None)
                            need_finalize = False
                        time.sleep(1.5)
                        continue
                    return []
                slots = (ctypes.c_ulong * cnt.value)()
                rv = lib.C_GetSlotList(1, slots, ctypes.byref(cnt))
                if rv != _CKR_OK:
                    return []
                target_slot: int | None = None
                if slot_filter is not None and str(slot_filter).strip():
                    try:
                        target_slot = int(str(slot_filter).strip(), 0)
                    except ValueError:
                        target_slot = None
                for i in range(cnt.value):
                    sid = int(slots[i])
                    if target_slot is not None and sid != target_slot:
                        continue
                    sess = ctypes.c_ulong(0)
                    rv = lib.C_OpenSession(sid, _CKF_SERIAL_SESSION, None, None, ctypes.byref(sess))
                    if rv != _CKR_OK:
                        continue
                    try:
                        cls_val = ctypes.c_ulong(_CKO_CERTIFICATE)
                        tmpl = (_CKAttribute * 1)(_CKAttribute(_CKA_CLASS, ctypes.addressof(cls_val), ctypes.sizeof(cls_val)))
                        if lib.C_FindObjectsInit(sess, tmpl, 1) != _CKR_OK:
                            continue
                        objs = (ctypes.c_ulong * 32)()
                        found = ctypes.c_ulong(0)
                        lib.C_FindObjects(sess, objs, 32, ctypes.byref(found))
                        lib.C_FindObjectsFinal(sess)
                        for j in range(found.value):
                            h = objs[j]
                            attrs = (_CKAttribute * 3)(
                                _CKAttribute(_CKA_ID, None, 0),
                                _CKAttribute(_CKA_LABEL, None, 0),
                                _CKAttribute(_CKA_VALUE, None, 0),
                            )
                            if lib.C_GetAttributeValue(sess, h, attrs, 3) != _CKR_OK:
                                continue
                            if any(attrs[k].ulValueLen == 0 or attrs[k].ulValueLen > 65536 for k in range(3)):
                                continue
                            bufs = [ctypes.create_string_buffer(attrs[k].ulValueLen) for k in range(3)]
                            for k in range(3):
                                attrs[k].pValue = ctypes.addressof(bufs[k])
                            if lib.C_GetAttributeValue(sess, h, attrs, 3) != _CKR_OK:
                                continue
                            cid = bufs[0].raw.hex().lower()
                            lbl = bufs[1].raw.decode("utf-8", errors="replace").strip()
                            der = bufs[2].raw
                            out.append((cid, lbl, der))
                    finally:
                        lib.C_CloseSession(sess)
                return out
            finally:
                if need_finalize:
                    lib.C_Finalize(None)
        return []


def _pkcs11_sign_direct(
    payload: bytes,
    *,
    expected_sha256: str,
    cert_id: str,
    pin: str,
    key_algorithm: str,
    module_path: str,
    slot_filter: str | int | None = None,
    require_login: bool = True,
) -> bytes:
    """Perform single-session in-process PKCS#11 C_Login + C_Sign with immediate PIN buffer zeroization."""
    id_bytes = bytes.fromhex(str(cert_id or "01"))
    with _PKCS11_LOCK:
        lib = _bind_pkcs11_lib(module_path)
        rv = lib.C_Initialize(None)
        need_finalize = rv == _CKR_OK
        if rv not in (_CKR_OK, _CKR_CRYPTOKI_ALREADY_INITIALIZED):
            raise CacVerifierError(f"PKCS#11 C_Initialize failed (rv=0x{rv:x}).")
        try:
            cnt = ctypes.c_ulong(0)
            rv = lib.C_GetSlotList(1, None, ctypes.byref(cnt))
            if rv != _CKR_OK or cnt.value == 0:
                raise CacVerifierError("Smartcard not detected in reader. Insert your CAC and try again.")
            slots = (ctypes.c_ulong * cnt.value)()
            lib.C_GetSlotList(1, slots, ctypes.byref(cnt))
            sid = int(slots[0])
            if slot_filter is not None and str(slot_filter).strip():
                try:
                    sid = int(str(slot_filter).strip(), 0)
                except ValueError:
                    pass
            sess = ctypes.c_ulong(0)
            rv = lib.C_OpenSession(sid, _CKF_SERIAL_SESSION, None, None, ctypes.byref(sess))
            if rv != _CKR_OK:
                raise CacVerifierError(f"Could not open PKCS#11 smartcard session (rv=0x{rv:x}).")
            logged_in = False
            try:
                # 1. Verify matching public cert BEFORE spending a smartcard PIN attempt!
                if expected_sha256:
                    c_cls = ctypes.c_ulong(_CKO_CERTIFICATE)
                    c_id_buf = ctypes.create_string_buffer(id_bytes, len(id_bytes))
                    c_tmpl = (_CKAttribute * 2)(
                        _CKAttribute(_CKA_CLASS, ctypes.addressof(c_cls), ctypes.sizeof(c_cls)),
                        _CKAttribute(_CKA_ID, ctypes.addressof(c_id_buf), len(id_bytes)),
                    )
                    if lib.C_FindObjectsInit(sess, c_tmpl, 2) == _CKR_OK:
                        c_objs = (ctypes.c_ulong * 4)()
                        c_found = ctypes.c_ulong(0)
                        lib.C_FindObjects(sess, c_objs, 4, ctypes.byref(c_found))
                        lib.C_FindObjectsFinal(sess)
                        if c_found.value == 0:
                            raise CacVerifierError(f"Certificate slot {cert_id} not found on inserted smartcard.")
                        v_attr = (_CKAttribute * 1)(_CKAttribute(_CKA_VALUE, None, 0))
                        lib.C_GetAttributeValue(sess, c_objs[0], v_attr, 1)
                        v_buf = ctypes.create_string_buffer(v_attr[0].ulValueLen)
                        v_attr[0].pValue = ctypes.addressof(v_buf)
                        lib.C_GetAttributeValue(sess, c_objs[0], v_attr, 1)
                        actual_fp = sha256_bytes(v_buf.raw)
                        if not hmac.compare_digest(actual_fp, expected_sha256.lower()):
                            raise CacVerifierError(
                                "Inserted smartcard does not match this profile's enrolled CAC fingerprint."
                            )

                # 2. Authenticate with PIN stored strictly in mutable memory buffer and wiped immediately
                if require_login:
                    pin_raw = pin.encode("utf-8")
                    pin_buf = ctypes.create_string_buffer(pin_raw, len(pin_raw))
                    try:
                        rv = lib.C_Login(sess, _CKU_USER, pin_buf, len(pin_raw))
                    finally:
                        ctypes.memset(ctypes.addressof(pin_buf), 0, len(pin_raw))
                    if rv == _CKR_PIN_INCORRECT:
                        raise CacVerifierError(
                            "Smartcard PIN incorrect. Warning: CAC locks after 3 consecutive wrong PINs."
                        )
                    if rv == _CKR_PIN_LOCKED:
                        raise CacVerifierError("Smartcard PIN is locked (CKR_PIN_LOCKED). Reset via DEERS/RAPIDS.")
                    if rv == _CKR_TOKEN_NOT_PRESENT:
                        raise CacVerifierError("Smartcard removed before authentication completed.")
                    if rv not in (_CKR_OK, _CKR_USER_ALREADY_LOGGED_IN):
                        raise CacVerifierError(f"Smartcard login failed (rv=0x{rv:x}).")
                    logged_in = rv == _CKR_OK

                # 3. Locate private key matching cert_id
                k_cls = ctypes.c_ulong(_CKO_PRIVATE_KEY)
                k_id_buf = ctypes.create_string_buffer(id_bytes, len(id_bytes))
                k_tmpl = (_CKAttribute * 2)(
                    _CKAttribute(_CKA_CLASS, ctypes.addressof(k_cls), ctypes.sizeof(k_cls)),
                    _CKAttribute(_CKA_ID, ctypes.addressof(k_id_buf), len(id_bytes)),
                )
                if lib.C_FindObjectsInit(sess, k_tmpl, 2) != _CKR_OK:
                    raise CacVerifierError("Could not search private keys on smartcard.")
                k_objs = (ctypes.c_ulong * 4)()
                k_found = ctypes.c_ulong(0)
                lib.C_FindObjects(sess, k_objs, 4, ctypes.byref(k_found))
                lib.C_FindObjectsFinal(sess)
                if k_found.value == 0:
                    raise CacVerifierError(f"Private key for slot {cert_id} not accessible on smartcard.")
                key_handle = k_objs[0]

                # 4. Sign fresh challenge payload on-card
                is_ecdsa = "ECDSA" in key_algorithm.upper()
                mech_id = _CKM_ECDSA_SHA256 if is_ecdsa else _CKM_SHA256_RSA_PKCS
                mech = _CKMechanism(mech_id, None, 0)
                sign_input = payload
                rv = lib.C_SignInit(sess, ctypes.byref(mech), key_handle)
                if rv == _CKR_MECHANISM_INVALID and not is_ecdsa:
                    # Fallback for tokens that expose raw CKM_RSA_PKCS only
                    mech = _CKMechanism(_CKM_RSA_PKCS, None, 0)
                    sign_input = _SHA256_DIGEST_INFO_PREFIX + hashlib.sha256(payload).digest()
                    rv = lib.C_SignInit(sess, ctypes.byref(mech), key_handle)
                if rv != _CKR_OK:
                    raise CacVerifierError(f"PKCS#11 C_SignInit failed (rv=0x{rv:x}).")

                sig_len = ctypes.c_ulong(0)
                in_buf = ctypes.create_string_buffer(sign_input, len(sign_input))
                rv = lib.C_Sign(sess, in_buf, len(sign_input), None, ctypes.byref(sig_len))
                if rv != _CKR_OK or sig_len.value == 0 or sig_len.value > 4096:
                    raise CacVerifierError(f"PKCS#11 C_Sign sizing failed (rv=0x{rv:x}).")
                sig_buf = ctypes.create_string_buffer(sig_len.value)
                rv = lib.C_Sign(sess, in_buf, len(sign_input), sig_buf, ctypes.byref(sig_len))
                if rv != _CKR_OK:
                    raise CacVerifierError(f"PKCS#11 C_Sign failed (rv=0x{rv:x}).")
                return sig_buf.raw[: sig_len.value]
            finally:
                if logged_in:
                    lib.C_Logout(sess)
                lib.C_CloseSession(sess)
        finally:
            if need_finalize:
                lib.C_Finalize(None)


def pkcs11_decrypt_oaep_direct(
    ciphertext: bytes,
    *,
    expected_sha256: str,
    cert_id: str = "03",
    pin: str,
    module_path: str | Path | None = None,
    slot_filter: str | int | None = None,
) -> bytes:
    """Unwrap an RSA-OAEP-SHA-256 wrapped DEK on-card via CAC Slot 9D (Key Management) PKCS#11 C_Decrypt."""
    if not validate_pin_format(pin)[0]:
        raise CacVerifierError("Invalid CAC PIN format (4..16 printable ASCII characters required).")
    mod = detect_pkcs11_module(module_path)
    if not mod:
        raise CacVerifierError("OpenSC PKCS#11 library (opensc-pkcs11.so) not found on this host.")
    id_bytes = bytes.fromhex(str(cert_id or "03"))
    with _PKCS11_LOCK:
        lib = _bind_pkcs11_lib(mod)
        rv = lib.C_Initialize(None)
        need_finalize = rv == _CKR_OK
        if rv not in (_CKR_OK, _CKR_CRYPTOKI_ALREADY_INITIALIZED):
            raise CacVerifierError(f"PKCS#11 C_Initialize failed (rv=0x{rv:x}).")
        try:
            cnt = ctypes.c_ulong(0)
            rv = lib.C_GetSlotList(1, None, ctypes.byref(cnt))
            if rv != _CKR_OK or cnt.value == 0:
                raise CacVerifierError("Smartcard not detected in reader. Insert your CAC and try again.")
            slots = (ctypes.c_ulong * cnt.value)()
            lib.C_GetSlotList(1, slots, ctypes.byref(cnt))
            sid = int(slots[0])
            if slot_filter is not None and str(slot_filter).strip():
                try:
                    sid = int(str(slot_filter).strip(), 0)
                except ValueError:
                    pass
            sess = ctypes.c_ulong(0)
            rv = lib.C_OpenSession(sid, _CKF_SERIAL_SESSION, None, None, ctypes.byref(sess))
            if rv != _CKR_OK:
                raise CacVerifierError(f"Could not open PKCS#11 session (rv=0x{rv:x}).")
            logged_in = False
            try:
                if expected_sha256:
                    c_cls = ctypes.c_ulong(_CKO_CERTIFICATE)
                    c_id_buf = ctypes.create_string_buffer(id_bytes, len(id_bytes))
                    c_tmpl = (_CKAttribute * 2)(
                        _CKAttribute(_CKA_CLASS, ctypes.addressof(c_cls), ctypes.sizeof(c_cls)),
                        _CKAttribute(_CKA_ID, ctypes.addressof(c_id_buf), len(id_bytes)),
                    )
                    if lib.C_FindObjectsInit(sess, c_tmpl, 2) == _CKR_OK:
                        c_objs = (ctypes.c_ulong * 4)()
                        c_found = ctypes.c_ulong(0)
                        lib.C_FindObjects(sess, c_objs, 4, ctypes.byref(c_found))
                        lib.C_FindObjectsFinal(sess)
                        if c_found.value == 0:
                            raise CacVerifierError(f"Certificate slot {cert_id} not found on inserted smartcard.")
                        v_attr = (_CKAttribute * 1)(_CKAttribute(_CKA_VALUE, None, 0))
                        lib.C_GetAttributeValue(sess, c_objs[0], v_attr, 1)
                        v_buf = ctypes.create_string_buffer(v_attr[0].ulValueLen)
                        v_attr[0].pValue = ctypes.addressof(v_buf)
                        lib.C_GetAttributeValue(sess, c_objs[0], v_attr, 1)
                        if not hmac.compare_digest(sha256_bytes(v_buf.raw), expected_sha256.lower()):
                            raise CacVerifierError("Inserted CAC does not match the vault's Slot 9D certificate fingerprint.")

                pin_raw = pin.encode("utf-8")
                pin_buf = ctypes.create_string_buffer(pin_raw, len(pin_raw))
                try:
                    rv = lib.C_Login(sess, _CKU_USER, pin_buf, len(pin_raw))
                finally:
                    ctypes.memset(ctypes.addressof(pin_buf), 0, len(pin_raw))
                if rv == _CKR_PIN_INCORRECT:
                    raise CacVerifierError("Smartcard PIN incorrect. Warning: CAC locks after 3 wrong PINs.")
                if rv == _CKR_PIN_LOCKED:
                    raise CacVerifierError("Smartcard PIN is locked (CKR_PIN_LOCKED).")
                if rv not in (_CKR_OK, _CKR_USER_ALREADY_LOGGED_IN):
                    raise CacVerifierError(f"Smartcard login failed (rv=0x{rv:x}).")
                logged_in = rv == _CKR_OK

                k_cls = ctypes.c_ulong(_CKO_PRIVATE_KEY)
                k_id_buf = ctypes.create_string_buffer(id_bytes, len(id_bytes))
                k_tmpl = (_CKAttribute * 2)(
                    _CKAttribute(_CKA_CLASS, ctypes.addressof(k_cls), ctypes.sizeof(k_cls)),
                    _CKAttribute(_CKA_ID, ctypes.addressof(k_id_buf), len(id_bytes)),
                )
                if lib.C_FindObjectsInit(sess, k_tmpl, 2) != _CKR_OK:
                    raise CacVerifierError("Could not search private keys on smartcard.")
                k_objs = (ctypes.c_ulong * 4)()
                k_found = ctypes.c_ulong(0)
                lib.C_FindObjects(sess, k_objs, 4, ctypes.byref(k_found))
                lib.C_FindObjectsFinal(sess)
                if k_found.value == 0:
                    raise CacVerifierError(f"Private key for slot {cert_id} (9D Key Management) not accessible.")

                oaep = _CKRsaPkcsOaepParams(
                    _CKM_SHA256,
                    _CKG_MGF1_SHA256,
                    _CKZ_DATA_SPECIFIED,
                    None,
                    0,
                )
                mech = _CKMechanism(
                    _CKM_RSA_PKCS_OAEP,
                    ctypes.addressof(oaep),
                    ctypes.sizeof(oaep),
                )
                rv = lib.C_DecryptInit(sess, ctypes.byref(mech), k_objs[0])
                if rv != _CKR_OK:
                    raise CacVerifierError(f"PKCS#11 C_DecryptInit (RSA-OAEP-SHA-256) failed (rv=0x{rv:x}).")
                in_buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
                out_len = ctypes.c_ulong(0)
                rv = lib.C_Decrypt(sess, in_buf, len(ciphertext), None, ctypes.byref(out_len))
                if rv != _CKR_OK or out_len.value == 0 or out_len.value > 1024:
                    raise CacVerifierError(f"PKCS#11 C_Decrypt sizing failed (rv=0x{rv:x}).")
                out_buf = ctypes.create_string_buffer(out_len.value)
                try:
                    rv = lib.C_Decrypt(sess, in_buf, len(ciphertext), out_buf, ctypes.byref(out_len))
                    if rv != _CKR_OK:
                        raise CacVerifierError(f"PKCS#11 C_Decrypt failed (rv=0x{rv:x}).")
                    return out_buf.raw[: out_len.value]
                finally:
                    ctypes.memset(ctypes.addressof(out_buf), 0, len(out_buf))
            finally:
                if logged_in:
                    lib.C_Logout(sess)
                lib.C_CloseSession(sess)
        finally:
            if need_finalize:
                lib.C_Finalize(None)


def list_cac_certificates(
    *,
    pkcs11_module: str | Path | None = None,
    slot: str | int | None = None,
    dod_ca_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only zero-PIN extraction of all public X.509 certificates on an inserted CAC/PIV card."""
    mod = detect_pkcs11_module(pkcs11_module)
    if not mod:
        return {
            "ok": False,
            "error": "OpenSC PKCS#11 library (opensc-pkcs11.so) not found on this host.",
            "certificates": [],
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }

    # Prefer single-session direct ctypes PKCS#11 read (avoids USB CCID power-cycle races)
    raw_items: list[tuple[str, str, bytes]] = []
    direct_err = ""
    try:
        raw_items = _pkcs11_read_certs_direct(mod, slot_filter=slot)
    except Exception as exc:
        direct_err = str(exc)

    if not raw_items and shutil.which("pkcs11-tool") is not None and direct_err:
        base_cmd = ["pkcs11-tool", "--module", mod]
        if slot is not None and str(slot).strip():
            base_cmd.extend(["--slot", str(slot).strip()])
        rc, out, err = _run_cmd(base_cmd + ["--list-objects", "--type", "cert"], timeout=15.0)
        if rc != 0:
            msg = (err or out).strip() or direct_err or "No smartcard detected in PC/SC reader."
            return {
                "ok": False,
                "error": mask_sensitive_id(msg),
                "certificates": [],
                "constitution": dict(CONSTITUTIONAL_INVARIANTS),
            }
        discovered: list[tuple[str, str]] = []
        cur_label, cur_id = "", ""
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("Certificate Object"):
                if cur_id:
                    discovered.append((cur_id, cur_label))
                cur_label, cur_id = "", ""
            elif s.startswith("label:"):
                cur_label = s.split(":", 1)[1].strip()
            elif s.startswith("ID:"):
                cur_id = s.split(":", 1)[1].strip().lower()
        if cur_id:
            discovered.append((cur_id, cur_label))
        with tempfile.TemporaryDirectory(prefix="gem-cac-read-") as td:
            work = Path(td)
            for cid, clabel in discovered:
                der_path = work / f"cert_{cid}.der"
                r2, _, _ = _run_cmd(
                    base_cmd + ["--read-object", "--type", "cert", "--id", cid, "-o", str(der_path)],
                    timeout=12.0,
                )
                if r2 == 0 and der_path.is_file():
                    raw_items.append((cid, clabel, der_path.read_bytes()))

    if not raw_items:
        return {
            "ok": False,
            "error": mask_sensitive_id(direct_err) if direct_err else "No smartcard detected in PC/SC reader.",
            "certificates": [],
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }

    certs: list[dict[str, Any]] = []
    for cid, clabel, der_bytes in raw_items:
        try:
            parsed = parse_x509_certificate(der_bytes, slot_id=cid, label=clabel)
            parsed["chain_verification"] = verify_x509_pem_chain(parsed["pem"], dod_ca_dir=dod_ca_dir)
            certs.append(parsed)
        except Exception:
            continue

    return {
        "ok": True,
        "checked_at": _now_utc_iso(),
        "pkcs11_module": mod,
        "certificate_count": len(certs),
        "certificates": certs,
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def is_any_smartcard_inserted() -> bool:
    """Ultra-lightweight (~10ms) read-only PC/SC presence check without resetting the card."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False
    if shutil.which("opensc-tool") is not None:
        rc, out, _ = _run_cmd(["opensc-tool", "--list-readers"], timeout=4.0)
        if rc == 0:
            return any(re.match(r"^\s*\d+\s+Yes\b", ln) for ln in out.splitlines())
    try:
        from smartcard.System import readers as pcsc_readers
        for rdr in pcsc_readers():
            try:
                conn = rdr.createConnection()
                conn.connect()
                atr = conn.getATR()
                conn.disconnect()
                if atr:
                    return True
            except Exception:
                continue
        return False
    except Exception:
        return False


def get_smartcard_presence_status(*, allow_in_tests: bool = False) -> dict[str, Any]:
    """Read-only zero-PIN PC/SC reader & smartcard insertion status for live Login UI."""
    if not allow_in_tests and (os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1"):
        return {"reader_present": False, "card_present": False, "reader_name": ""}
    if shutil.which("opensc-tool") is not None:
        rc, out, _ = _run_cmd(["opensc-tool", "--list-readers"], timeout=3.5)
        if rc == 0:
            first_reader = ""
            for ln in out.splitlines():
                m = re.match(r"^\s*\d+\s+(Yes|No)\s+(.*)$", ln)
                if m:
                    rname = m.group(2).strip()
                    if not first_reader:
                        first_reader = rname
                    if m.group(1) == "Yes":
                        return {"reader_present": True, "card_present": True, "reader_name": rname}
            if first_reader:
                return {"reader_present": True, "card_present": False, "reader_name": first_reader}
            return {"reader_present": False, "card_present": False, "reader_name": ""}
    present = is_any_smartcard_inserted()
    return {"reader_present": present, "card_present": present, "reader_name": "PC/SC Smartcard Reader" if present else ""}


def check_enrolled_card_present(
    expected_sha256: str,
    *,
    cert_id: str = "01",
    pkcs11_module: str | Path | None = None,
) -> dict[str, Any]:
    """Fast read-only zero-PIN check confirming whether the enrolled CAC is currently inserted."""
    exp = str(expected_sha256 or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", exp):
        return {"present": False, "reason": "invalid_expected_fingerprint"}
    mod = detect_pkcs11_module(pkcs11_module)
    if not mod:
        return {"present": False, "reason": "pkcs11_unavailable"}

    want_id = str(cert_id or "01").strip().lower()
    try:
        items = _pkcs11_read_certs_direct(mod)
    except Exception:
        items = []
    if not items:
        return {"present": False, "reason": "card_absent"}
    for cid, _lbl, der in items:
        if cid == want_id:
            actual = sha256_bytes(der)
            matched = hmac.compare_digest(actual, exp)
            return {
                "present": matched,
                "reason": "matched_enrolled_cac" if matched else "different_card_inserted",
                "actual_sha256_prefix": actual[:16],
            }
    return {"present": False, "reason": "slot_not_found"}


def validate_pin_locally(pin: str) -> tuple[bool, str]:
    """Pre-validate smartcard PIN format locally BEFORE ever touching the hardware retry counter."""
    if not isinstance(pin, str) or not pin:
        return False, "Enter your smartcard PIN (GEM never auto-retries PINs)."
    if len(pin) < MIN_PIN_LEN or len(pin) > MAX_PIN_LEN:
        return False, f"PIN length must be between {MIN_PIN_LEN} and {MAX_PIN_LEN} characters."
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in pin):
        return False, "PIN contains unsupported whitespace or control characters."
    return True, ""


def _raw_ecdsa_to_der(raw_sig: bytes, key_bits: int) -> bytes:
    """Convert raw PKCS#11 r||s ECDSA signature bytes to ASN.1 DER if not already DER."""
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    coord_len = (key_bits + 7) // 8
    if len(raw_sig) == 2 * coord_len:
        r_val = int.from_bytes(raw_sig[:coord_len], "big")
        s_val = int.from_bytes(raw_sig[coord_len:], "big")
        return encode_dss_signature(r_val, s_val)
    return raw_sig


def _verify_signature_against_cert(cert_pem: str, payload: bytes, signature: bytes) -> tuple[bool, str]:
    """Verify RSA-PKCS1v15-SHA256 or ECDSA-SHA256 signature against an X.509 certificate's public key."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

    cert = x509.load_pem_x509_certificate(cert_pem.encode("utf-8"))
    pub = cert.public_key()
    try:
        if isinstance(pub, rsa.RSAPublicKey):
            pub.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
            return True, "SHA256-RSA-PKCS verified"
        if isinstance(pub, ec.EllipticCurvePublicKey):
            der_sig = _raw_ecdsa_to_der(signature, pub.key_size)
            pub.verify(der_sig, payload, ec.ECDSA(hashes.SHA256()))
            return True, f"ECDSA-SHA256 ({pub.curve.name}) verified"
        return False, f"Unsupported certificate public key type: {type(pub).__name__}"
    except Exception as exc:
        return False, f"Cryptographic signature verification failed: {exc}"


def _pkcs11_sign_payload(
    payload: bytes,
    *,
    cert_id: str,
    pin: str,
    key_algorithm: str,
    pkcs11_module: str,
    slot: str | int | None = None,
    require_login: bool = True,
) -> bytes:
    """Invoke OpenSC pkcs11-tool to sign payload using hardware key without exposing PIN in argv."""
    mech = "ECDSA-SHA256" if "ECDSA" in key_algorithm.upper() else "SHA256-RSA-PKCS"
    with tempfile.TemporaryDirectory(prefix="gem-cac-chal-") as td:
        work = Path(td)
        in_file = work / "challenge.bin"
        out_file = work / "signature.bin"
        in_file.write_bytes(payload)
        os.chmod(in_file, 0o600)

        cmd = ["pkcs11-tool", "--module", pkcs11_module]
        if slot is not None and str(slot).strip():
            cmd.extend(["--slot", str(slot).strip()])
        if require_login:
            cmd.extend(["--login", "--pin", "env:GEM_CAC_PIN"])
        cmd.extend([
            "--id", str(cert_id),
            "--sign",
            "--mechanism", mech,
            "--input-file", str(in_file),
            "--output-file", str(out_file),
        ])

        child_env = dict(os.environ)
        if require_login:
            child_env["GEM_CAC_PIN"] = pin
        try:
            rc, out, err = _run_cmd(cmd, env=child_env, timeout=20.0)
        finally:
            child_env.pop("GEM_CAC_PIN", None)

        if rc != 0 or not out_file.is_file():
            detail = (err or out).strip()
            if "CKR_PIN_INCORRECT" in detail:
                raise CacVerifierError("Smartcard PIN incorrect. Warning: CAC locks after 3 consecutive wrong PINs.")
            if "CKR_PIN_LOCKED" in detail:
                raise CacVerifierError("Smartcard PIN is locked (CKR_PIN_LOCKED). Reset via DEERS/RAPIDS.")
            if "CKR_TOKEN_NOT_PRESENT" in detail or "No slot" in detail:
                raise CacVerifierError("Smartcard not detected in reader. Insert your CAC and try again.")
            raise CacVerifierError(f"Hardware PKCS#11 signature failed: {mask_sensitive_id(detail or 'unknown error')}")
        return out_file.read_bytes()


def verify_cac_hardware_possession(
    expected_cert_pem: str,
    *,
    pin: str = "",
    cert_id: str = "01",
    slot: str | int | None = None,
    profile_id: str = "",
    pkcs11_module: str | Path | None = None,
    require_unexpired: bool = False,
    dod_ca_dir: str | Path | None = None,
    extra_ca_pem: str | None = None,
    crl_dir: str | Path | None = None,
    enforce_crl: bool = True,
    enforce_nist_800_78: bool = True,
    session_epoch: int = 0,
    require_login: bool = True,
    signer_fn: Callable[[bytes, str, str], bytes] | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Prove live hardware possession of the enrolled CAC private key via CSPRNG challenge-response.

    Enforces NIST SP 800-78-5 algorithm compliance, offline RFC 5280 CRL revocation gating,
    temporal validity (when required), domain-separated CSPRNG challenges, and single-use
    anti-replay nonce tracking BEFORE ever touching a smartcard PIN retry counter.
    """
    from .gem_auth_hardening import consume_unique_challenge_nonce

    ledger = audit_ledger or CacAuditLedger()
    try:
        cert_info = parse_x509_certificate(expected_cert_pem.encode("utf-8"), slot_id=cert_id)
    except Exception as exc:
        return {"ok": False, "error": f"Invalid enrolled certificate PEM: {exc}", "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    chain = verify_x509_pem_chain(
        expected_cert_pem,
        dod_ca_dir=dod_ca_dir,
        extra_ca_pem=extra_ca_pem,
        crl_dir=crl_dir,
    )
    if enforce_nist_800_78 and (not cert_info.get("nist_800_78_compliant", True) or chain.get("status") == "ALGORITHM_NON_COMPLIANT"):
        msg = "Enrolled certificate fails NIST SP 800-78-5 cryptographic algorithm compliance (rejected before PIN)."
        ledger.append("cac_verify_failed", profile_id=profile_id, ok=False, detail=msg, cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": msg, "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    if enforce_crl and chain.get("status") == "REVOKED_CERTIFICATE":
        msg = "Enrolled CAC certificate is REVOKED by local offline CRL (unlock blocked before PIN)."
        ledger.append("cac_verify_revoked", profile_id=profile_id, ok=False, detail=msg, cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": msg, "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    if require_unexpired and (cert_info["is_expired"] or cert_info["is_not_yet_valid"]):
        msg = f"Enrolled certificate is outside validity dates ({cert_info['not_before']} to {cert_info['not_after']})."
        ledger.append("cac_verify_failed", profile_id=profile_id, ok=False, detail=msg, cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": msg, "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    if require_login and signer_fn is None:
        pin_ok, pin_err = validate_pin_locally(pin)
        if not pin_ok:
            return {"ok": False, "error": pin_err, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    nonce_hex = secrets.token_hex(32)
    ts = _now_utc_iso()
    challenge = f"GEM-CAC-CHALLENGE-V2|{profile_id or 'default'}|{int(session_epoch)}|{ts}|{nonce_hex}".encode("utf-8")
    chal_digest = sha256_bytes(challenge)
    if not consume_unique_challenge_nonce(chal_digest):
        msg = "Anti-replay guard rejected duplicate challenge nonce."
        ledger.append("cac_replay_blocked", profile_id=profile_id, ok=False, detail=msg, cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": msg, "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    try:
        if signer_fn is not None:
            sig_bytes = signer_fn(challenge, str(cert_id), pin)
        else:
            mod = detect_pkcs11_module(pkcs11_module)
            if not mod:
                raise CacVerifierError("OpenSC PKCS#11 library not found on this host.")
            # Prefer single-session direct ctypes PKCS#11 signing (zero PIN in argv/env/disk!)
            try:
                sig_bytes = _pkcs11_sign_direct(
                    challenge,
                    expected_sha256=cert_info["sha256_fingerprint"],
                    cert_id=str(cert_id),
                    pin=pin,
                    key_algorithm=cert_info["key_algorithm"],
                    module_path=mod,
                    slot_filter=slot,
                    require_login=require_login,
                )
            except CacVerifierError:
                raise
            except Exception:
                # Fallback to pkcs11-tool with PIN passed strictly via isolated child env var
                pres = check_enrolled_card_present(cert_info["sha256_fingerprint"], cert_id=cert_id, pkcs11_module=mod)
                if not pres.get("present"):
                    reason = pres.get("reason", "card_absent")
                    if reason == "different_card_inserted":
                        raise CacVerifierError("Inserted smartcard does not match this profile's enrolled CAC fingerprint.")
                    raise CacVerifierError("Enrolled CAC smartcard not detected in reader. Insert your CAC first.")
                sig_bytes = _pkcs11_sign_payload(
                    challenge,
                    cert_id=str(cert_id),
                    pin=pin,
                    key_algorithm=cert_info["key_algorithm"],
                    pkcs11_module=mod,
                    slot=slot,
                    require_login=require_login,
                )
    except CacVerifierError as exc:
        ledger.append("cac_verify_failed", profile_id=profile_id, ok=False, detail=str(exc), cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": str(exc), "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    sig_ok, sig_detail = _verify_signature_against_cert(expected_cert_pem, challenge, sig_bytes)
    if not sig_ok:
        ledger.append("cac_verify_failed", profile_id=profile_id, ok=False, detail=sig_detail, cert_sha256=cert_info["sha256_fingerprint"])
        return {"ok": False, "error": sig_detail, "chain_verification": chain, "certificate": cert_info, "constitution": dict(CONSTITUTIONAL_INVARIANTS)}

    ledger.append(
        "cac_verify_ok",
        profile_id=profile_id,
        ok=True,
        detail=f"{sig_detail}; chain={chain['status']}; rev={chain.get('revocation_status', 'unknown')}",
        cert_sha256=cert_info["sha256_fingerprint"],
    )
    return {
        "ok": True,
        "verified_at": ts,
        "challenge_sha256": chal_digest,
        "signature_sha256": sha256_bytes(sig_bytes),
        "signature_detail": sig_detail,
        "certificate": cert_info,
        "chain_verification": chain,
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def generate_recovery_codes(count: int = 4) -> tuple[list[str], list[dict[str, str]]]:
    """Generate single-use high-entropy recovery codes and return (plaintext_once, scrypt_v2_hashes)."""
    from .gem_auth_hardening import hash_password_v2

    n_codes = max(1, min(12, int(count)))
    plaintexts: list[str] = []
    hashes: list[dict[str, str]] = []
    for _ in range(n_codes):
        groups = ["".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(4)) for _ in range(4)]
        code = "-".join(groups)
        norm = code.replace("-", "").upper()
        salt_hex, hash_enc = hash_password_v2(norm)
        plaintexts.append(code)
        hashes.append({"salt": salt_hex, "hash": hash_enc})
    return plaintexts, hashes


def verify_and_consume_recovery_code(
    code: str,
    stored_hashes: list[dict[str, str]],
) -> tuple[bool, list[dict[str, str]]]:
    """Verify a single-use recovery code in constant time (v2 N=65536 + legacy N=16384)."""
    from .gem_auth_hardening import verify_password_compat

    norm = re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()
    if len(norm) < 8 or len(norm) > 64 or not stored_hashes:
        return False, list(stored_hashes or [])
    matched_idx = -1
    for idx, entry in enumerate(stored_hashes):
        if not isinstance(entry, dict):
            continue
        salt_hex = str(entry.get("salt") or "")
        hash_hex = str(entry.get("hash") or "")
        if not salt_hex or not hash_hex:
            continue
        try:
            if verify_password_compat(norm, salt_hex, hash_hex) and matched_idx == -1:
                matched_idx = idx
        except Exception:
            continue
    if matched_idx < 0:
        return False, list(stored_hashes)
    remaining = [h for i, h in enumerate(stored_hashes) if i != matched_idx]
    return True, remaining


class CacAuditLedger:
    """Append-only SHA-384 hash-chained local security ledger (0600, zero PINs logged)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path: Path = Path(path) if path is not None else CAC_AUDIT_LEDGER_PATH

    def _last_hash(self) -> str:
        if not self.path.is_file():
            return "0" * 96
        try:
            lines = [ln.strip() for ln in self.path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                return "0" * 96
            last = json.loads(lines[-1])
            return str(last.get("entry_sha384") or ("0" * 96))
        except Exception:
            return "0" * 96

    def append(
        self,
        event: str,
        *,
        profile_id: str = "",
        ok: bool = True,
        detail: str = "",
        cert_sha256: str = "",
    ) -> dict[str, Any]:
        prev = self._last_hash()
        payload = {
            "ts_utc": _now_utc_iso(),
            "event": str(event)[:64],
            "profile_id": str(profile_id)[:48],
            "ok": bool(ok),
            "detail": mask_sensitive_id(str(detail))[:240],
            "cert_sha256_prefix": str(cert_sha256 or "")[:16],
            "prev_sha384": prev,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload["entry_sha384"] = sha384_bytes(canonical)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, sort_keys=True) + "\n")
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError:
            pass
        return payload

    def read_recent(self, limit: int = 30) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        out: list[dict[str, Any]] = []
        try:
            for ln in self.path.read_text(encoding="utf-8").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    obj = json.loads(ln)
                    if isinstance(obj, dict):
                        out.append(obj)
                except json.JSONDecodeError:
                    continue
        except OSError:
            return []
        return out[-max(1, int(limit)):]

    def verify_chain(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {"ok": True, "entries": 0, "status": "EMPTY_LEDGER"}
        prev = "0" * 96
        count = 0
        try:
            for idx, ln in enumerate(self.path.read_text(encoding="utf-8").splitlines()):
                ln = ln.strip()
                if not ln:
                    continue
                obj = json.loads(ln)
                if not isinstance(obj, dict):
                    return {"ok": False, "entries": count, "status": f"MALFORMED_LINE_{idx}"}
                recorded = str(obj.get("entry_sha384") or "")
                if str(obj.get("prev_sha384") or "") != prev:
                    return {"ok": False, "entries": count, "status": f"CHAIN_BREAK_AT_{idx}"}
                body = {k: v for k, v in obj.items() if k != "entry_sha384"}
                expected = sha384_bytes(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8"))
                if not hmac.compare_digest(recorded, expected):
                    return {"ok": False, "entries": count, "status": f"HASH_MISMATCH_AT_{idx}"}
                prev = recorded
                count += 1
        except Exception as exc:
            return {"ok": False, "entries": count, "status": f"ERROR:{exc}"}
        return {"ok": True, "entries": count, "head_sha384": prev, "status": "CHAIN_VERIFIED"}


# ==============================================================================
# Ablation PDF Signature Toolkit + CAC / DoD Trust Verification Bridge
# ==============================================================================

def _build_temp_nss_with_ca(nss_dir: Path, ca_bundle_pem: str) -> int:
    """Create an ephemeral read-only NSS trust DB populated with trusted CA certificates."""
    nss_dir.mkdir(parents=True, exist_ok=True)
    rc, _, err = _run_cmd(["certutil", "-N", "-d", f"sql:{nss_dir}", "--empty-password"])
    if rc != 0:
        raise CacVerifierError(f"certutil failed to create temporary NSS DB: {err.strip()}")
    if not ca_bundle_pem:
        return 0
    pem_blocks = re.findall(
        r"-----BEGIN CERTIFICATE-----[\s\S]+?-----END CERTIFICATE-----",
        ca_bundle_pem,
    )
    loaded = 0
    for idx, block in enumerate(pem_blocks):
        cfile = nss_dir / f"ca_{idx}.pem"
        cfile.write_text(block + "\n", encoding="utf-8")
        r2, _, _ = _run_cmd([
            "certutil", "-A", "-d", f"sql:{nss_dir}",
            "-n", f"gem-trust-ca-{idx}",
            "-t", "CT,C,C",
            "-i", str(cfile),
        ])
        cfile.unlink(missing_ok=True)
        if r2 == 0:
            loaded += 1
    return loaded


def _extract_pdf_signer_certs(pdf_path: Path, work_dir: Path) -> list[dict[str, Any]]:
    """Extract embedded CMS signing certificates from a signed PDF using pdfsig -dump + openssl."""
    rc, _, _ = _run_cmd(["pdfsig", "-dump", str(pdf_path)], cwd=work_dir)
    if rc != 0:
        return []
    sig_files = sorted(work_dir.glob(f"{pdf_path.name}.sig*"))
    extracted: list[dict[str, Any]] = []
    for sf in sig_files:
        rc2, out2, _ = _run_cmd(["openssl", "pkcs7", "-inform", "DER", "-in", str(sf), "-print_certs"])
        if rc2 != 0:
            continue
        blocks = re.findall(
            r"-----BEGIN CERTIFICATE-----[\s\S]+?-----END CERTIFICATE-----",
            out2,
        )
        for blk in blocks:
            try:
                parsed = parse_x509_certificate((blk + "\n").encode("utf-8"))
                # Skip pure CA certs (keyCertSign) when picking leaf signers; keep all if only 1
                extracted.append(parsed)
            except Exception:
                continue
    return extracted


def verify_source_record(source_path: str | Path, record_path: str | Path) -> dict[str, Any]:
    """Verify an Ablation pdf-signature-toolkit LaTeX source integrity record."""
    sp = Path(source_path)
    rp = Path(record_path)
    if not sp.is_file():
        raise CacVerifierError(f"Source file not found: {sp}")
    if not rp.is_file():
        raise CacVerifierError(f"Signature record not found: {rp}")
    raw = sp.read_bytes()
    raw.decode("utf-8")
    record = json.loads(rp.read_text(encoding="utf-8"))
    if record.get("signature_version") != 1 or record.get("algorithm") != "SHA-256":
        raise CacVerifierError("Unsupported source-signature record format.")
    if record.get("payload_scope") != PAYLOAD_SCOPE:
        raise CacVerifierError("Unexpected source payload scope.")
    matches = list(SOURCE_SECTION_RE.finditer(raw))
    if len(matches) != 1:
        raise CacVerifierError("LaTeX source must contain exactly one Source signature section.")
    payload = raw[:matches[0].start()]
    payload_hash = sha256_bytes(payload)
    source_hash = sha256_bytes(raw)
    if not hmac.compare_digest(payload_hash, str(record.get("payload_sha256") or "")):
        raise CacVerifierError("LaTeX source payload SHA-256 does not match the signature record.")
    if not hmac.compare_digest(source_hash, str(record.get("signed_source_sha256") or "")):
        raise CacVerifierError("Complete LaTeX source SHA-256 does not match the signature record.")
    return {
        "verified": True,
        "source": sp.name,
        "signer": record.get("signer"),
        "timestamp_utc": record.get("timestamp_utc"),
        "payload_sha256": payload_hash,
        "signed_source_sha256": source_hash,
    }


def verify_pdf_signature(
    pdf_path: str | Path,
    *,
    record_path: str | Path | None = None,
    source_path: str | Path | None = None,
    certificate_path: str | Path | None = None,
    detached_path: str | Path | None = None,
    expected_attachments: int | None = None,
    dod_ca_dir: str | Path | None = None,
    custom_ca_pem: str | None = None,
    no_cert_validation: bool = False,
    ocsp: bool = False,
    expected_cac_sha256: str | None = None,
    check_inserted_cac: bool = True,
    pkcs11_module: str | Path | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Verify a signed PDF via Ablation pdf-signature-toolkit + offline DoD CA & CAC matching."""
    pp = Path(pdf_path)
    if not pp.is_file():
        return {
            "ok": False,
            "verdict": "FILE_NOT_FOUND",
            "error": f"PDF file not found: {pp}",
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }
    if shutil.which("pdfsig") is None or shutil.which("openssl") is None:
        return {
            "ok": False,
            "verdict": "TOOLS_MISSING",
            "error": "Requires pdfsig (poppler-utils) and openssl installed.",
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }

    pdf_h256 = sha256_file(pp)
    pdf_h384 = sha384_file(pp)
    errors: list[str] = []
    warnings: list[str] = []

    bundle_pem, ca_count, bundle_src = _collect_ca_pem_bundle(
        dod_ca_dir=dod_ca_dir,
        extra_ca_pem=custom_ca_pem,
        include_system_ca=False,
    )

    with tempfile.TemporaryDirectory(prefix="gem-pdf-verify-") as td:
        work = Path(td)
        cmd = ["pdfsig"]
        if no_cert_validation:
            cmd.append("-nocert")
        if not ocsp:
            cmd.append("-no-ocsp")
        if not no_cert_validation and bundle_pem and shutil.which("certutil"):
            nss_dir = work / "nss"
            try:
                _build_temp_nss_with_ca(nss_dir, bundle_pem)
                cmd.extend(["-nssdir", f"sql:{nss_dir}"])
            except CacVerifierError as exc:
                warnings.append(str(exc))
        cmd.append(str(pp))

        rc, out, err = _run_cmd(cmd, timeout=20.0)
        combined = (out + "\n" + err).strip()

        sig_headers = re.findall(r"(?m)^Signature #\d+:", combined)
        if not sig_headers:
            res = {
                "ok": False,
                "verdict": "UNSIGNED_PDF",
                "pdf": pp.name,
                "pdf_sha256": pdf_h256,
                "pdf_sha384": pdf_h384,
                "signature_count": 0,
                "error": "No digital signatures found in this PDF.",
                "constitution": dict(CONSTITUTIONAL_INVARIANTS),
            }
            if audit_ledger is not None:
                audit_ledger.append("pdf_verify", ok=False, detail=f"{pp.name}: UNSIGNED_PDF")
            return res

        def _field(name: str) -> str:
            m = re.search(rf"(?m)^\s*- {re.escape(name)}:\s*(.*?)\s*$", combined)
            return m.group(1).strip() if m else ""

        sig_val = _field("Signature Validation")
        cert_val = _field("Certificate Validation") or "not_checked"
        sig_type = _field("Signature Type")
        hash_algo = _field("Signing Hash Algorithm")
        common_name = _field("Signer Certificate Common Name")
        distinguished_name = _field("Signer full Distinguished Name")
        signing_time = _field("Signing Time")
        field_name = _field("Signature Field Name")
        signed_ranges = _field("Signed Ranges")
        total_doc = "Total document signed" in combined

        crypto_valid = sig_val == "Signature is Valid."
        if not crypto_valid:
            errors.append(f"Cryptographic signature validation failed: {sig_val or 'invalid'}")
        if sig_type not in ("adbe.pkcs7.detached", "ETSI.CAdES.detached", "adbe.pkcs7.sha1"):
            warnings.append(f"Non-standard signature subfilter: {sig_type or 'unknown'}")
        if hash_algo not in ("SHA-256", "SHA-384", "SHA-512"):
            warnings.append(f"Weak or non-SHA2 hash algorithm: {hash_algo or 'unknown'}")
        if not total_doc:
            errors.append("PDF signature does not cover the total document (possible post-signing modification).")

        # Attachment count (Ablation pdf-signature-toolkit parity)
        attach_cnt: int | None = None
        if shutil.which("pdfdetach"):
            rc_a, out_a, _ = _run_cmd(["pdfdetach", "-list", str(pp)])
            m_a = re.search(r"(?m)^(\d+) embedded files", out_a)
            if rc_a == 0 and m_a:
                attach_cnt = int(m_a.group(1))
        if expected_attachments is not None and attach_cnt != expected_attachments:
            errors.append(f"Expected {expected_attachments} attachments, found {attach_cnt}.")

        # Extract embedded leaf signing certificate(s) from CMS
        embedded_certs = _extract_pdf_signer_certs(pp, work)
        leaf_cert: dict[str, Any] | None = None
        for ec in embedded_certs:
            if "keyCertSign" not in (ec.get("key_usages") or []):
                leaf_cert = ec
                break
        if leaf_cert is None and embedded_certs:
            leaf_cert = embedded_certs[0]

        chain_check: dict[str, Any] | None = None
        if leaf_cert is not None:
            chain_check = verify_x509_pem_chain(
                leaf_cert["pem"],
                dod_ca_dir=dod_ca_dir,
                extra_ca_pem=custom_ca_pem,
            )

        # Optional Ablation .signature.json record & LaTeX source & .pem & .p7s checks
        record_verified = False
        if record_path is not None and Path(record_path).is_file():
            try:
                rec = json.loads(Path(record_path).read_text(encoding="utf-8"))
                pdf_rec = rec.get("pdf") or {}
                if pdf_rec.get("sha256") and not hmac.compare_digest(pdf_h256, str(pdf_rec["sha256"])):
                    errors.append("Signed PDF SHA-256 does not match .signature.json record.")
                elif pdf_rec.get("total_document_signed") is False:
                    errors.append("Signature record does not assert total-document coverage.")
                else:
                    record_verified = True
            except Exception as exc:
                errors.append(f"Invalid signature record JSON: {exc}")

        source_verified = False
        if source_path is not None and record_path is not None:
            try:
                verify_source_record(source_path, record_path)
                source_verified = True
            except CacVerifierError as exc:
                errors.append(str(exc))

        if certificate_path is not None and Path(certificate_path).is_file():
            try:
                ext_cert = parse_x509_certificate(Path(certificate_path).read_bytes())
                if common_name and ext_cert["common_name"] != common_name:
                    errors.append("External certificate Common Name does not match PDF signer.")
                if leaf_cert and not hmac.compare_digest(ext_cert["sha256_fingerprint"], leaf_cert["sha256_fingerprint"]):
                    errors.append("External certificate SHA-256 fingerprint does not match embedded PDF signer cert.")
            except Exception as exc:
                errors.append(f"External certificate error: {exc}")

        if detached_path is not None and Path(detached_path).is_file():
            rc_c, _, err_c = _run_cmd(["openssl", "cms", "-inform", "DER", "-in", str(detached_path), "-cmsout", "-print"])
            if rc_c != 0:
                errors.append(f"Detached CMS .p7s inspection failed: {err_c.strip()}")

        # Cross-check signer fingerprint against enrolled GEM Profile CAC and/or inserted live CAC
        matches_enrolled = False
        matches_inserted = False
        matched_slot = ""
        leaf_fp = str((leaf_cert or {}).get("sha256_fingerprint") or "").lower()
        if leaf_fp and expected_cac_sha256:
            exp_clean = str(expected_cac_sha256).strip().lower()
            if len(exp_clean) == 64:
                matches_enrolled = hmac.compare_digest(leaf_fp, exp_clean)

        if leaf_fp and check_inserted_cac:
            live = list_cac_certificates(pkcs11_module=pkcs11_module, dod_ca_dir=dod_ca_dir)
            if live.get("ok"):
                for lc in live.get("certificates") or []:
                    lfp = str(lc.get("sha256_fingerprint") or "").lower()
                    if len(lfp) == 64 and hmac.compare_digest(leaf_fp, lfp):
                        matches_inserted = True
                        matched_slot = str(lc.get("slot_id") or "")
                        break

        chain_status = str((chain_check or {}).get("status") or "UNKNOWN")
        if errors:
            verdict = "TAMPERED_OR_INVALID"
            ok = False
        elif chain_status in ("VALID_DOD_CHAIN", "VALID_CUSTOM_CA_CHAIN"):
            verdict = "VERIFIED_TRUSTED_CAC"
            ok = True
        elif chain_status in ("EXPIRED_DOD_CHAIN", "EXPIRED_CUSTOM_CA_CHAIN"):
            verdict = "VERIFIED_EXPIRED_DOD_CAC"
            ok = True
            warnings.append(
                "PDF cryptographic signature and DoD CA chain are valid, but the signing certificate is now past its expiration date."
            )
        else:
            verdict = "VERIFIED_CRYPTO_SELF_SIGNED"
            ok = True if (no_cert_validation or crypto_valid) else False
            if not no_cert_validation:
                warnings.append(f"Document integrity verified, but CA chain status is {chain_status}.")

        res = {
            "ok": ok,
            "verdict": verdict,
            "pdf": pp.name,
            "pdf_sha256": pdf_h256,
            "pdf_sha384": pdf_h384,
            "signature_count": len(sig_headers),
            "attachments": attach_cnt,
            "record_verified": record_verified,
            "source_verified": source_verified,
            "matches_enrolled_profile_cac": matches_enrolled,
            "matches_inserted_cac": matches_inserted,
            "matched_cac_slot": matched_slot,
            "ca_bundle_source": bundle_src,
            "ca_bundle_certs": ca_count,
            "signature": {
                "field_name": field_name,
                "common_name": common_name,
                "common_name_masked": mask_sensitive_id(common_name),
                "distinguished_name": distinguished_name,
                "distinguished_name_masked": mask_sensitive_id(distinguished_name),
                "signing_time_reported": signing_time,
                "hash_algorithm": hash_algo,
                "signature_type": sig_type,
                "signed_ranges": signed_ranges,
                "total_document_signed": total_doc,
                "signature_validation": sig_val,
                "certificate_validation": cert_val,
            },
            "signer_certificate": leaf_cert,
            "chain_verification": chain_check,
            "errors": errors,
            "warnings": warnings,
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }
        if audit_ledger is not None:
            audit_ledger.append(
                "pdf_verify",
                ok=ok,
                detail=f"{pp.name}: {verdict} (signer={mask_sensitive_id(common_name)})",
                cert_sha256=leaf_fp,
            )
        return res


def sign_pdf_document(
    pdf_path: str | Path,
    output_path: str | Path,
    *,
    mode: str = "self_signed",
    signer: str = "GEM Verified Signer",
    signer_id: str | None = None,
    organization: str = "Nuclide Research",
    country: str = "US",
    days: int = 365,
    pkcs12_path: str | Path | None = None,
    pkcs12_password: str | None = None,
    nickname: str | None = None,
    cac_pin: str = "",
    cac_cert_id: str = "02",
    pkcs11_module: str | Path | None = None,
    field_name: str | None = None,
    reason: str = "GEM CAC Document Integrity & Verification",
    certificate_path: str | Path | None = None,
    detached_path: str | Path | None = None,
    record_path: str | Path | None = None,
    force: bool = False,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Sign an unsigned PDF using self-signed RSA-3072, PKCS#12, or live CAC PKCS#11 hardware."""
    pp = Path(pdf_path)
    out_p = Path(output_path)
    if not pp.is_file():
        raise CacVerifierError(f"Input PDF not found: {pp}")
    if out_p.resolve() == pp.resolve():
        raise CacVerifierError("Output signed PDF path must differ from input PDF.")
    if out_p.exists() and not force:
        raise CacVerifierError(f"Output PDF already exists (pass force=True to overwrite): {out_p}")
    for req in ("openssl", "pdfsig", "certutil"):
        if shutil.which(req) is None:
            raise CacVerifierError(f"Missing required CLI tool: {req}")

    cert_out = Path(certificate_path) if certificate_path else out_p.with_name(out_p.stem + "-cert.pem")
    p7s_out = Path(detached_path) if detached_path else out_p.with_suffix(".p7s")
    rec_out = Path(record_path) if record_path else out_p.with_suffix(".signature.json")

    with tempfile.TemporaryDirectory(prefix="gem-pdf-sign-") as td:
        work = Path(td)
        nss = work / "nss"
        nss.mkdir()
        rc_n, _, err_n = _run_cmd(["certutil", "-N", "-d", f"sql:{nss}", "--empty-password"])
        if rc_n != 0:
            raise CacVerifierError(f"certutil NSS init failed: {err_n.strip()}")

        nick = nickname or "gem-pdf-signer"
        pub_cert_path = work / "signing-cert.pem"
        signed_tmp = work / "signed.pdf"
        pw_file: Path | None = None
        pdfsig_extra: list[str] = []

        if mode == "self_signed":
            if shutil.which("pk12util") is None:
                raise CacVerifierError("Missing required CLI tool: pk12util")
            ident = f"{signer} [{signer_id}]" if signer_id else signer
            if any(ord(c) < 32 or c == "/" for c in ident):
                raise CacVerifierError("Invalid characters in signer name.")
            key_path = work / "key.pem"
            bundle = work / "signer.p12"
            pw_file = work / "p12.pw"
            empty_pw = work / "empty.pw"
            pw_file.write_text(secrets.token_urlsafe(32) + "\n", encoding="utf-8")
            empty_pw.write_bytes(b"\n")
            os.chmod(pw_file, 0o600)
            os.chmod(empty_pw, 0o600)
            subj = f"/CN={ident}/O={organization}/C={country}"
            rc1, _, e1 = _run_cmd([
                "openssl", "req", "-x509", "-newkey", "rsa:3072", "-sha256",
                "-days", str(max(1, int(days))), "-nodes", "-subj", subj,
                "-keyout", str(key_path), "-out", str(pub_cert_path),
                "-addext", "basicConstraints=critical,CA:FALSE",
                "-addext", "keyUsage=critical,digitalSignature,nonRepudiation",
            ])
            if rc1 != 0:
                raise CacVerifierError(f"openssl req failed: {e1.strip()}")
            rc2, _, e2 = _run_cmd([
                "openssl", "pkcs12", "-export", "-out", str(bundle),
                "-inkey", str(key_path), "-in", str(pub_cert_path),
                "-name", nick, "-passout", f"file:{pw_file}",
            ])
            if rc2 != 0:
                raise CacVerifierError(f"openssl pkcs12 failed: {e2.strip()}")
            rc3, _, e3 = _run_cmd([
                "pk12util", "-i", str(bundle), "-d", f"sql:{nss}",
                "-k", str(empty_pw), "-w", str(pw_file),
            ])
            if rc3 != 0:
                raise CacVerifierError(f"pk12util import failed: {e3.strip()}")

        elif mode == "pkcs12":
            if shutil.which("pk12util") is None:
                raise CacVerifierError("Missing required CLI tool: pk12util")
            if not pkcs12_path or not Path(pkcs12_path).is_file():
                raise CacVerifierError("Valid PKCS#12 file path is required.")
            if not nick:
                raise CacVerifierError("Certificate nickname is required for PKCS#12 mode.")
            pw_file = work / "p12.pw"
            empty_pw = work / "empty.pw"
            pw_file.write_text((pkcs12_password or "") + "\n", encoding="utf-8")
            empty_pw.write_bytes(b"\n")
            os.chmod(pw_file, 0o600)
            os.chmod(empty_pw, 0o600)
            rc1, _, e1 = _run_cmd([
                "openssl", "pkcs12", "-in", str(pkcs12_path), "-clcerts", "-nokeys",
                "-out", str(pub_cert_path), "-passin", f"file:{pw_file}",
            ])
            if rc1 != 0:
                raise CacVerifierError(f"Could not read PKCS#12 certificate: {e1.strip()}")
            rc2, _, e2 = _run_cmd([
                "pk12util", "-i", str(pkcs12_path), "-d", f"sql:{nss}",
                "-k", str(empty_pw), "-w", str(pw_file),
            ])
            if rc2 != 0:
                raise CacVerifierError(f"pk12util import failed: {e2.strip()}")

        elif mode == "cac":
            raise CacVerifierError(
                "Zero-argv PIN policy (NIST SP 800-218 / CISA Secure by Design): GEM refuses to pass a "
                "CAC smartcard PIN on pdfsig -kpw argv. Use sign_file_detached_cac() for zero-argv in-process "
                "PKCS#11 hardware attestation (.cac.sig.json) or sign_pdf_document(mode='self_signed'|'pkcs12')."
            )
        else:
            raise CacVerifierError(f"Unsupported PDF signing mode: {mode}")

        sig_field = field_name or f"GEM_CAC_SIG_{secrets.token_hex(3).upper()}"
        sign_cmd = [
            "pdfsig", "-nocert", "-no-ocsp",
            "-nssdir", f"sql:{nss}",
            "-nick", nick,
            *pdfsig_extra,
            "-add-signature",
            "-new-signature-field-name", sig_field,
            "-digest", "SHA256",
            "-reason", reason,
            str(pp), str(signed_tmp),
        ]
        rc_s, out_s, err_s = _run_cmd(sign_cmd, timeout=30.0)
        if rc_s != 0 or not signed_tmp.is_file():
            raise CacVerifierError(f"pdfsig signing failed: {mask_sensitive_id((err_s or out_s).strip())}")

        # Export detached .p7s and verify before writing outputs atomically
        _run_cmd(["pdfsig", "-dump", str(signed_tmp)], cwd=work)
        detached_tmp = work / "signed.pdf.sig0"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(signed_tmp, out_p)
        if pub_cert_path.is_file():
            shutil.copy2(pub_cert_path, cert_out)
        if detached_tmp.is_file():
            shutil.copy2(detached_tmp, p7s_out)

        cert_parsed = parse_x509_certificate(pub_cert_path.read_bytes()) if pub_cert_path.is_file() else {}
        ver = verify_pdf_signature(out_p, no_cert_validation=(mode == "self_signed"), check_inserted_cac=False)
        record = {
            "signature_version": 1,
            "algorithm": "SHA-256",
            "mode": mode,
            "signer": cert_parsed.get("common_name") or signer,
            "pdf": {
                "file": out_p.name,
                "sha256": sha256_file(out_p),
                "sha384": sha384_file(out_p),
                "signature_type": "adbe.pkcs7.detached",
                "total_document_signed": bool((ver.get("signature") or {}).get("total_document_signed")),
                "certificate_file": cert_out.name,
                "certificate_sha256_fingerprint": cert_parsed.get("sha256_fingerprint", ""),
                "signature_file": p7s_out.name if p7s_out.is_file() else "",
                "verification_utc": _now_utc_iso(),
            },
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }
        rec_out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if audit_ledger is not None:
            audit_ledger.append(
                "pdf_signed",
                ok=bool(ver.get("ok")),
                detail=f"{out_p.name} ({mode})",
                cert_sha256=str(cert_parsed.get("sha256_fingerprint") or ""),
            )
        return {
            "ok": bool(ver.get("ok")),
            "mode": mode,
            "signed_pdf": str(out_p),
            "certificate_pem": str(cert_out),
            "detached_p7s": str(p7s_out) if p7s_out.is_file() else "",
            "record_json": str(rec_out),
            "verification": ver,
            "regulatory": dict(REGULATORY_BOUNDARIES),
            "constitution": dict(CONSTITUTIONAL_INVARIANTS),
        }


def sign_file_detached_cac(
    target_path: str | Path,
    *,
    pin: str = "",
    cert_id: str = "02",
    output_path: str | Path | None = None,
    pkcs11_module: str | Path | None = None,
    dod_ca_dir: str | Path | None = None,
    reason: str = "GEM Hardware CAC Document Attestation",
    signer_cert_pem: str | None = None,
    signer_fn: Callable[[bytes, str, str], bytes] | None = None,
    audit_ledger: CacAuditLedger | None = None,
) -> dict[str, Any]:
    """Sign any PDF or artifact via zero-argv in-process ctypes PKCS#11 C_Sign (.cac.sig.json)."""
    import base64

    tp = Path(target_path)
    if not tp.is_file():
        raise CacVerifierError(f"Target file not found: {tp}")
    out_p = Path(output_path) if output_path else tp.with_name(tp.name + ".cac.sig.json")

    file_h256 = sha256_file(tp)
    file_h384 = sha384_file(tp)
    ts = _now_utc_iso()

    cert_pem = signer_cert_pem or ""
    if not cert_pem:
        live = list_cac_certificates(pkcs11_module=pkcs11_module, dod_ca_dir=dod_ca_dir)
        if not live.get("ok"):
            raise CacVerifierError(str(live.get("error") or "No CAC smartcard detected."))
        chosen = next((c for c in live.get("certificates") or [] if c.get("slot_id") == str(cert_id).lower()), None)
        if chosen is None:
            raise CacVerifierError(f"CAC slot {cert_id} certificate not found on inserted smartcard.")
        cert_pem = str(chosen["pem"])

    cert_info = parse_x509_certificate(cert_pem.encode("utf-8"), slot_id=cert_id)
    if not cert_info["nist_800_78_compliant"]:
        raise CacVerifierError("Signing certificate failed NIST SP 800-78-5 check: " + "; ".join(cert_info["nist_800_78_issues"]))

    signed_payload = (
        f"GEM-CAC-FILE-ATTEST-V1|{tp.name}|{tp.stat().st_size}|{file_h256}|{file_h384}|{ts}|{reason}"
    ).encode("utf-8")

    if signer_fn is not None:
        sig_bytes = signer_fn(signed_payload, str(cert_id), pin)
    else:
        pin_ok, pin_err = validate_pin_locally(pin)
        if not pin_ok:
            raise CacVerifierError(pin_err)
        mod = detect_pkcs11_module(pkcs11_module)
        if not mod:
            raise CacVerifierError("OpenSC PKCS#11 library not found.")
        sig_bytes = _pkcs11_sign_direct(
            signed_payload,
            expected_sha256=cert_info["sha256_fingerprint"],
            cert_id=str(cert_id),
            pin=pin,
            key_algorithm=cert_info["key_algorithm"],
            module_path=mod,
            require_login=True,
        )

    sig_ok, sig_detail = _verify_signature_against_cert(cert_pem, signed_payload, sig_bytes)
    if not sig_ok:
        raise CacVerifierError(f"Self-check after hardware signing failed: {sig_detail}")

    chain = verify_x509_pem_chain(cert_pem, dod_ca_dir=dod_ca_dir)
    attestation = {
        "contract": "gem-cac-detached-attestation/v1",
        "signed_at_utc": ts,
        "reason": reason,
        "file": {
            "name": tp.name,
            "bytes": tp.stat().st_size,
            "sha256": file_h256,
            "sha384": file_h384,
        },
        "payload_text": signed_payload.decode("utf-8"),
        "signature_b64": base64.b64encode(sig_bytes).decode("ascii"),
        "signature_algorithm": sig_detail,
        "signer": {
            "slot_id": cert_info["slot_id"],
            "role": cert_info["role"],
            "common_name_masked": cert_info["common_name_masked"],
            "issuer_cn": cert_info["issuer_cn"],
            "pki_domain": cert_info["pki_domain"],
            "certificate_policies": cert_info["certificate_policies"],
            "sha256_fingerprint": cert_info["sha256_fingerprint"],
            "sha384_fingerprint": cert_info["sha384_fingerprint"],
            "certificate_pem": cert_pem,
            "chain_status_at_signing": chain["status"],
            "revocation_status_at_signing": chain["revocation_status"],
        },
        "regulatory": dict(REGULATORY_BOUNDARIES),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(attestation, indent=2) + "\n", encoding="utf-8")
    if audit_ledger is not None:
        audit_ledger.append(
            "cac_file_signed",
            ok=True,
            detail=f"{tp.name} -> {out_p.name} (slot={cert_id}, chain={chain['status']})",
            cert_sha256=cert_info["sha256_fingerprint"],
        )
    return {
        "ok": True,
        "attestation_path": str(out_p),
        "attestation": attestation,
        "chain_verification": chain,
        "regulatory": dict(REGULATORY_BOUNDARIES),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }


def verify_file_detached_cac(
    target_path: str | Path,
    attestation_path: str | Path,
    *,
    dod_ca_dir: str | Path | None = None,
    extra_ca_pem: str | None = None,
    crl_dir: str | Path | None = None,
    check_ocsp: bool = False,
) -> dict[str, Any]:
    """Verify a zero-argv .cac.sig.json hardware attestation against a PDF or file."""
    import base64

    tp = Path(target_path)
    ap = Path(attestation_path)
    if not tp.is_file():
        return {"ok": False, "verdict": "FILE_NOT_FOUND", "error": f"Target file not found: {tp}"}
    if not ap.is_file():
        return {"ok": False, "verdict": "ATTESTATION_NOT_FOUND", "error": f"Attestation not found: {ap}"}

    att = json.loads(ap.read_text(encoding="utf-8"))
    if att.get("contract") != "gem-cac-detached-attestation/v1":
        return {"ok": False, "verdict": "INVALID_CONTRACT", "error": "Unsupported attestation contract."}

    errors: list[str] = []
    f_rec = att.get("file") or {}
    actual_256 = sha256_file(tp)
    actual_384 = sha384_file(tp)
    if not hmac.compare_digest(actual_256, str(f_rec.get("sha256") or "")):
        errors.append("File SHA-256 mismatch (file was modified after signing).")
    if not hmac.compare_digest(actual_384, str(f_rec.get("sha384") or "")):
        errors.append("File SHA-384 mismatch (file was modified after signing).")

    payload_text = str(att.get("payload_text") or "")
    if actual_256 not in payload_text or actual_384 not in payload_text:
        errors.append("Signed payload text does not bind file SHA-256 and SHA-384 digests.")

    signer_rec = att.get("signer") or {}
    cert_pem = str(signer_rec.get("certificate_pem") or "")
    sig_bytes = base64.b64decode(str(att.get("signature_b64") or "").encode("ascii"))
    sig_ok, sig_detail = _verify_signature_against_cert(cert_pem, payload_text.encode("utf-8"), sig_bytes)
    if not sig_ok:
        errors.append(sig_detail)

    chain = verify_x509_pem_chain(
        cert_pem,
        dod_ca_dir=dod_ca_dir,
        extra_ca_pem=extra_ca_pem,
        crl_dir=crl_dir,
        check_ocsp=check_ocsp,
    )
    if chain["status"] in ("REVOKED_CERTIFICATE", "ALGORITHM_NON_COMPLIANT"):
        errors.append(chain["detail"])

    ok = len(errors) == 0
    return {
        "ok": ok,
        "verdict": "VERIFIED_CAC_ATTESTATION" if ok else "TAMPERED_OR_INVALID",
        "file": tp.name,
        "file_sha256": actual_256,
        "file_sha384": actual_384,
        "signature_detail": sig_detail,
        "chain_verification": chain,
        "errors": errors,
        "regulatory": dict(REGULATORY_BOUNDARIES),
        "constitution": dict(CONSTITUTIONAL_INVARIANTS),
    }
