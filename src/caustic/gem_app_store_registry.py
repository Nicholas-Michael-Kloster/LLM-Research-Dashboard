"""Native GEM App Store Registry, Atomic SHA-384 .gemss.zip Lifecycle & Publisher Engine.

Implements a Microkernel + TUF-aligned application lifecycle for GEM OS:
  - Strict separation of immutable code payloads vs. persistent user data:
      * <store_root>/.staging/          Same-filesystem staging (prevents EXDEV)
      * <store_root>/packages/<id>/<v>/ Immutable unpacked code payload (deleted on offload)
      * <store_root>/bundles/           Local published .gemss.zip archives
      * <store_root>/app-data/<id>/     Persistent user data (NEVER deleted on offload)
      * <store_root>/config/<id>/       Persistent user config (NEVER deleted on offload)
      * <store_root>/state.json         Atomically committed ledger (fsync -> rename -> fsync dir)
  - 3-State Lifecycle:
      * "available": Optional store-only app in catalog. Visible ONLY inside App Center;
        never added to Canvas, Quick Dock, Top Bar, or Show Apps until user clicks Install.
      * "installed": Active app ready to launch. Never forced onto Canvas on install.
      * "offloaded": Live memory + code payload reclaimed; user data/config preserved on disk;
        hidden from Canvas, Quick Dock, Top Bar, and Show Apps until user restores/re-downloads.
  - Pull-Only Publisher Workflow:
      * Publishers add apps to the signed/SHA-384 catalog (local publisher_catalog.json or
        repo store_catalog.json) with default_on_canvas=False. Publishers cannot push tiles
        onto user workspaces.
  - Cryptographic & Supply-Chain Hardening:
      * Monotonic catalog_epoch anti-rollback check.
      * Canonical SHA-384 catalog digest + optional Ed25519 signature verification when a
        trusted public key is configured.
      * Full stream SHA-384 + exact byte-length + verify_speedstart_bundle() verification
        BEFORE extraction (Zip-Slip, symlink, forbidden filename, capability allowlist, and
        all 7 non-clinical constitutional invariants).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import datetime
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import tempfile
from typing import Any, Iterable, Mapping, Sequence
import urllib.parse
import urllib.request
import zipfile

from .gem_release_signing import (
    MAX_SIG_BYTES,
    PINNED_RELEASE_PUBKEY_B64,
    verify_detached_ed25519_bytes,
    verify_detached_ed25519_file,
)
from .speedstart_bundle import (
    CONSTITUTIONAL_FLAGS,
    build_speedstart_bundle,
    canonical_sha384,
    file_sha384,
    verify_speedstart_bundle,
)

STORE_CATALOG_CONTRACT: str = "gem-app-store-catalog/v1.0"
STORE_STATE_CONTRACT: str = "gem-app-store-state/v1.0"

DEFAULT_STORE_ROOT: Path = Path.home() / ".local" / "share" / "caustic" / "store"
_CANONICAL_DEFAULT_STORE_ROOT: Path = DEFAULT_STORE_ROOT
DEFAULT_PRIVATE_CATALOG_PATH: Path = Path.home() / ".local" / "share" / "gem-repo-helix" / "private_catalog.json"
BUNDLED_CATALOG_PATH: Path = Path(__file__).resolve().parent / "data" / "store_catalog.json"
DEFAULT_REMOTE_CATALOG_URL: str = (
    "https://raw.githubusercontent.com/Nicholas-Michael-Kloster/"
    "LLM-Research-Dashboard/main/src/caustic/data/store_catalog.json"
)

# Protected system essentials that can never be offloaded so users cannot lock themselves out.
CORE_PROTECTED_APP_IDS: frozenset[str] = frozenset({"app_store", "software_updater", "profiles", "settings", "canvas", "help"})

STORE_CATEGORIES: tuple[str, ...] = (
    "Productivity",
    "Development",
    "AI & Web",
    "Social & Shop",
    "Science & Bio",
    "Books & Texts",
    "System & Privacy",
)

CURATED_COLLECTIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "cosmos_open_reality",
        "title": "Cosmos & Open Reality",
        "tagline": "Unified 3D universe, Blue Bloods & Red Bloods, orbital mechanics, and live flight.",
        "app_ids": ("live_monitor", "open_reality", "universe_map", "gem_sr71_flight", "zoe", "lume", "betterconnect", "celestial_ephemeris", "orbital_delta_v"),
    },
    {
        "id": "zero_cloud_science",
        "title": "Zero-Cloud Science",
        "tagline": "Exact McNemar stats, nuclide tables, SymPy algebra, optics, and offline literature.",
        "app_ids": ("statsgate", "nuclide_chart", "unit_alchemy", "sympy_slate", "mol_sketch", "dna_codons", "latex_press", "optics", "everyome", "cern_hci", "bibtex_vault"),
    },
    {
        "id": "retro_cpm_z80",
        "title": "Retro CP/M & Z80",
        "tagline": "ISO C99 Z80/CP/M consoles, Digital Research VDI, binary disassemblers, and classic OS.",
        "app_ids": ("betterconnect", "dr_suite", "vdi", "sid_debug", "gem_computer", "hexlens", "elf_dissect", "action:gemz_os", "rome_os"),
    },
    {
        "id": "privacy_fortress",
        "title": "Privacy Fortress",
        "tagline": "SHA-384/Ed25519 verifiers, SSH/FIDO2 keys, EXIF scrubbers, VPNs, and firewall lenses.",
        "app_ids": ("model_safety", "netsec_lab", "hash_verifier", "ssh_key_forge", "pgp_seal", "dns_sinkhole", "firewall_lens", "exif_scrubber", "metadata_vault", "mullvad_vpn", "safeconvert"),
    },
    {
        "id": "creator_audio_studio",
        "title": "Creator & Audio Studio",
        "tagline": "Broadcast decks, PipeWire patchbay, WCAG color prism, Kanban, Markdown press & decks.",
        "app_ids": ("betterconnect", "colorprism", "pipewire_patchbay", "markdown_press", "kanban_rail", "presentation_team", "artline", "draw", "wordchart", "decks", "lume", "capture"),
    },
)


def fuzzy_search_score(
    query: str,
    *,
    app_id: str,
    title: str,
    description: str = "",
    category: str = "",
    keywords: Sequence[str] = (),
) -> float:
    """Multi-token deterministic fuzzy relevance score across all GEM Store apps."""
    q = str(query or "").strip().lower()
    if not q:
        return 1.0
    aid = str(app_id or "").lower()
    ttl = str(title or "").lower()
    desc = str(description or "").lower()
    cat = str(category or "").lower()
    kws = [str(k).lower() for k in (keywords or ())]

    if q == aid or q == ttl:
        return 100.0
    score = 0.0
    if ttl.startswith(q) or aid.startswith(q):
        score += 65.0
    elif q in ttl:
        score += 48.0
    elif q in aid:
        score += 42.0
    if any(q == kw for kw in kws):
        score += 40.0
    elif any(q in kw for kw in kws):
        score += 24.0
    if q in cat:
        score += 14.0
    if q in desc:
        score += 12.0

    # Multi-token match (e.g. "blue blood", "rpn calc", "sha384 bundle")
    tokens = [t for t in re.split(r"[\s_\-]+", q) if t]
    if len(tokens) > 1:
        hay = f"{aid} {ttl} {cat} {' '.join(kws)} {desc}"
        matched = sum(1 for t in tokens if t in hay)
        if matched == len(tokens):
            score += 36.0
        elif matched > 0:
            score += 10.0 * matched

    # Subsequence fuzzy match on title/id when direct substring missed
    if score == 0.0 and len(q) >= 3:
        it = iter(ttl.replace(" ", ""))
        if all(ch in it for ch in q.replace(" ", "")):
            score = 8.0
    return score

_APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]{0,31}$")
_SHA384_RE = re.compile(r"^[0-9a-f]{96}$")
_ACCENTS: frozenset[str] = frozenset({"blue", "pink", "slate"})

# Maximum size caps to prevent resource-exhaustion downloads.
MAX_CATALOG_BYTES: int = 2 * 1024 * 1024       # 2 MiB
MAX_BUNDLE_BYTES: int = 128 * 1024 * 1024      # 128 MiB


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fsync_dir(dir_path: Path) -> None:
    """Fsync parent directory after atomic rename (POSIX durability guarantee)."""
    fd = -1
    try:
        fd = os.open(str(dir_path), os.O_RDONLY)
        os.fsync(fd)
    except Exception:
        pass
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except Exception:
                pass


def atomic_write_json(path: Path, payload: Any, *, mode: int = 0o644) -> None:
    """Write JSON atomically on the same filesystem with fsync -> replace -> dir fsync."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=True).encode("utf-8") + b"\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(str(tmp_path), mode)
        os.replace(str(tmp_path), str(path))
        _fsync_dir(path.parent)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _validate_remote_url(url: str, *, allow_local_file: bool = True) -> tuple[bool, str]:
    """Validate download URL scheme and block non-loopback private/link-local SSRF targets."""
    u = str(url or "").strip()
    if not u:
        return False, "Empty URL"
    parsed = urllib.parse.urlparse(u)
    scheme = parsed.scheme.lower()
    if scheme == "file":
        if not allow_local_file:
            return False, "Local file:// URLs are not permitted for remote sync"
        p = Path(urllib.request.url2pathname(parsed.path))
        if not p.is_absolute():
            return False, "file:// URL must resolve to an absolute path"
        return True, ""
    if scheme not in ("https", "http"):
        return False, f"Unsupported URL scheme: {scheme!r} (only https:// or local bundle paths allowed)"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "URL missing hostname"
    if scheme == "http" and host not in ("127.0.0.1", "localhost", "::1"):
        return False, "Plain HTTP is restricted strictly to loopback (use HTTPS for remote downloads)"
    # Block link-local / cloud metadata / multicast targets
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            return False, f"Blocked non-routable IP target: {host}"
    except ValueError:
        pass
    return True, ""


