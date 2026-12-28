"""Offline Ed25519 commercial license verification for GEM Pro, Team, and Enterprise.

Zero phone-home, zero telemetry, zero network calls. Supports both the optional
`cryptography` library and a pure-Python RFC 8032 Ed25519 verifier fallback so
air-gapped workstations with only Python 3 stdlib verify `.lic` keys cleanly.
Accepts both GEM-native licenses (`product="nuclide-gem"` / `"gem"`) and unified
Nuclide Workbench suite licenses (`product="nuclide-workbench"`).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS

LICENSE_SCHEMA: Final[str] = "nuclide-license/v1"
DEFAULT_KEY_ID: Final[str] = "nuclide-ed25519-v1"
EX_LICENSE_REQUIRED: Final[int] = 3
DEFAULT_STORE_URL: Final[str] = "https://www.nuclide-research.com/"
ACCEPTED_PRODUCTS: Final[frozenset[str]] = frozenset(
    {"gem", "nuclide-gem", "llm-research-dashboard", "nuclide-workbench"}
)

# Raw 32-byte Ed25519 PUBLIC verification key (Base64).
# The corresponding private signing key stays offline in founder custody and is
# never committed or distributed.
DEFAULT_PUBLIC_KEY_B64: Final[str] = "P0fk+PjMz/X14vMVnizI/9BwNEzVSGteGzFB8yekg10="

VALID_TIERS: Final[frozenset[str]] = frozenset(
    {"community", "pro", "team", "enterprise"}
)

TIER_FEATURES: Final[dict[str, tuple[str, ...]]] = {
    "community": (
        "gui_workbench",
        "proxy_8790",
        "single_model_vet",
        "ptq_audit_quick",
        "ptq_audit_base_free_full",
        "attest_local",
        "graphs_and_systat",
        "audit_pack_pdf",
        "audit_pack_sarif",
        "batch_fleet_vet",
        "pro_model_packs",
        "ci_github_action_gate",
        "custom_policy_packs",
        "multi_seat_deployment",
        "airgap_custom_pubkey",
    ),
    "pro": (
        "gui_workbench",
        "proxy_8790",
        "single_model_vet",
        "ptq_audit_quick",
        "ptq_audit_base_free_full",
        "attest_local",
        "graphs_and_systat",
        "audit_pack_pdf",
        "audit_pack_sarif",
        "batch_fleet_vet",
        "pro_model_packs",
        "commercial_non_gpl_license",
    ),
    "team": (
        "gui_workbench",
        "proxy_8790",
        "single_model_vet",
        "ptq_audit_quick",
        "ptq_audit_base_free_full",
        "attest_local",
        "graphs_and_systat",
        "audit_pack_pdf",
        "audit_pack_sarif",
        "batch_fleet_vet",
        "pro_model_packs",
        "commercial_non_gpl_license",
        "ci_github_action_gate",
        "custom_policy_packs",
        "multi_seat_deployment",
    ),
    "enterprise": (
        "gui_workbench",
        "proxy_8790",
        "single_model_vet",
        "ptq_audit_quick",
        "ptq_audit_base_free_full",
        "attest_local",
        "graphs_and_systat",
        "audit_pack_pdf",
        "audit_pack_sarif",
        "batch_fleet_vet",
        "pro_model_packs",
        "commercial_non_gpl_license",
        "ci_github_action_gate",
        "custom_policy_packs",
        "multi_seat_deployment",
        "airgap_custom_pubkey",
        "priority_sla_support",
    ),
}

# ---------------------------------------------------------------------------
# Pure-Python RFC 8032 Ed25519 verification fallback (Python stdlib only)
# ---------------------------------------------------------------------------
_ED_P: Final[int] = (1 << 255) - 19
_ED_L: Final[int] = (1 << 252) + 27742317777372353535851937790883648493
_ED_D: Final[int] = (-121665 * pow(121666, _ED_P - 2, _ED_P)) % _ED_P
_ED_I: Final[int] = pow(2, (_ED_P - 1) // 4, _ED_P)
_ED_BY: Final[int] = (4 * pow(5, _ED_P - 2, _ED_P)) % _ED_P
_ED_BX: Final[int] = (
    15112221349535400772501151409588531511454012693041857206046113283949847762202
)
_ED_B: Final[tuple[int, int, int, int]] = (
    _ED_BX,
    _ED_BY,
    1,
    (_ED_BX * _ED_BY) % _ED_P,
)
_ED_IDENTITY: Final[tuple[int, int, int, int]] = (0, 1, 1, 0)


def _ed_point_add(
    p1: tuple[int, int, int, int],
    p2: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _ED_P
    b = ((y1 + x1) * (y2 + x2)) % _ED_P
    c = (2 * _ED_D * t1 * t2) % _ED_P
    d = (2 * z1 * z2) % _ED_P
    e = (b - a) % _ED_P
    f = (d - c) % _ED_P
    g = (d + c) % _ED_P
    h = (b + a) % _ED_P
    return ((e * f) % _ED_P, (g * h) % _ED_P, (f * g) % _ED_P, (e * h) % _ED_P)


def _ed_scalar_mult(
    scalar: int,
    point: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    acc = _ED_IDENTITY
    addend = point
    k = scalar
    while k > 0:
        if k & 1:
            acc = _ed_point_add(acc, addend)
        addend = _ed_point_add(addend, addend)
        k >>= 1
    return acc


def _ed_point_equal(
    p1: tuple[int, int, int, int],
    p2: tuple[int, int, int, int],
) -> bool:
    x1, y1, z1, _ = p1
    x2, y2, z2, _ = p2
    return ((x1 * z2 - x2 * z1) % _ED_P == 0) and ((y1 * z2 - y2 * z1) % _ED_P == 0)


def _ed_decode_point(raw: bytes) -> tuple[int, int, int, int] | None:
    if len(raw) != 32:
        return None
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    sign = raw[31] >> 7
    if y >= _ED_P:
        return None
    u = (y * y - 1) % _ED_P
    v = (_ED_D * y * y + 1) % _ED_P
    v3 = pow(v, 3, _ED_P)
    v7 = (v3 * v3 * v) % _ED_P
    x = (u * v3 * pow((u * v7) % _ED_P, (_ED_P - 5) // 8, _ED_P)) % _ED_P
    check = (v * x * x) % _ED_P
    if check != u:
        if check == (-u) % _ED_P:
            x = (x * _ED_I) % _ED_P
        else:
            return None
    if x == 0 and sign == 1:
        return None
    if (x & 1) != sign:
        x = _ED_P - x
    return (x, y, 1, (x * y) % _ED_P)


def verify_ed25519_pure_python(
    public_key_bytes: bytes,
    message: bytes,
    signature_bytes: bytes,
) -> bool:
    """Verify an RFC 8032 Ed25519 signature using Python stdlib only."""
    if len(public_key_bytes) != 32 or len(signature_bytes) != 64:
        return False
    r_bytes = signature_bytes[:32]
    s_bytes = signature_bytes[32:]
    s_val = int.from_bytes(s_bytes, "little")
    if s_val >= _ED_L:
        return False
    point_a = _ed_decode_point(public_key_bytes)
    point_r = _ed_decode_point(r_bytes)
    if point_a is None or point_r is None:
        return False
    h_digest = hashlib.sha512(r_bytes + public_key_bytes + message).digest()
    h_val = int.from_bytes(h_digest, "little") % _ED_L
    lhs = _ed_scalar_mult(s_val, _ED_B)
    rhs = _ed_point_add(point_r, _ed_scalar_mult(h_val, point_a))
    return _ed_point_equal(lhs, rhs)


def verify_ed25519_signature(
    public_key_bytes: bytes,
    message: bytes,
    signature_bytes: bytes,
    *,
    force_pure_python: bool = False,
) -> tuple[bool, str]:
    """Verify an Ed25519 signature via cryptography or pure-Python RFC 8032 fallback."""
    if len(public_key_bytes) != 32 or len(signature_bytes) != 64:
        return False, "invalid_key_or_signature_length"
    if not force_pure_python:
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                Ed25519PublicKey,
            )

            pub = Ed25519PublicKey.from_public_bytes(public_key_bytes)
            try:
                pub.verify(signature_bytes, message)
                return True, "cryptography-ed25519"
            except InvalidSignature:
                return False, "cryptography-ed25519"
        except ImportError:
            pass
    ok = verify_ed25519_pure_python(public_key_bytes, message, signature_bytes)
    return ok, "stdlib-rfc8032-ed25519"


def canonical_payload_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize a license payload to deterministic canonical JSON bytes."""
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def _parse_iso_utc(raw: str) -> datetime:
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_public_key(
    *,
    public_key_b64: str | None = None,
    public_key_bytes: bytes | None = None,
    public_key_path: Path | None = None,
) -> bytes:
    if public_key_bytes is not None:
        return public_key_bytes
    if public_key_path is not None:
        raw_text = Path(public_key_path).expanduser().read_text(encoding="utf-8").strip()
        return base64.b64decode(raw_text)
    if public_key_b64 is not None:
        return base64.b64decode(public_key_b64.strip())

    for env_key in ("GEM_LICENSE_PUBKEY_PATH", "NUCLIDE_LICENSE_PUBKEY_PATH"):
        env_path = os.environ.get(env_key, "").strip()
        if env_path:
            raw_text = Path(env_path).expanduser().read_text(encoding="utf-8").strip()
            return base64.b64decode(raw_text)

    for env_key in ("GEM_LICENSE_PUBKEY_B64", "NUCLIDE_LICENSE_PUBKEY_B64"):
        env_b64 = os.environ.get(env_key, "").strip()
        if env_b64:
            return base64.b64decode(env_b64)

    return base64.b64decode(DEFAULT_PUBLIC_KEY_B64)


