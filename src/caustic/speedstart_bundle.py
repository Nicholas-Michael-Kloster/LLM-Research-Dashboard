"""SpeedStart Zero-Install Portable App Bundles & Live Cross-App Data-Exchange Bus.

Clean-room implementation of Pillar 13 for GEM Workbench:
  - Deterministic, bit-for-bit reproducible `.gemss.zip` zero-install bundles
    sealed with SHA-384 per-file digests and a canonical `manifest_sha384`.
  - Strict capability allowlist rejecting forbidden host/clinical capabilities
    (`raw_block_write`, `network_unrestricted`, `shell_unbounded`,
    `clinical_action`, etc.) at BOTH build time and verification time.
  - Secret and proprietary filename firewall matching `usb_bundle._FORBIDDEN_NAME_RE`,
    plus strict ZIP path-traversal and symlink blocking.
  - Ephemeral isolated unpack-and-launch runner that never mutates global pip
    or host OS directories.
  - `SpeedStartBus`: thread-safe in-process pub/sub live data-exchange bus
    enabling atomic cross-app updates (modeled on the 1983 Concurrent CP/M
    shared-data workflow) with monotonic revisions, UTC timestamps, SHA-384
    payload digests, and a bounded 64-entry audit ring.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import collections
import copy
from dataclasses import dataclass, field
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import stat
import tempfile
import threading
from typing import Any, Callable, Mapping, Sequence
import zipfile

def canonical_sha384(obj: Any) -> str:
    """Bit-identical SHA-384 over canonical JSON without eager ccpm_kernel import."""
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def file_sha384(path: str | pathlib.Path) -> str:
    """Streaming SHA-384 file digest without eager gguf_patch/numpy import."""
    h = hashlib.sha384()
    with pathlib.Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(1 << 16)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()

SPEEDSTART_CONTRACT: str = "gem-speedstart/v1.0"
SPEEDSTART_RUNTIME_SHIM_CONTRACT: str = "gem-speedstart-runtime-shim/v1.0"
SPEEDSTART_BUS_CONTRACT: str = "gem-speedstart-bus/v1.0"

MANIFEST_FILENAME: str = "speedstart_manifest.json"
RUNTIME_SHIM_FILENAME: str = "runtime_shim.json"

# Fixed DOS/ZIP timestamp (1985-01-01 00:00:00) for bit-for-bit deterministic archives.
FIXED_ZIP_DATE_TIME: tuple[int, int, int, int, int, int] = (1985, 1, 1, 0, 0, 0)

# All 7 non-clinical constitutional invariants enforced at build AND verify time.
CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Strict capability allowlist for zero-install SpeedStart bundles.
ALLOWED_CAPABILITIES: frozenset[str] = frozenset(
    {
        "telemetry_read",
        "telemetry_publish",
        "bus_subscribe",
        "bus_publish",
        "canvas_render",
        "doc_export",
        "graph_render",
        "vector_edit",
        "bitmap_scan",
        "sandbox_read",
        "sandbox_tmp_write",
        "eval_readonly",
        "tutorial_guide",
    }
)

# Explicitly prohibited capabilities rejected with dedicated error diagnostics.
FORBIDDEN_CAPABILITIES: frozenset[str] = frozenset(
    {
        "raw_block_write",
        "network_unrestricted",
        "shell_unbounded",
        "clinical_action",
        "kernel_mutate",
        "global_pip_install",
        "host_fs_write",
        "secret_read",
    }
)

# Secret & proprietary filename firewall matching `usb_bundle._FORBIDDEN_NAME_RE`.
_FORBIDDEN_NAME_RE = re.compile(
    r"(^|/)\.git(/|$)|(^|/)\.env(\.|$)|(^|/)__pycache__(/|$)|(^|/)\.pytest_cache(/|$)"
    r"|proton[-_]?recovery|recovery[-_]?phrase|(^|/)poems(/|$)|\.imd$|\.pem$|\.key$|id_rsa|id_ed25519"
    r"|client_secret|credentials\.json|token\.json|settings\.json$",
    re.IGNORECASE,
)

_APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")

_BLOCKED_WORK_ROOTS: frozenset[str] = frozenset(
    {
        "/",
        "/bin",
        "/boot",
        "/boot/efi",
        "/dev",
        "/etc",
        "/lib",
        "/lib64",
        "/proc",
        "/root",
        "/run",
        "/sbin",
        "/srv",
        "/sys",
        "/usr",
        "/var",
    }
)

DEFAULT_BUS_TOPICS: tuple[str, ...] = (
    "telemetry.session",
    "access.records",
    "graph.dataset",
    "draw.figure",
    "scan.bitmap",
    "publisher.doc",
)


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _sha384_bytes(raw: bytes) -> str:
    return hashlib.sha384(raw).hexdigest()


def is_forbidden_bundle_path(rel_posix: str) -> bool:
    """Return True if `rel_posix` matches the secret or proprietary filename firewall."""
    return bool(_FORBIDDEN_NAME_RE.search(rel_posix))


def validate_rel_posix_path(raw_path: str) -> tuple[str | None, str | None]:
    """Validate and normalize a relative POSIX path inside a SpeedStart archive.

    Returns `(clean_path, error_message)`. Rejects absolute paths, backslashes,
    Windows drive prefixes, NUL bytes, empty segments, `.` or `..` traversal,
    and forbidden secret/proprietary filenames.
    """
    if not isinstance(raw_path, str) or not raw_path:
        return None, "Archive path must be a non-empty string"
    if "\x00" in raw_path:
        return None, f"Archive path contains NUL byte: {raw_path!r}"
    if "\\" in raw_path:
        return None, f"Backslash path separator forbidden in archive path: {raw_path!r}"
    if raw_path.startswith("/") or _WIN_DRIVE_RE.match(raw_path):
        return None, f"Absolute path traversal forbidden in archive: {raw_path!r}"
    parts = raw_path.split("/")
    for seg in parts:
        if seg in ("", ".", ".."):
            return None, f"Relative path traversal or empty segment forbidden: {raw_path!r}"
    clean = "/".join(parts)
    if is_forbidden_bundle_path(clean):
        return None, f"Forbidden secret or proprietary filename blocked: {clean}"
    return clean, None


def validate_constitutional_flags(flags: Mapping[str, Any] | None) -> list[str]:
    """Enforce exact presence and boolean value of all 7 constitutional invariants."""
    errors: list[str] = []
    if not isinstance(flags, Mapping):
        return ["Missing constitutional metadata block"]
    for key, expected in CONSTITUTIONAL_FLAGS.items():
        if key not in flags:
            errors.append(f"Missing constitutional invariant: {key}")
            continue
        actual = flags[key]
        if type(actual) is not bool or actual is not expected:
            errors.append(
                f"Constitutional invariant violation on {key}: expected {expected!r}, got {actual!r}"
            )
    return errors


def validate_capabilities(capabilities: Sequence[str] | Any) -> tuple[tuple[str, ...], list[str]]:
    """Enforce the strict capability allowlist and reject forbidden capabilities."""
    errors: list[str] = []
    if isinstance(capabilities, (str, bytes)) or not isinstance(capabilities, Sequence):
        return (), ["Capabilities must be a sequence of capability strings"]
    cleaned: list[str] = []
    seen: set[str] = set()
    for cap in capabilities:
        if not isinstance(cap, str) or not cap.strip():
            errors.append(f"Invalid capability entry: {cap!r}")
            continue
        name = cap.strip()
        if name in FORBIDDEN_CAPABILITIES:
            errors.append(f"Forbidden capability rejected: {name}")
            continue
        if name not in ALLOWED_CAPABILITIES:
            errors.append(f"Capability outside strict allowlist rejected: {name}")
            continue
        if name not in seen:
            seen.add(name)
            cleaned.append(name)
    return tuple(sorted(cleaned)), errors


def _validate_manifest_fields(
    *,
    contract: Any,
    app_id: Any,
    title: Any,
    version: Any,
    category: Any,
    entrypoint: Any,
    required_abi: Any,
    capabilities: Any,
    constitutional: Any,
) -> tuple[tuple[str, ...], list[str]]:
    errors: list[str] = []
    if contract != SPEEDSTART_CONTRACT:
        errors.append(f"Unsupported SpeedStart contract: {contract!r} (expected {SPEEDSTART_CONTRACT!r})")
    if not isinstance(app_id, str) or not _APP_ID_RE.match(app_id):
        errors.append(f"Invalid app_id {app_id!r}; expected lowercase slug matching ^[a-z0-9][a-z0-9_.-]{{0,63}}$")
    if not isinstance(title, str) or not title.strip():
        errors.append("Manifest title must be a non-empty string")
    if not isinstance(version, str) or not version.strip():
        errors.append("Manifest version must be a non-empty string")
    if not isinstance(category, str) or not category.strip():
        errors.append("Manifest category must be a non-empty string")
    if not isinstance(entrypoint, str) or not entrypoint.strip():
        errors.append("Manifest entrypoint must be a non-empty string")
    elif ".." in entrypoint or entrypoint.startswith("/") or "\\" in entrypoint or "\x00" in entrypoint:
        errors.append(f"Unsafe entrypoint path rejected: {entrypoint!r}")
    if not isinstance(required_abi, str) or not required_abi.strip():
        errors.append("Manifest required_abi must be a non-empty string")

    norm_caps, cap_errs = validate_capabilities(capabilities)
    errors.extend(cap_errs)
    errors.extend(validate_constitutional_flags(constitutional))
    return norm_caps, errors


@dataclass(frozen=True)
class SpeedStartManifest:
    """Cryptographically sealed manifest embedded inside every `.gemss.zip` bundle."""

    app_id: str
    title: str
    version: str
    category: str
    entrypoint: str
    contract: str = SPEEDSTART_CONTRACT
    required_abi: str = "1.1.0"
    capabilities: tuple[str, ...] = ()
    constitutional: dict[str, bool] = field(default_factory=lambda: dict(CONSTITUTIONAL_FLAGS))
    files: dict[str, str] = field(default_factory=dict)
    manifest_sha384: str = ""

    def canonical_body(self) -> dict[str, Any]:
        """Return deterministic dictionary covering all signed fields (excluding `manifest_sha384`)."""
        return {
            "app_id": self.app_id,
            "capabilities": list(self.capabilities),
            "category": self.category,
            "constitutional": {k: self.constitutional[k] for k in sorted(self.constitutional)},
            "contract": self.contract,
            "entrypoint": self.entrypoint,
            "files": {k: self.files[k] for k in sorted(self.files)},
            "required_abi": self.required_abi,
            "title": self.title,
            "version": self.version,
        }

    def compute_manifest_sha384(self) -> str:
        """Compute canonical SHA-384 hex digest over the manifest body."""
        return canonical_sha384(self.canonical_body())

    def to_dict(self) -> dict[str, Any]:
        body = self.canonical_body()
        body["manifest_sha384"] = self.manifest_sha384 or self.compute_manifest_sha384()
        return body

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SpeedStartManifest":
        raw_caps = data.get("capabilities", ())
        caps = tuple(raw_caps) if isinstance(raw_caps, (list, tuple)) else ()
        raw_const = data.get("constitutional")
        const_map = dict(raw_const) if isinstance(raw_const, Mapping) else {}
        raw_files = data.get("files")
        files_map = dict(raw_files) if isinstance(raw_files, Mapping) else {}
        return cls(
            contract=str(data.get("contract", "")),
            app_id=str(data.get("app_id", "")),
            title=str(data.get("title", "")),
            version=str(data.get("version", "")),
            category=str(data.get("category", "")),
            entrypoint=str(data.get("entrypoint", "")),
            required_abi=str(data.get("required_abi", "1.1.0")),
            capabilities=caps,
            constitutional=const_map,
            files=files_map,
            manifest_sha384=str(data.get("manifest_sha384", "")),
        )


def _coerce_file_payload(rel: str, value: bytes | bytearray | str | pathlib.Path) -> bytes:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, pathlib.Path):
        if not value.is_file():
            raise FileNotFoundError(f"Source file for archive entry {rel!r} not found: {value}")
        return value.read_bytes()
    if isinstance(value, str):
        return value.encode("utf-8")
    raise TypeError(f"Unsupported file payload type for {rel!r}: {type(value).__name__}")


def _build_runtime_shim_bytes(
    *,
    app_id: str,
    version: str,
    entrypoint: str,
    required_abi: str,
    capabilities: Sequence[str],
) -> bytes:
    shim = {
        "app_id": app_id,
        "capabilities": list(capabilities),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "contract": SPEEDSTART_RUNTIME_SHIM_CONTRACT,
        "entrypoint": entrypoint,
        "isolation": {
            "ephemeral_unpack_only": True,
            "global_pip_mutation": False,
            "host_os_mutation": False,
        },
        "required_abi": required_abi,
        "version": version,
        "zero_install": True,
    }
    return (json.dumps(shim, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_speedstart_bundle(
    out_path: str | pathlib.Path,
    manifest_meta: SpeedStartManifest | Mapping[str, Any],
    files_map: Mapping[str, bytes | bytearray | str | pathlib.Path],
    *,
    include_runtime_shim: bool = True,
) -> dict[str, Any]:
    """Build a deterministic, SHA-384-sealed `.gemss.zip` SpeedStart portable bundle."""
    if isinstance(manifest_meta, SpeedStartManifest):
        meta: dict[str, Any] = manifest_meta.to_dict()
    elif isinstance(manifest_meta, Mapping):
        meta = dict(manifest_meta)
    else:
        raise TypeError("manifest_meta must be a SpeedStartManifest or Mapping")

    contract = meta.get("contract", SPEEDSTART_CONTRACT)
    app_id = meta.get("app_id", "")
    title = meta.get("title", "")
    version = meta.get("version", "")
    category = meta.get("category", "")
    entrypoint = meta.get("entrypoint", "")
    required_abi = meta.get("required_abi", "1.1.0")
    capabilities = meta.get("capabilities", ())
    constitutional = (
        dict(meta["constitutional"])
        if "constitutional" in meta and meta["constitutional"] is not None
        else dict(CONSTITUTIONAL_FLAGS)
    )

    norm_caps, meta_errors = _validate_manifest_fields(
        contract=contract,
        app_id=app_id,
        title=title,
        version=version,
        category=category,
        entrypoint=entrypoint,
        required_abi=required_abi,
        capabilities=capabilities,
        constitutional=constitutional,
    )
    if meta_errors:
        raise ValueError("Invalid SpeedStart manifest metadata: " + "; ".join(meta_errors))

    if not isinstance(files_map, Mapping) or len(files_map) == 0:
        raise ValueError("files_map must be a non-empty mapping of relative paths to payloads")

    payloads: dict[str, bytes] = {}
    file_hashes: dict[str, str] = {}
    for raw_rel in sorted(files_map.keys()):
        clean_rel, err = validate_rel_posix_path(raw_rel)
        if err or clean_rel is None:
            raise ValueError(err or f"Invalid archive path: {raw_rel!r}")
        if clean_rel == MANIFEST_FILENAME:
            raise ValueError(f"Reserved manifest path cannot be supplied in files_map: {MANIFEST_FILENAME}")
        if include_runtime_shim and clean_rel == RUNTIME_SHIM_FILENAME:
            raise ValueError(
                f"Reserved runtime shim path cannot be supplied when include_runtime_shim=True: {RUNTIME_SHIM_FILENAME}"
            )
        if clean_rel in payloads:
            raise ValueError(f"Duplicate normalized archive path: {clean_rel}")
        raw_bytes = _coerce_file_payload(clean_rel, files_map[raw_rel])
        payloads[clean_rel] = raw_bytes
        file_hashes[clean_rel] = _sha384_bytes(raw_bytes)

    if include_runtime_shim:
        shim_bytes = _build_runtime_shim_bytes(
            app_id=str(app_id),
            version=str(version),
            entrypoint=str(entrypoint),
            required_abi=str(required_abi),
            capabilities=norm_caps,
        )
        payloads[RUNTIME_SHIM_FILENAME] = shim_bytes
        file_hashes[RUNTIME_SHIM_FILENAME] = _sha384_bytes(shim_bytes)

    unsigned_manifest = SpeedStartManifest(
        contract=SPEEDSTART_CONTRACT,
        app_id=str(app_id),
        title=str(title).strip(),
        version=str(version).strip(),
        category=str(category).strip(),
        entrypoint=str(entrypoint).strip(),
        required_abi=str(required_abi).strip(),
        capabilities=norm_caps,
        constitutional=dict(CONSTITUTIONAL_FLAGS),
        files={k: file_hashes[k] for k in sorted(file_hashes)},
    )
    manifest_digest = unsigned_manifest.compute_manifest_sha384()
    manifest = SpeedStartManifest(
        contract=unsigned_manifest.contract,
        app_id=unsigned_manifest.app_id,
        title=unsigned_manifest.title,
        version=unsigned_manifest.version,
        category=unsigned_manifest.category,
        entrypoint=unsigned_manifest.entrypoint,
        required_abi=unsigned_manifest.required_abi,
        capabilities=unsigned_manifest.capabilities,
        constitutional=unsigned_manifest.constitutional,
        files=unsigned_manifest.files,
        manifest_sha384=manifest_digest,
    )

    manifest_bytes = (json.dumps(manifest.to_dict(), sort_keys=True, indent=2) + "\n").encode("utf-8")
    all_entries: dict[str, bytes] = dict(payloads)
    all_entries[MANIFEST_FILENAME] = manifest_bytes

    out_file = pathlib.Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_file, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(all_entries.keys()):
            zi = zipfile.ZipInfo(filename=rel, date_time=FIXED_ZIP_DATE_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3  # Unix
            zi.external_attr = 0o100644 << 16
            zf.writestr(zi, all_entries[rel], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

    bundle_digest = file_sha384(out_file)
    return {
        "ok": True,
        "contract": SPEEDSTART_CONTRACT,
        "bundle_path": str(out_file),
        "bundle_sha384": bundle_digest,
        "manifest": manifest.to_dict(),
        "manifest_sha384": manifest.manifest_sha384,
        "file_count": len(manifest.files),
        "include_runtime_shim": bool(include_runtime_shim),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def verify_speedstart_bundle(bundle_path: str | pathlib.Path) -> dict[str, Any]:
    """Verify ZIP integrity, zero traversal, constitutional flags, capabilities, and SHA-384 digests."""
    bpath = pathlib.Path(bundle_path)
    errors: list[str] = []
    if not bpath.is_file():
        return {
            "ok": False,
            "contract": SPEEDSTART_CONTRACT,
            "bundle_path": str(bpath),
            "bundle_sha384": "",
            "manifest": None,
            "manifest_sha384": "",
            "checked_files": 0,
            "errors": [f"SpeedStart bundle file not found: {bpath}"],
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    bundle_digest = file_sha384(bpath)
    manifest_dict: dict[str, Any] | None = None
    manifest_digest = ""
    checked_files = 0

    try:
        zf = zipfile.ZipFile(bpath, mode="r")
    except (zipfile.BadZipFile, OSError) as exc:
        return {
            "ok": False,
            "contract": SPEEDSTART_CONTRACT,
            "bundle_path": str(bpath),
            "bundle_sha384": bundle_digest,
            "manifest": None,
            "manifest_sha384": "",
            "checked_files": 0,
            "errors": [f"Corrupt or invalid ZIP archive: {exc}"],
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    with zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            errors.append(f"ZIP CRC integrity check failed on member: {bad_member}")

        infos = zf.infolist()
        seen_names: set[str] = set()
        valid_members: list[str] = []
        for zi in infos:
            name = zi.filename
            if name in seen_names:
                errors.append(f"Duplicate ZIP member detected: {name}")
                continue
            seen_names.add(name)

            if zi.is_dir():
                errors.append(f"Unexpected directory entry in flat SpeedStart archive: {name}")
                continue

            mode = zi.external_attr >> 16
            if stat.S_ISLNK(mode):
                errors.append(f"Symlink member forbidden in SpeedStart archive: {name}")
                continue

            clean_rel, path_err = validate_rel_posix_path(name)
            if path_err or clean_rel is None:
                errors.append(path_err or f"Unsafe ZIP member path: {name}")
                continue
            valid_members.append(clean_rel)

        if MANIFEST_FILENAME not in seen_names:
            errors.append(f"Missing required manifest member: {MANIFEST_FILENAME}")
        else:
            try:
                raw_man = zf.read(MANIFEST_FILENAME)
                parsed = json.loads(raw_man.decode("utf-8"))
                if not isinstance(parsed, dict):
                    errors.append("Manifest JSON root must be an object")
                else:
                    manifest_dict = parsed
            except Exception as exc:
                errors.append(f"Failed to parse {MANIFEST_FILENAME}: {exc}")

        if manifest_dict is not None:
            norm_caps, meta_errs = _validate_manifest_fields(
                contract=manifest_dict.get("contract"),
                app_id=manifest_dict.get("app_id"),
                title=manifest_dict.get("title"),
                version=manifest_dict.get("version"),
                category=manifest_dict.get("category"),
                entrypoint=manifest_dict.get("entrypoint"),
                required_abi=manifest_dict.get("required_abi"),
                capabilities=manifest_dict.get("capabilities"),
                constitutional=manifest_dict.get("constitutional"),
            )
            errors.extend(meta_errs)

            raw_files = manifest_dict.get("files")
            if not isinstance(raw_files, dict) or len(raw_files) == 0:
                errors.append("Manifest files map must be a non-empty object")
                raw_files = {}

            manifest_obj = SpeedStartManifest.from_dict(manifest_dict)
            expected_manifest_sha = manifest_obj.compute_manifest_sha384()
            recorded_manifest_sha = str(manifest_dict.get("manifest_sha384", ""))
            manifest_digest = recorded_manifest_sha
            if not recorded_manifest_sha or recorded_manifest_sha != expected_manifest_sha:
                errors.append(
                    f"manifest_sha384 mismatch: expected {expected_manifest_sha}, recorded {recorded_manifest_sha!r}"
                )

            archive_payload_members = {m for m in valid_members if m != MANIFEST_FILENAME}
            manifest_file_keys = set(raw_files.keys())

            extra_members = sorted(archive_payload_members - manifest_file_keys)
            for extra in extra_members:
                errors.append(f"Unmanifested stowaway member detected in archive: {extra}")

            for rel_key in sorted(manifest_file_keys):
                clean_key, key_err = validate_rel_posix_path(rel_key)
                if key_err or clean_key is None:
                    errors.append(f"Manifest files key rejected: {key_err}")
                    continue
                if rel_key not in seen_names:
                    errors.append(f"Manifested file missing from archive: {rel_key}")
                    continue
                expected_hex = raw_files[rel_key]
                actual_bytes = zf.read(rel_key)
                actual_hex = _sha384_bytes(actual_bytes)
                if not isinstance(expected_hex, str) or actual_hex != expected_hex:
                    errors.append(f"SHA-384 tamper detected on {rel_key}")
                checked_files += 1

            # Verify optional runtime shim consistency if bundled
            if RUNTIME_SHIM_FILENAME in seen_names:
                try:
                    shim = json.loads(zf.read(RUNTIME_SHIM_FILENAME).decode("utf-8"))
                    if not isinstance(shim, dict):
                        errors.append("runtime_shim.json root must be an object")
                    else:
                        if shim.get("contract") != SPEEDSTART_RUNTIME_SHIM_CONTRACT:
                            errors.append(f"Unexpected runtime_shim.json contract: {shim.get('contract')!r}")
                        if shim.get("app_id") != manifest_dict.get("app_id"):
                            errors.append("runtime_shim.json app_id does not match manifest app_id")
                        if shim.get("zero_install") is not True:
                            errors.append("runtime_shim.json must assert zero_install=True")
                        iso = shim.get("isolation") or {}
                        if iso.get("global_pip_mutation") is not False or iso.get("host_os_mutation") is not False:
                            errors.append("runtime_shim.json isolation flags violated")
                        errors.extend(validate_constitutional_flags(shim.get("constitutional")))
                except Exception as exc:
                    errors.append(f"Failed to parse {RUNTIME_SHIM_FILENAME}: {exc}")

            # Ensure capabilities are normalized consistently
            if isinstance(manifest_dict.get("capabilities"), list):
                if list(norm_caps) != sorted(set(manifest_dict["capabilities"])) and not meta_errs:
                    errors.append("Manifest capabilities normalization mismatch")

    return {
        "ok": len(errors) == 0 and manifest_dict is not None and checked_files >= 1,
        "contract": SPEEDSTART_CONTRACT,
        "bundle_path": str(bpath),
        "bundle_sha384": bundle_digest,
        "manifest": manifest_dict,
        "manifest_sha384": manifest_digest,
        "checked_files": checked_files,
        "errors": errors,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def _assert_safe_work_root(work_root: pathlib.Path) -> pathlib.Path:
    resolved = work_root.resolve(strict=False)
    rstr = str(resolved)
    if rstr in _BLOCKED_WORK_ROOTS:
        raise ValueError(f"Blocked system directory for SpeedStart isolated work_root: {resolved}")
    for prefix in ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/sbin", "/sys", "/usr", "/var"):
        if rstr == prefix or rstr.startswith(prefix + "/"):
            raise ValueError(f"Blocked system path prefix for SpeedStart isolated work_root: {resolved}")
    return resolved


def launch_speedstart_bundle(
    bundle_path: str | pathlib.Path,
    *,
    work_root: str | pathlib.Path | None = None,
    dry_run: bool = True,
    bus: "SpeedStartBus | None" = None,
) -> dict[str, Any]:
    """Verify, unpack strictly into an isolated ephemeral directory, and launch/validate a bundle.

    Never mutates global pip environments or host OS directories. Verification
    runs strictly BEFORE any filesystem unpack.
    """
    verdict = verify_speedstart_bundle(bundle_path)
    if not verdict["ok"] or verdict["manifest"] is None:
        receipt_body: dict[str, Any] = {
            "contract": SPEEDSTART_CONTRACT,
            "ok": False,
            "launched": False,
            "dry_run": bool(dry_run),
            "bundle_path": str(bundle_path),
            "bundle_sha384": verdict["bundle_sha384"],
            "manifest_sha384": verdict["manifest_sha384"],
            "ephemeral_dir": "",
            "ephemeral_cleaned": True,
            "unpacked_files": [],
            "entrypoint_descriptor": None,
            "bus_events_emitted": [],
            "errors": list(verdict["errors"]),
            "launched_utc": _utc_now_iso(),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        receipt_body["receipt_sha384"] = canonical_sha384(receipt_body)
        return receipt_body

    manifest = verdict["manifest"]
    app_id = str(manifest["app_id"])
    entrypoint = str(manifest["entrypoint"])

    auto_cleanup = work_root is None
    base_dir: pathlib.Path | None = None
    if work_root is not None:
        base_dir = _assert_safe_work_root(pathlib.Path(work_root))
        base_dir.mkdir(parents=True, exist_ok=True)

    ephemeral_dir = pathlib.Path(
        tempfile.mkdtemp(
            prefix=f"gemss_{app_id}_",
            dir=str(base_dir) if base_dir is not None else None,
        )
    )
    ephemeral_resolved = ephemeral_dir.resolve()
    unpacked_files: list[str] = []
    entrypoint_descriptor: dict[str, Any] = {}
    bus_events_emitted: list[dict[str, Any]] = []
    errors: list[str] = []
    cleaned = False

    try:
        with zipfile.ZipFile(pathlib.Path(bundle_path), mode="r") as zf:
            for member in sorted(manifest["files"].keys()):
                clean_rel, err = validate_rel_posix_path(member)
                if err or clean_rel is None:
                    raise ValueError(err or f"Invalid member during unpack: {member}")
                dst_path = (ephemeral_resolved / clean_rel).resolve()
                if not dst_path.is_relative_to(ephemeral_resolved):
                    raise ValueError(f"Unpack path escaped ephemeral root: {clean_rel}")
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                dst_path.write_bytes(zf.read(clean_rel))
                unpacked_files.append(clean_rel)

        # Load declarative entrypoint descriptor if the entrypoint points to a JSON file
        entry_path = (ephemeral_resolved / entrypoint).resolve()
        if entry_path.is_relative_to(ephemeral_resolved) and entry_path.is_file() and entry_path.suffix == ".json":
            raw_desc = json.loads(entry_path.read_text(encoding="utf-8"))
            if isinstance(raw_desc, dict):
                entrypoint_descriptor = dict(raw_desc)
            else:
                errors.append("Declarative JSON entrypoint must contain a JSON object")
        else:
            entrypoint_descriptor = {
                "kind": "declarative_ref",
                "app_id": app_id,
                "entrypoint": entrypoint,
                "exists_in_bundle": entry_path.is_relative_to(ephemeral_resolved) and entry_path.is_file(),
            }

        # Execute bounded declarative actions when dry_run=False (zero unbounded shell/pip mutation)
        if not dry_run and not errors:
            if bus is not None and isinstance(entrypoint_descriptor.get("bus_publish"), list):
                if "bus_publish" not in set(manifest.get("capabilities") or ()):
                    errors.append("Declarative entrypoint requested bus_publish without bus_publish capability")
                else:
                    for item in entrypoint_descriptor["bus_publish"]:
                        if isinstance(item, Mapping) and item.get("topic"):
                            env = bus.publish(
                                str(item["topic"]),
                                app_id,
                                item.get("payload", {}),
                            )
                            bus_events_emitted.append(
                                {
                                    "topic": env["topic"],
                                    "rev": env["rev"],
                                    "payload_sha384": env["payload_sha384"],
                                }
                            )
            # Record local isolated launch marker strictly inside ephemeral_dir
            marker = ephemeral_resolved / ".speedstart_launch_state.json"
            marker.write_text(
                json.dumps(
                    {
                        "app_id": app_id,
                        "bundle_sha384": verdict["bundle_sha384"],
                        "entrypoint": entrypoint,
                        "isolated": True,
                        "global_pip_mutated": False,
                    },
                    sort_keys=True,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
    except Exception as exc:
        errors.append(f"Isolated SpeedStart launch failed: {exc}")
    finally:
        if auto_cleanup and ephemeral_dir.exists():
            shutil.rmtree(ephemeral_dir, ignore_errors=True)
            cleaned = True

    receipt: dict[str, Any] = {
        "contract": SPEEDSTART_CONTRACT,
        "ok": len(errors) == 0,
        "launched": len(errors) == 0 and not dry_run,
        "validated": len(errors) == 0,
        "dry_run": bool(dry_run),
        "app_id": app_id,
        "version": manifest["version"],
        "bundle_path": str(bundle_path),
        "bundle_sha384": verdict["bundle_sha384"],
        "manifest_sha384": verdict["manifest_sha384"],
        "ephemeral_dir": str(ephemeral_resolved),
        "ephemeral_cleaned": cleaned,
        "global_pip_mutated": False,
        "host_os_mutated": False,
        "unpacked_files": unpacked_files,
        "entrypoint_descriptor": entrypoint_descriptor,
        "bus_events_emitted": bus_events_emitted,
        "errors": errors,
        "launched_utc": _utc_now_iso(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    receipt["receipt_sha384"] = canonical_sha384(receipt)
    return receipt


class SpeedStartBus:
    """Thread-safe in-process pub/sub Live Cross-App Data-Exchange Bus.

    Modeled on the 1983 Concurrent CP/M shared-information workflow: when one
    application updates a dataset, drawing, bitmap, or document, subscribed
    applications receive the verified SHA-384 envelope atomically.
    """

    def __init__(self, *, max_history: int = 64) -> None:
        if max_history < 1:
            raise ValueError("max_history must be >= 1")
        self._lock = threading.RLock()
        self._max_history = int(max_history)
        self._rev: int = 0
        self._topic_revs: dict[str, int] = {}
        self._latest: dict[str, dict[str, Any]] = {}
        self._subscribers: dict[str, dict[str, tuple[Callable[[dict[str, Any]], Any], bool]]] = {}
        self._history: collections.deque[dict[str, Any]] = collections.deque(maxlen=self._max_history)

    @property
    def max_history(self) -> int:
        return self._max_history

    def subscribe(
        self,
        topic: str,
        app_id: str,
        callback: Callable[[dict[str, Any]], Any],
        *,
        ignore_self: bool = False,
    ) -> tuple[str, str]:
        """Subscribe `app_id` to `topic` (or `'*'` for all topics)."""
        clean_topic = str(topic or "").strip()
        clean_app = str(app_id or "").strip()
        if not clean_topic:
            raise ValueError("Bus topic must be a non-empty string")
        if not clean_app:
            raise ValueError("Subscriber app_id must be a non-empty string")
        if not callable(callback):
            raise TypeError("Subscriber callback must be callable")
        with self._lock:
            self._subscribers.setdefault(clean_topic, {})[clean_app] = (callback, bool(ignore_self))
        return (clean_topic, clean_app)

    def unsubscribe(self, topic: str, app_id: str) -> bool:
        """Remove `app_id` subscription from `topic`. Returns True if removed."""
        clean_topic = str(topic or "").strip()
        clean_app = str(app_id or "").strip()
        with self._lock:
            subs = self._subscribers.get(clean_topic)
            if not subs or clean_app not in subs:
                return False
            del subs[clean_app]
            if not subs:
                del self._subscribers[clean_topic]
            return True

    def publish(self, topic: str, source_app: str, payload: Any) -> dict[str, Any]:
        """Atomically publish `payload` on `topic` with monotonic rev, UTC timestamp, and SHA-384."""
        clean_topic = str(topic or "").strip()
        clean_src = str(source_app or "").strip()
        if not clean_topic:
            raise ValueError("Bus topic must be a non-empty string")
        if not clean_src:
            raise ValueError("source_app must be a non-empty string")

        frozen_payload = copy.deepcopy(payload)
        payload_digest = canonical_sha384(frozen_payload)

        with self._lock:
            self._rev += 1
            rev = self._rev
            topic_rev = self._topic_revs.get(clean_topic, 0) + 1
            self._topic_revs[clean_topic] = topic_rev
            ts = _utc_now_iso()

            # Collect exact-topic and wildcard subscribers deterministically
            targets: list[tuple[str, Callable[[dict[str, Any]], Any]]] = []
            seen_apps: set[str] = set()
            for bucket_key in (clean_topic, "*"):
                bucket = self._subscribers.get(bucket_key)
                if not bucket:
                    continue
                for sub_app in sorted(bucket.keys()):
                    cb, ignore_self = bucket[sub_app]
                    if ignore_self and sub_app == clean_src:
                        continue
                    if sub_app not in seen_apps:
                        seen_apps.add(sub_app)
                        targets.append((sub_app, cb))

            envelope: dict[str, Any] = {
                "topic": clean_topic,
                "source_app": clean_src,
                "rev": rev,
                "topic_rev": topic_rev,
                "timestamp_utc": ts,
                "payload": frozen_payload,
                "payload_sha384": payload_digest,
                "subscribers_notified": [app for app, _ in targets],
            }
            self._latest[clean_topic] = envelope
            audit_entry: dict[str, Any] = {
                "rev": rev,
                "topic_rev": topic_rev,
                "topic": clean_topic,
                "source_app": clean_src,
                "timestamp_utc": ts,
                "payload_sha384": payload_digest,
                "subscribers_notified": [app for app, _ in targets],
            }
            self._history.append(audit_entry)

        # Invoke subscribers outside the lock so callbacks can query latest()/snapshot() safely
        delivery_errors: list[dict[str, str]] = []
        for sub_app, cb in targets:
            try:
                cb(copy.deepcopy(envelope))
            except Exception as exc:
                delivery_errors.append({"app_id": sub_app, "error": str(exc)})

        result = copy.deepcopy(envelope)
        result["delivery_errors"] = delivery_errors
        return result

    def latest(self, topic: str) -> dict[str, Any] | None:
        """Return a copy of the latest published envelope for `topic`, or None."""
        with self._lock:
            env = self._latest.get(str(topic or "").strip())
            return copy.deepcopy(env) if env is not None else None

    def history(self, topic: str | None = None) -> list[dict[str, Any]]:
        """Return bounded audit ring entries (optionally filtered to `topic`)."""
        with self._lock:
            items = list(self._history)
        if topic is not None:
            clean_t = str(topic).strip()
            items = [item for item in items if item["topic"] == clean_t]
        return copy.deepcopy(items)

    def snapshot(self) -> dict[str, Any]:
        """Return a thread-safe, JSON-serializable snapshot of all bus channels and audit ring."""
        with self._lock:
            topics_copy = {k: copy.deepcopy(v) for k, v in sorted(self._latest.items())}
            subs_copy = {k: sorted(v.keys()) for k, v in sorted(self._subscribers.items()) if v}
            hist_copy = copy.deepcopy(list(self._history))
            rev = self._rev
            max_hist = self._max_history
        return {
            "contract": SPEEDSTART_BUS_CONTRACT,
            "rev": rev,
            "max_history": max_hist,
            "topics": topics_copy,
            "subscribers": subs_copy,
            "history": hist_copy,
            "history_count": len(hist_copy),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }


__all__ = [
    "ALLOWED_CAPABILITIES",
    "CONSTITUTIONAL_FLAGS",
    "DEFAULT_BUS_TOPICS",
    "FIXED_ZIP_DATE_TIME",
    "FORBIDDEN_CAPABILITIES",
    "MANIFEST_FILENAME",
    "RUNTIME_SHIM_FILENAME",
    "SPEEDSTART_BUS_CONTRACT",
    "SPEEDSTART_CONTRACT",
    "SPEEDSTART_RUNTIME_SHIM_CONTRACT",
    "SpeedStartBus",
    "SpeedStartManifest",
    "build_speedstart_bundle",
    "is_forbidden_bundle_path",
    "launch_speedstart_bundle",
    "validate_capabilities",
    "validate_constitutional_flags",
    "validate_rel_posix_path",
    "verify_speedstart_bundle",
]