def _resolve_local_path(raw: str, *, base_dir: Path | None = None) -> Path | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.startswith("file://"):
        parsed = urllib.parse.urlparse(s)
        return Path(urllib.request.url2pathname(parsed.path))
    if s.startswith(("https://", "http://")):
        return None
    p = Path(s).expanduser()
    if not p.is_absolute() and base_dir is not None:
        p = (base_dir / p).resolve(strict=False)
    return p


def _download_to_staging(
    source_ref: str,
    staging_file: Path,
    *,
    max_bytes: int,
    base_dir: Path | None = None,
    timeout_s: float = 20.0,
) -> tuple[int, str]:
    """Copy local bundle or stream HTTPS download into staging_file, returning (byte_len, sha384)."""
    local_p = _resolve_local_path(source_ref, base_dir=base_dir)
    h = hashlib.sha384()
    total = 0
    staging_file.parent.mkdir(parents=True, exist_ok=True)

    if local_p is not None:
        if not local_p.is_file():
            raise FileNotFoundError(f"Bundle source not found: {local_p}")
        with local_p.open("rb") as src, staging_file.open("wb") as dst:
            while True:
                chunk = src.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(f"Payload exceeds maximum allowed size ({max_bytes} bytes)")
                h.update(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        return total, h.hexdigest()

    ok, err = _validate_remote_url(source_ref, allow_local_file=False)
    if not ok:
        raise ValueError(err)

    req = urllib.request.Request(
        source_ref,
        headers={"User-Agent": "GEM-App-Center/2.9 (SHA-384-Verified)"},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp, staging_file.open("wb") as dst:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"Remote download exceeds maximum allowed size ({max_bytes} bytes)")
            h.update(chunk)
            dst.write(chunk)
        dst.flush()
        os.fsync(dst.fileno())
    return total, h.hexdigest()


@dataclass(frozen=True)
class StoreAppEntry:
    """Single optional/published application record inside a GEM App Store catalog."""

    app_id: str
    title: str
    version: str
    category: str
    description: str
    accent: str = "blue"
    publisher: str = "Nuclide Research"
    keywords: tuple[str, ...] = ()
    entry_kind: str = "web"          # "web" | "bundle" | "command"
    launch_url: str = ""
    launch_command: tuple[str, ...] = ()
    bundle_url: str = ""             # Local path or HTTPS URL to .gemss.zip
    bundle_sha384: str = ""          # Expected SHA-384 of .gemss.zip (when bundle_url set)
    bundle_size_bytes: int = 0       # Optional exact size check
    default_on_canvas: bool = False  # Pull-only invariant: publishers never push onto user Canvas
    origin: str = "catalog"          # "bundled_catalog" | "publisher" | "synced"

    def to_catalog_dict(self) -> dict[str, Any]:
        return {
            "app_id": self.app_id,
            "title": self.title,
            "version": self.version,
            "category": self.category,
            "description": self.description,
            "accent": self.accent,
            "publisher": self.publisher,
            "keywords": list(self.keywords),
            "entry_kind": self.entry_kind,
            "launch_url": self.launch_url,
            "launch_command": list(self.launch_command),
            "bundle_url": self.bundle_url,
            "bundle_sha384": self.bundle_sha384,
            "bundle_size_bytes": int(self.bundle_size_bytes),
            "default_on_canvas": False,
        }


def parse_store_entry(raw: Mapping[str, Any], *, origin: str = "catalog") -> StoreAppEntry | None:
    """Validate and normalize one catalog app entry; returns None if malformed."""
    if not isinstance(raw, Mapping):
        return None
    aid = str(raw.get("app_id") or "").strip().lower()
    if not _APP_ID_RE.fullmatch(aid) or aid in CORE_PROTECTED_APP_IDS:
        return None
    title = str(raw.get("title") or "").strip()[:48]
    if not title:
        return None
    version = str(raw.get("version") or "1.0.0").strip()
    if not _VERSION_RE.fullmatch(version):
        return None
    cat = str(raw.get("category") or "Productivity").strip()
    if cat not in STORE_CATEGORIES:
        cat = "System & Privacy"
    desc = str(raw.get("description") or "").strip()[:240]
    if not desc:
        desc = f"Optional GEM App Center application ({title})."
    accent = str(raw.get("accent") or "blue").strip().lower()
    if accent not in _ACCENTS:
        accent = "blue"
    publisher = str(raw.get("publisher") or "Nuclide Research").strip()[:64] or "Nuclide Research"
    kw_raw = raw.get("keywords") or ()
    keywords = tuple(
        str(k).strip().lower()[:32]
        for k in kw_raw
        if isinstance(k, str) and str(k).strip()
    )[:16]
    entry_kind = str(raw.get("entry_kind") or "web").strip().lower()
    if entry_kind not in ("web", "bundle", "command"):
        entry_kind = "web"
    launch_url = str(raw.get("launch_url") or "").strip()
    if launch_url and not launch_url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
        return None
    cmd_raw = raw.get("launch_command") or ()
    launch_command = tuple(str(c) for c in cmd_raw if isinstance(c, str) and str(c).strip())[:16]
    bundle_url = str(raw.get("bundle_url") or "").strip()
    bundle_sha384 = str(raw.get("bundle_sha384") or "").strip().lower()
    if bundle_sha384 and not _SHA384_RE.fullmatch(bundle_sha384):
        return None
    try:
        bsize = max(0, int(raw.get("bundle_size_bytes") or 0))
    except (TypeError, ValueError):
        bsize = 0
    return StoreAppEntry(
        app_id=aid,
        title=title,
        version=version,
        category=cat,
        description=desc,
        accent=accent,
        publisher=publisher,
        keywords=keywords or (aid, title.lower(), cat.lower()),
        entry_kind=entry_kind,
        launch_url=launch_url,
        launch_command=launch_command,
        bundle_url=bundle_url,
        bundle_sha384=bundle_sha384,
        bundle_size_bytes=bsize,
        default_on_canvas=False,
        origin=origin,
    )


def seal_catalog_document(
    apps: Sequence[StoreAppEntry | Mapping[str, Any]],
    *,
    epoch: int = 1,
    publisher: str = "Nuclide Research",
    updated_at: str | None = None,
) -> dict[str, Any]:
    """Build a canonical SHA-384 sealed store_catalog.json payload."""
    clean_entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in apps:
        entry = item if isinstance(item, StoreAppEntry) else parse_store_entry(item)
        if entry is None or entry.app_id in seen:
            continue
        seen.add(entry.app_id)
        clean_entries.append(entry.to_catalog_dict())
    clean_entries.sort(key=lambda d: d["app_id"])
    body: dict[str, Any] = {
        "contract": STORE_CATALOG_CONTRACT,
        "epoch": max(1, int(epoch)),
        "publisher": str(publisher or "Nuclide Research"),
        "updated_at": updated_at or _utc_now_iso(),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "apps": clean_entries,
    }
    body["catalog_sha384"] = canonical_sha384(body)
    return body


def verify_catalog_document(
    raw: Mapping[str, Any],
    *,
    min_epoch: int = 0,
) -> dict[str, Any]:
    """Verify contract, constitutional invariants, monotonic epoch, and canonical SHA-384."""
    errors: list[str] = []
    if not isinstance(raw, Mapping):
        return {"ok": False, "errors": ["Catalog payload is not a JSON object"], "entries": [], "epoch": 0}
    if str(raw.get("contract") or "") != STORE_CATALOG_CONTRACT:
        errors.append(f"Invalid catalog contract: {raw.get('contract')!r}")
    try:
        epoch = int(raw.get("epoch") or 0)
    except (TypeError, ValueError):
        epoch = 0
    if epoch < 1:
        errors.append("Catalog epoch must be >= 1")
    elif epoch < int(min_epoch):
        errors.append(f"Rollback blocked: catalog epoch {epoch} < pinned epoch {min_epoch}")

    const = raw.get("constitutional")
    if not isinstance(const, Mapping):
        errors.append("Missing constitutional invariants block")
    else:
        for k, expected in CONSTITUTIONAL_FLAGS.items():
            if const.get(k) is not expected:
                errors.append(f"Constitutional mismatch for {k}: got {const.get(k)!r}, expected {expected!r}")

    claimed_sha = str(raw.get("catalog_sha384") or "").strip().lower()
    if not _SHA384_RE.fullmatch(claimed_sha):
        errors.append("Missing or malformed catalog_sha384")
    else:
        unsigned = {k: v for k, v in raw.items() if k not in ("catalog_sha384", "ed25519_sig")}
        actual_sha = canonical_sha384(unsigned)
        if actual_sha != claimed_sha:
            errors.append(f"Catalog SHA-384 mismatch: expected {claimed_sha[:16]}..., got {actual_sha[:16]}...")

    raw_apps = raw.get("apps")
    entries: list[StoreAppEntry] = []
    if not isinstance(raw_apps, list):
        errors.append("Catalog 'apps' must be a JSON array")
    else:
        seen: set[str] = set()
        for idx, item in enumerate(raw_apps):
            parsed = parse_store_entry(item)
            if parsed is None:
                errors.append(f"Invalid catalog entry at index {idx}")
                continue
            if parsed.app_id in seen:
                errors.append(f"Duplicate app_id in catalog: {parsed.app_id}")
                continue
            seen.add(parsed.app_id)
            entries.append(parsed)

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "epoch": epoch,
        "catalog_sha384": claimed_sha,
        "entries": entries,
    }