def verify_license_data(
    document: dict[str, Any],
    *,
    public_key_b64: str | None = None,
    public_key_bytes: bytes | None = None,
    public_key_path: Path | None = None,
    now_utc: datetime | None = None,
    force_pure_python: bool = False,
) -> dict[str, Any]:
    """Verify a parsed `.lic` JSON dictionary completely offline."""
    now = now_utc or datetime.now(timezone.utc)
    base_result: dict[str, Any] = {
        "valid": False,
        "tier": "community",
        "reason": "unverified",
        "offline": True,
        "telemetry_enabled": False,
        "verifier": "none",
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }

    if not isinstance(document, dict):
        base_result["reason"] = "invalid_document_type"
        return base_result

    if document.get("schema") != LICENSE_SCHEMA:
        base_result["reason"] = "unsupported_schema"
        return base_result

    payload = document.get("payload")
    sig_b64 = document.get("signature")
    if not isinstance(payload, dict) or not isinstance(sig_b64, str):
        base_result["reason"] = "missing_payload_or_signature"
        return base_result

    product = str(payload.get("product", "")).strip().lower()
    if product not in ACCEPTED_PRODUCTS:
        base_result["reason"] = "product_mismatch"
        return base_result

    tier = str(payload.get("tier", "")).strip().lower()
    if tier not in VALID_TIERS:
        base_result["reason"] = "unknown_tier"
        return base_result

    try:
        pub_bytes = _resolve_public_key(
            public_key_b64=public_key_b64,
            public_key_bytes=public_key_bytes,
            public_key_path=public_key_path,
        )
        sig_bytes = base64.b64decode(sig_b64.strip())
    except Exception as exc:
        base_result["reason"] = f"decode_error:{type(exc).__name__}"
        return base_result

    sig_ok, verifier_name = verify_ed25519_signature(
        pub_bytes,
        canonical_payload_bytes(payload),
        sig_bytes,
        force_pure_python=force_pure_python,
    )
    base_result["verifier"] = verifier_name
    if not sig_ok:
        base_result["reason"] = "tampered_signature"
        return base_result

    issued_raw = payload.get("issued_at")
    if not isinstance(issued_raw, str):
        base_result["reason"] = "missing_issued_at"
        return base_result
    try:
        issued_dt = _parse_iso_utc(issued_raw)
    except ValueError:
        base_result["reason"] = "invalid_issued_at"
        return base_result

    if issued_dt > now:
        base_result["reason"] = "not_yet_valid"
        base_result["issued_at"] = issued_raw
        return base_result

    perpetual = bool(payload.get("perpetual", False))
    expires_raw = payload.get("expires_at")
    days_remaining: int | None = None
    if not perpetual:
        if not isinstance(expires_raw, str):
            base_result["reason"] = "missing_expires_at"
            return base_result
        try:
            expires_dt = _parse_iso_utc(expires_raw)
        except ValueError:
            base_result["reason"] = "invalid_expires_at"
            return base_result
        if now >= expires_dt:
            base_result["reason"] = "expired"
            base_result["expires_at"] = expires_raw
            base_result["license_id"] = payload.get("license_id")
            base_result["customer"] = payload.get("customer")
            return base_result
        days_remaining = max(0, (expires_dt - now).days)

    return {
        "valid": True,
        "tier": tier,
        "product": product,
        "reason": "verified_offline_ed25519",
        "offline": True,
        "telemetry_enabled": False,
        "verifier": verifier_name,
        "license_id": payload.get("license_id"),
        "customer": payload.get("customer"),
        "seats": int(payload.get("seats", 1)),
        "issued_at": issued_raw,
        "expires_at": expires_raw,
        "perpetual": perpetual,
        "days_remaining": days_remaining,
        "features": list(payload.get("features") or TIER_FEATURES[tier]),
        "key_id": payload.get("key_id", DEFAULT_KEY_ID),
        "issuer": payload.get("issuer", "Nuclide Research"),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def verify_license_file(
    license_path: str | Path,
    *,
    public_key_b64: str | None = None,
    public_key_bytes: bytes | None = None,
    public_key_path: Path | None = None,
    now_utc: datetime | None = None,
    force_pure_python: bool = False,
) -> dict[str, Any]:
    """Read and verify a `.lic` JSON file offline."""
    path = Path(license_path).expanduser()
    if not path.is_file():
        return {
            "valid": False,
            "tier": "community",
            "reason": "license_file_not_found",
            "source": str(path),
            "offline": True,
            "telemetry_enabled": False,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "valid": False,
            "tier": "community",
            "reason": f"invalid_json:{type(exc).__name__}",
            "source": str(path),
            "offline": True,
            "telemetry_enabled": False,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
    result = verify_license_data(
        document,
        public_key_b64=public_key_b64,
        public_key_bytes=public_key_bytes,
        public_key_path=public_key_path,
        now_utc=now_utc,
        force_pure_python=force_pure_python,
    )
    result["source"] = str(path.resolve())
    return result


def default_install_license_path() -> Path:
    """Return canonical per-user destination for an installed GEM `.lic` key."""
    return Path.home() / ".config" / "nuclide-gem" / "license.lic"


def candidate_license_paths() -> list[Path]:
    """Return ordered offline search locations for an active GEM or Workbench license."""
    paths: list[Path] = []
    for env_var in ("GEM_LICENSE_PATH", "NUCLIDE_LICENSE_PATH"):
        env_lic = os.environ.get(env_var, "").strip()
        if env_lic:
            paths.append(Path(env_lic).expanduser())
    paths.append(default_install_license_path())
    paths.append(Path.home() / ".config" / "nuclide-workbench" / "license.lic")
    paths.append(Path.cwd() / "gem.lic")
    paths.append(Path.cwd() / "nuclide.lic")
    return paths


def install_license_file(
    source_path: str | Path,
    *,
    dest_path: str | Path | None = None,
    public_key_b64: str | None = None,
    public_key_bytes: bytes | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Verify a `.lic` file offline before installing it into `~/.config/nuclide-gem/license.lic`."""
    src = Path(source_path).expanduser()
    res = verify_license_file(
        src,
        public_key_b64=public_key_b64,
        public_key_bytes=public_key_bytes,
        now_utc=now_utc,
    )
    if not res.get("valid"):
        res["installed"] = False
        return res
    dst = Path(dest_path).expanduser() if dest_path is not None else default_install_license_path()
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass
    res["installed"] = True
    res["installed_path"] = str(dst.resolve())
    return res


def load_active_license(
    *,
    license_path: str | Path | None = None,
    public_key_b64: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Load and verify the active license, defaulting cleanly to GPL-3.0 Community tier."""
    if license_path is not None:
        return verify_license_file(
            license_path, public_key_b64=public_key_b64, now_utc=now_utc
        )

    for candidate in candidate_license_paths():
        if candidate.is_file():
            return verify_license_file(
                candidate, public_key_b64=public_key_b64, now_utc=now_utc
            )

    return {
        "valid": True,
        "tier": "community",
        "product": "nuclide-gem",
        "reason": "built_in_community_tier",
        "source": "built-in-community",
        "offline": True,
        "telemetry_enabled": False,
        "verifier": "built-in",
        "license_id": "GEM-COMMUNITY-GPL3",
        "customer": "Local Workstation",
        "seats": 1,
        "perpetual": True,
        "expires_at": None,
        "features": list(TIER_FEATURES["community"]),
        "issuer": "Nuclide Research",
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


class LicenseEntitlementError(PermissionError):
    """Raised when a Pro/Team/Enterprise feature is invoked without a valid signed `.lic`."""

    def __init__(
        self,
        feature: str,
        license_status: dict[str, Any],
        *,
        store_url: str | None = None,
    ) -> None:
        self.feature = str(feature)
        self.license_status = dict(license_status)
        self.tier = str(license_status.get("tier") or "community")
        self.reason = str(license_status.get("reason") or "community_tier_restricted")
        self.store_url = (
            str(store_url or os.environ.get("GEM_STORE_URL") or DEFAULT_STORE_URL).strip()
        )
        super().__init__(
            f"GEM Pro license required for '{self.feature}' "
            f"(active tier: {self.tier}, reason: {self.reason}). "
            f"Install an offline Ed25519 license via 'gem-dashboard license install <file>.lic' "
            f"or purchase GEM Pro at {self.store_url}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "license_required",
            "exit_code": EX_LICENSE_REQUIRED,
            "feature": self.feature,
            "active_tier": self.tier,
            "reason": self.reason,
            "store_url": self.store_url,
            "install_hint": "gem-dashboard license install /path/to/gem_pro.lic",
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }


def require_entitlement(
    feature: str,
    *,
    license_path: str | Path | None = None,
    public_key_b64: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Return active open-source entitlement (all features unlocked under GPL-3.0-or-later)."""
    lic = load_active_license(
        license_path=license_path,
        public_key_b64=public_key_b64,
        now_utc=now_utc,
    )
    if lic.get("valid") and feature in set(lic.get("features") or ()):
        return lic
    # If an explicit missing/optional .lic path was passed, fall back cleanly to open-source community tier
    if lic.get("reason") == "license_file_not_found":
        return load_active_license(license_path=None, public_key_b64=public_key_b64, now_utc=now_utc)
    raise LicenseEntitlementError(feature, lic)


__all__ = [
    "ACCEPTED_PRODUCTS",
    "DEFAULT_KEY_ID",
    "DEFAULT_PUBLIC_KEY_B64",
    "DEFAULT_STORE_URL",
    "EX_LICENSE_REQUIRED",
    "LICENSE_SCHEMA",
    "LicenseEntitlementError",
    "TIER_FEATURES",
    "VALID_TIERS",
    "candidate_license_paths",
    "canonical_payload_bytes",
    "default_install_license_path",
    "install_license_file",
    "load_active_license",
    "require_entitlement",
    "verify_ed25519_pure_python",
    "verify_ed25519_signature",
    "verify_license_data",
    "verify_license_file",
]
