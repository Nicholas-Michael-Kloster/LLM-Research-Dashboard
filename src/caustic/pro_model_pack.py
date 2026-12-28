"""Signed Offline `.gempack` Pro Special-Edition Model Pack Loader & Packager.

Implements the Burp-Suite-Pro-style private model distribution container for GEM Pro,
Team, and Enterprise subscribers (`nuclide-gempack/v1`):

  - Every `.gempack` archive is a ZIP bundle containing:
      1. `manifest.json`          Pack metadata, Apache-2.0 base compatibility, and SHA-384
                                  digests of every bundled LoRA/adapter/payload file.
      2. `signature.ed25519.b64`  Detached offline Ed25519 signature over canonical manifest JSON.
      3. `models/<file>`          Private F16 LoRA / specialist model files (never hosted on HF).
  - Hard paywall gate: verifying or installing a `.gempack` requires BOTH:
      1. An active, valid Founder-signed Ed25519 `.lic` with the `pro_model_packs` entitlement, AND
      2. A valid Founder Ed25519 signature + 100% SHA-384 member integrity inside the `.gempack`.
  - Zip-slip immune extraction into `~/.local/share/nuclide-gem/pro-packs/<pack_id>/`.
  - Pure Python 3 stdlib verification (RFC 8032 Ed25519 fallback included; zero phone-home).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS

from .licensing import (
    DEFAULT_KEY_ID,
    DEFAULT_PUBLIC_KEY_B64,
    canonical_payload_bytes,
    require_entitlement,
    verify_ed25519_signature,
)

PRO_PACK_SCHEMA: Final[str] = "nuclide-gempack/v1"


def default_pro_packs_dir() -> Path:
    """Return canonical per-user installation root for verified GEM Pro Model Packs."""
    env_dir = os.environ.get("GEM_PRO_PACKS_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".local" / "share" / "nuclide-gem" / "pro-packs").resolve()


def _sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _sha384_file(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _safe_rel_member(name: str) -> str:
    cleaned = str(name or "").replace("\\", "/").lstrip("/")
    parts = [p for p in cleaned.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise ValueError(f"Unsafe archive member path: {name!r}")
    return "/".join(parts)


def build_signed_pro_pack(
    *,
    out_pack: str | Path,
    pack_id: str,
    version: str,
    title: str,
    description: str,
    model_files: Sequence[str | Path],
    private_key_path: str | Path,
    target_base_model: str = "Qwen/Qwen2.5-0.5B-Instruct",
    base_license: str = "Apache-2.0",
    tier_required: str = "pro",
    key_id: str = DEFAULT_KEY_ID,
) -> dict[str, Any]:
    """Build and Ed25519-sign a private `.gempack` bundle offline (founder-side tool)."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    except ImportError as exc:
        raise RuntimeError(
            "Building signed .gempack archives requires 'cryptography' (pip install cryptography)."
        ) from exc

    priv_p = Path(private_key_path).expanduser().resolve()
    raw_priv = base64.b64decode(priv_p.read_text(encoding="utf-8").strip())
    signer = Ed25519PrivateKey.from_private_bytes(raw_priv)

    entries: list[dict[str, Any]] = []
    staged: list[tuple[str, Path]] = []
    for mf in model_files:
        mp = Path(mf).expanduser().resolve()
        if not mp.is_file():
            raise FileNotFoundError(f"Model file not found: {mp}")
        arcname = _safe_rel_member(f"models/{mp.name}")
        entries.append({
            "arcname": arcname,
            "filename": mp.name,
            "bytes": mp.stat().st_size,
            "sha384": _sha384_file(mp),
        })
        staged.append((arcname, mp))

    if not entries:
        raise ValueError("At least one model file is required to build a .gempack bundle.")

    manifest: dict[str, Any] = {
        "schema": PRO_PACK_SCHEMA,
        "pack_id": str(pack_id).strip(),
        "version": str(version).strip(),
        "title": str(title).strip(),
        "description": str(description).strip(),
        "tier_required": str(tier_required).strip().lower(),
        "target_base_model": str(target_base_model).strip(),
        "base_license": str(base_license).strip(),
        "issued_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "issuer": "Nuclide Research",
        "key_id": key_id,
        "models": entries,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    sig_bytes = signer.sign(canonical_payload_bytes(manifest))
    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")

    out_p = Path(out_pack).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_p, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        zf.writestr("signature.ed25519.b64", sig_b64 + "\n")
        for arcname, mp in staged:
            zf.write(mp, arcname=arcname)

    return {
        "ok": True,
        "schema": PRO_PACK_SCHEMA,
        "pack_path": str(out_p),
        "pack_sha384": _sha384_file(out_p),
        "pack_bytes": out_p.stat().st_size,
        "manifest": manifest,
    }


def verify_pro_pack(
    pack_path: str | Path,
    *,
    license_path: str | Path | None = None,
    public_key_b64: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Enforce Pro `.lic` entitlement and cryptographically verify a `.gempack` bundle offline."""
    lic = require_entitlement(
        "pro_model_packs",
        license_path=license_path,
        public_key_b64=public_key_b64,
        now_utc=now_utc,
    )
    p = Path(pack_path).expanduser().resolve()
    if not p.is_file():
        return {
            "valid": False,
            "reason": "pack_file_not_found",
            "pack_path": str(p),
            "license_tier": lic.get("tier"),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    pub_b64 = (
        public_key_b64
        or os.environ.get("GEM_LICENSE_PUBKEY_B64", "").strip()
        or DEFAULT_PUBLIC_KEY_B64
    )
    pub_bytes = base64.b64decode(pub_b64)

    try:
        with zipfile.ZipFile(p, "r") as zf:
            names = set(zf.namelist())
            if "manifest.json" not in names or "signature.ed25519.b64" not in names:
                return {
                    "valid": False,
                    "reason": "missing_manifest_or_signature",
                    "pack_path": str(p),
                    "license_tier": lic.get("tier"),
                    "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                }
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            sig_b64 = zf.read("signature.ed25519.b64").decode("ascii").strip()
            sig_bytes = base64.b64decode(sig_b64)

            if manifest.get("schema") != PRO_PACK_SCHEMA:
                return {
                    "valid": False,
                    "reason": "unsupported_pack_schema",
                    "pack_path": str(p),
                    "license_tier": lic.get("tier"),
                    "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                }

            sig_ok, verifier = verify_ed25519_signature(
                pub_bytes, canonical_payload_bytes(manifest), sig_bytes
            )
            if not sig_ok:
                return {
                    "valid": False,
                    "reason": "tampered_pack_signature",
                    "verifier": verifier,
                    "pack_path": str(p),
                    "license_tier": lic.get("tier"),
                    "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                }

            verified_models: list[dict[str, Any]] = []
            for entry in manifest.get("models") or []:
                arcname = _safe_rel_member(str(entry.get("arcname") or ""))
                if arcname not in names:
                    return {
                        "valid": False,
                        "reason": f"missing_member:{arcname}",
                        "pack_path": str(p),
                        "license_tier": lic.get("tier"),
                        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                    }
                blob = zf.read(arcname)
                actual_sha = _sha384_bytes(blob)
                if actual_sha != str(entry.get("sha384") or ""):
                    return {
                        "valid": False,
                        "reason": f"sha384_mismatch:{arcname}",
                        "pack_path": str(p),
                        "license_tier": lic.get("tier"),
                        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                    }
                verified_models.append({
                    "arcname": arcname,
                    "filename": entry.get("filename"),
                    "bytes": len(blob),
                    "sha384": actual_sha,
                })
    except (zipfile.BadZipFile, ValueError, KeyError, json.JSONDecodeError) as exc:
        return {
            "valid": False,
            "reason": f"corrupt_pack:{type(exc).__name__}",
            "pack_path": str(p),
            "license_tier": lic.get("tier"),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    return {
        "valid": True,
        "reason": "verified_offline_ed25519_gempack",
        "verifier": verifier,
        "pack_id": manifest.get("pack_id"),
        "version": manifest.get("version"),
        "title": manifest.get("title"),
        "target_base_model": manifest.get("target_base_model"),
        "base_license": manifest.get("base_license"),
        "license_tier": lic.get("tier"),
        "license_id": lic.get("license_id"),
        "models": verified_models,
        "pack_path": str(p),
        "pack_sha384": _sha384_file(p),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def install_pro_pack(
    pack_path: str | Path,
    *,
    dest_root: str | Path | None = None,
    license_path: str | Path | None = None,
    public_key_b64: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Verify active Pro license + `.gempack` signature, then unpack safely offline."""
    ver = verify_pro_pack(
        pack_path,
        license_path=license_path,
        public_key_b64=public_key_b64,
        now_utc=now_utc,
    )
    if not ver.get("valid"):
        ver["installed"] = False
        return ver

    root = Path(dest_root).expanduser().resolve() if dest_root is not None else default_pro_packs_dir()
    pack_id = _safe_rel_member(str(ver["pack_id"])).replace("/", "_")
    target_dir = (root / pack_id).resolve()
    target_dir.relative_to(root)
    target_dir.mkdir(parents=True, exist_ok=True)

    p = Path(pack_path).expanduser().resolve()
    extracted: list[str] = []
    with zipfile.ZipFile(p, "r") as zf:
        for member in ["manifest.json", "signature.ed25519.b64"] + [m["arcname"] for m in ver["models"]]:
            safe_m = _safe_rel_member(member)
            dst = (target_dir / safe_m).resolve()
            dst.relative_to(target_dir)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(zf.read(safe_m))
            extracted.append(str(dst))

    ver["installed"] = True
    ver["install_dir"] = str(target_dir)
    ver["extracted_files"] = extracted
    return ver


def list_installed_pro_packs(
    *,
    dest_root: str | Path | None = None,
) -> dict[str, Any]:
    """List locally installed verified GEM Pro Model Packs."""
    root = Path(dest_root).expanduser().resolve() if dest_root is not None else default_pro_packs_dir()
    packs: list[dict[str, Any]] = []
    if root.is_dir():
        for mf in sorted(root.glob("*/manifest.json")):
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                packs.append({
                    "pack_id": data.get("pack_id"),
                    "version": data.get("version"),
                    "title": data.get("title"),
                    "target_base_model": data.get("target_base_model"),
                    "base_license": data.get("base_license"),
                    "model_count": len(data.get("models") or []),
                    "models": list(data.get("models") or []),
                    "install_dir": str(mf.parent.resolve()),
                })
            except Exception:
                continue
    return {
        "ok": True,
        "packs_dir": str(root),
        "count": len(packs),
        "packs": packs,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


__all__ = [
    "PRO_PACK_SCHEMA",
    "build_signed_pro_pack",
    "default_pro_packs_dir",
    "install_pro_pack",
    "list_installed_pro_packs",
    "verify_pro_pack",
]
