"""Offline Detached Ed25519 Release Signing & Verification for GEM App Center & Updater.

Provides deterministic, zero-network detached Ed25519 signature creation and
verification over exact raw UTF-8 file/payload bytes (`gem-detached-ed25519-sig/v1`),
with:
  - Pinned release public key (`PINNED_RELEASE_PUBKEY_B64`) matching
    `src/caustic/data/release_signing_ed25519.pub`
  - Dual-backend Ed25519 verification (`cryptography` when installed, plus
    Python stdlib RFC 8032 fallback via `caustic.licensing.verify_ed25519_pure_python`)
  - Fail-closed semantics on tampered payloads, missing `.sig` files, corrupted
    `.sig` envelopes, or unpinned public keys (unless `allow_custom_pubkey=True`).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
import base64
import binascii
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Final, Mapping, Sequence

from .licensing import verify_ed25519_pure_python
from .speedstart_bundle import CONSTITUTIONAL_FLAGS

DETACHED_SIG_CONTRACT: Final[str] = "gem-detached-ed25519-sig/v1"
DEFAULT_KEY_ID: Final[str] = "nuclide-release-2027-v1"
PINNED_RELEASE_PUBKEY_B64: Final[str] = "R5ApHBXGyUqVyTRLujsvVYqMUeSVhwknjqGAgM6zaZc="
RELEASE_PUBKEY_PATH: Final[Path] = Path(__file__).resolve().parent / "data" / "release_signing_ed25519.pub"
DEFAULT_PRIVATE_KEY_PATH: Final[Path] = Path.home() / ".config" / "gem-signing" / "release_ed25519.key"
MAX_SIG_BYTES: Final[int] = 65536

_SHA384_RE = re.compile(r"^[0-9a-f]{96}$")


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _atomic_write_bytes(path: Path, raw: bytes, *, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(str(tmp_path), mode)
        os.replace(str(tmp_path), str(path))
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def decode_ed25519_pubkey_b64(pubkey_b64: str) -> bytes:
    """Decode and validate a Base64-encoded raw 32-byte Ed25519 public key."""
    cleaned = str(pubkey_b64 or "").strip()
    if not cleaned:
        raise ValueError("Empty Ed25519 public key")
    try:
        raw = base64.b64decode(cleaned.encode("ascii"), validate=True)
    except (ValueError, binascii.Error, UnicodeEncodeError) as exc:
        raise ValueError(f"Malformed Base64 Ed25519 public key: {exc}") from exc
    if len(raw) != 32:
        raise ValueError(f"Ed25519 public key must be 32 raw bytes, got {len(raw)}")
    return raw


def load_pinned_pubkey_b64(pubkey_path: Path | None = None) -> str:
    """Load the pinned release public key and assert parity with PINNED_RELEASE_PUBKEY_B64."""
    path = Path(pubkey_path) if pubkey_path is not None else RELEASE_PUBKEY_PATH
    if path.is_file():
        disk_b64 = path.read_text(encoding="utf-8").strip()
        decode_ed25519_pubkey_b64(disk_b64)
        if pubkey_path is None and disk_b64 != PINNED_RELEASE_PUBKEY_B64:
            raise ValueError(
                "Bundled release_signing_ed25519.pub does not match PINNED_RELEASE_PUBKEY_B64"
            )
        return disk_b64
    return PINNED_RELEASE_PUBKEY_B64


def verify_ed25519_bytes(
    public_key_bytes: bytes,
    payload_bytes: bytes,
    signature_bytes: bytes,
    *,
    force_pure_python: bool = False,
) -> tuple[bool, str]:
    """Verify raw 64-byte Ed25519 signature via cryptography or pure-Python RFC 8032 fallback."""
    if len(public_key_bytes) != 32 or len(signature_bytes) != 64:
        return False, "invalid_key_or_signature_length"
    if not force_pure_python:
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

            pub = Ed25519PublicKey.from_public_bytes(public_key_bytes)
            try:
                pub.verify(signature_bytes, payload_bytes)
                return True, "cryptography-ed25519"
            except InvalidSignature:
                return False, "cryptography-ed25519"
        except ImportError:
            pass
    ok = verify_ed25519_pure_python(public_key_bytes, payload_bytes, signature_bytes)
    return ok, "stdlib-rfc8032-ed25519"


def sign_detached_ed25519_bytes(
    payload_bytes: bytes,
    privkey_pem_or_b64: str,
    *,
    target_name: str,
    key_id: str = DEFAULT_KEY_ID,
    signed_at: str | None = None,
) -> dict[str, Any]:
    """Sign exact raw payload bytes and return a `gem-detached-ed25519-sig/v1` envelope."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw_key = str(privkey_pem_or_b64 or "").strip()
    if not raw_key:
        raise ValueError("Empty Ed25519 private key")
    if "BEGIN PRIVATE KEY" in raw_key:
        key = serialization.load_pem_private_key(raw_key.encode("utf-8"), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("PEM private key is not an Ed25519 key")
    else:
        raw_bytes = base64.b64decode(raw_key.encode("ascii"), validate=True)
        key = Ed25519PrivateKey.from_private_bytes(raw_bytes)

    sig_bytes = key.sign(payload_bytes)
    payload_sha384 = hashlib.sha384(payload_bytes).hexdigest()
    clean_target = Path(str(target_name or "payload")).name or "payload"
    return {
        "contract": DETACHED_SIG_CONTRACT,
        "algorithm": "Ed25519",
        "key_id": str(key_id or DEFAULT_KEY_ID),
        "target": clean_target,
        "payload_sha384": payload_sha384,
        "signature_b64": base64.b64encode(sig_bytes).decode("ascii"),
        "signed_at": signed_at or _utc_now_iso(),
    }


def sign_detached_ed25519_file(
    target_path: Path | str,
    *,
    privkey_path: Path | str | None = None,
    sig_out_path: Path | str | None = None,
    key_id: str = DEFAULT_KEY_ID,
    signed_at: str | None = None,
) -> dict[str, Any]:
    """Create a detached `.sig` envelope signing the exact raw bytes of `target_path`."""
    tgt = Path(target_path)
    if not tgt.is_file():
        raise FileNotFoundError(f"Target file not found: {tgt}")
    key_file = Path(privkey_path or DEFAULT_PRIVATE_KEY_PATH).expanduser()
    if not key_file.is_file():
        raise FileNotFoundError(f"Private signing key not found: {key_file}")

    payload_bytes = tgt.read_bytes()
    envelope = sign_detached_ed25519_bytes(
        payload_bytes,
        key_file.read_text(encoding="utf-8"),
        target_name=tgt.name,
        key_id=key_id,
        signed_at=signed_at,
    )
    out_path = Path(sig_out_path) if sig_out_path is not None else Path(f"{tgt}.sig")
    raw_json = (json.dumps(envelope, indent=2, sort_keys=False, ensure_ascii=True) + "\n").encode("utf-8")
    _atomic_write_bytes(out_path, raw_json, mode=0o644)
    return {
        "ok": True,
        "target_path": str(tgt),
        "sig_path": str(out_path),
        "envelope": envelope,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def _fail_result(
    err: str,
    *,
    errors: list[str] | None = None,
    key_id: str = "",
    pubkey_b64: str = "",
    pinned: bool = False,
    verifier: str = "none",
    payload_sha384: str = "",
    target: str = "",
) -> dict[str, Any]:
    err_list = list(errors) if errors else [err]
    return {
        "ok": False,
        "contract": DETACHED_SIG_CONTRACT,
        "error": err_list[0],
        "errors": err_list,
        "key_id": key_id,
        "pubkey_b64": pubkey_b64,
        "pinned": pinned,
        "verifier": verifier,
        "payload_sha384": payload_sha384,
        "target": target,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def verify_detached_ed25519_bytes(
    payload_bytes: bytes,
    sig_raw: bytes | str | Mapping[str, Any] | None,
    *,
    expected_pubkey_b64: str | None = None,
    allow_custom_pubkey: bool = False,
    force_pure_python: bool = False,
    expected_target: str | None = None,
) -> dict[str, Any]:
    """Verify exact payload bytes against a `gem-detached-ed25519-sig/v1` envelope.

    Fails closed (`ok=False`) on missing signature, malformed JSON/envelope,
    SHA-384 mismatch, Ed25519 verification failure, or unpinned public key
    (unless `allow_custom_pubkey=True` is explicitly supplied).
    """
    actual_sha384 = hashlib.sha384(payload_bytes).hexdigest()

    if sig_raw is None:
        return _fail_result("Missing detached signature payload", payload_sha384=actual_sha384)

    envelope: Any
    if isinstance(sig_raw, Mapping):
        envelope = dict(sig_raw)
    else:
        if isinstance(sig_raw, bytes):
            if len(sig_raw) > MAX_SIG_BYTES:
                return _fail_result("Detached signature exceeds maximum byte cap", payload_sha384=actual_sha384)
            try:
                sig_text = sig_raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                return _fail_result(f"Corrupted signature encoding: {exc}", payload_sha384=actual_sha384)
        elif isinstance(sig_raw, str):
            if len(sig_raw.encode("utf-8")) > MAX_SIG_BYTES:
                return _fail_result("Detached signature exceeds maximum byte cap", payload_sha384=actual_sha384)
            sig_text = sig_raw
        else:
            return _fail_result("Unsupported detached signature type", payload_sha384=actual_sha384)

        if not sig_text.strip():
            return _fail_result("Empty detached signature payload", payload_sha384=actual_sha384)
        try:
            envelope = json.loads(sig_text)
        except Exception as exc:
            return _fail_result(f"Corrupted detached signature JSON: {exc}", payload_sha384=actual_sha384)

    if not isinstance(envelope, dict):
        return _fail_result("Detached signature must be a JSON object", payload_sha384=actual_sha384)

    if str(envelope.get("contract") or "") != DETACHED_SIG_CONTRACT:
        return _fail_result(
            f"Unsupported detached signature contract: {envelope.get('contract')!r}",
            payload_sha384=actual_sha384,
        )
    if str(envelope.get("algorithm") or "") != "Ed25519":
        return _fail_result(
            f"Unsupported signature algorithm: {envelope.get('algorithm')!r}",
            payload_sha384=actual_sha384,
        )

    key_id = str(envelope.get("key_id") or "").strip()
    target = str(envelope.get("target") or "").strip()
    if not target or "/" in target or "\\" in target or ".." in target:
        return _fail_result(
            f"Invalid target field in detached signature: {target!r}",
            key_id=key_id,
            payload_sha384=actual_sha384,
        )
    if expected_target is not None and target != Path(expected_target).name:
        return _fail_result(
            f"Detached signature target mismatch: expected {Path(expected_target).name!r}, got {target!r}",
            key_id=key_id,
            payload_sha384=actual_sha384,
            target=target,
        )

    # Resolve & enforce public key pinning BEFORE signature evaluation
    try:
        pinned_b64 = load_pinned_pubkey_b64()
    except Exception as exc:
        return _fail_result(str(exc), key_id=key_id, payload_sha384=actual_sha384, target=target)

    cand_b64 = str(expected_pubkey_b64 or "").strip() or pinned_b64
    try:
        pub_bytes = decode_ed25519_pubkey_b64(cand_b64)
    except ValueError as exc:
        return _fail_result(str(exc), key_id=key_id, pubkey_b64=cand_b64, payload_sha384=actual_sha384, target=target)

    is_pinned = cand_b64 == pinned_b64
    if not is_pinned and not allow_custom_pubkey:
        return _fail_result(
            "Unpinned Ed25519 public key rejected (explicit allow_custom_pubkey=True required)",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=False,
            payload_sha384=actual_sha384,
            target=target,
        )

    claimed_sha384 = str(envelope.get("payload_sha384") or "").strip().lower()
    if not _SHA384_RE.fullmatch(claimed_sha384):
        return _fail_result(
            "Detached signature missing valid 96-hex payload_sha384",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            payload_sha384=actual_sha384,
            target=target,
        )
    if claimed_sha384 != actual_sha384:
        return _fail_result(
            f"Payload SHA-384 mismatch (signed {claimed_sha384[:16]}... != actual {actual_sha384[:16]}...)",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            payload_sha384=actual_sha384,
            target=target,
        )

    sig_b64 = str(envelope.get("signature_b64") or "").strip()
    if not sig_b64:
        return _fail_result(
            "Detached signature missing signature_b64",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            payload_sha384=actual_sha384,
            target=target,
        )
    try:
        sig_bytes = base64.b64decode(sig_b64.encode("ascii"), validate=True)
    except (ValueError, binascii.Error, UnicodeEncodeError) as exc:
        return _fail_result(
            f"Corrupted signature_b64: {exc}",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            payload_sha384=actual_sha384,
            target=target,
        )
    if len(sig_bytes) != 64:
        return _fail_result(
            f"Ed25519 signature must be 64 raw bytes, got {len(sig_bytes)}",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            payload_sha384=actual_sha384,
            target=target,
        )

    sig_ok, verifier_name = verify_ed25519_bytes(
        pub_bytes,
        payload_bytes,
        sig_bytes,
        force_pure_python=force_pure_python,
    )
    if not sig_ok:
        return _fail_result(
            "Detached Ed25519 signature verification failed",
            key_id=key_id,
            pubkey_b64=cand_b64,
            pinned=is_pinned,
            verifier=verifier_name,
            payload_sha384=actual_sha384,
            target=target,
        )

    return {
        "ok": True,
        "contract": DETACHED_SIG_CONTRACT,
        "algorithm": "Ed25519",
        "key_id": key_id,
        "pubkey_b64": cand_b64,
        "pinned": is_pinned,
        "verifier": verifier_name,
        "payload_sha384": actual_sha384,
        "target": target,
        "signed_at": str(envelope.get("signed_at") or ""),
        "errors": [],
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def verify_detached_ed25519_file(
    target_path: Path | str,
    *,
    sig_path: Path | str | None = None,
    expected_pubkey_b64: str | None = None,
    allow_custom_pubkey: bool = False,
    force_pure_python: bool = False,
    expected_target: str | None = None,
) -> dict[str, Any]:
    """Read target bytes and detached `.sig` file from disk and verify fail-closed."""
    tgt = Path(target_path)
    sig_p = Path(sig_path) if sig_path is not None else Path(f"{tgt}.sig")

    if not tgt.is_file():
        res = _fail_result(f"Target payload file not found: {tgt}")
        res["target_path"] = str(tgt)
        res["sig_path"] = str(sig_p)
        return res
    if not sig_p.is_file():
        res = _fail_result(f"Missing detached signature file: {sig_p}")
        res["target_path"] = str(tgt)
        res["sig_path"] = str(sig_p)
        return res
    if sig_p.stat().st_size > MAX_SIG_BYTES:
        res = _fail_result(f"Detached signature file exceeds {MAX_SIG_BYTES} bytes: {sig_p}")
        res["target_path"] = str(tgt)
        res["sig_path"] = str(sig_p)
        return res

    payload_bytes = tgt.read_bytes()
    sig_raw = sig_p.read_bytes()
    res = verify_detached_ed25519_bytes(
        payload_bytes,
        sig_raw,
        expected_pubkey_b64=expected_pubkey_b64,
        allow_custom_pubkey=allow_custom_pubkey,
        force_pure_python=force_pure_python,
        expected_target=expected_target,
    )
    res["target_path"] = str(tgt)
    res["sig_path"] = str(sig_p)
    return res


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m caustic.gem_release_signing",
        description="Detached Ed25519 release signing and verification for GEM App Center & Updater.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ver = sub.add_parser("verify", help="Verify a target file against its detached .sig envelope.")
    p_ver.add_argument("target", help="Path to target JSON/payload file.")
    p_ver.add_argument("--sig", default=None, help="Optional explicit path to detached .sig file.")
    p_ver.add_argument("--pubkey", default=None, help="Optional Base64 Ed25519 public key (must be pinned unless --allow-custom-pubkey).")
    p_ver.add_argument("--allow-custom-pubkey", action="store_true", help="Allow verifying against a non-pinned public key.")
    p_ver.add_argument("--pure-python", action="store_true", help="Force pure-Python RFC 8032 verifier fallback.")
    p_ver.add_argument("--json", action="store_true", help="Emit structured JSON output.")

    p_sign = sub.add_parser("sign", help="Sign a target file into a detached .sig envelope using an offline private key.")
    p_sign.add_argument("target", help="Path to target JSON/payload file.")
    p_sign.add_argument("--key", default=str(DEFAULT_PRIVATE_KEY_PATH), help="Path to Ed25519 private key outside git.")
    p_sign.add_argument("--sig", default=None, help="Optional output path for detached .sig file.")
    p_sign.add_argument("--key-id", default=DEFAULT_KEY_ID, help="Key ID stamped in envelope.")
    p_sign.add_argument("--json", action="store_true", help="Emit structured JSON output.")

    p_pub = sub.add_parser("pubkey", help="Display the pinned Ed25519 release verification public key.")
    p_pub.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_cli_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "pubkey":
        pub_b64 = load_pinned_pubkey_b64()
        out = {
            "ok": True,
            "key_id": DEFAULT_KEY_ID,
            "pubkey_b64": pub_b64,
            "pubkey_path": str(RELEASE_PUBKEY_PATH),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(f"{DEFAULT_KEY_ID}: {pub_b64}")
        return 0

    if args.command == "sign":
        try:
            res = sign_detached_ed25519_file(
                args.target,
                privkey_path=args.key,
                sig_out_path=args.sig,
                key_id=args.key_id,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(f"SIGNED {res['target_path']} -> {res['sig_path']} (key_id={res['envelope']['key_id']})")
            return 0
        except Exception as exc:
            err = {"ok": False, "error": str(exc), "constitutional": dict(CONSTITUTIONAL_FLAGS)}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"SIGN FAILED: {exc}", file=sys.stderr)
            return 2

    if args.command == "verify":
        res = verify_detached_ed25519_file(
            args.target,
            sig_path=args.sig,
            expected_pubkey_b64=args.pubkey,
            allow_custom_pubkey=bool(args.allow_custom_pubkey),
            force_pure_python=bool(args.pure_python),
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            if res["ok"]:
                print(
                    f"VERIFIED {res['target_path']} (key_id={res['key_id']}, "
                    f"pinned={res['pinned']}, verifier={res['verifier']})"
                )
            else:
                print(f"VERIFY FAILED: {res.get('error', 'unknown error')}", file=sys.stderr)
        return 0 if res.get("ok") else 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_KEY_ID",
    "DEFAULT_PRIVATE_KEY_PATH",
    "DETACHED_SIG_CONTRACT",
    "MAX_SIG_BYTES",
    "PINNED_RELEASE_PUBKEY_B64",
    "RELEASE_PUBKEY_PATH",
    "decode_ed25519_pubkey_b64",
    "load_pinned_pubkey_b64",
    "main",
    "sign_detached_ed25519_bytes",
    "sign_detached_ed25519_file",
    "verify_detached_ed25519_bytes",
    "verify_detached_ed25519_file",
    "verify_ed25519_bytes",
]
