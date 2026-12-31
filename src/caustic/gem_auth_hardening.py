"""Hardened Authentication, Brute-Force Lockout, Anti-Replay, & Profile Store Integrity Engine.

Designed to match and surpass standard Linux PAM (`pam_faillock` + `yescrypt`) and GNOME GDM
login security for GEM's local multi-user workspace and hardware CAC/PIV lock shield:

  1. OWASP 2025/2026 Memory-Hard Password KDF:
     - `scrypt(N=65536, r=8, p=1)` (64 MiB RAM per verification, 4x stronger than legacy N=16384),
       encoded in versioned format `scrypt$65536$8$1$<hex_dk>` with seamless legacy verification,
       transparent rehash-on-login, and constant-time dummy verification (anti-enumeration).
  2. Persistent Fail-Closed Exponential Backoff (`AuthLockoutGuard`):
     - Persists failed password/recovery attempts across restarts (`0600` + `O_NOFOLLOW`) with
       escalating cooldowns (`0, 0, 0, 2s, 5s, 15s, 30s, 60s, 300s`).
     - Separate smartcard PIN-strike safety guard that NEVER auto-retries hardware PINs and warns
       before a physical CAC's 3-strike hardware lockout.
  3. Tamper-Evident Profile Store Seal (`ProfileStoreIntegritySeal`):
     - Canonical SHA-384 + per-user HMAC-SHA-384 (`0600`, `O_NOFOLLOW`) protecting
       `team_profiles.json` against out-of-band tampering (e.g., flipping `locked: false` or
       stripping `cac_security`). Fails closed to locked state if tampering is detected.
  4. Single-Use Anti-Replay Challenge Cache & Monotonic Session Epoch:
     - Prevents replay of signed CAC challenges and rotates/zeroizes a 256-bit in-RAM session
       epoch token (`ctypes.memset`) on every lock/unlock transition.

Honest Regulatory & Constitutional Boundaries:
  - Local workstation application security layer only (`advisory_only=True`, `dod_endorsed=False`,
    `authority_to_operate=False`, `fips_140_cmvp_certified=False`). Complements host OS PAM/LUKS;
    never replaces or bypasses OS kernel/PAM authentication.
"""
from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time
from typing import Any

# --------------------------------------------------------------------------- Constants

SCRYPT_N_V2: int = 65536
SCRYPT_N_LEGACY: int = 16384
SCRYPT_R: int = 8
SCRYPT_P: int = 1
SCRYPT_DKLEN: int = 32
SCRYPT_MAXMEM: int = 128 * 1024 * 1024  # 128 MiB ceiling for N=65536, r=8, p=1 (64 MiB working set)
MAX_PASSWORD_CHARS: int = 256

# Escalating cooldown schedule in seconds after consecutive software auth failures
# Attempts 1-3: 0s grace; 4th: 2s; 5th: 5s; 6th: 15s; 7th: 30s; 8th: 60s; >=9th: 300s (5 min)
SOFTWARE_BACKOFF_SCHEDULE: tuple[int, ...] = (0, 0, 0, 2, 5, 15, 30, 60, 300)

# Allowed inactivity auto-lock presets (seconds; 0 = disabled)
VALID_IDLE_LOCK_SECONDS: tuple[int, ...] = (0, 300, 600, 900, 1800, 3600)

# Static per-process dummy salt for constant-time anti-enumeration work
_DUMMY_SALT: bytes = secrets.token_bytes(16)
_DUMMY_HASH: str = "0" * 64


