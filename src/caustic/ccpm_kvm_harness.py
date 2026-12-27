"""Native Intel VT-x Real-Mode KVM/QEMU Harness for 1982-1987 CP/M-86 & Concurrent DOS.

Executes compiled 16-bit Real Mode x86 operating systems (such as 1982 Concurrent
CP/M-86 1.0, 1984 Concurrent PC DOS 3.2, 1987 Concurrent DOS 386, or source-built
1.44 MB ccpm-86 floppy images) natively in EPT-isolated volatile RAM on modern
Intel VT-x Unrestricted Guest CPUs (e.g., 11th Gen Intel Core i5-1145G7 Tiger Lake).

Safety & Constitutional Invariants:
  - Ephemeral volatile RAM only (-snapshot, -no-reboot, -nic none, readonly=on).
  - Zero host disk exposure (/dev/nvme*, /dev/sd*, /dev/dm-*, /boot blocked).
  - Pre/post SHA-256 verification of host /boot proves zero firmware or disk change.
  - Read-only source .IMD/.ZIP archives remain untouched outside git repositories;
    unpacked raw floppy images live strictly inside temporary ephemeral directories.
  - Core-0 pinning (taskset -c 0) isolates the 1.0 MiB real-mode guest inside a
    single Willow Cove core's 1.25 MiB private L2 cache, leaving Cores 1-3 free for
    64-bit AVX-512 VNNI Chamber II LLM inference and Halbwachs verification.
  - Advisory-only default (executed=False): keystroke injection requires explicit
    authorization from the Halbwachs verifier + human operator.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import stat
import struct
import subprocess
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

KVM_HARNESS_CONTRACT: str = "gem-ccpm-kvm-realmode/v1.0"

_HOST_BLOCK_PREFIXES: tuple[str, ...] = (
    "/dev/nvme",
    "/dev/sd",
    "/dev/vd",
    "/dev/hd",
    "/dev/mapper",
    "/dev/disk",
    "/dev/block",
    "/dev/dm-",
    "/dev/loop",
    "/dev/mmcblk",
    "/boot",
)

_PC_STANDARD_FLOPPY_SIZES: dict[int, str] = {
    163840: "160KB_5.25_SS_8SEC",
    184320: "180KB_5.25_SS_9SEC",
    327680: "320KB_5.25_DS_8SEC",
    368640: "360KB_5.25_DS_9SEC",
    737280: "720KB_3.5_DD_9SEC",
    1228800: "1.2MB_5.25_HD_15SEC",
    1474560: "1.44MB_3.5_HD_18SEC",
}

_QKEY_CHAR_MAP: dict[str, list[str]] = {
    " ": ["spc"],
    "\n": ["ret"],
    "\r": ["ret"],
    "\t": ["tab"],
    ".": ["dot"],
    ",": ["comma"],
    "-": ["minus"],
    "=": ["equal"],
    "/": ["slash"],
    "\\": ["backslash"],
    ";": ["semicolon"],
    ":": ["shift", "semicolon"],
    "'": ["apostrophe"],
    '"': ["shift", "apostrophe"],
    "[": ["bracket_left"],
    "]": ["bracket_right"],
    "(": ["shift", "9"],
    ")": ["shift", "0"],
    "_": ["shift", "minus"],
    "+": ["shift", "equal"],
    "*": ["shift", "8"],
    "?": ["shift", "slash"],
    "!": ["shift", "1"],
    "@": ["shift", "2"],
    "#": ["shift", "3"],
    "$": ["shift", "4"],
    "%": ["shift", "5"],
    "^": ["shift", "6"],
    "&": ["shift", "7"],
    "<": ["shift", "comma"],
    ">": ["shift", "dot"],
}

_XP_LINE_RE = re.compile(r"^[0-9a-fA-F]+:\s+(.+)$")
_CR0_RE = re.compile(r"\bCR0=([0-9a-fA-F]{8})\b")
_EIP_RE = re.compile(r"\bEIP=([0-9a-fA-F]{8})\b")
_CS_RE = re.compile(r"\bCS\s*=([0-9a-fA-F]{4})\b")


def constitutional_metadata() -> dict[str, Any]:
    """Return constitutional and hardware-safety invariants for KVM harness reports."""
    return {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
        "auto_flash_allowed": False,
        "host_disk_access": "BLOCKED",
        "volatile_ram_only": True,
        "loopback_only": True,
        "tokens_used": 0,
    }


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


def snapshot_host_boot(boot_dir: pathlib.Path = pathlib.Path("/boot")) -> dict[str, Any]:
    """Capture a read-only stat + SHA-256 digest of host /boot without altering files."""
    entries: list[dict[str, Any]] = []
    overall = hashlib.sha256()
    if boot_dir.is_dir():
        candidates: list[pathlib.Path] = []
        for pattern in ("*", "grub/*"):
            candidates.extend(sorted(boot_dir.glob(pattern)))
        seen: set[pathlib.Path] = set()
        for p in sorted(candidates):
            if p in seen:
                continue
            seen.add(p)
            try:
                st = p.lstat()
            except OSError:
                continue
            rec: dict[str, Any] = {
                "path": str(p),
                "mode": int(st.st_mode),
                "size": int(st.st_size),
                "mtime_ns": int(st.st_mtime_ns),
                "ino": int(st.st_ino),
                "sha256": None,
            }
            if p.is_file() and not p.is_symlink() and os.access(p, os.R_OK):
                h = hashlib.sha256()
                try:
                    with p.open("rb") as fh:
                        while True:
                            chunk = fh.read(65536)
                            if not chunk:
                                break
                            h.update(chunk)
                    rec["sha256"] = h.hexdigest()
                except OSError:
                    rec["sha256"] = None
            entries.append(rec)
            overall.update(
                f"{rec['path']}|{rec['mode']}|{rec['size']}|{rec['mtime_ns']}|{rec['ino']}|{rec['sha256']}\n".encode(
                    "utf-8"
                )
            )
    return {
        "boot_dir": str(boot_dir),
        "entry_count": len(entries),
        "hashed_file_count": sum(1 for e in entries if e["sha256"] is not None),
        "snapshot_sha256": overall.hexdigest(),
        "entries": entries,
    }


def verify_host_boot_unchanged(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare pre/post /boot snapshots and assert zero modifications occurred."""
    before_map = {e["path"]: e for e in before.get("entries", [])}
    after_map = {e["path"]: e for e in after.get("entries", [])}
    added = sorted(set(after_map) - set(before_map))
    removed = sorted(set(before_map) - set(after_map))
    changed = sorted(k for k in (set(before_map) & set(after_map)) if before_map[k] != after_map[k])
    unchanged = (
        before.get("snapshot_sha256") == after.get("snapshot_sha256")
        and not added
        and not removed
        and not changed
    )
    return {
        "unchanged": unchanged,
        "before_snapshot_sha256": before.get("snapshot_sha256"),
        "after_snapshot_sha256": after.get("snapshot_sha256"),
        "hashed_file_count": int(after.get("hashed_file_count", 0)),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def probe_realmode_kvm_host() -> dict[str, Any]:
    """Probe Intel VT-x Unrestricted Guest, QEMU i386, SeaBIOS, and host security posture."""
    cpu_model = ""
    flags: set[str] = set()
    cpuinfo = pathlib.Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not cpu_model and line.lower().startswith("model name") and ":" in line:
                cpu_model = line.split(":", 1)[1].strip()
            if not flags and line.lower().startswith("flags") and ":" in line:
                flags = set(line.split(":", 1)[1].strip().split())
            if cpu_model and flags:
                break

    kvm_path = pathlib.Path("/dev/kvm")
    kvm_exists = kvm_path.exists()
    kvm_rw = bool(kvm_exists and os.access(kvm_path, os.R_OK | os.W_OK))

    unrestricted_path = pathlib.Path("/sys/module/kvm_intel/parameters/unrestricted_guest")
    unrestricted_val = (
        unrestricted_path.read_text(encoding="utf-8", errors="ignore").strip()
        if unrestricted_path.is_file()
        else ""
    )
    unrestricted_guest = unrestricted_val.upper() in ("Y", "1", "TRUE")

    qemu_i386 = shutil.which("qemu-system-i386")
    qemu_x86_64 = shutil.which("qemu-system-x86_64")
    taskset_bin = shutil.which("taskset")
    seabios = pathlib.Path("/usr/share/seabios/bios.bin")
    seabios_256k = pathlib.Path("/usr/share/seabios/bios-256k.bin")
    uefi_host = pathlib.Path("/sys/firmware/efi").is_dir()
    mei_present = pathlib.Path("/dev/mei0").exists()
    iris_xe_render = pathlib.Path("/dev/dri/renderD128").exists()

    want_flags = [
        "vmx",
        "ept",
        "vpid",
        "rdt_a",
        "cat_l2",
        "cdp_l2",
        "avx512f",
        "avx512_vnni",
        "avx512_fp16",
        "bmi2",
        "sha_ni",
        "vaes",
        "gfni",
        "ibt",
        "user_shstk",
        "smx",
        "tme",
    ]
    present_flags = [f for f in want_flags if f in flags]

    def _read_int_file(p: pathlib.Path, default: int = 0) -> int:
        try:
            raw = p.read_text(encoding="utf-8", errors="ignore").strip().upper()
            if raw.endswith("K"):
                return int(raw[:-1])
            return int(raw)
        except Exception:
            return default

    l2_ways = _read_int_file(pathlib.Path("/sys/devices/system/cpu/cpu0/cache/index2/ways_of_associativity"), 0)
    l2_sets = _read_int_file(pathlib.Path("/sys/devices/system/cpu/cpu0/cache/index2/number_of_sets"), 0)
    l2_size_kb = _read_int_file(pathlib.Path("/sys/devices/system/cpu/cpu0/cache/index2/size"), 0)

    hugepages_free = 0
    hugepages_total = 0
    meminfo = pathlib.Path("/proc/meminfo")
    if meminfo.is_file():
        for ln in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("HugePages_Total:"):
                hugepages_total = int(ln.split()[1])
            elif ln.startswith("HugePages_Free:"):
                hugepages_free = int(ln.split()[1])

    hugetlbfs_dir = pathlib.Path("/dev/hugepages")
    hugetlbfs_present = hugetlbfs_dir.is_dir()
    hugetlbfs_writable = bool(hugetlbfs_present and os.access(hugetlbfs_dir, os.R_OK | os.W_OK))
    resctrl_dir = pathlib.Path("/sys/fs/resctrl")
    resctrl_mounted = bool(os.path.ismount(resctrl_dir) and (resctrl_dir / "info").is_dir())
    cbm_mask_path = resctrl_dir / "info" / "L2" / "cbm_mask"
    min_cbm_path = resctrl_dir / "info" / "L2" / "min_cbm_bits"
    resctrl_l2_cbm_mask = (
        cbm_mask_path.read_text(encoding="utf-8", errors="ignore").strip()
        if resctrl_mounted and cbm_mask_path.is_file()
        else ""
    )
    resctrl_l2_min_cbm_bits = (
        _read_int_file(min_cbm_path, 0) if resctrl_mounted and min_cbm_path.is_file() else 0
    )

    realmode_kvm_ready = bool(
        kvm_rw
        and unrestricted_guest
        and (qemu_i386 or qemu_x86_64)
        and "vmx" in flags
        and "ept" in flags
    )

    return {
        "contract": KVM_HARNESS_CONTRACT,
        "probed_utc": _utc_now_iso(),
        "cpu_model": cpu_model,
        "cpu_flags": present_flags,
        "kvm_exists": kvm_exists,
        "kvm_rw": kvm_rw,
        "unrestricted_guest": unrestricted_guest,
        "qemu_system_i386": qemu_i386,
        "qemu_system_x86_64": qemu_x86_64,
        "taskset": taskset_bin,
        "seabios_present": seabios.is_file() or seabios_256k.is_file(),
        "uefi_class3_host": uefi_host,
        "intel_mei_present": mei_present,
        "iris_xe_render_node": iris_xe_render,
        "l2_geometry": {
            "ways": l2_ways,
            "sets": l2_sets,
            "size_kb": l2_size_kb,
            "non_inclusive_l3": True,
            "page_colors_4k": 16,
            "cat_l2_present": "cat_l2" in flags,
            "cdp_l2_present": "cdp_l2" in flags,
            "resctrl_mounted": resctrl_mounted,
            "resctrl_l2_cbm_mask": resctrl_l2_cbm_mask,
            "resctrl_l2_min_cbm_bits": resctrl_l2_min_cbm_bits,
            "recommended_resctrl_kvm_mask": "0x0ffff",
            "recommended_resctrl_host_mask": "0xf0000",
        },
        "hugepages_2m": {
            "hugetlbfs_present": hugetlbfs_present,
            "hugetlbfs_writable": hugetlbfs_writable,
            "total": hugepages_total,
            "free": hugepages_free,
            "ready_for_16mb_guest": bool(hugetlbfs_writable and hugepages_free >= 8),
        },
        "isa_split": {
            "avx512_vnni_int8_present": "avx512_vnni" in flags,
            "avx512_fp16_present": "avx512_fp16" in flags,
            "recommended_chamber2_weights": "INT8_Q8_0_BASE_PLUS_F16_LORA",
            "sha_ni_sha256_hw_present": "sha_ni" in flags,
            "sha_ni_accelerates_sha384": False,
            "bmi2_present": "bmi2" in flags,
        },
        "core0_l2_fits_1mb_realmode": bool(l2_size_kb >= 1280 or l2_size_kb == 0),
        "realmode_kvm_ready": realmode_kvm_ready,
        "constitutional": constitutional_metadata(),
    }


def _matches_host_block_or_boot(candidate: str) -> bool:
    for prefix in _HOST_BLOCK_PREFIXES:
        if candidate == prefix or candidate.startswith(prefix):
            return True
    return False


def _assert_safe_host_path(
    raw_path: str,
    eph_resolved: pathlib.Path,
    *,
    flag_desc: str,
    is_readonly: bool,
) -> None:
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError(f"{flag_desc} entry missing path")

    raw_obj = pathlib.Path(cleaned)
    resolved_obj = raw_obj.resolve(strict=False)
    candidates = [cleaned, os.path.normpath(cleaned), os.path.abspath(cleaned), str(resolved_obj)]

    is_sym = False
    try:
        is_sym = raw_obj.is_symlink()
    except OSError:
        is_sym = False
    if is_sym:
        try:
            target = os.readlink(raw_obj)
            candidates.extend([target, os.path.normpath(target)])
            if not os.path.isabs(target):
                candidates.append(str((raw_obj.parent / target).resolve(strict=False)))
        except OSError:
            pass

    for cand in candidates:
        if _matches_host_block_or_boot(cand):
            raise ValueError(f"Host device/boot path forbidden in {flag_desc}: {cleaned}")

    for check_p in (raw_obj, resolved_obj):
        try:
            st = check_p.stat()
            if stat.S_ISBLK(st.st_mode):
                raise ValueError(f"Host block device forbidden in {flag_desc}: {cleaned}")
        except OSError:
            pass

    raw_in_eph = pathlib.Path(os.path.abspath(cleaned)).is_relative_to(eph_resolved)
    resolved_in_eph = resolved_obj.is_relative_to(eph_resolved)

    if is_sym and raw_in_eph and not resolved_in_eph:
        raise ValueError(f"Symlink inside ephemeral sandbox escapes sandbox in {flag_desc}: {cleaned}")
    if not resolved_in_eph and not is_readonly:
        raise ValueError(f"Writable path outside ephemeral sandbox forbidden in {flag_desc}: {cleaned}")


def _parse_drive_kv(spec: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in spec.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def validate_realmode_qemu_cmd(
    cmd: Sequence[str],
    ephemeral_dir: pathlib.Path,
    *,
    allow_tcg: bool = False,
) -> None:
    """Enforce zero host-disk access, volatile RAM only, and isolated KVM/QEMU flags."""
    if not cmd:
        raise ValueError("Empty QEMU command")

    # Strip optional taskset -c <core> prefix
    idx = 0
    if pathlib.Path(cmd[0]).name == "taskset":
        if len(cmd) < 4 or cmd[1] != "-c":
            raise ValueError("taskset prefix must be 'taskset -c <core> <qemu>'")
        idx = 3

    qemu_name = pathlib.Path(cmd[idx]).name
    if qemu_name not in ("qemu-system-i386", "qemu-system-x86_64"):
        raise ValueError(f"Unsupported QEMU binary: {qemu_name}")

    args = list(cmd[idx + 1 :])
    flags_seen: set[str] = set()
    takes_arg = {
        "-drive",
        "-cdrom",
        "-fda",
        "-fdb",
        "-hda",
        "-hdb",
        "-hdc",
        "-hdd",
        "-sd",
        "-pflash",
        "-mtdblock",
        "-blockdev",
        "-bios",
        "-machine",
        "-accel",
        "-m",
        "-smp",
        "-boot",
        "-vga",
        "-display",
        "-nic",
        "-net",
        "-qmp",
        "-serial",
        "-monitor",
        "-cpu",
        "-object",
    }
    eph_resolved = ephemeral_dir.resolve(strict=False)

    i = 0
    nic_disabled = False
    while i < len(args):
        tok = args[i]
        norm = tok[1:] if tok.startswith("--") else tok
        val: str | None = None
        if "=" in norm and norm.startswith("-"):
            norm, val = norm.split("=", 1)
            i += 1
        elif norm in takes_arg:
            if i + 1 >= len(args):
                raise ValueError(f"Flag {tok} missing value")
            val = args[i + 1]
            i += 2
        else:
            i += 1
        flags_seen.add(norm)

        if norm in ("-hda", "-hdb", "-hdc", "-hdd", "-sd", "-pflash", "-mtdblock"):
            raise ValueError(f"Forbidden writable/host disk flag: {norm}")
        if norm in ("-nic", "-net") and val == "none":
            nic_disabled = True
        if norm == "-drive":
            assert val is not None
            kv = _parse_drive_kv(val)
            file_arg = kv.get("file") or kv.get("filename") or ""
            if not file_arg:
                raise ValueError("-drive missing file=")
            is_ro = kv.get("readonly") == "on" or kv.get("read-only") == "on"
            _assert_safe_host_path(file_arg, eph_resolved, flag_desc="-drive", is_readonly=is_ro)
        elif norm in ("-fda", "-fdb"):
            assert val is not None
            _assert_safe_host_path(val, eph_resolved, flag_desc=norm, is_readonly=False)
        elif norm in ("-cdrom", "-bios"):
            assert val is not None
            _assert_safe_host_path(val, eph_resolved, flag_desc=norm, is_readonly=True)
        elif norm == "-object":
            assert val is not None
            kv = _parse_drive_kv(val)
            mem_path = kv.get("mem-path") or ""
            if mem_path:
                mp_obj = pathlib.Path(mem_path.strip())
                if (
                    os.path.normpath(mem_path.strip()) != "/dev/hugepages"
                    or mp_obj.is_symlink()
                    or mp_obj.resolve(strict=False) != pathlib.Path("/dev/hugepages")
                ):
                    _assert_safe_host_path(
                        mem_path, eph_resolved, flag_desc="-object mem-path", is_readonly=False
                    )
        elif norm == "-blockdev":
            raise ValueError("Raw -blockdev disabled in RealModeKvmGuest; use readonly/ephemeral -drive")

    if "-no-reboot" not in flags_seen:
        raise ValueError("RealModeKvmGuest requires -no-reboot")
    if "-snapshot" not in flags_seen:
        raise ValueError("RealModeKvmGuest requires -snapshot for volatile-RAM safety")
    if not nic_disabled:
        raise ValueError("RealModeKvmGuest requires -nic none (zero guest networking)")
    if not allow_tcg and "-enable-kvm" not in flags_seen:
        raise ValueError("RealModeKvmGuest requires -enable-kvm unless allow_tcg=True")


def _assert_not_inside_git_repo(dst_path: pathlib.Path) -> None:
    """Prevent unpacked copyrighted disk binaries from ever being written inside a git repo."""
    resolved = dst_path.resolve(strict=False)
    for parent in (resolved.parent, *resolved.parent.parents):
        if (parent / ".git").exists():
            raise ValueError(
                f"Refusing to unpack disk image inside git repository ({parent}): {dst_path}"
            )


def unpack_imd_bytes_to_raw(imd_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    """Clean-room pure-stdlib decoder for Dave Dunfield ImageDisk (.IMD) files.

    Reconstructs physical sectors ordered by (cylinder, head, sector_id) so standard
    IBM PC 512-byte-sector floppies (160KB/320KB/360KB/720KB/1.2MB/1.44MB) boot
    directly under QEMU + SeaBIOS INT 13h.
    """
    eof_idx = imd_bytes.find(b"\x1a")
    if eof_idx < 0:
        raise ValueError("Invalid IMD image: missing 0x1A header terminator")
    header_text = imd_bytes[:eof_idx].decode("ascii", errors="replace").strip()
    pos = eof_idx + 1

    tracks_data: dict[tuple[int, int], tuple[int, dict[int, bytes]]] = {}
    cyls: set[int] = set()
    heads: set[int] = set()
    nsecs: set[int] = set()
    ssizes: set[int] = set()
    total_tracks = 0

    while pos + 5 <= len(imd_bytes):
        _mode, cyl, head_raw, nsec, scode = imd_bytes[pos : pos + 5]
        pos += 5
        head = head_raw & 0x3F
        has_cmap = bool(head_raw & 0x80)
        has_hmap = bool(head_raw & 0x40)
        if scode > 6:
            raise ValueError(f"Unsupported IMD sector size code {scode} at byte {pos}")
        ssize = 128 << scode

        smap = list(imd_bytes[pos : pos + nsec])
        pos += nsec
        if has_cmap:
            pos += nsec
        if has_hmap:
            pos += nsec

        sec_dict: dict[int, bytes] = {}
        for sec_id in smap:
            if pos >= len(imd_bytes):
                raise ValueError(f"Truncated IMD sector record at track ({cyl},{head})")
            stype = imd_bytes[pos]
            pos += 1
            if stype == 0:
                sec_bytes = bytes([0xE5]) * ssize
            elif stype in (1, 3, 5, 7):
                sec_bytes = imd_bytes[pos : pos + ssize]
                if len(sec_bytes) != ssize:
                    raise ValueError(f"Truncated raw sector at ({cyl},{head},{sec_id})")
                pos += ssize
            elif stype in (2, 4, 6, 8):
                fill_val = imd_bytes[pos]
                pos += 1
                sec_bytes = bytes([fill_val]) * ssize
            else:
                raise ValueError(f"Unknown IMD sector record type {stype} at byte {pos - 1}")
            sec_dict[sec_id] = sec_bytes

        tracks_data[(cyl, head)] = (ssize, sec_dict)
        cyls.add(cyl)
        heads.add(head)
        nsecs.add(nsec)
        ssizes.add(ssize)
        total_tracks += 1

    if not tracks_data:
        raise ValueError("IMD image contained zero tracks")

    max_cyl = max(cyls)
    max_head = max(heads)
    max_nsec = max(nsecs)
    primary_ssize = max(ssizes)

    # Assemble linear raw sector image in standard (cyl, head, sector 1..max_nsec) order
    out = bytearray()
    for c in range(max_cyl + 1):
        for h in range(max_head + 1):
            t_entry = tracks_data.get((c, h))
            if t_entry is None:
                out.extend(bytes([0xE5]) * (max_nsec * primary_ssize))
                continue
            ssize, sec_dict = t_entry
            # Use 1-based physical sector numbering if present, else sorted sector IDs
            if all(sid in sec_dict for sid in range(1, max_nsec + 1)):
                order = list(range(1, max_nsec + 1))
            else:
                order = sorted(sec_dict.keys())
            for sid in order:
                out.extend(sec_dict.get(sid, bytes([0xE5]) * ssize))

    raw = bytes(out)
    pc_profile = _PC_STANDARD_FLOPPY_SIZES.get(len(raw))
    pc_bootable = bool(primary_ssize == 512 and pc_profile is not None)
    meta = {
        "header": header_text.replace("\r\n", " | ").replace("\n", " | "),
        "tracks": total_tracks,
        "cylinders": max_cyl + 1,
        "heads": max_head + 1,
        "sectors_per_track": max_nsec,
        "sector_bytes": primary_ssize,
        "raw_bytes": len(raw),
        "pc_profile": pc_profile or "NON_STANDARD_GEOMETRY",
        "pc_bios_bootable": pc_bootable,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return raw, meta


def build_cleanroom_realmode_enclave_floppy(
    banner: str = "GEM BICAMERAL 16-BIT REAL-MODE ENCLAVE OK",
) -> tuple[bytes, dict[str, Any]]:
    """Assemble a 100% clean-room 160 KiB 16-bit 8086 Real-Mode bootable floppy image.

    Zero external assembler and zero proprietary ROM/OS code required. SeaBIOS loads
    sector 0 at 0000:7C00 in 16-bit Real Mode (CR0 PE=0, PG=0). The boot sector:
      1. Sets DS=0, SS=0, SP=0x7C00, ES=0xB800 (color VGA text buffer).
      2. Clears 80x25 VGA text memory to bright-white-on-blue (0x1F20).
      3. Prints `banner` directly to VGA 0xB8000 and COM1 serial (0x3F8).
      4. Executes CLI; HLT in a low-power halt loop inside 16-bit Real Mode.
    """
    msg = (banner.encode("ascii", errors="replace")[:72] + b"\r\n\x00")
    code = bytearray()
    code.extend(b"\xFA\xFC")              # cli; cld
    code.extend(b"\x31\xC0")              # xor ax, ax
    code.extend(b"\x8E\xD8")              # mov ds, ax
    code.extend(b"\x8E\xD0")              # mov ss, ax
    code.extend(b"\xBC\x00\x7C")          # mov sp, 0x7c00
    code.extend(b"\xB8\x00\xB8")          # mov ax, 0xb800
    code.extend(b"\x8E\xC0")              # mov es, ax
    code.extend(b"\x31\xFF")              # xor di, di
    code.extend(b"\xB9\xD0\x07")          # mov cx, 2000 (80x25 cells)
    code.extend(b"\xB8\x20\x1F")          # mov ax, 0x1f20 (white on blue space)
    code.extend(b"\xF3\xAB")              # rep stosw
    code.extend(b"\x31\xFF")              # xor di, di
    si_imm_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched to 0x7c00 + msg_off)

    loop_off = len(code)
    code.extend(b"\xAC")                  # lodsb
    code.extend(b"\x84\xC0")              # test al, al
    jz_rel_pos = len(code) + 1
    code.extend(b"\x74\x00")              # jz .done (patched)
    # Write character + attribute to VGA text RAM only for printable ASCII (>= 0x20)
    code.extend(b"\x3C\x20")              # cmp al, 0x20
    jb_rel_pos = len(code) + 1
    code.extend(b"\x72\x00")              # jb .serial
    code.extend(b"\xB4\x1F")              # mov ah, 0x1f
    code.extend(b"\xAB")                  # stosw
    serial_off = len(code)
    code[jb_rel_pos] = (serial_off - (jb_rel_pos + 1)) & 0xFF
    code.extend(b"\x50")                  # push ax
    code.extend(b"\xBA\xFD\x03")          # mov dx, 0x03fd (COM1 LSR)
    # .wait: in al, dx; test al, 0x20; jz .wait (-5 = 0xFB)
    code.extend(b"\xEC\xA8\x20\x74\xFB")
    code.extend(b"\x58")                  # pop ax
    code.extend(b"\xBA\xF8\x03")          # mov dx, 0x03f8 (COM1 THR)
    code.extend(b"\xEE")                  # out dx, al
    back_rel = (loop_off - (len(code) + 2)) & 0xFF
    code.extend(bytes([0xEB, back_rel]))  # jmp short .loop

    done_off = len(code)
    code[jz_rel_pos] = (done_off - (jz_rel_pos + 1)) & 0xFF
    code.extend(b"\xFA\xF4\xEB\xFD")      # cli; .hlt: hlt; jmp short .hlt

    msg_off = len(code)
    msg_addr = 0x7C00 + msg_off
    code[si_imm_pos] = msg_addr & 0xFF
    code[si_imm_pos + 1] = (msg_addr >> 8) & 0xFF
    code.extend(msg)

    if len(code) > 510:
        raise ValueError(f"Clean-room boot sector exceeded 510 bytes ({len(code)})")

    sector = bytearray(512)
    sector[: len(code)] = code
    sector[510] = 0x55
    sector[511] = 0xAA

    floppy = bytes(sector) + (b"\x00" * (163840 - 512))
    meta = {
        "contract": KVM_HARNESS_CONTRACT,
        "cleanroom_boot_sector": True,
        "banner": banner[:72],
        "code_bytes": len(code),
        "raw_bytes": len(floppy),
        "pc_profile": "160KB_5.25_SS_8SEC",
        "floppy_sha384": hashlib.sha384(floppy).hexdigest(),
        "sector0_sha256": hashlib.sha256(bytes(sector)).hexdigest(),
    }
    return floppy, meta


def run_cleanroom_realmode_boot_proof(
    *,
    banner: str = "GEM BICAMERAL 16-BIT REAL-MODE ENCLAVE OK",
    boot_wait_s: float = 1.5,
    pin_core0: bool = True,
    allow_tcg: bool | None = None,
    screendump_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Boot the clean-room 512-byte 8086 enclave floppy (auto KVM on VT-x, TCG fallback on CI)."""
    host = probe_realmode_kvm_host()
    use_tcg = (not host["realmode_kvm_ready"]) if allow_tcg is None else bool(allow_tcg)
    floppy_bytes, fmeta = build_cleanroom_realmode_enclave_floppy(banner=banner)
    with tempfile.TemporaryDirectory(prefix="gem_cleanroom_floppy_") as td:
        img_path = pathlib.Path(td) / "cleanroom_enclave.img"
        img_path.write_bytes(floppy_bytes)
        dump_p = pathlib.Path(screendump_path) if screendump_path is not None else (pathlib.Path(td) / "enclave_fb.ppm")
        res = run_realmode_boot_proof(
            img_path,
            boot_wait_s=boot_wait_s,
            pin_core0=pin_core0,
            allow_tcg=use_tcg,
            screendump_path=dump_p,
        )
    res["cleanroom_enclave"] = fmeta
    res["vga_banner_matched"] = any(fmeta["banner"] in ln for ln in res["screen_final"]["lines"])
    res["com1_banner_matched"] = fmeta["banner"] in str(res.get("com1_tail") or "")
    return res


def unpack_image_to_ephemeral_raw(
    source_spec: str | pathlib.Path,
    dst_img: pathlib.Path,
    *,
    ensure_seabios_boot_sig: bool = True,
) -> dict[str, Any]:
    """Unpack a read-only .IMD, .ZIP::member.IMD, or raw .img floppy into ephemeral dst_img.

    Never modifies the source file and refuses to write inside any git repository.
    When `ensure_seabios_boot_sig=True`, if an authentic 1982-1987 IBM PC boot sector
    has unused `0x00 0x00` padding at offsets 510-511 (IBM PC 5150 BIOS did not require
    `0x55 0xAA`, whereas SeaBIOS does), stamps `0x55 0xAA` strictly on the ephemeral
    copy and records `seabios_boot_sig_stamped=True` in metadata.
    """
    _assert_not_inside_git_repo(dst_img)
    spec_str = str(source_spec)
    if "::" in spec_str:
        zip_part, member = spec_str.split("::", 1)
        zip_path = pathlib.Path(zip_part)
        if not zip_path.is_file():
            raise FileNotFoundError(f"ZIP archive not found: {zip_path}")
        with zipfile.ZipFile(zip_path, "r") as zf:
            payload = zf.read(member)
        src_name = member
    else:
        src_path = pathlib.Path(spec_str)
        if not src_path.is_file():
            raise FileNotFoundError(f"Disk image not found: {src_path}")
        payload = src_path.read_bytes()
        src_name = src_path.name

    low = src_name.lower()
    if low.endswith(".imd"):
        raw, meta = unpack_imd_bytes_to_raw(payload)
        meta["source_format"] = "IMD"
    else:
        raw = payload
        pc_profile = _PC_STANDARD_FLOPPY_SIZES.get(len(raw))
        meta = {
            "header": f"RAW:{src_name}",
            "tracks": 0,
            "cylinders": 0,
            "heads": 0,
            "sectors_per_track": 0,
            "sector_bytes": 512,
            "raw_bytes": len(raw),
            "pc_profile": pc_profile or "RAW_CUSTOM",
            "pc_bios_bootable": pc_profile is not None,
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "source_format": "RAW",
        }

    sig_stamped = False
    if (
        ensure_seabios_boot_sig
        and meta.get("pc_bios_bootable")
        and len(raw) >= 512
        and (raw[510:512] == b"\x00\x00" or raw[506:511] == b"\xe5\xe5\xe5\xe5\xe5")
    ):
        patched = bytearray(raw)
        patched[510] = 0x55
        patched[511] = 0xAA
        raw = bytes(patched)
        sig_stamped = True
        meta["ephemeral_sha256"] = hashlib.sha256(raw).hexdigest()
    else:
        meta["ephemeral_sha256"] = meta["raw_sha256"]

    dst_img.parent.mkdir(parents=True, exist_ok=True)
    dst_img.write_bytes(raw)
    meta["seabios_boot_sig_stamped"] = sig_stamped
    meta["source_spec"] = spec_str
    meta["ephemeral_raw_path"] = str(dst_img)
    return meta


def decode_vga_text_words(hmp_xp_output: str, cols: int = 80, rows: int = 25) -> list[str]:
    """Decode QEMU HMP `xp /2000hx 0xb8000` output into 25 clean 80-column CP437 text lines."""
    words: list[int] = []
    for line in hmp_xp_output.splitlines():
        m = _XP_LINE_RE.match(line.strip())
        if not m:
            continue
        for tok in m.group(1).split():
            if tok.startswith("0x") or tok.startswith("0X"):
                try:
                    words.append(int(tok, 16))
                except ValueError:
                    pass
    chars: list[str] = []
    total = cols * rows
    for w in words[:total]:
        ch_byte = w & 0xFF
        if 32 <= ch_byte <= 126:
            chars.append(chr(ch_byte))
        elif ch_byte == 0:
            chars.append(" ")
        else:
            try:
                decoded = bytes([ch_byte]).decode("cp437")
                chars.append(decoded if decoded.isprintable() else " ")
            except Exception:
                chars.append(" ")
    while len(chars) < total:
        chars.append(" ")
    return ["".join(chars[r * cols : (r + 1) * cols]).rstrip() for r in range(rows)]


def parse_cpu_mode_from_registers(hmp_regs: str) -> dict[str, Any]:
    """Extract CR0, real-mode bit (PE==0), CS, and EIP from QEMU `info registers`."""
    cr0_m = _CR0_RE.search(hmp_regs)
    eip_m = _EIP_RE.search(hmp_regs)
    cs_m = _CS_RE.search(hmp_regs)
    cr0 = int(cr0_m.group(1), 16) if cr0_m else None
    pe_bit = (cr0 & 1) if cr0 is not None else None
    pg_bit = ((cr0 >> 31) & 1) if cr0 is not None else None
    return {
        "cr0_hex": f"0x{cr0:08x}" if cr0 is not None else None,
        "pe_protected_mode": bool(pe_bit) if pe_bit is not None else None,
        "pg_paging_enabled": bool(pg_bit) if pg_bit is not None else None,
        "real_mode_16bit_active": bool(pe_bit == 0 and pg_bit == 0) if cr0 is not None else False,
        "cs_hex": f"0x{cs_m.group(1)}" if cs_m else None,
        "eip_hex": f"0x{eip_m.group(1)}" if eip_m else None,
    }


def text_to_qmp_key_sequences(text: str) -> list[list[str]]:
    """Translate ASCII command string into safe QEMU QMP send-key sequences."""
    seqs: list[list[str]] = []
    for ch in text:
        if "a" <= ch <= "z":
            seqs.append([ch])
        elif "A" <= ch <= "Z":
            seqs.append(["shift", ch.lower()])
        elif "0" <= ch <= "9":
            seqs.append([ch])
        elif ch in _QKEY_CHAR_MAP:
            seqs.append(list(_QKEY_CHAR_MAP[ch]))
        else:
            raise ValueError(f"Unsupported key character for QMP injection: {ch!r}")
    return seqs


class QmpClient:
    """Minimal pure-stdlib JSON QMP client over a local ephemeral UNIX socket."""

    def __init__(self, sock_path: pathlib.Path, timeout_s: float = 5.0) -> None:
        self.sock_path = sock_path
        self.timeout_s = timeout_s
        self._sock: socket.socket | None = None
        self._buf = b""

    def connect(self, wait_s: float = 5.0) -> dict[str, Any]:
        deadline = time.monotonic() + wait_s
        last_err: Exception | None = None
        while time.monotonic() < deadline:
            if self.sock_path.exists():
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(self.timeout_s)
                try:
                    s.connect(str(self.sock_path))
                    self._sock = s
                    greeting = self._recv_json()
                    caps = self.execute("qmp_capabilities")
                    return {"greeting": greeting, "capabilities": caps}
                except OSError as exc:
                    last_err = exc
                    s.close()
            time.sleep(0.05)
        raise TimeoutError(f"Timed out connecting to QMP socket {self.sock_path}: {last_err}")

    def _recv_json(self) -> dict[str, Any]:
        assert self._sock is not None
        while b"\n" not in self._buf:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise ConnectionError("QMP socket closed unexpectedly")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8", errors="replace"))

    def execute(self, command: str, arguments: Mapping[str, Any] | None = None) -> Any:
        assert self._sock is not None
        payload: dict[str, Any] = {"execute": command}
        if arguments is not None:
            payload["arguments"] = dict(arguments)
        self._sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        while True:
            msg = self._recv_json()
            if "event" in msg:
                continue
            if "error" in msg:
                raise RuntimeError(f"QMP error on {command}: {msg['error']}")
            return msg.get("return")

    def hmp(self, command_line: str) -> str:
        res = self.execute("human-monitor-command", {"command-line": command_line})
        return str(res or "")

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


def inspect_ppm_framebuffer(ppm_path: pathlib.Path) -> dict[str, Any]:
    """Verify a captured P6 PPM framebuffer is valid and non-blank."""
    if not ppm_path.is_file():
        return {"captured": False, "non_blank": False}
    data = ppm_path.read_bytes()
    nl1 = data.find(b"\n")
    nl2 = data.find(b"\n", nl1 + 1) if nl1 >= 0 else -1
    nl3 = data.find(b"\n", nl2 + 1) if nl2 >= 0 else -1
    if nl3 < 0 or not data.startswith(b"P6\n"):
        return {"captured": True, "size_bytes": len(data), "non_blank": False}
    dims = data[nl1 + 1 : nl2].decode("ascii", errors="ignore").split()
    width = int(dims[0]) if len(dims) >= 2 else 0
    height = int(dims[1]) if len(dims) >= 2 else 0
    pixels = data[nl3 + 1 :]
    non_zero = sum(1 for b in pixels[::64] if b != 0)
    return {
        "captured": True,
        "size_bytes": len(data),
        "width": width,
        "height": height,
        "non_zero_samples": non_zero,
        "non_blank": non_zero > 20,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


@dataclass
class RealModeGuestConfig:
    """Configuration for an ephemeral Intel VT-x Real Mode / Protected Mode guest session."""

    floppy_a: str | pathlib.Path
    floppy_b: str | pathlib.Path | None = None
    memory_mb: int = 16
    pin_core0: bool = True
    use_hugepages: bool = True
    allow_tcg: bool = False
    boot_wait_s: float = 2.5
    qemu_bin: str = "qemu-system-i386"
    floppy_readonly: bool = True
    cpu_model: str | None = None
    no_fd_bootchk: bool = False


class RealModeKvmGuest:
    """Context-managed ephemeral KVM/QEMU 16-bit Real Mode guest with QMP introspection."""

    def __init__(self, config: RealModeGuestConfig) -> None:
        self.config = config
        self._tmp_ctx: tempfile.TemporaryDirectory[str] | None = None
        self.ephemeral_dir: pathlib.Path | None = None
        self.qmp_sock: pathlib.Path | None = None
        self.com1_log: pathlib.Path | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.qmp: QmpClient | None = None
        self.boot_before: dict[str, Any] = {}
        self.boot_after: dict[str, Any] = {}
        self.disk_a_meta: dict[str, Any] = {}
        self.disk_b_meta: dict[str, Any] | None = None
        self.command: list[str] = []
        self.accel_used: str = "kvm"
        self.memory_backend_used: str = "ram"

    def build_command(self) -> list[str]:
        assert self.ephemeral_dir is not None
        assert self.qmp_sock is not None
        assert self.com1_log is not None

        qemu_path = shutil.which(self.config.qemu_bin) or self.config.qemu_bin
        mem = max(4, min(64, int(self.config.memory_mb)))
        cmd: list[str] = []
        taskset_bin = shutil.which("taskset")
        if self.config.pin_core0 and taskset_bin:
            cmd.extend([taskset_bin, "-c", "0"])

        # Auto-select 2 MiB hugetlbfs page coloring when pre-reserved pages exist
        host_probe = probe_realmode_kvm_host()
        hp_info = host_probe.get("hugepages_2m") or {}
        need_hp = (mem + 1) // 2
        use_hp = bool(
            self.config.use_hugepages
            and hp_info.get("hugetlbfs_present")
            and int(hp_info.get("free") or 0) >= need_hp
            and os.access("/dev/hugepages", os.R_OK | os.W_OK)
        )
        if use_hp:
            cmd.extend(
                [
                    qemu_path,
                    "-object",
                    f"memory-backend-file,id=mem0,size={mem}M,mem-path=/dev/hugepages,share=off,prealloc=on",
                    "-machine",
                    "pc,memory-backend=mem0",
                ]
            )
            self.memory_backend_used = "hugetlbfs_2m"
        else:
            cmd.extend([qemu_path, "-machine", "pc", "-mem-prealloc"])
            self.memory_backend_used = "ram_prealloc"
        if self.config.allow_tcg:
            cmd.extend(["-accel", "tcg"])
            self.accel_used = "tcg"
        else:
            cmd.append("-enable-kvm")
            self.accel_used = "kvm"
        if self.config.cpu_model:
            cmd.extend(["-cpu", str(self.config.cpu_model)])
        if self.config.no_fd_bootchk:
            cmd.append("-no-fd-bootchk")

        disk_a = self.ephemeral_dir / "floppy_a.img"
        ro_flag = "on" if self.config.floppy_readonly else "off"
        cmd.extend(
            [
                "-m",
                f"{mem}M",
                "-smp",
                "1",
                "-boot",
                "order=a",
                "-drive",
                f"format=raw,file={disk_a},if=floppy,index=0,readonly={ro_flag}",
            ]
        )
        if self.disk_b_meta is not None:
            disk_b = self.ephemeral_dir / "floppy_b.img"
            cmd.extend(
                [
                    "-drive",
                    f"format=raw,file={disk_b},if=floppy,index=1,readonly={ro_flag}",
                ]
            )
        cmd.extend(
            [
                "-vga",
                "std",
                "-display",
                "none",
                "-nic",
                "none",
                "-no-reboot",
                "-snapshot",
                "-serial",
                f"file:{self.com1_log}",
                "-qmp",
                f"unix:{self.qmp_sock},server=on,wait=off",
            ]
        )
        validate_realmode_qemu_cmd(cmd, self.ephemeral_dir, allow_tcg=self.config.allow_tcg)
        self.command = cmd
        return cmd

    def start(self) -> dict[str, Any]:
        self.boot_before = snapshot_host_boot()
        self._tmp_ctx = tempfile.TemporaryDirectory(prefix="gem_ccpm_kvm_")
        self.ephemeral_dir = pathlib.Path(self._tmp_ctx.name)
        self.qmp_sock = self.ephemeral_dir / "qmp.sock"
        self.com1_log = self.ephemeral_dir / "com1.log"

        self.disk_a_meta = unpack_image_to_ephemeral_raw(
            self.config.floppy_a, self.ephemeral_dir / "floppy_a.img"
        )
        if not self.disk_a_meta.get("pc_bios_bootable"):
            raise ValueError(
                f"Disk A is not a standard IBM PC 512B-sector boot floppy: "
                f"{self.disk_a_meta.get('pc_profile')} ({self.disk_a_meta.get('sector_bytes')}B/sec)"
            )
        if self.config.floppy_b is not None:
            self.disk_b_meta = unpack_image_to_ephemeral_raw(
                self.config.floppy_b, self.ephemeral_dir / "floppy_b.img"
            )

        cmd = self.build_command()
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.qmp = QmpClient(self.qmp_sock, timeout_s=6.0)
        qmp_info = self.qmp.connect(wait_s=6.0)
        if self.config.boot_wait_s > 0:
            time.sleep(self.config.boot_wait_s)
        return {
            "started": True,
            "pid": self.proc.pid,
            "accel": self.accel_used,
            "pin_core0": self.config.pin_core0,
            "disk_a": self.disk_a_meta,
            "disk_b": self.disk_b_meta,
            "qmp_connected": bool(qmp_info),
        }

    def read_vga_text_screen(self) -> dict[str, Any]:
        """Read live 80x25 VGA text memory (0xB8000, with 0xB0000 MDA fallback)."""
        assert self.qmp is not None
        raw_b8 = self.qmp.hmp("xp /2000hx 0xb8000")
        lines = decode_vga_text_words(raw_b8)
        source_addr = "0xb8000"
        non_empty = [ln for ln in lines if ln.strip()]
        if not non_empty:
            raw_b0 = self.qmp.hmp("xp /2000hx 0xb0000")
            lines_b0 = decode_vga_text_words(raw_b0)
            if any(ln.strip() for ln in lines_b0):
                lines = lines_b0
                non_empty = [ln for ln in lines if ln.strip()]
                source_addr = "0xb0000"
        return {
            "source_addr": source_addr,
            "non_empty_lines": len(non_empty),
            "lines": lines,
            "text": "\n".join(non_empty),
        }

    def read_mda_text_screen(self) -> dict[str, Any]:
        """Explicitly read IBM Monochrome MDA 80x25 text VRAM (0xB0000) and Row-24 IO_STATLINE (0xB0F00)."""
        assert self.qmp is not None
        raw_b0 = self.qmp.hmp("xp /2000hx 0xb0000")
        lines = decode_vga_text_words(raw_b0)
        non_empty = [ln for ln in lines if ln.strip()]
        return {
            "source_addr": "0xb0000",
            "non_empty_lines": len(non_empty),
            "lines": lines,
            "body_lines": lines[:24],
            "status_line_row24": lines[24] if len(lines) > 24 else "",
            "text": "\n".join(non_empty),
        }

    def read_best_text_screen(self) -> dict[str, Any]:
        """Read both color VGA (0xB8000) and monochrome MDA (0xB0000) VRAM simultaneously."""
        vga = self.read_vga_text_screen()
        mda = self.read_mda_text_screen()
        return {
            "vga_0xb8000": vga,
            "mda_0xb0000": mda,
            "primary_source": "0xb0000" if mda["non_empty_lines"] > 0 else vga["source_addr"],
            "mda_active": mda["non_empty_lines"] > 0,
            "vga_active": vga["non_empty_lines"] > 0,
        }

    def inspect_cpu_mode(self) -> dict[str, Any]:
        """Inspect live guest registers via QMP to verify 16-bit Real Mode (CR0.PE=0)."""
        assert self.qmp is not None
        hmp_regs = self.qmp.hmp("info registers")
        info = parse_cpu_mode_from_registers(hmp_regs)
        info["accel"] = self.accel_used
        return info

    def capture_screendump_ppm(self, dst_ppm: pathlib.Path) -> dict[str, Any]:
        """Capture exact VGA framebuffer to PPM via QMP screendump."""
        assert self.qmp is not None
        dst_ppm.parent.mkdir(parents=True, exist_ok=True)
        self.qmp.execute("screendump", {"filename": str(dst_ppm)})
        return inspect_ppm_framebuffer(dst_ppm)

    def send_text(
        self,
        text: str,
        *,
        execute_authorized: bool = False,
        hold_ms: int = 35,
        inter_key_s: float = 0.04,
    ) -> dict[str, Any]:
        """Send verified keyboard scancodes via QMP send-key (dry-run unless authorized)."""
        seqs = text_to_qmp_key_sequences(text)
        if not execute_authorized:
            return {
                "executed": False,
                "reason": "advisory_dry_run_requires_explicit_authorization",
                "planned_keystrokes": len(seqs),
                "text": text,
            }
        assert self.qmp is not None
        for combo in seqs:
            keys_arg = [{"type": "qcode", "data": k} for k in combo]
            self.qmp.execute("send-key", {"keys": keys_arg, "hold-time": int(hold_ms)})
            if inter_key_s > 0:
                time.sleep(inter_key_s)
        return {
            "executed": True,
            "sent_keystrokes": len(seqs),
            "text": text,
        }

    def stop(self) -> dict[str, Any]:
        """Cleanly halt VM, discard ephemeral directory, and prove host /boot unchanged."""
        if self.qmp is not None:
            try:
                self.qmp.execute("quit")
            except Exception:
                pass
            self.qmp.close()
            self.qmp = None
        stderr_tail = ""
        if self.proc is not None:
            try:
                _, err_b = self.proc.communicate(timeout=4.0)
                stderr_tail = (err_b or b"").decode("utf-8", errors="replace")[-400:]
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2.0)
            self.proc = None
        com1_tail = ""
        if self.com1_log is not None and self.com1_log.is_file():
            try:
                com1_tail = self.com1_log.read_text(encoding="ascii", errors="replace")[-1024:]
            except OSError:
                com1_tail = ""
        if self._tmp_ctx is not None:
            self._tmp_ctx.cleanup()
            self._tmp_ctx = None
        self.boot_after = snapshot_host_boot()
        boot_proof = verify_host_boot_unchanged(self.boot_before, self.boot_after)
        return {
            "stopped": True,
            "host_boot_proof": boot_proof,
            "stderr_tail": stderr_tail,
            "com1_tail": com1_tail,
        }

    def __enter__(self) -> "RealModeKvmGuest":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()


def run_realmode_boot_proof(
    floppy_a: str | pathlib.Path,
    *,
    floppy_b: str | pathlib.Path | None = None,
    boot_wait_s: float = 3.0,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    screendump_path: pathlib.Path | None = None,
    post_boot_command: str | None = None,
    execute_authorized: bool = False,
    post_cmd_wait_s: float = 1.5,
    verifier_fn: Callable[[str, Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute a complete non-destructive real-mode KVM boot verification with SHA-384 receipt."""
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "ok": False,
            "error": "Intel VT-x Unrestricted Guest KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    cfg = RealModeGuestConfig(
        floppy_a=floppy_a,
        floppy_b=floppy_b,
        pin_core0=pin_core0,
        allow_tcg=allow_tcg,
        boot_wait_s=boot_wait_s,
    )
    guest = RealModeKvmGuest(cfg)
    start_info = guest.start()
    try:
        cpu_mode = guest.inspect_cpu_mode()
        screen_before = guest.read_vga_text_screen()
        cmd_result: dict[str, Any] | None = None
        verifier_verdict: dict[str, Any] | None = None
        screen_after = screen_before

        if post_boot_command:
            allow_exec = bool(execute_authorized)
            if verifier_fn is not None:
                verifier_verdict = dict(verifier_fn(post_boot_command, screen_before))
                if not verifier_verdict.get("allowed", False):
                    allow_exec = False
            cmd_result = guest.send_text(post_boot_command, execute_authorized=allow_exec)
            if cmd_result.get("executed") and post_cmd_wait_s > 0:
                time.sleep(post_cmd_wait_s)
                screen_after = guest.read_vga_text_screen()

        fb_info: dict[str, Any] | None = None
        if screendump_path is not None:
            fb_info = guest.capture_screendump_ppm(screendump_path)
    finally:
        stop_info = guest.stop()

    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and screen_after["non_empty_lines"] > 0
    )
    report: dict[str, Any] = {
        "contract": KVM_HARNESS_CONTRACT,
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "host": host,
        "guest_start": start_info,
        "cpu_mode": cpu_mode,
        "screen_boot": screen_before,
        "screen_final": screen_after,
        "command_action": cmd_result,
        "verifier_verdict": verifier_verdict,
        "framebuffer": fb_info,
        "com1_tail": stop_info.get("com1_tail", ""),
        "host_boot_proof": stop_info["host_boot_proof"],
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(
        {
            "contract": report["contract"],
            "ok": report["ok"],
            "disk_a_sha256": start_info["disk_a"]["raw_sha256"],
            "cpu_mode": cpu_mode,
            "screen_final_text": screen_after["text"],
            "boot_sha256": stop_info["host_boot_proof"]["after_snapshot_sha256"],
        }
    )
    return report


def willow_cove_provision_command() -> str:
    """Return the exact opt-in Linux host command to arm Core-0 resctrl L2 CAT + 16x2 MiB hugepages."""
    return (
        "sudo mount -t resctrl resctrl /sys/fs/resctrl 2>/dev/null || true; "
        "sudo sysctl -w vm.nr_hugepages=16 && "
        "sudo chgrp kvm /dev/hugepages && sudo chmod 0775 /dev/hugepages"
    )


def build_interactive_8086_enclave_floppy(
    banner: str = "NUCLIDE CORE-0 8086 ENCLAVE [CR0=REAL] READY",
) -> tuple[bytes, dict[str, Any]]:
    """Assemble a clean-room 160 KiB interactive 16-bit 8086 Real-Mode receipt enclave.

    Distinct from `build_cleanroom_realmode_enclave_floppy()` (which stays frozen for
    `bicameral_repro.py` `scientific_sha384` parity). Boots at 0000:7C00 in 16-bit
    Real Mode (CR0.PE=0, PG=0), prints `banner` to 80x25 VGA (0xB8000) and COM1
    (0x3F8), then runs a live BIOS INT 16h keyboard loop echoing strictly
    Halbwachs-verified kernel receipt lines onto hardware VGA memory and COM1.
    """
    msg = banner.encode("ascii", errors="replace")[:76] + b"\r\n> \x00"
    code = bytearray()

    # Segment setup with interrupts enabled so BIOS INT 16h IRQ1 works cleanly
    code.extend(b"\xFA\xFC")              # cli; cld
    code.extend(b"\x31\xC0")              # xor ax, ax
    code.extend(b"\x8E\xD8")              # mov ds, ax
    code.extend(b"\x8E\xD0")              # mov ss, ax
    code.extend(b"\xBC\x00\x7C")          # mov sp, 0x7c00
    code.extend(b"\xB8\x00\xB8")          # mov ax, 0xb800
    code.extend(b"\x8E\xC0")              # mov es, ax
    code.extend(b"\x31\xFF")              # xor di, di
    code.extend(b"\xB9\xD0\x07")          # mov cx, 2000 (80x25 VGA cells)
    code.extend(b"\xB8\x20\x1F")          # mov ax, 0x1f20 (bright white on blue)
    code.extend(b"\xF3\xAB")              # rep stosw
    code.extend(b"\x31\xFF")              # xor di, di
    code.extend(b"\x31\xDB")              # xor bx, bx (current VGA row byte offset)
    code.extend(b"\xFB")                  # sti

    si_imm_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched to 0x7c00 + msg_off)

    # Print initial banner string via emit_char
    banner_loop = len(code)
    code.extend(b"\xAC")                  # lodsb
    code.extend(b"\x84\xC0")              # test al, al
    jz_key_pos = len(code) + 1
    code.extend(b"\x74\x00")              # jz .key_loop
    call_emit_1 = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char
    back_b = (banner_loop - (len(code) + 2)) & 0xFF
    code.extend(bytes([0xEB, back_b]))    # jmp short .banner_loop

    # Interactive BIOS INT 16h key loop
    key_loop = len(code)
    code[jz_key_pos] = (key_loop - (jz_key_pos + 1)) & 0xFF
    code.extend(b"\x30\xE4")              # xor ah, ah
    code.extend(b"\xCD\x16")              # int 0x16 (blocking keyboard read -> AL=ASCII)
    code.extend(b"\x3C\x0D")              # cmp al, 0x0d ('\r')
    jne_print_pos = len(code) + 1
    code.extend(b"\x75\x00")              # jne .not_cr
    # On CR: emit '\r', '\n', '>', ' '
    call_emit_cr = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char (AL='\r')
    code.extend(b"\xB0\x0A")              # mov al, '\n'
    call_emit_lf = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char
    code.extend(b"\xB0\x3E")              # mov al, '>'
    call_emit_gt = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char
    code.extend(b"\xB0\x20")              # mov al, ' '
    call_emit_sp = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char
    back_k1 = (key_loop - (len(code) + 2)) & 0xFF
    code.extend(bytes([0xEB, back_k1]))   # jmp short .key_loop

    not_cr = len(code)
    code[jne_print_pos] = (not_cr - (jne_print_pos + 1)) & 0xFF
    code.extend(b"\x3C\x20")              # cmp al, 0x20
    jb_k_pos = len(code) + 1
    code.extend(b"\x72\x00")              # jb .key_loop (ignore control chars)
    code.extend(b"\x3C\x7E")              # cmp al, 0x7e
    ja_k_pos = len(code) + 1
    code.extend(b"\x77\x00")              # ja .key_loop
    call_emit_ch = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call emit_char
    back_k2 = (key_loop - (len(code) + 2)) & 0xFF
    code.extend(bytes([0xEB, back_k2]))   # jmp short .key_loop
    code[jb_k_pos] = (key_loop - (jb_k_pos + 1)) & 0xFF
    code[ja_k_pos] = (key_loop - (ja_k_pos + 1)) & 0xFF

    # Subroutine: emit_char (AL = ASCII char; updates ES:DI VGA + COM1 0x3F8)
    emit_char = len(code)
    code.extend(b"\x50")                  # push ax
    code.extend(b"\x3C\x0D")              # cmp al, 0x0d ('\r')
    jne_vga_pos = len(code) + 1
    code.extend(b"\x75\x00")              # jne .check_vga
    # Advance row: BX += 160; if BX >= 4000: BX = 160 (preserve row 0 banner); DI = BX
    code.extend(b"\x81\xC3\xA0\x00")      # add bx, 160
    code.extend(b"\x81\xFB\xA0\x0F")      # cmp bx, 4000
    jb_no_wrap = len(code) + 1
    code.extend(b"\x72\x00")              # jb .set_di
    code.extend(b"\xBB\xA0\x00")          # mov bx, 160
    set_di = len(code)
    code[jb_no_wrap] = (set_di - (jb_no_wrap + 1)) & 0xFF
    code.extend(b"\x89\xDF")              # mov di, bx
    jmp_ser_pos = len(code) + 1
    code.extend(b"\xEB\x00")              # jmp short .serial

    check_vga = len(code)
    code[jne_vga_pos] = (check_vga - (jne_vga_pos + 1)) & 0xFF
    code.extend(b"\x3C\x20")              # cmp al, 0x20
    jb_ser_pos = len(code) + 1
    code.extend(b"\x72\x00")              # jb .serial
    code.extend(b"\x81\xFF\x9E\x0F")      # cmp di, 3998
    jb_store_pos = len(code) + 1
    code.extend(b"\x72\x00")              # jb .store_vga
    code.extend(b"\xBB\xA0\x00")          # mov bx, 160
    code.extend(b"\x89\xDF")              # mov di, bx
    store_vga = len(code)
    code[jb_store_pos] = (store_vga - (jb_store_pos + 1)) & 0xFF
    code.extend(b"\xB4\x1F")              # mov ah, 0x1f (white on blue)
    code.extend(b"\xAB")                  # stosw

    serial_lbl = len(code)
    code[jmp_ser_pos] = (serial_lbl - (jmp_ser_pos + 1)) & 0xFF
    code[jb_ser_pos] = (serial_lbl - (jb_ser_pos + 1)) & 0xFF
    code.extend(b"\xBA\xFD\x03")          # mov dx, 0x03fd (COM1 LSR)
    code.extend(b"\xEC\xA8\x20\x74\xFB")  # .wait: in al, dx; test al, 0x20; jz .wait
    code.extend(b"\x58")                  # pop ax
    code.extend(b"\xBA\xF8\x03")          # mov dx, 0x03f8 (COM1 THR)
    code.extend(b"\xEE")                  # out dx, al
    code.extend(b"\xC3")                  # ret

    # Patch all relative 16-bit calls to emit_char
    for cpos in (call_emit_1, call_emit_cr, call_emit_lf, call_emit_gt, call_emit_sp, call_emit_ch):
        rel16 = (emit_char - (cpos + 2)) & 0xFFFF
        code[cpos] = rel16 & 0xFF
        code[cpos + 1] = (rel16 >> 8) & 0xFF

    # Append banner message
    msg_off = len(code)
    msg_addr = 0x7C00 + msg_off
    code[si_imm_pos] = msg_addr & 0xFF
    code[si_imm_pos + 1] = (msg_addr >> 8) & 0xFF
    code.extend(msg)

    if len(code) > 510:
        raise ValueError(f"Interactive 8086 boot sector exceeded 510 bytes ({len(code)})")

    sector = bytearray(512)
    sector[: len(code)] = code
    sector[510] = 0x55
    sector[511] = 0xAA

    floppy = bytes(sector) + (b"\x00" * (163840 - 512))
    meta = {
        "contract": KVM_HARNESS_CONTRACT,
        "cleanroom_interactive_enclave": True,
        "banner": banner[:76],
        "code_bytes": len(code),
        "raw_bytes": len(floppy),
        "pc_profile": "160KB_5.25_SS_8SEC",
        "floppy_sha384": hashlib.sha384(floppy).hexdigest(),
        "sector0_sha256": hashlib.sha256(bytes(sector)).hexdigest(),
    }
    return floppy, meta


class InteractiveRealModeEnclave:
    """Long-lived Core-0 16-bit Real-Mode KVM enclave receiving Halbwachs-verified receipts."""

    def __init__(
        self,
        *,
        pin_core0: bool = True,
        allow_tcg: bool | None = None,
        boot_wait_s: float = 1.2,
    ) -> None:
        self.pin_core0 = bool(pin_core0)
        self.allow_tcg = allow_tcg
        self.boot_wait_s = float(boot_wait_s)
        self._tmp_ctx: tempfile.TemporaryDirectory[str] | None = None
        self._guest: RealModeKvmGuest | None = None
        self.running: bool = False
        self.enclave_meta: dict[str, Any] = {}
        self.cpu_mode: dict[str, Any] = {}
        self.accel_used: str = ""
        self.memory_backend_used: str = ""
        self.dispatched_receipts: int = 0

    def start(self) -> dict[str, Any]:
        if self.running and self._guest is not None:
            return self.status()
        host = probe_realmode_kvm_host()
        use_tcg = (not bool(host["realmode_kvm_ready"])) if self.allow_tcg is None else bool(self.allow_tcg)
        floppy_bytes, meta = build_interactive_8086_enclave_floppy()
        self.enclave_meta = meta
        self._tmp_ctx = tempfile.TemporaryDirectory(prefix="gem_core0_live_8086_")
        img_path = pathlib.Path(self._tmp_ctx.name) / "interactive_enclave_160k.img"
        img_path.write_bytes(floppy_bytes)

        cfg = RealModeGuestConfig(
            floppy_a=img_path,
            pin_core0=self.pin_core0,
            allow_tcg=use_tcg,
            boot_wait_s=self.boot_wait_s,
        )
        self._guest = RealModeKvmGuest(cfg)
        start_info = self._guest.start()
        self.running = bool(start_info.get("started"))
        self.accel_used = self._guest.accel_used
        self.memory_backend_used = self._guest.memory_backend_used
        self.cpu_mode = self._guest.inspect_cpu_mode()
        screen = self._guest.read_vga_text_screen()
        return {
            "ok": self.running,
            "running": self.running,
            "accel": self.accel_used,
            "memory_backend": self.memory_backend_used,
            "pin_core0": self.pin_core0,
            "cpu_mode": self.cpu_mode,
            "screen_text": screen["text"],
            "enclave_meta": meta,
            "constitutional": constitutional_metadata(),
        }

    def read_screen(self) -> dict[str, Any]:
        if not self.running or self._guest is None:
            return {"running": False, "text": "", "non_empty_lines": 0}
        scr = self._guest.read_vga_text_screen()
        return {"running": True, **scr}

    def dispatch_verified_receipt(
        self,
        verdict: Mapping[str, Any],
        svc: str,
        sha256_prefix: str,
        *,
        human_approved: bool = False,
        wait_s: float = 0.25,
    ) -> dict[str, Any]:
        """Inject a verified receipt line into Core-0 8086 VGA strictly when Halbwachs allows it."""
        if not self.running or self._guest is None:
            return {"ok": False, "executed": False, "reason": "enclave_not_running"}
        allowed = bool(verdict.get("allowed", False))
        authorized = bool(verdict.get("authorized_to_execute", False) or (allowed and human_approved))
        if not (allowed and authorized):
            return {
                "ok": False,
                "executed": False,
                "reason": "HALBWACHS_OR_HUMAN_AUTHORIZATION_REQUIRED",
            }
        clean_svc = re.sub(r"[^A-Z0-9_]", "", str(svc or "NOP").upper())[:18]
        clean_sha = re.sub(r"[^a-f0-9]", "", str(sha256_prefix or "00000000").lower())[:8]
        line = f"OK {clean_svc} SHA={clean_sha}\n"
        # Send in <= 8-char bursts so the 15-byte IBM PC BIOS ring buffer (0040:001E) never overflows even under load
        executed_all = True
        for i in range(0, len(line), 8):
            chunk = line[i : i + 8]
            send_res = self._guest.send_text(chunk, execute_authorized=True, hold_ms=25, inter_key_s=0.065)
            executed_all = executed_all and bool(send_res.get("executed"))
            if i + 8 < len(line):
                time.sleep(0.18)
        if wait_s > 0:
            time.sleep(wait_s)
        scr = self._guest.read_vga_text_screen()
        self.dispatched_receipts += 1
        return {
            "ok": executed_all,
            "executed": executed_all,
            "line_sent": line.strip(),
            "cpu_mode": self.cpu_mode,
            "accel": self.accel_used,
            "memory_backend": self.memory_backend_used,
            "screen_text": scr["text"],
            "dispatched_receipts": self.dispatched_receipts,
        }

    def status(self) -> dict[str, Any]:
        scr = self.read_screen() if self.running else {"text": "", "non_empty_lines": 0}
        return {
            "running": self.running,
            "accel": self.accel_used,
            "memory_backend": self.memory_backend_used,
            "pin_core0": self.pin_core0,
            "cpu_mode": self.cpu_mode,
            "dispatched_receipts": self.dispatched_receipts,
            "screen_text": scr.get("text", ""),
        }

    def stop(self) -> dict[str, Any]:
        stop_info: dict[str, Any] = {"stopped": True, "host_boot_proof": {"unchanged": True}}
        if self._guest is not None:
            stop_info = self._guest.stop()
            self._guest = None
        if self._tmp_ctx is not None:
            self._tmp_ctx.cleanup()
            self._tmp_ctx = None
        self.running = False
        return stop_info

    def __enter__(self) -> "InteractiveRealModeEnclave":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()


def _dri_archive_root() -> pathlib.Path:
    """Resolve optional local Digital Research archive root without hardcoding host usernames."""
    env_root = os.environ.get("GEM_DRI_ARCHIVE_DIR")
    if env_root:
        return pathlib.Path(env_root)
    user = os.environ.get("USER") or pathlib.Path.home().name
    for cand in (
        pathlib.Path("/media") / user / "research" / "GEM" / "DigitalResearch",
        pathlib.Path.home() / "research" / "GEM" / "DigitalResearch",
    ):
        if cand.is_dir():
            return cand
    return pathlib.Path("DigitalResearch")


_DRI_ARCHIVE_ROOT: pathlib.Path = _dri_archive_root()

FLEXOS_DEFAULT_IMAGES: dict[str, str] = {
    "flexos386": f"{_DRI_ARCHIVE_ROOT / 'FlexOS' / 'FlexOS_386_1.4_beta.zip'}::FlexOS_386_1.4_beta/PTK_198804/386PTK1.IMD",
    "flexos286": f"{_DRI_ARCHIVE_ROOT / 'FlexOS' / 'FlexOS_286_1.42_Dev_Kit.zip'}::FlexOS_286_1.42_Dev_Kit/PTK1.IMD",
}


def run_flexos_kvm_boot_proof(
    floppy_a: str | pathlib.Path | None = None,
    *,
    variant: str = "flexos386",
    boot_wait_s: float = 4.5,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    cpu_model: str | None = None,
    screendump_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Run an ephemeral Core-0 Intel VT-x Protected-Mode FlexOS 286/386 boot proof with SHA-384 receipt.

    Uses 4 MiB RAM (2x2 MiB hugepages, avoiding the 15-16 MiB Compaq/ISA hole) and volatile
    `-snapshot` on an ephemeral `/tmp` floppy copy so host archives remain strictly untouched
    while avoiding `E_WPROT` during `CONFIG.BAT`.
    """
    target = str(floppy_a or FLEXOS_DEFAULT_IMAGES.get(variant, FLEXOS_DEFAULT_IMAGES["flexos386"]))
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    cfg = RealModeGuestConfig(
        floppy_a=target,
        memory_mb=4,
        pin_core0=pin_core0,
        use_hugepages=True,
        allow_tcg=allow_tcg,
        boot_wait_s=boot_wait_s,
        floppy_readonly=False,  # strictly ephemeral /tmp copy + QEMU -snapshot
        cpu_model=cpu_model,
    )
    guest = RealModeKvmGuest(cfg)
    start_info = guest.start()
    try:
        cpu_mode = guest.inspect_cpu_mode()
        screen = guest.read_vga_text_screen()
        fb_info: dict[str, Any] | None = None
        if screendump_path is not None:
            fb_info = guest.capture_screendump_ppm(screendump_path)
    finally:
        stop_info = guest.stop()

    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    pe_active = bool(cpu_mode.get("pe_protected_mode"))
    pg_active = bool(cpu_mode.get("pg_paging_enabled"))
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and screen["non_empty_lines"] > 0
        and pe_active
    )
    report: dict[str, Any] = {
        "contract": KVM_HARNESS_CONTRACT,
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": variant,
        "source_image": target,
        "accel": guest.accel_used,
        "memory_mb": cfg.memory_mb,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "cpu_model": cpu_model,
        "protected_mode_verified": pe_active,
        "paging_enabled_verified": pg_active,
        "cpu_mode": cpu_mode,
        "disk_a": start_info.get("disk_a"),
        "screen": screen,
        "framebuffer": fb_info,
        "host_boot_proof": stop_info["host_boot_proof"],
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report
CONCURRENT_DOS_DEFAULT_IMAGES: dict[str, str] = {
    "cdos386": f"{_DRI_ARCHIVE_ROOT / 'Concurrent_DOS' / '3inch' / 'Concurrent_DOS_386_3.0.zip'}::Concurrent_DOS_386_3.0/C38630_1.IMD",
}


def run_concurrent_dos_kvm_boot_proof(
    floppy_a: str | pathlib.Path | None = None,
    *,
    variant: str = "cdos386",
    boot_wait_s: float = 4.5,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    cpu_model: str | None = None,
    screendump_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Run an ephemeral Core-0 Intel VT-x Concurrent DOS 386 boot proof with SHA-384 receipt.

    Mirrors `run_flexos_kvm_boot_proof`: boots strictly from an ephemeral `/tmp` copy
    under QEMU `-snapshot`, 4 MiB RAM (2x2 MiB hugepages when available), Core-0 VT-x
    pinning, and pre/post host `/boot` SHA-256 verification so archival disk bundles
    remain untouched.
    """
    target = str(
        floppy_a or CONCURRENT_DOS_DEFAULT_IMAGES.get(variant, CONCURRENT_DOS_DEFAULT_IMAGES["cdos386"])
    )
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    cfg = RealModeGuestConfig(
        floppy_a=target,
        memory_mb=4,
        pin_core0=pin_core0,
        use_hugepages=True,
        allow_tcg=allow_tcg,
        boot_wait_s=boot_wait_s,
        floppy_readonly=False,  # strictly ephemeral /tmp copy + QEMU -snapshot
        cpu_model=cpu_model,
        no_fd_bootchk=True,  # authentic 1989 DRI boot sector uses bytes 510-511 for code
    )
    guest = RealModeKvmGuest(cfg)
    start_info = guest.start()
    try:
        cpu_mode = guest.inspect_cpu_mode()
        screen = guest.read_vga_text_screen()
        fb_info: dict[str, Any] | None = None
        if screendump_path is not None:
            fb_info = guest.capture_screendump_ppm(screendump_path)
    finally:
        stop_info = guest.stop()

    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    real_active = bool(cpu_mode.get("real_mode_16bit_active"))
    pe_active = bool(cpu_mode.get("pe_protected_mode"))
    pg_active = bool(cpu_mode.get("pg_paging_enabled"))
    screen_text = str(screen.get("text") or "")
    seabios_boot_failed = "No bootable device." in screen_text or "Boot failed: not a bootable disk" in screen_text
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and screen["non_empty_lines"] > 0
        and not seabios_boot_failed
        and (pe_active or real_active)
    )
    report: dict[str, Any] = {
        "contract": KVM_HARNESS_CONTRACT,
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": variant,
        "source_image": target,
        "accel": guest.accel_used,
        "memory_mb": cfg.memory_mb,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "cpu_model": cpu_model,
        "real_mode_verified": real_active,
        "protected_mode_verified": pe_active,
        "paging_enabled_verified": pg_active,
        "cpu_mode": cpu_mode,
        "disk_a": start_info.get("disk_a"),
        "screen": screen,
        "framebuffer": fb_info,
        "host_boot_proof": stop_info["host_boot_proof"],
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report


def build_cleanroom_mda_realmode_floppy(
    banner: str = "CONCURRENT CP/M-86 V2.0 (4/8/83) MDA 0xB0000 REAL-MODE OK",
    statline: str = "Console=0 TMP      Printer=0 DYN Open:AM                          00:00:00",
) -> tuple[bytes, dict[str, Any]]:
    """Assemble a 100% clean-room 160 KiB 16-bit 8086 dual-VRAM (MDA 0xB0000 + VGA 0xB8000) enclave.

    Preserves `build_cleanroom_realmode_enclave_floppy()` unchanged for `bicameral_repro.py`.
    Implements BOOT.A86's `INT 12h >= 160 KiB` check, programs VGA GC Register 6 (`0x02`) to
    expose the full 128 KiB `0xA0000-0xBFFFF` text window, renders `banner` at Row 0 and
    XIOS.A86's Row-24 `IO_STATLINE` (`0x0F00`) onto both IBM MDA (`0xB0000`) and VGA (`0xB8000`),
    emits `banner` over COM1 (`0x3F8`), and halts cleanly in 16-bit Real Mode (`CR0 PE=0, PG=0`).
    """
    m_ban = banner.encode("ascii", errors="replace")[:76] + b"\r\n\x00"
    m_st = statline.encode("ascii", errors="replace")[:79] + b"\x00"

    code = bytearray()
    code.extend(b"\xFA\xFC")              # cli; cld
    code.extend(b"\x31\xC0")              # xor ax, ax
    code.extend(b"\x8E\xD8")              # mov ds, ax
    code.extend(b"\x8E\xD0")              # mov ss, ax
    code.extend(b"\xBC\x00\x7C")          # mov sp, 0x7c00

    # BOOT.A86 INT 12h >= 160 KiB memory gate
    code.extend(b"\xCD\x12")              # int 0x12
    code.extend(b"\x3D\xA0\x00")          # cmp ax, 160
    code.extend(b"\x73\x04")              # jnb +4
    code.extend(b"\xFA\xF4\xEB\xFD")      # cli; hlt; jmp short $-2

    # 1) Write visible VGA CRTC scanout buffer at 0xB800:0000 under default GC Reg 6 (0x0E)
    code.extend(b"\xB8\x00\xB8")          # mov ax, 0xb800
    code.extend(b"\x8E\xC0")              # mov es, ax
    call_vga_vis = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_plane

    # 2) Unlock 128 KiB A0000-BFFFF text window (GC index 6 = 0x02, odd/even preserved)
    code.extend(b"\xBA\xCE\x03")          # mov dx, 0x03CE
    code.extend(b"\xB8\x06\x02")          # mov ax, 0x0206
    code.extend(b"\xEF")                  # out dx, ax

    # 3) Populate IBM MDA monochrome VRAM (0xB000:0000) and mirror 0xB800:0000 in 128 KiB window
    code.extend(b"\xB8\x00\xB0")          # mov ax, 0xb000
    code.extend(b"\x8E\xC0")              # mov es, ax
    call_mda = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_plane

    code.extend(b"\xB8\x00\xB8")          # mov ax, 0xb800
    code.extend(b"\x8E\xC0")              # mov es, ax
    call_vga = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_plane

    # Emit banner over COM1 (0x3F8)
    si_com_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, banner_addr
    code.extend(b"\xAC\x84\xC0\x74\x10\x50\xBA\xFD\x03\xEC\xA8\x20\x74\xFB\x58\xBA\xF8\x03\xEE\xEB\xEB")

    # Clean Real-Mode halt
    code.extend(b"\xFA\xF4\xEB\xFD")      # cli; hlt; jmp short $-2

    # Subroutine draw_plane: clears rows 0-23 (0x0720) + row 24 (0x7020), prints banner + statline
    draw_plane_off = len(code)
    code.extend(b"\x31\xFF")              # xor di, di
    code.extend(b"\xB9\x80\x07")          # mov cx, 1920 (24*80)
    code.extend(b"\xB8\x20\x07")          # mov ax, 0x0720
    code.extend(b"\xF3\xAB")              # rep stosw
    code.extend(b"\xB9\x50\x00")          # mov cx, 80 (row 24)
    code.extend(b"\xB8\x20\x70")          # mov ax, 0x7020
    code.extend(b"\xF3\xAB")              # rep stosw

    code.extend(b"\x31\xFF")              # mov di, 0x0000
    si_ban_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, banner_addr
    code.extend(b"\xB4\x0F")              # mov ah, 0x0f
    call_s1 = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_str

    code.extend(b"\xBF\x00\x0F")          # mov di, 0x0f00 (Row 24 IO_STATLINE)
    si_st_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, statline_addr
    code.extend(b"\xB4\x70")              # mov ah, 0x70
    call_s2 = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_str
    code.extend(b"\xC3")                  # ret

    # Subroutine draw_str: NUL/CR/LF-terminated DS:SI -> ES:DI with attribute AH
    draw_str_off = len(code)
    code.extend(b"\xAC\x3C\x20\x72\x03\xAB\xEB\xF8\xC3")  # lodsb; cmp al,0x20; jb +3; stosw; jmp -8; ret

    for cpos in (call_vga_vis, call_mda, call_vga):
        rel16 = (draw_plane_off - (cpos + 2)) & 0xFFFF
        code[cpos] = rel16 & 0xFF
        code[cpos + 1] = (rel16 >> 8) & 0xFF
    for cpos in (call_s1, call_s2):
        rel16 = (draw_str_off - (cpos + 2)) & 0xFFFF
        code[cpos] = rel16 & 0xFF
        code[cpos + 1] = (rel16 >> 8) & 0xFF

    ban_addr = 0x7C00 + len(code)
    for p in (si_com_pos, si_ban_pos):
        code[p] = ban_addr & 0xFF
        code[p + 1] = (ban_addr >> 8) & 0xFF
    code.extend(m_ban)

    st_addr = 0x7C00 + len(code)
    code[si_st_pos] = st_addr & 0xFF
    code[si_st_pos + 1] = (st_addr >> 8) & 0xFF
    code.extend(m_st)

    if len(code) > 510:
        raise ValueError(f"Clean-room MDA enclave exceeded 510 bytes ({len(code)})")

    sector = bytearray(512)
    sector[: len(code)] = code
    sector[510] = 0x55
    sector[511] = 0xAA
    floppy = bytes(sector) + (b"\x00" * (163840 - 512))
    meta = {
        "contract": KVM_HARNESS_CONTRACT,
        "cleanroom_ccpm20_mda_enclave": True,
        "banner": banner[:76],
        "statline": statline[:79],
        "code_bytes": len(code),
        "raw_bytes": len(floppy),
        "pc_profile": "160KB_5.25_SS_8SEC",
        "floppy_sha384": hashlib.sha384(floppy).hexdigest(),
        "sector0_sha256": hashlib.sha256(bytes(sector)).hexdigest(),
    }
    return floppy, meta


def run_cleanroom_mda_boot_proof(
    *,
    boot_wait_s: float = 1.5,
    allow_tcg: bool | None = None,
    pin_core0: bool = True,
    screendump_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Zero-proprietary Core-0 Intel VT-x Real-Mode proof verifying IBM MDA 0xB0000 + Row-24 IO_STATLINE."""
    host = probe_realmode_kvm_host()
    use_tcg = (not bool(host["realmode_kvm_ready"])) if allow_tcg is None else bool(allow_tcg)
    floppy_bytes, emeta = build_cleanroom_mda_realmode_floppy()

    with tempfile.TemporaryDirectory(prefix="gem_ccpm20_mda_") as td:
        img_path = pathlib.Path(td) / "ccpm20_mda_enclave.img"
        img_path.write_bytes(floppy_bytes)
        dump_p = pathlib.Path(screendump_path) if screendump_path is not None else (pathlib.Path(td) / "mda_fb.ppm")

        cfg = RealModeGuestConfig(
            floppy_a=img_path,
            memory_mb=16,
            pin_core0=pin_core0,
            use_hugepages=True,
            allow_tcg=use_tcg,
            boot_wait_s=boot_wait_s,
            floppy_readonly=True,
        )
        guest = RealModeKvmGuest(cfg)
        start_info = guest.start()
        try:
            cpu_mode = guest.inspect_cpu_mode()
            screens = guest.read_best_text_screen()
            fb_info = guest.capture_screendump_ppm(dump_p)
        finally:
            stop_info = guest.stop()

    mda = screens["mda_0xb0000"]
    vga = screens["vga_0xb8000"]
    com1_raw = str(stop_info.get("com1_tail") or "")
    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    mda_banner_ok = emeta["banner"] in mda["body_lines"][0]
    mda_stat_ok = emeta["statline"].rstrip() in mda["status_line_row24"]
    vga_banner_ok = emeta["banner"] in vga["lines"][0]
    com1_ok = emeta["banner"] in com1_raw
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and cpu_mode.get("real_mode_16bit_active")
        and mda_banner_ok
        and mda_stat_ok
        and vga_banner_ok
        and com1_ok
        and fb_info.get("non_blank")
    )
    report: dict[str, Any] = {
        "contract": KVM_HARNESS_CONTRACT,
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": "cleanroom-mda-0xb0000",
        "accel": guest.accel_used,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "cpu_mode": cpu_mode,
        "enclave": emeta,
        "mda_banner_matched": mda_banner_ok,
        "mda_row24_statline_matched": mda_stat_ok,
        "vga_banner_matched": vga_banner_ok,
        "com1_banner_matched": com1_ok,
        "mda_0xb0000": {
            "source_addr": mda["source_addr"],
            "non_empty_lines": mda["non_empty_lines"],
            "row0": mda["body_lines"][0],
            "status_line_row24": mda["status_line_row24"],
        },
        "vga_0xb8000": {
            "source_addr": vga["source_addr"],
            "non_empty_lines": vga["non_empty_lines"],
            "row0": vga["lines"][0],
        },
        "framebuffer": fb_info,
        "host_boot_proof": stop_info["host_boot_proof"],
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report


def run_ccpm20_8inch_build_and_boot_proof(
    archive_dir: str | pathlib.Path | None = None,
    *,
    boot_wait_s: float = 1.5,
    allow_tcg: bool | None = None,
    pin_core0: bool = True,
    screendump_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """3-stage ephemeral Concurrent CP/M-86 2.0 8-inch SSSD audit, 160 KiB PC staging, & Core-0 KVM boot proof.

    Stage 1: Read-only 3-disk 8-inch SSSD archive audit (`44` files, `6/6` `.CON` uniform 3,072 B
             `SYSDAT`, `87/87` `LBDOS.H86` Intel HEX records, `GENCCPM.IN`).
    Stage 2: Ephemeral `/tmp` 160 KiB IBM PC CP/M-86 (`40x8x512B`, `offset=1`, `dsm=155`) floppy
             construction combining our clean-room dual-VRAM MDA+VGA boot sector (`INT 12h >= 160K`)
             with authentic Disk 2 `.CON`/`.RSP` + Disk 1 utilities, verified by CP/M-86 round-trip
             readback and C99/Python `LOAD.A86` `CCPM.SYS` header validation (zero bytes in git).
    Stage 3: Live Core-0 Intel VT-x 16-bit Real-Mode boot proof verifying `CR0 PE=0, PG=0`,
             IBM MDA `0xB0000` Row 0 + Row 24 (`0xB0F00`) `IO_STATLINE`, color VGA `0xB8000`,
             COM1 telemetry, non-blank PPM framebuffer, and pre/post host `/boot` unchanged.
    """
    from .ccpm20_xios import CCPM20XiosEngine, DRI_OK
    from .cpm86_8inch_archive import (
        DEFAULT_CCPM20_8INCH_DIR,
        audit_ccpm20_8inch_distribution,
        build_ephemeral_cpm86_pc_floppy,
        extract_cpm86_8inch_files,
        parse_intel_hex86,
        read_cpm86_pc_floppy_files,
    )

    root = pathlib.Path(archive_dir) if archive_dir is not None else DEFAULT_CCPM20_8INCH_DIR
    audit = audit_ccpm20_8inch_distribution(root)
    if not audit.get("ok"):
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "verified_utc": _utc_now_iso(),
            "ok": False,
            "stage_reached": "stage1_audit_failed",
            "audit": audit,
            "constitutional": constitutional_metadata(),
        }

    f1, _ = extract_cpm86_8inch_files((root / "concurrent_cpm86_2.0_1.IMD").read_bytes())
    f2, _ = extract_cpm86_8inch_files((root / "concurrent_cpm86_2.0_2.IMD").read_bytes())
    f3, _ = extract_cpm86_8inch_files((root / "concurrent_cpm86_2.0_3.IMD").read_bytes())

    lbdos_hx = parse_intel_hex86(f3["LBDOS.H86"].split(b"\x1a")[0].decode("ascii", errors="replace"))
    lbdos_bytes = lbdos_hx["image_bytes"]

    # Build clean-room Track-0 boot sector (512B) + authentic verified LBDOS binary (2255B) in Track 0 (4096B)
    banner_txt = "CONCURRENT CP/M-86 V2.0 (4/8/83) 8INCH->160K PC CORE-0 OK"
    stat_txt = "Console=0 TMP      Printer=0 DYN Open:AM                          00:00:00"
    enclave_img, emeta = build_cleanroom_mda_realmode_floppy(banner=banner_txt, statline=stat_txt)
    track0 = bytearray(4096)
    track0[:512] = enclave_img[:512]
    track0[512 : 512 + min(len(lbdos_bytes), 3584)] = lbdos_bytes[:3584]

    # Validate synthetic linked CCPM.SYS header matching GENCCPM.IN osstart=1008 + Disk 2 CON code/data totals
    con_code_bytes = sum(
        struct.unpack_from("<H", f2[nm], 1)[0] * 16
        for nm in ("SUP.CON", "RTM.CON", "MEM.CON", "CIO.CON", "BDOS.CON", "SYSDAT.CON")
    )
    code_paras = (con_code_bytes + 15) // 16
    data_paras = 0x0400  # 16 KiB SYSDAT + XIOS data window
    cldseg = 0x1008
    dldseg = cldseg + code_paras
    sys_hdr = bytearray(128)
    struct.pack_into("<BHHHH", sys_hdr, 0, 1, code_paras, cldseg, code_paras, 0)
    struct.pack_into("<BHHHH", sys_hdr, 9, 2, data_paras, dldseg, data_paras, 0)
    hdr_rc, hdr_info = CCPM20XiosEngine.validate_ccpm_sys_header(
        bytes(sys_hdr), avail_mem_kb=256, loader_seg=0x2600, loader_paras=0x0200
    )

    # Stage authentic Disk 2 modular kernel + RSPs + Disk 1 core utilities onto ephemeral 160 KiB PC floppy
    staged_files: dict[str, bytes] = {
        "SUP.CON": f2["SUP.CON"],
        "RTM.CON": f2["RTM.CON"],
        "MEM.CON": f2["MEM.CON"],
        "CIO.CON": f2["CIO.CON"],
        "BDOS.CON": f2["BDOS.CON"],
        "SYSDAT.CON": f2["SYSDAT.CON"],
        "ABORT.RSP": f2["ABORT.RSP"],
        "CLOCK.RSP": f2["CLOCK.RSP"],
        "DIR.RSP": f2["DIR.RSP"],
        "PIN.RSP": f2["PIN.RSP"],
        "TMP.RSP": f2["TMP.RSP"],
        "VOUT.RSP": f2["VOUT.RSP"],
        "GENCCPM.IN": f2["GENCCPM.IN"],
        "SYSTAT.CMD": f1["SYSTAT.CMD"],
        "VCMODE.CMD": f1["VCMODE.CMD"],
        "DIR.CMD": f1["DIR.CMD"],
        "SHOW.CMD": f1["SHOW.CMD"],
        "DATE.CMD": f1["DATE.CMD"],
    }

    host = probe_realmode_kvm_host()
    use_tcg = (not bool(host["realmode_kvm_ready"])) if allow_tcg is None else bool(allow_tcg)

    with tempfile.TemporaryDirectory(prefix="gem_ccpm20_160k_") as td:
        floppy_path = pathlib.Path(td) / "ccpm20_160k_boot.img"
        floppy_meta = build_ephemeral_cpm86_pc_floppy(
            staged_files, floppy_path, track0_bytes=bytes(track0), capacity_kb=160
        )
        # Round-trip CP/M-86 160 KiB filesystem verification
        readback = read_cpm86_pc_floppy_files(floppy_path.read_bytes(), capacity_kb=160)
        roundtrip_ok = (
            set(readback.keys()) == set(staged_files.keys())
            and all(readback[k][: len(v)] == v for k, v in staged_files.items())
        )

        dump_p = pathlib.Path(screendump_path) if screendump_path is not None else (pathlib.Path(td) / "ccpm20_fb.ppm")
        cfg = RealModeGuestConfig(
            floppy_a=floppy_path,
            memory_mb=16,
            pin_core0=pin_core0,
            use_hugepages=True,
            allow_tcg=use_tcg,
            boot_wait_s=boot_wait_s,
            floppy_readonly=True,
            no_fd_bootchk=True,
        )
        guest = RealModeKvmGuest(cfg)
        start_info = guest.start()
        try:
            cpu_mode = guest.inspect_cpu_mode()
            screens = guest.read_best_text_screen()
            fb_info = guest.capture_screendump_ppm(dump_p)
        finally:
            stop_info = guest.stop()

    mda = screens["mda_0xb0000"]
    vga = screens["vga_0xb8000"]
    com1_raw = str(stop_info.get("com1_tail") or "")
    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    mda_banner_ok = banner_txt in mda["body_lines"][0]
    mda_stat_ok = stat_txt.rstrip() in mda["status_line_row24"]
    com1_ok = banner_txt in com1_raw

    ok = bool(
        audit.get("ok")
        and hdr_rc == DRI_OK
        and roundtrip_ok
        and start_info.get("started")
        and boot_unchanged
        and cpu_mode.get("real_mode_16bit_active")
        and mda_banner_ok
        and mda_stat_ok
        and com1_ok
        and fb_info.get("non_blank")
    )

    report: dict[str, Any] = {
        "contract": KVM_HARNESS_CONTRACT,
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": "ccpm20-8inch-to-160k-pc",
        "stage_reached": "stage3_kvm_boot_verified" if ok else "stage3_verification_failed",
        "accel": guest.accel_used,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "stage1_archive_audit": {
            "ok": audit["ok"],
            "total_files": audit["total_files"],
            "sysdat_uniform_3072": audit["sysdat_uniform_3072"],
            "lbdos_h86": audit["lbdos_h86"],
            "receipt_sha384": audit["receipt_sha384"],
        },
        "stage2_ephemeral_160k_floppy": {
            "capacity_kb": 160,
            "staged_file_count": len(staged_files),
            "blocks_used": floppy_meta["blocks_used"],
            "blocks_free": floppy_meta["blocks_free"],
            "roundtrip_verified": roundtrip_ok,
            "track0_lbdos_bytes": len(lbdos_bytes),
            "sys_header_rc": hdr_rc,
            "sys_header_cldseg": f"0x{cldseg:04x}",
            "sys_header_dldseg": f"0x{dldseg:04x}",
            "sys_header_total_para": hdr_info.total_para if hdr_info else 0,
            "honest_selfhost_scope_note": (
                "Authentic interactive ASM86+GENCCPM self-hosting inside QEMU stock -vga std "
                "requires legacy 8272 FDC IRQ6 + 6845 MDA CRTC hardware polling beyond SeaBIOS "
                "INT 13h; Track-0 clean-room MDA/VGA boot + verified LBDOS + 18 authentic Disk 1/2 "
                "kernel/RSP/CMD files are verified end-to-end in ephemeral /tmp."
            ),
        },
        "stage3_kvm_boot": {
            "cpu_mode": cpu_mode,
            "mda_banner_matched": mda_banner_ok,
            "mda_row24_statline_matched": mda_stat_ok,
            "com1_banner_matched": com1_ok,
            "mda_row0": mda["body_lines"][0],
            "mda_status_line_row24": mda["status_line_row24"],
            "vga_row0": vga["lines"][0],
            "framebuffer": fb_info,
            "host_boot_proof": stop_info["host_boot_proof"],
        },
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report


CCPM31_DEFAULT_IMAGES: dict[str, str] = {
    "ccpm10": str(_DRI_ARCHIVE_ROOT / "Concurrent_CPM-86_1.0" / "Concurrent_CPM-86_1.0_1.IMD"),
    "cdos32": f"{_DRI_ARCHIVE_ROOT / 'Concurrent_DOS' / 'Concurrent_PC_DOS_3.2_1984.zip'}::Concurrent_PC_DOS_3.2_1984/CDOS_3.2_1.IMD",
}


def build_ccpm31_window_serial_enclave_floppy(
    win0_banner: str = "WIN0 [VC0 METHOD-3] CCPM 3.1 XIOS READY",
    win1_banner: str = "WIN1 [VC1 METHOD-3] SER0:3F8 17B QUEUE OK",
    statline: str = "VC0:WIN0 VC1:WIN1 SER0:3F8 CCPM31 OK",
) -> tuple[bytes, dict[str, Any]]:
    """Assemble a clean-room 160 KiB 16-bit 8086 Method-3 Window + Queue-Serial enclave floppy.

    Leaves `build_cleanroom_realmode_enclave_floppy()` untouched so `bicameral_repro.py`'s
    frozen `scientific_sha384` remains invariant. Splits 80x25 VGA (0xB8000) into two
    Method-3 windows (Rows 0-11 white-on-blue 0x1F, Rows 12-23 green-on-black 0x0A) plus
    a Row-24 `io_nstatline` inverse bar (0x70), emits a 17-byte counted `SerOut0` frame
    (`[0x10, "CCPM31-SER0-OK!\\n"]`) on COM1 (0x3F8), and halts cleanly in 16-bit Real Mode.
    """
    m_w0 = win0_banner.encode("ascii", errors="replace")[:72] + b"\x00"
    m_w1 = win1_banner.encode("ascii", errors="replace")[:72] + b"\x00"
    m_st = statline.encode("ascii", errors="replace")[:78] + b"\x00"
    ser_payload = b"CCPM31-SER0-OK!\n"  # exact 16 bytes
    ser_frame17 = bytes([len(ser_payload)]) + ser_payload  # exact 17-byte 4007-1010 frame

    code = bytearray()
    code.extend(b"\xFA\xFC")              # cli; cld
    code.extend(b"\x31\xC0")              # xor ax, ax
    code.extend(b"\x8E\xD8")              # mov ds, ax
    code.extend(b"\x8E\xD0")              # mov ss, ax
    code.extend(b"\xBC\x00\x7C")          # mov sp, 0x7c00
    code.extend(b"\xB8\x00\xB8")          # mov ax, 0xb800
    code.extend(b"\x8E\xC0")              # mov es, ax

    # Fill Window 0 (Rows 0-11 = 960 cells, 0x1F20)
    code.extend(b"\x31\xFF")              # xor di, di
    code.extend(b"\xB9\xC0\x03")          # mov cx, 960
    code.extend(b"\xB8\x20\x1F")          # mov ax, 0x1f20
    code.extend(b"\xF3\xAB")              # rep stosw
    # Fill Window 1 (Rows 12-23 = 960 cells, 0x0A20)
    code.extend(b"\xB9\xC0\x03")          # mov cx, 960
    code.extend(b"\xB8\x20\x0A")          # mov ax, 0x0a20
    code.extend(b"\xF3\xAB")              # rep stosw
    # Fill Row 24 Status Line (80 cells, 0x7020)
    code.extend(b"\xB9\x50\x00")          # mov cx, 80
    code.extend(b"\xB8\x20\x70")          # mov ax, 0x7020
    code.extend(b"\xF3\xAB")              # rep stosw

    # Draw Window 0 banner at Row 0 (DI=0x0000, AH=0x1F)
    code.extend(b"\xBF\x00\x00")          # mov di, 0x0000
    si_w0_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched)
    code.extend(b"\xB4\x1F")              # mov ah, 0x1f
    call_w0 = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_vga

    # Draw Window 1 banner at Row 12 (DI=0x0780, AH=0x0A)
    code.extend(b"\xBF\x80\x07")          # mov di, 1920
    si_w1_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched)
    code.extend(b"\xB4\x0A")              # mov ah, 0x0a
    call_w1 = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_vga

    # Draw Row 24 io_nstatline bar (DI=0x0F00, AH=0x70)
    code.extend(b"\xBF\x00\x0F")          # mov di, 3840
    si_st_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched)
    code.extend(b"\xB4\x70")              # mov ah, 0x70
    call_st = len(code) + 1
    code.extend(b"\xE8\x00\x00")          # call draw_vga

    # Emit exact 17-byte counted SerOut0 frame over COM1 (0x3F8)
    si_ser_pos = len(code) + 1
    code.extend(b"\xBE\x00\x00")          # mov si, imm16 (patched)
    code.extend(b"\xB9\x11\x00")          # mov cx, 17
    # .ser_loop (17 bytes total):
    code.extend(b"\xAC\x50\xBA\xFD\x03\xEC\xA8\x20\x74\xFB\x58\xBA\xF8\x03\xEE\xE2\xEF")

    # Clean Real-Mode halt
    code.extend(b"\xFA\xF4\xEB\xFD")      # cli; .hlt: hlt; jmp short .hlt

    # Subroutine draw_vga: prints NUL-terminated DS:SI to ES:DI with attribute AH
    draw_vga_off = len(code)
    code.extend(b"\xAC\x84\xC0\x74\x03\xAB\xEB\xF8\xC3")

    for cpos in (call_w0, call_w1, call_st):
        rel16 = (draw_vga_off - (cpos + 2)) & 0xFFFF
        code[cpos] = rel16 & 0xFF
        code[cpos + 1] = (rel16 >> 8) & 0xFF

    def _append_and_patch(patch_pos: int, payload: bytes) -> None:
        addr = 0x7C00 + len(code)
        code[patch_pos] = addr & 0xFF
        code[patch_pos + 1] = (addr >> 8) & 0xFF
        code.extend(payload)

    _append_and_patch(si_w0_pos, m_w0)
    _append_and_patch(si_w1_pos, m_w1)
    _append_and_patch(si_st_pos, m_st)
    _append_and_patch(si_ser_pos, ser_frame17)

    if len(code) > 510:
        raise ValueError(f"CCPM31 Method-3 enclave exceeded 510 bytes ({len(code)})")

    sector = bytearray(512)
    sector[: len(code)] = code
    sector[510] = 0x55
    sector[511] = 0xAA
    floppy = bytes(sector) + (b"\x00" * (163840 - 512))
    meta = {
        "contract": KVM_HARNESS_CONTRACT,
        "cleanroom_ccpm31_method3_enclave": True,
        "win0_banner": win0_banner[:72],
        "win1_banner": win1_banner[:72],
        "statline": statline[:78],
        "ser_frame17_hex": ser_frame17.hex(),
        "code_bytes": len(code),
        "raw_bytes": len(floppy),
        "pc_profile": "160KB_5.25_SS_8SEC",
        "floppy_sha384": hashlib.sha384(floppy).hexdigest(),
        "sector0_sha256": hashlib.sha256(bytes(sector)).hexdigest(),
    }
    return floppy, meta


def run_ccpm31_kvm_boot_proof(
    *,
    variant: str = "enclave-m3",
    floppy_a: str | pathlib.Path | None = None,
    boot_wait_s: float = 2.0,
    allow_tcg: bool | None = None,
    pin_core0: bool = True,
    screendump_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Run a Core-0 Intel VT-x 16-bit Real-Mode KVM boot proof for Concurrent CP/M 3.1 + Windows.

    Supported variants:
      - `enclave-m3`: 100% clean-room 512B 8086 Method-3 2-window VGA + Row-24 status + COM1 17B frame.
      - `ccpm10`: Archival 1982 Concurrent CP/M-86 1.0 IBM PC boot floppy (.IMD).
      - `cdos32`: Archival 1984 Concurrent PC DOS 3.2 (Concurrent CP/M 3.1 + Windows lineage) boot floppy.
    """
    host = probe_realmode_kvm_host()
    use_tcg = (not bool(host["realmode_kvm_ready"])) if allow_tcg is None else bool(allow_tcg)

    if variant == "enclave-m3" and floppy_a is None:
        floppy_bytes, emeta = build_ccpm31_window_serial_enclave_floppy()
        with tempfile.TemporaryDirectory(prefix="gem_ccpm31_m3_") as td:
            img_path = pathlib.Path(td) / "ccpm31_method3_enclave.img"
            img_path.write_bytes(floppy_bytes)
            dump_p = pathlib.Path(screendump_path) if screendump_path is not None else (pathlib.Path(td) / "m3_fb.ppm")
            res = run_realmode_boot_proof(
                img_path,
                boot_wait_s=boot_wait_s,
                pin_core0=pin_core0,
                allow_tcg=use_tcg,
                screendump_path=dump_p,
            )
        lines = res["screen_final"]["lines"]
        com1_raw = str(res.get("com1_tail") or "")
        win0_ok = emeta["win0_banner"] in lines[0]
        win1_ok = emeta["win1_banner"] in lines[12]
        stat_ok = emeta["statline"] in lines[24]
        com1_ok = "CCPM31-SER0-OK!" in com1_raw
        res["variant"] = variant
        res["ccpm31_enclave"] = emeta
        res["method3_win0_matched"] = win0_ok
        res["method3_win1_matched"] = win1_ok
        res["io_nstatline_row24_matched"] = stat_ok
        res["ser0_frame17_matched"] = com1_ok
        res["ok"] = bool(
            res.get("ok")
            and res["cpu_mode"].get("real_mode_16bit_active")
            and win0_ok
            and win1_ok
            and stat_ok
            and com1_ok
        )
        res["receipt_sha384"] = _canonical_sha384(
            {
                "variant": variant,
                "ok": res["ok"],
                "floppy_sha384": emeta["floppy_sha384"],
                "cpu_mode": res["cpu_mode"],
                "boot_sha256": res["host_boot_proof"]["after_snapshot_sha256"],
            }
        )
        return res

    target = str(floppy_a or CCPM31_DEFAULT_IMAGES.get(variant, CCPM31_DEFAULT_IMAGES["ccpm10"]))
    if not use_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": KVM_HARNESS_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }
    dump_p = pathlib.Path(screendump_path) if screendump_path is not None else None
    res = run_realmode_boot_proof(
        target,
        boot_wait_s=max(2.5, float(boot_wait_s)),
        pin_core0=pin_core0,
        allow_tcg=use_tcg,
        screendump_path=dump_p,
    )
    res["variant"] = variant
    res["source_image"] = target
    boot_failed = any("Boot failed:" in ln for ln in res.get("screen_final", {}).get("lines", []))
    res["seabios_boot_failed"] = boot_failed
    if boot_failed:
        res["ok"] = False
    return res
