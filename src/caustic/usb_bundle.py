"""Non-Destructive Portable Ubuntu + Zoe + GEM Bicameral OS USB Appliance Packager.

Stages a clean-room, cryptographically sealed (`SHA384SUMS.usb`) Bicameral OS
reproducibility & runtime appliance onto an existing mounted Ubuntu + Zoe USB
stick using file-level copies ONLY.

Hard Safety Invariants:
  - ZERO `dd`, ZERO `mkfs`, ZERO partition-table edits, ZERO raw block writes.
  - Refuses `/`, `/boot`, `/etc`, `/usr`, `/var`, `/dev`, `/sys`, `/proc`,
    `/home`, `/home/<user>`, `/media/<user>/research`, or any mountpoint backed
    by internal `nvme*` storage.
  - Strict clean-room allowlist + secret/proprietary firewall blocks `.env`,
    private keys, tokens, `proton-recovery-phrase*`, `poems/`, and `.IMD` files.
  - Supports `mode="unified"` (integrates cleanly into an Ubuntu + Zoe `ext4`
    USB with launchers) and `mode="archive"` (cold-storage sealed folder only).
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
from typing import Any, Sequence

from .bicameral_repro import run_repro_bundle, verify_repro_bundle
from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_kvm_harness import build_cleanroom_realmode_enclave_floppy
from .gguf_patch import file_sha384
from .speedstart_bundle import verify_speedstart_bundle

USB_APPLIANCE_CONTRACT: str = "gem-bicameral-usb-appliance/v1.0"

_BLOCKED_SYSTEM_ROOTS: frozenset[str] = frozenset(
    {
        "/",
        "/bin",
        "/boot",
        "/boot/efi",
        "/dev",
        "/etc",
        "/home",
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

_FORBIDDEN_NAME_RE = re.compile(
    r"(^|/)\.git(/|$)|(^|/)\.env(\.|$)|(^|/)__pycache__(/|$)|(^|/)\.pytest_cache(/|$)"
    r"|proton[-_]?recovery|recovery[-_]?phrase|(^|/)poems(/|$)|\.imd$|\.pem$|\.key$|id_rsa|id_ed25519"
    r"|client_secret|credentials\.json|token\.json|settings\.json$",
    re.IGNORECASE,
)

_ALLOWED_REPO_SUBDIRS: tuple[str, ...] = (
    "src",
    "tools",
    "tests",
    "native",
    "benchmarks",
    "proofs",
    "zoe_frontier_os",
)

_ALLOWED_TOP_FILES: tuple[str, ...] = (
    "README.md",
    "LICENSE",
    "NOTICE",
    "pyproject.toml",
    "Makefile.repro",
    "Dockerfile.bicameral-repro",
    "requirements-bicameral-repro.txt",
    "zoe-frontier",
)


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _find_mount_info(path: pathlib.Path) -> dict[str, str]:
    """Return mount source, target, and fstype for `path` via /proc/mounts."""
    resolved = path.resolve(strict=False)
    best: dict[str, str] = {"source": "", "target": "/", "fstype": "unknown"}
    best_len = -1
    proc_mounts = pathlib.Path("/proc/mounts")
    if not proc_mounts.is_file():
        return best
    for ln in proc_mounts.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = ln.split()
        if len(parts) < 3:
            continue
        src, tgt, fstype = parts[0], parts[1].replace("\\040", " "), parts[2]
        try:
            tgt_p = pathlib.Path(tgt).resolve(strict=False)
            if resolved == tgt_p or resolved.is_relative_to(tgt_p):
                if len(str(tgt_p)) > best_len:
                    best_len = len(str(tgt_p))
                    best = {"source": src, "target": str(tgt_p), "fstype": fstype}
        except Exception:
            continue
    return best


def _assert_safe_usb_target(target_dir: pathlib.Path, *, allow_temp_test_target: bool = False) -> dict[str, str]:
    """Enforce hard zero-wipe, zero-nvme, zero-research-drive protection."""
    raw_str = str(target_dir)
    if raw_str.startswith("/dev/"):
        raise ValueError(f"Raw block devices are strictly forbidden (zero dd policy): {target_dir}")
    resolved = target_dir.resolve(strict=False)
    rstr = str(resolved)
    if rstr in _BLOCKED_SYSTEM_ROOTS:
        raise ValueError(f"Blocked system root target: {resolved}")
    home_res = pathlib.Path.home().resolve(strict=False)
    if resolved == home_res:
        raise ValueError(f"Blocked home root target: {resolved}")
    for forbidden_prefix in ("/boot", "/dev", "/etc", "/proc", "/sys", "/usr", "/var"):
        if rstr == forbidden_prefix or rstr.startswith(forbidden_prefix + "/"):
            raise ValueError(f"Blocked system directory target: {resolved}")
    # Explicitly protect any mounted primary /media/<user>/research archive drive
    for parent in (resolved, *resolved.parents):
        if parent.name == "research" and parent.parent.parent == pathlib.Path("/media"):
            raise ValueError(f"Protected primary research archive drive blocked: {resolved}")

    tmp_root = pathlib.Path(tempfile.gettempdir()).resolve(strict=False)
    in_tmp = resolved == tmp_root or resolved.is_relative_to(tmp_root)
    mnt = _find_mount_info(resolved)

    if allow_temp_test_target and in_tmp:
        return mnt

    src = mnt.get("source", "")
    if mnt.get("target") == "/" or "/dev/nvme" in src:
        raise ValueError(
            f"Refusing to stage USB appliance onto internal OS/NVMe disk ({src} @ {mnt.get('target')}): {resolved}"
        )
    return mnt


def _is_forbidden_relpath(rel_posix: str) -> bool:
    return bool(_FORBIDDEN_NAME_RE.search(rel_posix))


def list_attached_usb_disks() -> list[dict[str, Any]]:
    """Read-only lsblk scan listing attached USB disks and their mounted partitions."""
    lsblk = shutil.which("lsblk")
    if not lsblk:
        return []
    res = subprocess.run(
        [lsblk, "-J", "-o", "NAME,TRAN,SIZE,FSTYPE,LABEL,MOUNTPOINT,MODEL"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return []
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return []
    out: list[dict[str, Any]] = []
    for dev in data.get("blockdevices") or []:
        if str(dev.get("tran") or "").lower() == "usb":
            out.append(dev)
    return out


def inspect_usb_target(mount_path: str | pathlib.Path | None = None) -> dict[str, Any]:
    """100% read-only inspection of attached USB devices and an optional mountpoint."""
    usb_devs = list_attached_usb_disks()
    info: dict[str, Any] = {
        "contract": USB_APPLIANCE_CONTRACT,
        "probed_utc": _utc_now(),
        "attached_usb_disks": usb_devs,
        "recommended_space_mb": {"lightweight": 180, "full_airgapped": 1850},
        "constitutional": constitutional_metadata(),
    }
    if mount_path is None:
        info["target_inspected"] = None
        return info

    p = pathlib.Path(mount_path)
    if not p.exists():
        info["target_inspected"] = {"path": str(p), "exists": False, "safe_for_staging": False}
        return info

    mnt = _find_mount_info(p)
    usage = shutil.disk_usage(p)
    fstype = mnt.get("fstype", "unknown").lower()
    is_ubuntu_root = (p / "etc" / "os-release").is_file()
    has_zoe = any(
        (p / cand).exists()
        for cand in ("home", "opt/zoe", "zoe", "Zoe-One", "casper", "writable", "zoe-gem-os-lts.iso")
    )
    safe = True
    safety_err = ""
    try:
        _assert_safe_usb_target(p, allow_temp_test_target=False)
    except ValueError as exc:
        safe = False
        safety_err = str(exc)

    info["target_inspected"] = {
        "path": str(p.resolve(strict=False)),
        "exists": True,
        "safe_for_staging": safe,
        "safety_error": safety_err,
        "mount_source": mnt.get("source", ""),
        "mount_target": mnt.get("target", ""),
        "fstype": fstype,
        "posix_compatible": fstype in ("ext4", "ext3", "ext2", "btrfs", "xfs", "f2fs", "tmpfs"),
        "fat32_warning": fstype in ("vfat", "fat32", "msdos"),
        "free_mb": round(usage.free / (1024 * 1024), 1),
        "total_mb": round(usage.total / (1024 * 1024), 1),
        "ubuntu_rootfs_detected": is_ubuntu_root,
        "zoe_layout_detected": has_zoe,
        "fits_lightweight": usage.free >= 200 * 1024 * 1024,
        "fits_full_airgapped": usage.free >= 2000 * 1024 * 1024,
    }
    return info


def _copy_clean_repo_tree(src_repo: pathlib.Path, dst_repo: pathlib.Path, *, dry_run: bool) -> list[str]:
    copied: list[str] = []
    if not src_repo.is_dir():
        return copied
    for fname in _ALLOWED_TOP_FILES:
        fsrc = src_repo / fname
        if fsrc.is_file() and not _is_forbidden_relpath(fname):
            copied.append(fname)
            if not dry_run:
                fdst = dst_repo / fname
                fdst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fsrc, fdst)
    for sub in _ALLOWED_REPO_SUBDIRS:
        ssrc = src_repo / sub
        if not ssrc.is_dir():
            continue
        for item in sorted(ssrc.rglob("*")):
            if not item.is_file() or item.is_symlink():
                continue
            rel = item.relative_to(src_repo).as_posix()
            if _is_forbidden_relpath(rel):
                continue
            copied.append(rel)
            if not dry_run:
                idst = dst_repo / rel
                idst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, idst)
    return copied


def _write_usb_scripts(bundle_root: pathlib.Path, *, mode: str) -> list[str]:
    bin_dir = bundle_root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    verify_sh = bin_dir / "nuclide-usb-verify"
    verify_sh.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'ROOT="$(cd "$(dirname "$0")/.." && pwd)"\n'
        'export PYTHONPATH="$ROOT/repos/LLM-Research-Dashboard/src"\n'
        'python3 -m caustic.cli usb-stage --verify "$ROOT" --json\n',
        encoding="utf-8",
    )
    verify_sh.chmod(verify_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    written.append("bin/nuclide-usb-verify")

    launch_sh = bin_dir / "nuclide-usb-launch"
    launch_sh.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'ROOT="$(cd "$(dirname "$0")/.." && pwd)"\n'
        'export PYTHONPATH="$ROOT/repos/LLM-Research-Dashboard/src:$ROOT/repos/zoe-frontier-os"\n'
        'export GEM_DASHBOARD_SRC="$ROOT/repos/LLM-Research-Dashboard/src"\n'
        'export ZOE_C99_DIR="$ROOT/repos/LLM-Research-Dashboard/native/c99"\n'
        'if [ -d "$ROOT/models/Qwen2.5-0.5B-Instruct" ]; then\n'
        '  export BICAMERAL_BASE_MODEL_DIR="$ROOT/models/Qwen2.5-0.5B-Instruct"\n'
        "fi\n"
        'exec python3 -m caustic.cli gui "$@"\n',
        encoding="utf-8",
    )
    launch_sh.chmod(launch_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    written.append("bin/nuclide-usb-launch")

    repro_sh = bin_dir / "nuclide-usb-repro"
    repro_sh.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'ROOT="$(cd "$(dirname "$0")/.." && pwd)"\n'
        'OUT="${1:-/tmp/nuclide-bicameral-repro}"\n'
        'export PYTHONPATH="$ROOT/repos/LLM-Research-Dashboard/src:$ROOT/repos/zoe-frontier-os"\n'
        'export GEM_DASHBOARD_SRC="$ROOT/repos/LLM-Research-Dashboard/src"\n'
        'export ZOE_C99_DIR="$ROOT/repos/LLM-Research-Dashboard/native/c99"\n'
        'exec python3 -m caustic.cli repro-bicameral --profile ci --out "$OUT" --json\n',
        encoding="utf-8",
    )
    repro_sh.chmod(repro_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    written.append("bin/nuclide-usb-repro")

    readme_md = bundle_root / "README-USB.md"
    readme_md.write_text(
        "# Portable Ubuntu + Zoe + GEM Bicameral OS Appliance\n\n"
        "This directory is a non-destructive, SHA-384-sealed appliance staged alongside\n"
        "existing Ubuntu Live and Zoe partitions without modifying any boot sector or\n"
        "existing backup tree.\n\n"
        "## Quick Commands (Mount-Point Independent)\n\n"
        "1. Verify every staged file and embedded proof receipt offline:\n"
        "   ```bash\n"
        "   ./bin/nuclide-usb-verify\n"
        "   ```\n\n"
        "2. Re-run the 6-stage deterministic Bicameral OS proof bundle on any Linux host:\n"
        "   ```bash\n"
        "   ./bin/nuclide-usb-repro /tmp/nuclide-repro-check\n"
        "   ```\n\n"
        "3. Launch the GEM Workbench using the staged repos and optional local model:\n"
        "   ```bash\n"
        "   ./bin/nuclide-usb-launch\n"
        "   ```\n\n"
        "## Contents\n\n"
        "- `repos/LLM-Research-Dashboard`: Clean-room GEM Workbench, Chamber I-A math gate,\n"
        "  Chamber I-B 8086 enclave harness, reproducibility CLI, and zero-heap C99 mirror.\n"
        "- `repos/zoe-frontier-os`: Frontier Bicameral Stack bridge and Zoe Frontier OS suite.\n"
        "- `adapters/`: F16 GGUF LoRA adapter (`bicameral_os_qwen25_05b_f16.gguf`) and rank-8 NPZ.\n"
        "- `enclave/`: Clean-room 512-byte 8086 Real-Mode floppy image (`gem_realmode_512b.img`)\n"
        "  and optional bare-metal UEFI ISO (`zoe-gem-os-lts.iso`).\n"
        "- `models/`: Optional pinned `Qwen2.5-0.5B-Instruct` snapshot for air-gapped inference.\n"
        "- `speedstart/`: Optional verified SpeedStart (`.gemss.zip`) zero-install app bundles.\n"
        "- `proofs/`: Live 6-stage deterministic reproducibility bundle (`SHA384SUMS.repro`).\n"
        "- `SHA384SUMS.usb`: Complete SHA-384 integrity manifest for this appliance.\n\n"
        "## Constitutional Scope\n\n"
        "Computational research and systems-verification tooling only (`advisory_only=True`,\n"
        "`clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`,\n"
        "`sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).\n",
        encoding="utf-8",
    )
    written.append("README-USB.md")

    if mode == "unified":
        desk = bundle_root / "nuclide-bicameral.desktop"
        desk.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=GEM Bicameral OS Workbench (USB)\n"
            "Comment=Portable Ubuntu + Zoe + GEM Bicameral OS Workbench\n"
            'Exec=sh -c \'"$(dirname "$1")/bin/nuclide-usb-launch"\' _ %k\n'
            "Terminal=false\n"
            "Categories=Development;Science;\n",
            encoding="utf-8",
        )
        written.append("nuclide-bicameral.desktop")
    return written


def stage_usb_appliance(
    target_dir: str | pathlib.Path,
    *,
    mode: str = "unified",
    include_base_model: bool = False,
    include_zoe_iso: bool = False,
    dry_run: bool = True,
    allow_temp_test_target: bool = False,
    run_ci_proof: bool = True,
    speedstart_bundles: Sequence[str | pathlib.Path] | None = None,
) -> dict[str, Any]:
    """Non-destructively stage a SHA-384-sealed Bicameral OS USB appliance bundle."""
    if mode not in ("unified", "archive"):
        raise ValueError(f"Unsupported USB stage mode {mode!r}; expected 'unified' or 'archive'")
    dst = pathlib.Path(target_dir)
    mnt = _assert_safe_usb_target(dst, allow_temp_test_target=allow_temp_test_target)

    # Pre-verify all optional SpeedStart bundles fail-fast BEFORE writing any files to dst
    verified_speedstart: list[tuple[pathlib.Path, dict[str, Any]]] = []
    if speedstart_bundles:
        seen_names: set[str] = set()
        for raw_bundle in speedstart_bundles:
            bsrc = pathlib.Path(raw_bundle)
            if _is_forbidden_relpath(bsrc.name):
                raise ValueError(f"Forbidden SpeedStart bundle filename blocked: {bsrc.name}")
            if bsrc.name in seen_names:
                raise ValueError(f"Duplicate SpeedStart bundle filename in staging list: {bsrc.name}")
            seen_names.add(bsrc.name)
            verdict = verify_speedstart_bundle(bsrc)
            if not verdict["ok"] or verdict["manifest"] is None:
                err_txt = "; ".join(verdict.get("errors") or ["Unknown verification error"])
                raise ValueError(f"SpeedStart bundle failed verification ({bsrc}): {err_txt}")
            verified_speedstart.append((bsrc, verdict))

    gem_repo = pathlib.Path(__file__).resolve().parents[2]
    frontier_repo = gem_repo.parent / "zoe-frontier-os"
    if not frontier_repo.is_dir():
        frontier_repo = pathlib.Path.home() / "zoe-frontier-os"

    lora_dir = pathlib.Path.home() / ".local" / "share" / "gem-bicameral-os" / "loras"
    zoe_iso = pathlib.Path.home() / ".zoe" / "os-build" / "zoe-gem-os-lts.iso"
    model_snap = (
        pathlib.Path.home()
        / ".cache"
        / "huggingface"
        / "hub"
        / "models--Qwen--Qwen2.5-0.5B-Instruct"
        / "snapshots"
        / "7ae557604adf67be50417f59c2c2f167def9a775"
    )

    plan: dict[str, Any] = {
        "contract": USB_APPLIANCE_CONTRACT,
        "mode": mode,
        "dry_run": bool(dry_run),
        "target_dir": str(dst.resolve(strict=False)),
        "mount": mnt,
        "staged_utc": _utc_now(),
        "repos": {},
        "adapters": [],
        "enclave": [],
        "speedstart_bundles": [],
        "models_included": False,
        "zoe_iso_included": False,
        "constitutional": constitutional_metadata(),
    }

    if not dry_run:
        dst.mkdir(parents=True, exist_ok=True)

    gem_files = _copy_clean_repo_tree(gem_repo, dst / "repos" / "LLM-Research-Dashboard", dry_run=dry_run)
    plan["repos"]["LLM-Research-Dashboard"] = len(gem_files)
    if frontier_repo.is_dir():
        fr_files = _copy_clean_repo_tree(frontier_repo, dst / "repos" / "zoe-frontier-os", dry_run=dry_run)
        plan["repos"]["zoe-frontier-os"] = len(fr_files)

    # Adapters (F16 GGUF LoRA + compact rank-8 NPZ)
    for aname in ("bicameral_os_qwen25_05b_f16.gguf", "bicameral_os_qwen25_05b_r8.npz"):
        asrc = lora_dir / aname
        if asrc.is_file():
            plan["adapters"].append(aname)
            if not dry_run:
                adst = dst / "adapters" / aname
                adst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(asrc, adst)

    # Clean-room 512-byte 8086 Real-Mode enclave floppy
    floppy_bytes, fmeta = build_cleanroom_realmode_enclave_floppy()
    plan["enclave"].append({"file": "gem_realmode_512b.img", "sha384": fmeta["floppy_sha384"]})
    if not dry_run:
        edst = dst / "enclave" / "gem_realmode_512b.img"
        edst.parent.mkdir(parents=True, exist_ok=True)
        edst.write_bytes(floppy_bytes)

    # Optional Zoe-GEM OS LTS UEFI ISO
    if include_zoe_iso and zoe_iso.is_file():
        plan["zoe_iso_included"] = True
        plan["enclave"].append({"file": zoe_iso.name, "bytes": zoe_iso.stat().st_size})
        if not dry_run:
            idst = dst / "enclave" / zoe_iso.name
            idst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(zoe_iso, idst)

    # Optional pinned Qwen2.5-0.5B-Instruct snapshot (~1.0 GB)
    if include_base_model and model_snap.is_dir():
        plan["models_included"] = True
        if not dry_run:
            mdst = dst / "models" / "Qwen2.5-0.5B-Instruct"
            mdst.mkdir(parents=True, exist_ok=True)
            for item in sorted(model_snap.iterdir()):
                if item.is_file():
                    shutil.copy2(item.resolve(), mdst / item.name)

    # Optional SpeedStart (.gemss.zip) portable zero-install app bundles (pre-verified above)
    for bsrc, verdict in verified_speedstart:
        man = verdict["manifest"]
        plan["speedstart_bundles"].append(
            {
                "file": f"speedstart/{bsrc.name}",
                "app_id": man["app_id"],
                "version": man["version"],
                "bundle_sha384": verdict["bundle_sha384"],
                "manifest_sha384": verdict["manifest_sha384"],
            }
        )
        if not dry_run:
            sdst = dst / "speedstart" / bsrc.name
            sdst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bsrc, sdst)

    if dry_run:
        plan["ok"] = True
        return plan

    # Write portable scripts + run CI reproducibility proof directly into bundle/proofs
    plan["scripts"] = _write_usb_scripts(dst, mode=mode)
    if run_ci_proof:
        proof_man = run_repro_bundle(dst / "proofs", profile="ci", episodes_per_stratum=210)
        plan["proof_scientific_sha384"] = proof_man["scientific_sha384"]
        plan["proof_ok"] = proof_man["ok"]

    man_path = dst / "usb_appliance_manifest.json"
    plan["manifest_sha384"] = canonical_sha384(plan)
    man_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    # Seal every staged file into SHA384SUMS.usb
    sum_lines: list[str] = []
    for p in sorted(dst.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(dst).as_posix()
        if rel == "SHA384SUMS.usb":
            continue
        sum_lines.append(f"{file_sha384(p)}  {rel}")
    (dst / "SHA384SUMS.usb").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    verify_res = verify_usb_appliance(dst)
    plan["verification"] = verify_res
    plan["ok"] = bool(verify_res["ok"])
    return plan


def verify_usb_appliance(bundle_dir: str | pathlib.Path) -> dict[str, Any]:
    """Offline verifier confirming SHA384SUMS.usb integrity, zero secrets, and repro bundle."""
    bdir = pathlib.Path(bundle_dir)
    sums = bdir / "SHA384SUMS.usb"
    errors: list[str] = []
    if not sums.is_file():
        return {"ok": False, "errors": [f"Missing {sums}"]}

    checked = 0
    for raw in sums.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if not ln:
            continue
        parts = ln.split("  ", 1)
        if len(parts) != 2:
            errors.append(f"Malformed SHA384SUMS.usb line: {ln}")
            continue
        exp, rel = parts
        if _is_forbidden_relpath(rel):
            errors.append(f"Forbidden file detected inside USB appliance: {rel}")
        target = bdir / rel
        if not target.is_file():
            errors.append(f"Missing USB appliance file: {rel}")
            continue
        if file_sha384(target) != exp:
            errors.append(f"SHA-384 tamper detected on {rel}")
        checked += 1

    proof_res: dict[str, Any] | None = None
    if (bdir / "proofs" / "repro_manifest.json").is_file():
        proof_res = verify_repro_bundle(bdir / "proofs")
        if not proof_res["ok"]:
            errors.extend(proof_res.get("errors") or ["Repro bundle verification failed"])

    speedstart_results: list[dict[str, Any]] = []
    ss_dir = bdir / "speedstart"
    if ss_dir.is_dir():
        for ss_file in sorted(ss_dir.iterdir()):
            if ss_file.is_file():
                ss_verdict = verify_speedstart_bundle(ss_file)
                speedstart_results.append(
                    {
                        "file": ss_file.relative_to(bdir).as_posix(),
                        "ok": ss_verdict["ok"],
                        "bundle_sha384": ss_verdict["bundle_sha384"],
                        "errors": ss_verdict["errors"],
                    }
                )
                if not ss_verdict["ok"]:
                    errors.extend(
                        f"SpeedStart bundle {ss_file.name}: {err}"
                        for err in (ss_verdict.get("errors") or ["Verification failed"])
                    )

    return {
        "contract": USB_APPLIANCE_CONTRACT,
        "ok": len(errors) == 0 and checked >= 5,
        "checked_files": checked,
        "proof_verification": proof_res,
        "speedstart_verification": speedstart_results,
        "errors": errors,
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "USB_APPLIANCE_CONTRACT",
    "inspect_usb_target",
    "list_attached_usb_disks",
    "stage_usb_appliance",
    "verify_usb_appliance",
]