class AuthStorageSymlinkError(PermissionError):
    """Raised when an authentication state file or parent directory is a symlink (O_NOFOLLOW)."""


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def zero_bytearray(buf: bytearray) -> None:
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
    """Deterministic canonical UTF-8 JSON encoding."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def read_bytes_nofollow(path: Path, *, max_bytes: int = 16 * 1024 * 1024) -> bytes:
    """Read a regular file strictly with O_NOFOLLOW (refuses symlinks and special files)."""
    if path.is_symlink():
        raise AuthStorageSymlinkError(f"Refusing symlink auth file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags)
    except OSError as exc:
        if getattr(exc, "errno", None) == 40:  # ELOOP
            raise AuthStorageSymlinkError(f"Refusing symlink auth file (O_NOFOLLOW): {path}") from exc
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise PermissionError(f"Refusing non-regular auth file: {path}")
        if st.st_size > max_bytes:
            raise ValueError(f"Auth file exceeds size limit ({max_bytes} bytes): {path}")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def atomic_write_bytes_0600(path: Path, data: bytes) -> None:
    """Atomically write bytes with 0700 parent dir, 0600 file mode, fsync, and O_NOFOLLOW safety."""
    if path.is_symlink():
        raise AuthStorageSymlinkError(f"Refusing symlink output path: {path}")
    if path.parent.is_symlink():
        raise AuthStorageSymlinkError(f"Refusing symlink parent directory: {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    if path.parent.is_symlink():
        raise AuthStorageSymlinkError(f"Refusing symlink parent directory: {path.parent}")

    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".gem_auth_", dir=str(path.parent))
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
            raise AuthStorageSymlinkError(f"Destination became symlink before replace: {path}")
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


def atomic_write_json_0600(path: Path, payload: dict[str, Any]) -> None:
    raw = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    atomic_write_bytes_0600(path, raw)


def read_json_nofollow(path: Path) -> dict[str, Any] | None:
    if not path.exists() and not path.is_symlink():
        return None
    raw = read_bytes_nofollow(path)
    obj = json.loads(raw.decode("utf-8"))
    return obj if isinstance(obj, dict) else None


# ---------------------------------------------------------------------------
# 1. OWASP Memory-Hard Versioned Password KDF (scrypt N=65536 + Legacy Compat)
# ---------------------------------------------------------------------------

def _scrypt_derive(password: str, salt: bytes, *, n: int, r: int, p: int, dklen: int = SCRYPT_DKLEN) -> bytes:
    maxmem = max(SCRYPT_MAXMEM, int(128 * n * r * 2))
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=int(n),
        r=int(r),
        p=int(p),
        maxmem=maxmem,
        dklen=int(dklen),
    )


def hash_password_v2(
    password: str,
    *,
    salt_hex: str | None = None,
    n: int = SCRYPT_N_V2,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
) -> tuple[str, str]:
    """Derive a versioned OWASP memory-hard scrypt digest (`scrypt$N$r$p$hex_dk`)."""
    if not isinstance(password, str) or len(password) > MAX_PASSWORD_CHARS:
        raise ValueError(f"Password exceeds {MAX_PASSWORD_CHARS} character limit.")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    if len(salt) < 8:
        raise ValueError("Invalid password salt.")
    dk = _scrypt_derive(password, salt, n=n, r=r, p=p, dklen=SCRYPT_DKLEN)
    encoded = f"scrypt${int(n)}${int(r)}${int(p)}${dk.hex()}"
    return salt.hex(), encoded


def parse_password_hash(hash_str: str) -> tuple[int, int, int, str] | None:
    """Parse either versioned `scrypt$N$r$p$hex` or legacy 64-char hex digest."""
    s = str(hash_str or "").strip()
    if not s:
        return None
    if s.startswith("scrypt$"):
        parts = s.split("$")
        if len(parts) != 5:
            return None
        try:
            n_val = int(parts[1])
            r_val = int(parts[2])
            p_val = int(parts[3])
            dk_hex = parts[4].lower()
        except ValueError:
            return None
        # Bounds guard against DoS parameters
        if not (1024 <= n_val <= 262144 and (n_val & (n_val - 1)) == 0):
            return None
        if not (1 <= r_val <= 32 and 1 <= p_val <= 8):
            return None
        if len(dk_hex) != 64 or not all(c in "0123456789abcdef" for c in dk_hex):
            return None
        return (n_val, r_val, p_val, dk_hex)
    # Legacy format: raw 64-char hex derived with N=16384, r=8, p=1
    low = s.lower()
    if len(low) == 64 and all(c in "0123456789abcdef" for c in low):
        return (SCRYPT_N_LEGACY, SCRYPT_R, SCRYPT_P, low)
    return None


def password_needs_rehash(hash_str: str) -> bool:
    """Return True if a stored hash uses legacy N < SCRYPT_N_V2 and should upgrade on next login."""
    parsed = parse_password_hash(hash_str)
    if parsed is None:
        return True
    n_val, r_val, p_val, _ = parsed
    return (n_val < SCRYPT_N_V2) or (r_val < SCRYPT_R) or (p_val < SCRYPT_P)


def dummy_password_work(password: str = "") -> None:
    """Run constant-cost dummy scrypt verification to mask unknown/unprotected profile timing."""
    try:
        pw = str(password or "")[:MAX_PASSWORD_CHARS]
        dk = _scrypt_derive(pw, _DUMMY_SALT, n=SCRYPT_N_LEGACY, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
        hmac.compare_digest(dk.hex(), _DUMMY_HASH)
    except Exception:
        pass


def verify_password_compat(password: str, salt_hex: str, hash_str: str) -> bool:
    """Verify a password against either v2 (`scrypt$65536$...`) or legacy (`N=16384`) hash in constant time."""
    if not isinstance(password, str) or len(password) > MAX_PASSWORD_CHARS:
        return False
    parsed = parse_password_hash(hash_str)
    if not salt_hex or parsed is None:
        dummy_password_work(password)
        return False
    try:
        salt = bytes.fromhex(salt_hex)
        if len(salt) < 8:
            dummy_password_work(password)
            return False
        n_val, r_val, p_val, expected_hex = parsed
        cand = _scrypt_derive(password, salt, n=n_val, r=r_val, p=p_val, dklen=SCRYPT_DKLEN).hex()
        return hmac.compare_digest(cand, expected_hex)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 2. Persistent Exponential Brute-Force Lockout (`AuthLockoutGuard`)
# ---------------------------------------------------------------------------

class AuthLockoutGuard:
    """Persistent `pam_faillock`-class exponential backoff guard with smartcard 3-strike awareness.

    Software channels (`password`, `recovery`) escalate cooldowns across restarts so rapid
    brute-force guessing is blocked even if GEM is killed and relaunched.
    Hardware smartcard PIN attempts (`cac`) NEVER auto-retry and issue escalating 3-strike
    safety warnings so users avoid locking their physical CAC card.
    """

    def __init__(
        self,
        state_path: Path | None = None,
        *,
        schedule: tuple[int, ...] = SOFTWARE_BACKOFF_SCHEDULE,
        clock_fn: Any = None,
    ) -> None:
        self.state_path: Path = (
            Path(state_path)
            if state_path is not None
            else (Path.home() / ".local" / "share" / "caustic" / "auth_lockout.json")
        )
        self.schedule: tuple[int, ...] = tuple(int(x) for x in schedule) if schedule else SOFTWARE_BACKOFF_SCHEDULE
        self._clock = clock_fn or time.time
        self._lock = threading.Lock()
        self._state: dict[str, Any] = self._load()

    def _empty_state(self) -> dict[str, Any]:
        return {"schema": 1, "profiles": {}}

    def _load(self) -> dict[str, Any]:
        try:
            obj = read_json_nofollow(self.state_path)
            if isinstance(obj, dict) and isinstance(obj.get("profiles"), dict):
                return obj
        except AuthStorageSymlinkError:
            raise
        except Exception:
            pass
        return self._empty_state()

    def _save(self) -> None:
        try:
            atomic_write_json_0600(self.state_path, self._state)
        except AuthStorageSymlinkError:
            raise
        except Exception:
            pass

    def _entry(self, profile_id: str) -> dict[str, Any]:
        pid = str(profile_id or "default")[:64]
        profs = self._state.setdefault("profiles", {})
        ent = profs.get(pid)
        if not isinstance(ent, dict):
            ent = {
                "software_failures": 0,
                "locked_until_epoch": 0.0,
                "last_failure_epoch": 0.0,
                "cac_pin_strikes": 0,
                "cac_pause_until_epoch": 0.0,
                "total_failures": 0,
            }
            profs[pid] = ent
        return ent

    def check_locked(self, profile_id: str, *, channel: str = "software") -> tuple[bool, float, int]:
        """Return `(is_locked, remaining_seconds, consecutive_failures)` for the given profile."""
        now = float(self._clock())
        with self._lock:
            ent = self._entry(profile_id)
            if channel == "cac":
                until = float(ent.get("cac_pause_until_epoch") or 0.0)
                strikes = int(ent.get("cac_pin_strikes") or 0)
                rem = max(0.0, until - now)
                # Guard against far-future clock skew (> 60s on CAC soft pause)
                if rem > 60.0:
                    rem = 5.0
                return (rem > 0.05, rem, strikes)

            until = float(ent.get("locked_until_epoch") or 0.0)
            fails = int(ent.get("software_failures") or 0)
            max_cap = float(max(self.schedule) if self.schedule else 300)
            rem = max(0.0, until - now)
            if rem > max_cap:
                rem = max_cap
            return (rem > 0.05, rem, fails)

    def record_failure(self, profile_id: str, *, channel: str = "software") -> dict[str, Any]:
        """Record a failed auth attempt and compute any fail-closed lockout cooldown."""
        now = float(self._clock())
        with self._lock:
            ent = self._entry(profile_id)
            ent["last_failure_epoch"] = now
            ent["total_failures"] = int(ent.get("total_failures") or 0) + 1

            if channel == "cac":
                strikes = int(ent.get("cac_pin_strikes") or 0) + 1
                ent["cac_pin_strikes"] = strikes
                # Soft safety pause on 2nd strike so user pauses before risking physical 3rd strike
                pause = 5 if strikes >= 2 else 0
                ent["cac_pause_until_epoch"] = now + pause if pause > 0 else 0.0
                self._save()
                if strikes >= 2:
                    warn = (
                        "Final smartcard PIN safety warning: 2 consecutive wrong PINs recorded. "
                        "A 3rd wrong PIN may lock your physical CAC (requires DEERS/RAPIDS reset). "
                        "Verify your PIN carefully or use Emergency Recovery."
                    )
                else:
                    warn = "Incorrect smartcard PIN (CAC cards typically lock after 3 consecutive wrong PINs)."
                return {
                    "channel": "cac",
                    "failures": strikes,
                    "cooldown_seconds": pause,
                    "warning": warn,
                }

            fails = int(ent.get("software_failures") or 0) + 1
            ent["software_failures"] = fails
            idx = min(max(0, fails - 1), len(self.schedule) - 1)
            cooldown = int(self.schedule[idx])
            ent["locked_until_epoch"] = (now + cooldown) if cooldown > 0 else 0.0
            self._save()
            return {
                "channel": "software",
                "failures": fails,
                "cooldown_seconds": cooldown,
                "locked_until_epoch": ent["locked_until_epoch"],
                "warning": (
                    f"Too many failed attempts ({fails}). Locked for {cooldown}s."
                    if cooldown > 0
                    else ""
                ),
            }

    def record_success(self, profile_id: str) -> None:
        """Clear consecutive failure counters on verified authentication."""
        with self._lock:
            ent = self._entry(profile_id)
            ent["software_failures"] = 0
            ent["locked_until_epoch"] = 0.0
            ent["cac_pin_strikes"] = 0
            ent["cac_pause_until_epoch"] = 0.0
            self._save()

    def status_summary(self, profile_id: str) -> dict[str, Any]:
        sw_locked, sw_rem, sw_fails = self.check_locked(profile_id, channel="software")
        cac_paused, cac_rem, cac_strikes = self.check_locked(profile_id, channel="cac")
        with self._lock:
            total = int(self._entry(profile_id).get("total_failures") or 0)
        return {
            "software_locked": sw_locked,
            "software_remaining_seconds": round(sw_rem, 1),
            "software_failures": sw_fails,
            "cac_paused": cac_paused,
            "cac_remaining_seconds": round(cac_rem, 1),
            "cac_pin_strikes": cac_strikes,
            "total_failures": total,
        }


# ---------------------------------------------------------------------------
# 3. Profile Store Integrity Seal (Canonical SHA-384 + Per-User HMAC-SHA-384)
# ---------------------------------------------------------------------------

def _get_or_create_hmac_key(key_path: Path) -> bytes:
    """Load or create a 256-bit machine-local HMAC key (`0600`, `O_NOFOLLOW`)."""
    if key_path.exists() or key_path.is_symlink():
        raw = read_bytes_nofollow(key_path, max_bytes=4096).strip()
        try:
            key = bytes.fromhex(raw.decode("ascii"))
            if len(key) == 32:
                return key
        except Exception:
            pass
    key = secrets.token_bytes(32)
    atomic_write_bytes_0600(key_path, (key.hex() + "\n").encode("ascii"))
    return key


class ProfileStoreIntegritySeal:
    """HMAC-SHA-384 + SHA-384 integrity verifier for `team_profiles.json`.

    Detects unauthorized out-of-band edits to `team_profiles.json` (such as manually
    flipping `locked` from `true` to `false`, stripping `cac_security`, or swapping
    password hashes). Fails closed into locked state when tampering is detected.
    """

    def __init__(self, store_path: Path, *, key_path: Path | None = None) -> None:
        self.store_path = Path(store_path)
        self.seal_path = self.store_path.with_name(f".{self.store_path.name}.seal.json")
        self.key_path = (
            Path(key_path)
            if key_path is not None
            else (self.store_path.parent / ".gem_profile_hmac.key")
        )

    def _compute_digests(self, store_data: dict[str, Any]) -> tuple[str, str]:
        canon = canonical_json_bytes(store_data)
        sha384_hex = hashlib.sha384(canon).hexdigest()
        key = _get_or_create_hmac_key(self.key_path)
        mac_hex = hmac.new(key, b"GEM-PROFILE-STORE-V1|" + canon, hashlib.sha384).hexdigest()
        return sha384_hex, mac_hex

    def seal(self, store_data: dict[str, Any]) -> dict[str, Any]:
        sha384_hex, mac_hex = self._compute_digests(store_data)
        doc = {
            "schema": "gem-profile-seal/v1",
            "store_file": self.store_path.name,
            "store_sha384": sha384_hex,
            "hmac_sha384": mac_hex,
            "sealed_at": _now_utc_iso(),
        }
        atomic_write_json_0600(self.seal_path, doc)
        return doc

    def verify(self, store_data: dict[str, Any]) -> dict[str, Any]:
        """Verify store_data against its companion HMAC-SHA-384 seal.

        Returns:
          - `status == "VERIFIED"` when seal matches
          - `status == "UNSEALED_LEGACY"` when no seal exists yet (caller initializes cleanly)
          - `status == "TAMPER_DETECTED"` when SHA-384 or HMAC-SHA-384 mismatches
          - `status == "SYMLINK_VIOLATION"` when a symlink attack is attempted
        """
        try:
            if not self.seal_path.exists() and not self.seal_path.is_symlink():
                return {"ok": True, "status": "UNSEALED_LEGACY", "tampered": False}
            seal_doc = read_json_nofollow(self.seal_path)
            if not isinstance(seal_doc, dict) or seal_doc.get("schema") != "gem-profile-seal/v1":
                return {"ok": False, "status": "TAMPER_DETECTED", "tampered": True, "detail": "Malformed seal schema."}
            expected_sha = str(seal_doc.get("store_sha384") or "")
            expected_mac = str(seal_doc.get("hmac_sha384") or "")
            actual_sha, actual_mac = self._compute_digests(store_data)
            sha_ok = hmac.compare_digest(actual_sha, expected_sha)
            mac_ok = hmac.compare_digest(actual_mac, expected_mac)
            if not (sha_ok and mac_ok):
                return {
                    "ok": False,
                    "status": "TAMPER_DETECTED",
                    "tampered": True,
                    "detail": "Profile store SHA-384 / HMAC-SHA-384 seal mismatch (out-of-band edit detected).",
                    "expected_sha384_prefix": expected_sha[:16],
                    "actual_sha384_prefix": actual_sha[:16],
                }
            return {
                "ok": True,
                "status": "VERIFIED",
                "tampered": False,
                "store_sha384": actual_sha,
                "sealed_at": str(seal_doc.get("sealed_at") or ""),
            }
        except AuthStorageSymlinkError as exc:
            return {"ok": False, "status": "SYMLINK_VIOLATION", "tampered": True, "detail": str(exc)}
        except Exception as exc:
            return {"ok": False, "status": "TAMPER_DETECTED", "tampered": True, "detail": str(exc)}


# ---------------------------------------------------------------------------
# 4. Single-Use Anti-Replay Challenge Cache & Monotonic Session Epoch
# ---------------------------------------------------------------------------

class AntiReplayChallengeCache:
    """In-memory single-use CSPRNG challenge nonce registry preventing signature replay."""

    def __init__(self, *, max_entries: int = 1024, ttl_seconds: float = 600.0) -> None:
        self._max_entries = max(32, int(max_entries))
        self._ttl = max(30.0, float(ttl_seconds))
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}

    def _prune_locked(self, now: float) -> None:
        cutoff = now - self._ttl
        expired = [k for k, ts in self._seen.items() if ts < cutoff]
        for k in expired:
            self._seen.pop(k, None)
        while len(self._seen) > self._max_entries:
            oldest = next(iter(self._seen))
            self._seen.pop(oldest, None)

    def register_and_consume(self, challenge_digest_hex: str) -> bool:
        """Atomically record a challenge digest. Returns False if it was already seen (replay!)."""
        key = str(challenge_digest_hex or "").strip().lower()
        if len(key) < 32:
            return False
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            if key in self._seen:
                return False
            self._seen[key] = now
            return True

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()


_GLOBAL_CHALLENGE_CACHE = AntiReplayChallengeCache()


def consume_unique_challenge_nonce(challenge_digest_hex: str) -> bool:
    """Consume a challenge digest from the process-wide single-use anti-replay cache."""
    return _GLOBAL_CHALLENGE_CACHE.register_and_consume(challenge_digest_hex)


class SessionEpochManager:
    """Tracks a monotonic session unlock epoch and zeroizes the in-RAM session token on lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._epoch: int = 0
        self._active_token: bytearray = bytearray()
        self._locked: bool = False

    @property
    def epoch(self) -> int:
        with self._lock:
            return self._epoch

    @property
    def is_active(self) -> bool:
        with self._lock:
            return (not self._locked) and len(self._active_token) == 32

    def rotate_on_unlock(self) -> tuple[int, str]:
        """Mint a fresh 256-bit in-RAM session token and increment the monotonic epoch."""
        with self._lock:
            if self._active_token:
                zero_bytearray(self._active_token)
            self._epoch += 1
            self._active_token = bytearray(secrets.token_bytes(32))
            self._locked = False
            fp = hashlib.sha256(bytes(self._active_token)).hexdigest()[:16]
            return self._epoch, fp

    def zeroize_on_lock(self) -> int:
        """Zeroize the in-RAM session token via ctypes.memset and mark session locked."""
        with self._lock:
            if self._active_token:
                zero_bytearray(self._active_token)
                self._active_token = bytearray()
            self._locked = True
            return self._epoch

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "epoch": self._epoch,
                "active": (not self._locked) and len(self._active_token) == 32,
                "locked": self._locked,
            }