def _safe_extract_verified_bundle(bundle_path: Path, dest_dir: Path) -> list[str]:
    """Extract an already-verified .gemss.zip bundle into dest_dir with strict containment checks."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    root_resolved = dest_dir.resolve()
    extracted: list[str] = []
    with zipfile.ZipFile(bundle_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if not name or name.endswith("/"):
                continue
            # Double-check symlink bits & traversal even after verify_speedstart_bundle
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"Symlink rejected in bundle: {name}")
            rel = Path(name)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"Path traversal rejected in bundle: {name}")
            target = (root_resolved / rel).resolve()
            if root_resolved not in target.parents and target != root_resolved:
                raise ValueError(f"Escaped extraction target rejected: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=65536)
                dst.flush()
                os.fsync(dst.fileno())
            extracted.append(name)
    _fsync_dir(root_resolved)
    return sorted(extracted)


class GemAppStoreRegistry:
    """Headless, atomic, SHA-384-verified native GEM App Store registry.

    Manages:
      - Built-in catalog offload/restore state (mirrored to offloaded_apps.json)
      - Optional store-only apps (Available -> Installed -> Offloaded -> Reinstall)
      - Strict separation between immutable code payloads (`packages/`) and persistent
        user data (`app-data/` + `config/`), so offloading reclaims disk & RAM while
        preserving every user file and preference.
      - Pull-only publisher catalog creation & remote HTTPS catalog syncing.
    """

    def __init__(
        self,
        *,
        store_root: Path | None = None,
        bundled_catalog_path: Path | None = None,
        legacy_offloaded_path: Path | None = None,
        private_catalog_path: Path | None = None,
        include_private: bool | None = None,
    ) -> None:
        self.store_root: Path = Path(store_root or DEFAULT_STORE_ROOT)
        self.bundled_catalog_path: Path = Path(bundled_catalog_path or BUNDLED_CATALOG_PATH)
        self.legacy_offloaded_path: Path = Path(
            legacy_offloaded_path or (self.store_root.parent / "offloaded_apps.json")
        )
        self.private_catalog_path: Path = (
            Path(private_catalog_path).expanduser()
            if private_catalog_path is not None
            else DEFAULT_PRIVATE_CATALOG_PATH
        )
        if include_private is False or os.environ.get("GEM_STORE_DISABLE_PRIVATE") == "1":
            self._private_catalog_enabled: bool = False
        elif include_private is True or private_catalog_path is not None:
            self._private_catalog_enabled = True
        else:
            self._private_catalog_enabled = bool(
                store_root is None
                and DEFAULT_STORE_ROOT == _CANONICAL_DEFAULT_STORE_ROOT
                and self.bundled_catalog_path == BUNDLED_CATALOG_PATH
            )
        self.staging_dir: Path = self.store_root / ".staging"
        self.packages_dir: Path = self.store_root / "packages"
        self.bundles_dir: Path = self.store_root / "bundles"
        self.app_data_dir: Path = self.store_root / "app-data"
        self.app_config_dir: Path = self.store_root / "config"
        self.state_path: Path = self.store_root / "state.json"
        self.publisher_catalog_path: Path = self.store_root / "publisher_catalog.json"
        self.synced_catalog_path: Path = self.store_root / "synced_catalog.json"

    # ---- Persistent Ledger Helpers ----

    def _default_state(self) -> dict[str, Any]:
        return {
            "contract": STORE_STATE_CONTRACT,
            "catalog_epoch": 0,
            "feed_url": DEFAULT_REMOTE_CATALOG_URL,
            "installed": {},
            "offloaded": {},
            "recent_launches": [],
            "updated_at": _utc_now_iso(),
        }

    def load_state(self) -> dict[str, Any]:
        st = self._default_state()
        try:
            if self.state_path.is_file():
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    st["catalog_epoch"] = max(0, int(raw.get("catalog_epoch") or 0))
                    feed = str(raw.get("feed_url") or DEFAULT_REMOTE_CATALOG_URL).strip()
                    st["feed_url"] = feed or DEFAULT_REMOTE_CATALOG_URL
                    if isinstance(raw.get("installed"), dict):
                        st["installed"] = dict(raw["installed"])
                    if isinstance(raw.get("offloaded"), dict):
                        st["offloaded"] = {
                            k: v
                            for k, v in raw["offloaded"].items()
                            if isinstance(k, str) and k not in CORE_PROTECTED_APP_IDS
                        }
                    if isinstance(raw.get("recent_launches"), list):
                        st["recent_launches"] = [
                            str(x).strip().lower()
                            for x in raw["recent_launches"]
                            if isinstance(x, str) and str(x).strip()
                        ][:16]
                    st["updated_at"] = str(raw.get("updated_at") or st["updated_at"])
        except Exception:
            pass

        # Merge legacy offloaded_apps.json seamlessly so older tests & sessions stay in sync.
        try:
            if self.legacy_offloaded_path.is_file():
                legacy = json.loads(self.legacy_offloaded_path.read_text(encoding="utf-8"))
                if isinstance(legacy, list):
                    for aid in legacy:
                        sid = str(aid or "").strip()
                        if sid and sid not in CORE_PROTECTED_APP_IDS and sid not in st["offloaded"]:
                            st["offloaded"][sid] = {
                                "offloaded_at": _utc_now_iso(),
                                "kind": "builtin",
                            }
        except Exception:
            pass
        return st

    def save_state(self, state: Mapping[str, Any]) -> None:
        out = self._default_state()
        out["catalog_epoch"] = max(0, int(state.get("catalog_epoch") or 0))
        out["feed_url"] = str(state.get("feed_url") or DEFAULT_REMOTE_CATALOG_URL).strip() or DEFAULT_REMOTE_CATALOG_URL
        out["installed"] = dict(state.get("installed") or {})
        out["offloaded"] = {
            str(k): v
            for k, v in (state.get("offloaded") or {}).items()
            if str(k).strip() and str(k).strip() not in CORE_PROTECTED_APP_IDS
        }
        out["recent_launches"] = [
            str(x).strip().lower()
            for x in (state.get("recent_launches") or [])
            if isinstance(x, str) and str(x).strip()
        ][:16]
        out["updated_at"] = _utc_now_iso()
        atomic_write_json(self.state_path, out)
        # Keep legacy offloaded_apps.json mirror updated atomically
        atomic_write_json(self.legacy_offloaded_path, sorted(out["offloaded"].keys()))

    # ---- Catalog Discovery & Merging ----

    def _load_verified_catalog_file(self, path: Path, *, origin: str) -> tuple[int, list[StoreAppEntry]]:
        if not path.is_file():
            return 0, []
        sig_path = Path(f"{path}.sig")
        is_default_bundled = path.resolve(strict=False) == BUNDLED_CATALOG_PATH.resolve(strict=False)
        if is_default_bundled or sig_path.is_file():
            sig_ver = verify_detached_ed25519_file(path, sig_path=sig_path)
            if not sig_ver.get("ok"):
                return 0, []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return 0, []
        ver = verify_catalog_document(raw)
        if not ver["ok"]:
            return 0, []
        entries = [
            StoreAppEntry(
                **{
                    **asdict(e),
                    "origin": origin,
                }
            )
            for e in ver["entries"]
        ]
        return int(ver["epoch"]), entries

    def _load_private_catalog_entries(self) -> tuple[bool, dict[str, Any], list[StoreAppEntry]]:
        """Fail-closed loader for owner-only 0700/0600 private_catalog.json."""
        p = self.private_catalog_path
        parent = p.parent
        dir_0700_ok = False
        if not parent.is_symlink() and parent.exists():
            try:
                st_dir = os.lstat(parent)
                dmode = stat.S_IMODE(st_dir.st_mode)
                dir_0700_ok = bool(
                    stat.S_ISDIR(st_dir.st_mode)
                    and st_dir.st_uid == os.getuid()
                    and (dmode & 0o077) == 0
                    and (dmode & ~0o700) == 0
                )
            except OSError:
                dir_0700_ok = False

        present = p.exists() or p.is_symlink()
        if not present:
            return (
                True,
                {
                    "enabled": self._private_catalog_enabled,
                    "present": False,
                    "dir_0700_ok": dir_0700_ok,
                    "mode_0600_ok": False,
                    "ok": True,
                    "app_count": 0,
                    "errors": [],
                },
                [],
            )

        from .gem_repo_helix import validate_private_dir_and_file

        perm_ok, perm_errors = validate_private_dir_and_file(p)
        mode_0600_ok = False
        if not p.is_symlink() and p.is_file():
            try:
                st_file = os.lstat(p)
                fmode = stat.S_IMODE(st_file.st_mode)
                mode_0600_ok = bool(
                    st_file.st_uid == os.getuid()
                    and (fmode & 0o077) == 0
                    and (fmode & ~0o600) == 0
                )
            except OSError:
                mode_0600_ok = False

        if not perm_ok:
            return (
                False,
                {
                    "enabled": self._private_catalog_enabled,
                    "present": True,
                    "dir_0700_ok": dir_0700_ok,
                    "mode_0600_ok": mode_0600_ok,
                    "ok": False,
                    "app_count": 0,
                    "errors": perm_errors,
                },
                [],
            )

        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return (
                False,
                {
                    "enabled": self._private_catalog_enabled,
                    "present": True,
                    "dir_0700_ok": dir_0700_ok,
                    "mode_0600_ok": mode_0600_ok,
                    "ok": False,
                    "app_count": 0,
                    "errors": [f"Failed to parse private catalog JSON: {exc}"],
                },
                [],
            )

        ver = verify_catalog_document(raw)
        if not ver["ok"]:
            return (
                False,
                {
                    "enabled": self._private_catalog_enabled,
                    "present": True,
                    "dir_0700_ok": dir_0700_ok,
                    "mode_0600_ok": mode_0600_ok,
                    "ok": False,
                    "app_count": 0,
                    "errors": list(ver["errors"]),
                },
                [],
            )

        entries = [
            StoreAppEntry(
                **{
                    **asdict(e),
                    "origin": "private_local",
                }
            )
            for e in ver["entries"]
        ]
        return (
            True,
            {
                "enabled": self._private_catalog_enabled,
                "present": True,
                "dir_0700_ok": dir_0700_ok,
                "mode_0600_ok": mode_0600_ok,
                "ok": True,
                "epoch": int(ver["epoch"]),
                "app_count": len(entries),
                "errors": [],
            },
            entries,
        )

    def load_store_catalog(self) -> dict[str, StoreAppEntry]:
        """Return merged optional Store apps (bundled -> synced remote -> local publisher -> optional 0600 private)."""
        merged: dict[str, StoreAppEntry] = {}
        for path, origin in (
            (self.bundled_catalog_path, "bundled_catalog"),
            (self.synced_catalog_path, "synced"),
            (self.publisher_catalog_path, "publisher"),
        ):
            _epoch, entries = self._load_verified_catalog_file(path, origin=origin)
            for e in entries:
                merged[e.app_id] = e
        if self._private_catalog_enabled:
            priv_ok, _priv_meta, priv_entries = self._load_private_catalog_entries()
            if priv_ok:
                for e in priv_entries:
                    if e.app_id not in merged:
                        merged[e.app_id] = e
        return merged

    def get_store_entry(self, app_id: str) -> StoreAppEntry | None:
        return self.load_store_catalog().get(str(app_id or "").strip().lower())

    def get_installed_store_apps(self) -> dict[str, dict[str, Any]]:
        st = self.load_state()
        return dict(st.get("installed") or {})

    def get_offloaded_ids(self) -> set[str]:
        st = self.load_state()
        return {k for k in (st.get("offloaded") or {}).keys() if k not in CORE_PROTECTED_APP_IDS}

    def get_app_data_dir(self, app_id: str) -> Path:
        aid = str(app_id or "").strip().lower()
        return self.app_data_dir / aid

    def get_app_config_dir(self, app_id: str) -> Path:
        aid = str(app_id or "").strip().lower()
        return self.app_config_dir / aid

    def record_app_launch(self, app_id: str) -> list[str]:
        """Record an app launch in persistent recently-used history (most recent first)."""
        aid = str(app_id or "").strip().lower()
        if not aid:
            return self.get_recent_apps()
        st = self.load_state()
        recents = [x for x in (st.get("recent_launches") or []) if x != aid]
        recents.insert(0, aid)
        st["recent_launches"] = recents[:12]
        self.save_state(st)
        return list(st["recent_launches"])

    def get_recent_apps(self, *, limit: int = 8) -> list[str]:
        st = self.load_state()
        return list(st.get("recent_launches") or [])[: max(1, int(limit))]

    def list_collections(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c["id"],
                "title": c["title"],
                "tagline": c["tagline"],
                "app_ids": list(c["app_ids"]),
            }
            for c in CURATED_COLLECTIONS
        ]

    def search_inventory(
        self,
        query: str = "",
        *,
        builtin_specs: Sequence[Any] = (),
        collection_id: str = "",
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        """Smart fuzzy search + collection filtering across all built-in and Store apps."""
        rows = self.list_inventory(builtin_specs=builtin_specs)
        if collection_id:
            col_map = {c["id"]: set(c["app_ids"]) for c in CURATED_COLLECTIONS}
            allow = col_map.get(str(collection_id).strip(), set())
            rows = [r for r in rows if r["app_id"] in allow]
        q = str(query or "").strip()
        if not q:
            return rows[: max(1, int(limit))]
        catalog = self.load_store_catalog()
        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            entry = catalog.get(r["app_id"])
            kws = entry.keywords if entry is not None else ()
            sc = fuzzy_search_score(
                q,
                app_id=r["app_id"],
                title=r["title"],
                description=r.get("description", ""),
                category=r.get("category", ""),
                keywords=kws,
            )
            if sc > 0.0:
                scored.append((sc, {**r, "search_score": round(sc, 2)}))
        scored.sort(key=lambda pair: (-pair[0], pair[1]["title"].lower()))
        return [item for _sc, item in scored[: max(1, int(limit))]]

    def app_state(self, app_id: str, *, builtin_ids: Iterable[str] = ()) -> str:
        """Return 'installed', 'offloaded', or 'available' for any app_id."""
        aid = str(app_id or "").strip()
        st = self.load_state()
        if aid in st["offloaded"]:
            return "offloaded"
        if aid in st["installed"]:
            return "installed"
        if aid in set(builtin_ids):
            return "installed"
        if aid in self.load_store_catalog():
            return "available"
        return "unknown"

    # ---- Remote / Local Catalog Sync ----

    def sync_catalog(
        self,
        feed_url: str | None = None,
        *,
        timeout_s: float = 15.0,
        require_signature: bool | None = None,
        trusted_pubkey_b64: str | None = None,
        allow_custom_pubkey: bool = False,
    ) -> dict[str, Any]:
        """Download and verify a remote/local store_catalog.json with detached Ed25519 + epoch guard."""
        st = self.load_state()
        url = str(feed_url or st.get("feed_url") or DEFAULT_REMOTE_CATALOG_URL).strip()
        parsed = urllib.parse.urlparse(url)
        is_remote = parsed.scheme.lower() in ("https", "http")
        sig_url = (
            urllib.parse.urlunparse(parsed._replace(path=parsed.path + ".sig"))
            if parsed.scheme
            else f"{url}.sig"
        )
        local_p = _resolve_local_path(url)
        local_sig_exists = bool(local_p is not None and Path(f"{local_p}.sig").is_file())
        must_verify_sig = is_remote or (require_signature is True) or local_sig_exists

        self.staging_dir.mkdir(parents=True, exist_ok=True)
        staged = self.staging_dir / f"catalog-sync-{os.getpid()}.json"
        staged_sig = self.staging_dir / f"catalog-sync-{os.getpid()}.json.sig"
        sig_verified = False
        sig_meta: dict[str, Any] = {}
        try:
            byte_len, digest = _download_to_staging(url, staged, max_bytes=MAX_CATALOG_BYTES, timeout_s=timeout_s)
            raw_bytes = staged.read_bytes()

            if must_verify_sig:
                try:
                    _download_to_staging(sig_url, staged_sig, max_bytes=MAX_SIG_BYTES, timeout_s=timeout_s)
                except Exception as sig_exc:
                    return {
                        "ok": False,
                        "url": url,
                        "sig_url": sig_url,
                        "errors": [f"Detached Ed25519 signature fetch failed: {sig_exc}"],
                        "ed25519_verified": False,
                        "bytes": byte_len,
                        "sha384": digest,
                    }
                sig_meta = verify_detached_ed25519_bytes(
                    raw_bytes,
                    staged_sig.read_bytes(),
                    expected_pubkey_b64=trusted_pubkey_b64,
                    allow_custom_pubkey=allow_custom_pubkey,
                )
                if not sig_meta.get("ok"):
                    return {
                        "ok": False,
                        "url": url,
                        "sig_url": sig_url,
                        "errors": list(sig_meta.get("errors") or [sig_meta.get("error") or "Ed25519 verification failed"]),
                        "ed25519_verified": False,
                        "bytes": byte_len,
                        "sha384": digest,
                    }
                sig_verified = True

            raw = json.loads(raw_bytes.decode("utf-8"))
            ver = verify_catalog_document(raw, min_epoch=int(st.get("catalog_epoch") or 0))
            if not ver["ok"]:
                return {
                    "ok": False,
                    "url": url,
                    "errors": ver["errors"],
                    "ed25519_verified": sig_verified,
                    "bytes": byte_len,
                    "sha384": digest,
                }
            os.replace(str(staged), str(self.synced_catalog_path))
            synced_sig_path = Path(f"{self.synced_catalog_path}.sig")
            if sig_verified and staged_sig.is_file():
                os.replace(str(staged_sig), str(synced_sig_path))
            else:
                synced_sig_path.unlink(missing_ok=True)
            _fsync_dir(self.synced_catalog_path.parent)
            st["catalog_epoch"] = max(int(st.get("catalog_epoch") or 0), int(ver["epoch"]))
            st["feed_url"] = url
            self.save_state(st)
            return {
                "ok": True,
                "url": url,
                "epoch": int(ver["epoch"]),
                "app_count": len(ver["entries"]),
                "catalog_sha384": ver["catalog_sha384"],
                "ed25519_verified": sig_verified,
                "key_id": str(sig_meta.get("key_id") or "") if sig_verified else "",
                "bytes": byte_len,
            }
        except Exception as exc:
            return {"ok": False, "url": url, "errors": [str(exc)], "ed25519_verified": False}
        finally:
            for tmp_f in (staged, staged_sig):
                try:
                    tmp_f.unlink(missing_ok=True)
                except Exception:
                    pass

    # ---- Atomic Install / Download / Re-Download ----

    def install_store_app(self, app_id: str, *, timeout_s: float = 25.0) -> dict[str, Any]:
        """Download (if bundled), SHA-384 verify, stage on same FS, and install an optional store app.

        Preserves any existing user data in app-data/<app_id>/ and config/<app_id>/.
        Never adds the app to the user's Canvas automatically.
        """
        aid = str(app_id or "").strip().lower()
        catalog = self.load_store_catalog()
        entry = catalog.get(aid)
        if entry is None:
            return {"ok": False, "app_id": aid, "error": f"App {aid!r} not found in verified App Center catalog."}

        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.packages_dir.mkdir(parents=True, exist_ok=True)
        data_dir = self.get_app_data_dir(aid)
        cfg_dir = self.get_app_config_dir(aid)
        data_dir.mkdir(parents=True, exist_ok=True)
        cfg_dir.mkdir(parents=True, exist_ok=True)

        pkg_root = self.packages_dir / aid
        final_ver_dir = pkg_root / entry.version
        staged_bundle: Path | None = None
        staged_unpack: Path | None = None
        verified_sha384 = entry.bundle_sha384
        extracted_files: list[str] = []

        try:
            if entry.bundle_url:
                staged_bundle = self.staging_dir / f"{aid}-{entry.version}-{os.getpid()}.gemss.zip"
                base_dir = self.store_root if entry.origin == "publisher" else self.bundled_catalog_path.parent
                byte_len, actual_sha = _download_to_staging(
                    entry.bundle_url,
                    staged_bundle,
                    max_bytes=MAX_BUNDLE_BYTES,
                    base_dir=base_dir,
                    timeout_s=timeout_s,
                )
                if entry.bundle_size_bytes > 0 and byte_len != entry.bundle_size_bytes:
                    return {
                        "ok": False,
                        "app_id": aid,
                        "error": (
                            f"Download size check failed for {entry.title}: "
                            f"expected {entry.bundle_size_bytes} bytes, received {byte_len}."
                        ),
                        "expected_sha384": entry.bundle_sha384,
                        "actual_sha384": actual_sha,
                    }
                if not entry.bundle_sha384:
                    return {
                        "ok": False,
                        "app_id": aid,
                        "error": f"Catalog entry {aid!r} specifies a bundle without a pinned SHA-384 digest.",
                    }
                if actual_sha != entry.bundle_sha384:
                    return {
                        "ok": False,
                        "app_id": aid,
                        "error": (
                            f"SHA-384 verification failed for {entry.title}. "
                            "The package was blocked before extraction."
                        ),
                        "expected_sha384": entry.bundle_sha384,
                        "actual_sha384": actual_sha,
                    }
                verdict = verify_speedstart_bundle(staged_bundle)
                if not verdict.get("ok"):
                    return {
                        "ok": False,
                        "app_id": aid,
                        "error": f"SpeedStart bundle verification rejected {entry.title}.",
                        "verification_errors": list(verdict.get("errors") or ()),
                        "actual_sha384": actual_sha,
                    }
                verified_sha384 = actual_sha
                staged_unpack = self.staging_dir / f"unpack-{aid}-{entry.version}-{os.getpid()}"
                if staged_unpack.exists():
                    shutil.rmtree(staged_unpack, ignore_errors=True)
                extracted_files = _safe_extract_verified_bundle(staged_bundle, staged_unpack)

                # Atomic same-FS commit into packages/<app_id>/<version>
                pkg_root.mkdir(parents=True, exist_ok=True)
                backup_dir: Path | None = None
                if final_ver_dir.exists():
                    backup_dir = pkg_root / f".old-{entry.version}-{os.getpid()}"
                    if backup_dir.exists():
                        shutil.rmtree(backup_dir, ignore_errors=True)
                    os.replace(str(final_ver_dir), str(backup_dir))
                try:
                    os.replace(str(staged_unpack), str(final_ver_dir))
                    _fsync_dir(pkg_root)
                except Exception:
                    if backup_dir is not None and backup_dir.exists() and not final_ver_dir.exists():
                        os.replace(str(backup_dir), str(final_ver_dir))
                    raise
                if backup_dir is not None and backup_dir.exists():
                    shutil.rmtree(backup_dir, ignore_errors=True)
            else:
                # Declarative lightweight isolated web/command store app (no external payload needed)
                pkg_root.mkdir(parents=True, exist_ok=True)
                final_ver_dir.mkdir(parents=True, exist_ok=True)
                atomic_write_json(final_ver_dir / "app_descriptor.json", entry.to_catalog_dict())
                extracted_files = ["app_descriptor.json"]

            st = self.load_state()
            st["offloaded"].pop(aid, None)
            st["installed"][aid] = {
                "app_id": aid,
                "title": entry.title,
                "version": entry.version,
                "category": entry.category,
                "description": entry.description,
                "accent": entry.accent,
                "publisher": entry.publisher,
                "keywords": list(entry.keywords),
                "entry_kind": entry.entry_kind,
                "launch_url": entry.launch_url,
                "launch_command": list(entry.launch_command),
                "bundle_url": entry.bundle_url,
                "bundle_sha384": verified_sha384,
                "package_dir": str(final_ver_dir),
                "data_dir": str(data_dir),
                "config_dir": str(cfg_dir),
                "files": extracted_files,
                "installed_at": _utc_now_iso(),
                "default_on_canvas": False,
            }
            self.save_state(st)
            return {
                "ok": True,
                "app_id": aid,
                "title": entry.title,
                "version": entry.version,
                "state": "installed",
                "package_dir": str(final_ver_dir),
                "data_dir": str(data_dir),
                "config_dir": str(cfg_dir),
                "bundle_sha384": verified_sha384,
                "files": extracted_files,
                "added_to_canvas": False,
            }
        except Exception as exc:
            return {"ok": False, "app_id": aid, "error": str(exc)}
        finally:
            if staged_bundle is not None:
                try:
                    staged_bundle.unlink(missing_ok=True)
                except Exception:
                    pass
            if staged_unpack is not None and staged_unpack.exists():
                shutil.rmtree(staged_unpack, ignore_errors=True)

    # ---- Offload (Reclaim Code Payload & RAM, Strictly Preserve User Data) ----

    def offload_app(self, app_id: str) -> dict[str, Any]:
        """Offload a built-in or installed store app.

        Deletes only immutable code payloads in packages/<app_id>/ while keeping
        app-data/<app_id>/ and config/<app_id>/ completely intact for lossless restore.
        """
        aid = str(app_id or "").strip()
        if not aid or aid in CORE_PROTECTED_APP_IDS:
            return {"ok": False, "app_id": aid, "error": "Core system apps cannot be offloaded."}

        st = self.load_state()
        prev = st["installed"].pop(aid, None)
        reclaimed_bytes = 0
        pkg_root = self.packages_dir / aid
        if pkg_root.exists():
            for p in pkg_root.rglob("*"):
                if p.is_file():
                    try:
                        reclaimed_bytes += p.stat().st_size
                    except Exception:
                        pass
            shutil.rmtree(pkg_root, ignore_errors=True)

        st["offloaded"][aid] = {
            "offloaded_at": _utc_now_iso(),
            "kind": "store" if prev is not None else "builtin",
            "version": (prev or {}).get("version", ""),
            "bundle_sha384": (prev or {}).get("bundle_sha384", ""),
            "title": (prev or {}).get("title", ""),
            "reclaimed_bytes": reclaimed_bytes,
        }
        self.save_state(st)
        return {
            "ok": True,
            "app_id": aid,
            "state": "offloaded",
            "reclaimed_bytes": reclaimed_bytes,
            "user_data_preserved": True,
            "data_dir": str(self.get_app_data_dir(aid)),
        }

    def restore_app(self, app_id: str, *, timeout_s: float = 25.0) -> dict[str, Any]:
        """Restore an offloaded app (re-downloading & SHA-384 verifying if it is a store package)."""
        aid = str(app_id or "").strip()
        if not aid:
            return {"ok": False, "app_id": aid, "error": "Missing app_id."}

        catalog = self.load_store_catalog()
        if aid in catalog:
            return self.install_store_app(aid, timeout_s=timeout_s)

        st = self.load_state()
        st["offloaded"].pop(aid, None)
        self.save_state(st)
        return {
            "ok": True,
            "app_id": aid,
            "state": "installed",
            "user_data_preserved": True,
        }

    def purge_app_data(self, app_id: str) -> dict[str, Any]:
        """Explicit destructive purge of user data/config (only behind progressive disclosure)."""
        aid = str(app_id or "").strip().lower()
        if not aid or aid in CORE_PROTECTED_APP_IDS:
            return {"ok": False, "app_id": aid, "error": "Cannot purge core system app data."}
        removed = False
        for d in (self.get_app_data_dir(aid), self.get_app_config_dir(aid)):
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                removed = True
        return {"ok": True, "app_id": aid, "purged": removed}

    # ---- Pull-Only Publisher Workflow ("add apps onto there and not fill up everyone's canvas") ----

    def publish_app(
        self,
        *,
        app_id: str,
        title: str,
        category: str,
        description: str,
        version: str = "1.0.0",
        accent: str = "blue",
        publisher: str = "Nuclide Research",
        keywords: Sequence[str] = (),
        source_dir: str | Path | None = None,
        launch_url: str = "",
        launch_command: Sequence[str] = (),
        capabilities: Sequence[str] = ("sandbox_read", "canvas_render"),
        catalog_out: Path | None = None,
        bundle_out_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Package (as SHA-384 .gemss.zip if source_dir given) and publish an app into App Center.

        Pull-only guarantee: published apps appear strictly as 'Available' inside App Center
        with default_on_canvas=False and never mutate any user's Canvas, Dock, or Show Apps.
        """
        aid = str(app_id or "").strip().lower()
        if not _APP_ID_RE.fullmatch(aid) or aid in CORE_PROTECTED_APP_IDS:
            return {"ok": False, "error": f"Invalid or protected app_id: {aid!r}"}
        clean_title = str(title or "").strip()[:48]
        if not clean_title:
            return {"ok": False, "error": "Title is required."}
        cat = category if category in STORE_CATEGORIES else "Productivity"
        acc = accent if accent in _ACCENTS else "blue"

        bundle_url = ""
        bundle_sha = ""
        bundle_size = 0
        entry_kind = "web" if launch_url else ("command" if launch_command else "bundle")

        if source_dir is not None:
            src_p = Path(source_dir).expanduser().resolve()
            if not src_p.is_dir():
                return {"ok": False, "error": f"source_dir is not a directory: {src_p}"}
            files_map: dict[str, Path] = {}
            for fpath in sorted(src_p.rglob("*")):
                if fpath.is_file() and not fpath.is_symlink():
                    rel = fpath.relative_to(src_p).as_posix()
                    files_map[rel] = fpath
            if not files_map:
                return {"ok": False, "error": f"source_dir contains no files: {src_p}"}
            entrypoint = "main.py" if "main.py" in files_map else sorted(files_map.keys())[0]
            out_dir = Path(bundle_out_dir or self.bundles_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            bundle_file = out_dir / f"{aid}-{version}.gemss.zip"
            receipt = build_speedstart_bundle(
                bundle_file,
                {
                    "app_id": aid,
                    "title": clean_title,
                    "version": version,
                    "category": cat,
                    "entrypoint": entrypoint,
                    "capabilities": list(capabilities),
                },
                files_map,
            )
            ver = verify_speedstart_bundle(bundle_file)
            if not ver.get("ok"):
                return {
                    "ok": False,
                    "error": "Published bundle failed SpeedStart verification.",
                    "verification_errors": list(ver.get("errors") or ()),
                }
            bundle_url = str(bundle_file)
            bundle_sha = str(receipt.get("bundle_sha384") or file_sha384(bundle_file))
            bundle_size = int(bundle_file.stat().st_size)
            entry_kind = "bundle"
        elif launch_url:
            if not launch_url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
                return {"ok": False, "error": "launch_url must use https:// or local loopback http://127.0.0.1"}

        entry = StoreAppEntry(
            app_id=aid,
            title=clean_title,
            version=version,
            category=cat,
            description=str(description or f"Optional GEM app: {clean_title}").strip()[:240],
            accent=acc,
            publisher=str(publisher or "Nuclide Research").strip()[:64],
            keywords=tuple(str(k).strip().lower() for k in keywords if str(k).strip()) or (aid, clean_title.lower(), cat.lower()),
            entry_kind=entry_kind,
            launch_url=str(launch_url or "").strip(),
            launch_command=tuple(str(c) for c in launch_command if str(c).strip()),
            bundle_url=bundle_url,
            bundle_sha384=bundle_sha,
            bundle_size_bytes=bundle_size,
            default_on_canvas=False,
            origin="publisher",
        )

        target_catalog = Path(catalog_out or self.publisher_catalog_path)
        existing_epoch = 0
        existing_map: dict[str, StoreAppEntry] = {}
        if target_catalog.is_file():
            existing_epoch, existing_entries = self._load_verified_catalog_file(target_catalog, origin="publisher")
            for e in existing_entries:
                existing_map[e.app_id] = e
        existing_map[entry.app_id] = entry
        sealed = seal_catalog_document(
            list(existing_map.values()),
            epoch=max(1, existing_epoch + 1),
            publisher=entry.publisher,
        )
        atomic_write_json(target_catalog, sealed)
        return {
            "ok": True,
            "app_id": entry.app_id,
            "title": entry.title,
            "version": entry.version,
            "category": entry.category,
            "state": "available",
            "default_on_canvas": False,
            "catalog_path": str(target_catalog),
            "catalog_epoch": sealed["epoch"],
            "catalog_sha384": sealed["catalog_sha384"],
            "bundle_path": bundle_url,
            "bundle_sha384": bundle_sha,
        }

    def list_inventory(self, *, builtin_specs: Sequence[Any] = (), state_filter: str = "all") -> list[dict[str, Any]]:
        """Unified inventory across built-in and optional store apps for CLI and UI."""
        st = self.load_state()
        offloaded = set(st["offloaded"].keys())
        installed_store = dict(st["installed"])
        catalog = self.load_store_catalog()

        rows: list[dict[str, Any]] = []
        seen: set[str] = set()

        for spec in builtin_specs:
            aid = str(getattr(spec, "id", "") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            cur_state = "offloaded" if aid in offloaded else "installed"
            if state_filter != "all" and cur_state != state_filter:
                continue
            rows.append({
                "app_id": aid,
                "title": str(getattr(spec, "label", aid)),
                "version": "builtin",
                "category": str(getattr(spec, "category", "app")),
                "description": str(getattr(spec, "description", "")),
                "source": "builtin",
                "state": cur_state,
                "protected": aid in CORE_PROTECTED_APP_IDS,
                "default_on_canvas": False,
            })

        for aid, entry in sorted(catalog.items()):
            if aid in seen:
                continue
            seen.add(aid)
            if aid in offloaded:
                cur_state = "offloaded"
            elif aid in installed_store:
                cur_state = "installed"
            else:
                cur_state = "available"
            if state_filter != "all" and cur_state != state_filter:
                continue
            rows.append({
                "app_id": aid,
                "title": entry.title,
                "version": entry.version,
                "category": entry.category,
                "description": entry.description,
                "source": entry.origin,
                "entry_kind": entry.entry_kind,
                "state": cur_state,
                "protected": False,
                "bundle_sha384": entry.bundle_sha384,
                "default_on_canvas": False,
                "has_saved_data": self.get_app_data_dir(aid).exists(),
            })
        return rows

    def verify_integrity(
        self,
        *,
        require_signature: bool | None = None,
        trusted_pubkey_b64: str | None = None,
        allow_custom_pubkey: bool = False,
    ) -> dict[str, Any]:
        """Audit bundled, synced, and publisher catalogs with detached Ed25519 verification."""
        checks: dict[str, Any] = {}
        overall_ok = True
        for key, path in (
            ("bundled_catalog", self.bundled_catalog_path),
            ("synced_catalog", self.synced_catalog_path),
            ("publisher_catalog", self.publisher_catalog_path),
        ):
            is_default_bundled = (
                key == "bundled_catalog"
                and path.resolve(strict=False) == BUNDLED_CATALOG_PATH.resolve(strict=False)
            )
            must_sig = (
                (key == "bundled_catalog" and (is_default_bundled or require_signature is True))
                or (key == "synced_catalog" and require_signature is True)
            )
            sig_path = Path(f"{path}.sig")
            if not path.is_file():
                if must_sig:
                    checks[key] = {
                        "present": False,
                        "ok": False,
                        "ed25519_verified": False,
                        "ed25519_required": True,
                        "errors": [f"Required catalog file missing: {path}"],
                    }
                    overall_ok = False
                else:
                    checks[key] = {"present": False, "ok": True, "ed25519_verified": False}
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                ver = verify_catalog_document(raw)
                errors = list(ver["errors"])
                check_ok = bool(ver["ok"])
                sig_verified = False
                sig_key_id = ""
                if must_sig or sig_path.is_file():
                    sig_res = verify_detached_ed25519_file(
                        path,
                        sig_path=sig_path,
                        expected_pubkey_b64=trusted_pubkey_b64,
                        allow_custom_pubkey=allow_custom_pubkey,
                    )
                    sig_verified = bool(sig_res.get("ok"))
                    sig_key_id = str(sig_res.get("key_id") or "")
                    if not sig_verified:
                        check_ok = False
                        errors.extend(list(sig_res.get("errors") or [sig_res.get("error") or "Ed25519 verification failed"]))
                checks[key] = {
                    "present": True,
                    "ok": check_ok,
                    "epoch": ver["epoch"],
                    "app_count": len(ver["entries"]),
                    "ed25519_verified": sig_verified,
                    "ed25519_required": must_sig,
                    "ed25519_key_id": sig_key_id,
                    "errors": errors,
                }
                if not check_ok:
                    overall_ok = False
            except Exception as exc:
                checks[key] = {
                    "present": True,
                    "ok": False,
                    "ed25519_verified": False,
                    "ed25519_required": must_sig,
                    "errors": [str(exc)],
                }
                overall_ok = False
        st = self.load_state()
        _priv_ok, priv_status, _priv_entries = self._load_private_catalog_entries()
        return {
            "ok": overall_ok,
            "store_root": str(self.store_root),
            "catalog_epoch": st["catalog_epoch"],
            "installed_store_count": len(st["installed"]),
            "offloaded_count": len(st["offloaded"]),
            "pinned_pubkey_b64": PINNED_RELEASE_PUBKEY_B64,
            "bundled_catalog_ed25519_verified": bool(
                checks.get("bundled_catalog", {}).get("ed25519_verified", False)
            ),
            "checks": checks,
            "private_catalog": priv_status,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
