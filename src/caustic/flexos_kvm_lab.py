"""Interactive Core-0 Intel VT-x KVM Shell Lab & Live SASID386 COM0 Serial Lab for FlexOS.

Clean additive module preserving frozen `RealModeKvmGuest` defaults and `scientific_sha384`
hashes in `ccpm_kvm_harness.py`. Provides:
  1. `prepare_ephemeral_dri50_debug_floppy`: unpacks read-only DRI 5.0 debug `.IMD` images
     (`386SBK5.IMD`, `386DBG.IMD`, `SBK5.IMD`) into volatile `/tmp`, verifies original
     bytes `510..511 == 0x0000`, and stamps `0x55AA` strictly on the ephemeral copy.
  2. `load_flex386_sym_table`: read-only parser for authentic DRI `FLEX386.SYM` tables
     (`2,554` symbols in 1988/04 release) for reconciling live `SASID386` COM0 probes.
  3. `run_flexos_interactive_shell_lab`: boots ephemeral `/tmp` copies of `386PTK1.IMD`
     or `PTK1.IMD` on Core-0 VT-x KVM (`-snapshot -no-reboot -nic none`, `memory_mb=4`),
     injects authorized QMP keystrokes (`VER`, `DIR`, etc.), captures VGA text + PPM/PNG
     screendump, and verifies pre/post `/boot` + source ZIP SHA-256 invariance.
  4. `run_flexos_sasid_serial_lab`: boots ephemeral patched `386SBK5.IMD` (or `386DBG.IMD`)
     on Core-0 VT-x KVM with `-serial unix:<tmp>/com0.sock -snapshot -no-reboot -nic none`,
     connects to live COM0 serial, captures exact measured COM0 bytes + VGA screendump,
     sends safe read-only `SASID386` probes (`?`, `x`, `h.SYSPD`) when prompted, reconciles
     discovered symbols against read-only `FLEX386.SYM`, and proves 0 source mutations.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import select
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile
from typing import Any, Mapping, Sequence

from .ccpm_kvm_harness import (
    FLEXOS_DEFAULT_IMAGES,
    KVM_HARNESS_CONTRACT,
    QmpClient,
    RealModeGuestConfig,
    RealModeKvmGuest,
    _assert_not_inside_git_repo,
    _dri_archive_root,
    constitutional_metadata,
    decode_vga_text_words,
    inspect_ppm_framebuffer,
    parse_cpu_mode_from_registers,
    probe_realmode_kvm_host,
    snapshot_host_boot,
    text_to_qmp_key_sequences,
    unpack_imd_bytes_to_raw,
    validate_realmode_qemu_cmd,
    verify_host_boot_unchanged,
)

FLEXOS_KVM_LAB_CONTRACT = "gem-flexos-kvm-lab/v1.0"

_FLEXOS_DIR: pathlib.Path = _dri_archive_root() / "FlexOS"

FLEXOS_DEBUG_IMAGES: dict[str, str] = {
    "386sbk5": f"{_FLEXOS_DIR / 'FlexOS_386_1.4_beta.zip'}::FlexOS_386_1.4_beta/SBK_198804/386SBK5.IMD",
    "386dbg": f"{_FLEXOS_DIR / 'FlexOS_386_1.4_beta.zip'}::FlexOS_386_1.4_beta/SBK_198707/386DBG.IMD",
    "sbk5_286": f"{_FLEXOS_DIR / 'FlexOS_286_1.42_Dev_Kit.zip'}::FlexOS_286_1.42_Dev_Kit/SBK5.IMD",
}

FLEXOS_SYM_MEMBERS: dict[str, tuple[pathlib.Path, str]] = {
    "386sbk5": (_FLEXOS_DIR / "FlexOS_386_1.4_beta.zip", "FlexOS_386_1.4_beta/SBK_198804/dbg/FLEX386.SYM"),
    "386dbg": (_FLEXOS_DIR / "FlexOS_386_1.4_beta.zip", "FlexOS_386_1.4_beta/SBK_198707/DBG/FLEX386.SYM"),
}

_SYM_PAIR_RE = re.compile(r"\b([0-9A-Fa-f]{4})\s+([A-Za-z_?.@][A-Za-z0-9_?.@$]*)\b")
_HEX4_RE = re.compile(r"\b([0-9A-Fa-f]{4})\b")


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _file_sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def snapshot_flexos_source_zips(flexos_dir: pathlib.Path | None = None) -> dict[str, str]:
    """Hash all master FlexOS ZIPs read-only so pre/post invariance can be proven."""
    root = flexos_dir or _FLEXOS_DIR
    if not root.is_dir():
        return {}
    return {p.name: _file_sha256(p) for p in sorted(root.glob("*.zip"))}


def convert_ppm_to_png(ppm_path: pathlib.Path, png_path: pathlib.Path) -> dict[str, Any]:
    """Convert a QMP P6 PPM screendump into a lossless PNG image."""
    png_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image

        with Image.open(ppm_path) as img:
            img.save(png_path, format="PNG")
        return {
            "saved": True,
            "path": str(png_path),
            "size_bytes": png_path.stat().st_size,
            "sha256": _file_sha256(png_path),
        }
    except Exception as exc:
        return {"saved": False, "path": str(png_path), "error": str(exc)}


def prepare_ephemeral_dri50_debug_floppy(
    source_spec: str | pathlib.Path,
    dst_img: pathlib.Path,
) -> dict[str, Any]:
    """Unpack a read-only DRI 5.0 debug `.IMD` into volatile `/tmp` and stamp `0x55AA` strictly in `/tmp`.

    Explicitly verifies bytes `510..511 == 0x0000` on the unpacked raw image before
    stamping `0x55 0xAA` strictly in the volatile ephemeral destination. Refuses to
    write inside any git repository.
    """
    _assert_not_inside_git_repo(dst_img)
    spec_str = str(source_spec)
    if "::" in spec_str:
        zip_part, member = spec_str.split("::", 1)
        zip_path = pathlib.Path(zip_part)
        if not zip_path.is_file():
            raise FileNotFoundError(f"ZIP archive not found: {zip_path}")
        with zipfile.ZipFile(zip_path, "r") as zf:
            imd_bytes = zf.read(member)
    else:
        src_p = pathlib.Path(spec_str)
        if not src_p.is_file():
            raise FileNotFoundError(f"Image file not found: {src_p}")
        imd_bytes = src_p.read_bytes()

    raw, meta = unpack_imd_bytes_to_raw(imd_bytes)
    if len(raw) < 512:
        raise ValueError(f"Unpacked image too small ({len(raw)} bytes)")

    orig_sig_hex = f"{raw[510]:02x}{raw[511]:02x}"
    oem_id = raw[3:11].decode("ascii", errors="replace")
    patched = bytearray(raw)
    sig_patched = False
    if raw[510:512] == b"\x00\x00":
        patched[510] = 0x55
        patched[511] = 0xAA
        sig_patched = True

    out_bytes = bytes(patched)
    dst_img.parent.mkdir(parents=True, exist_ok=True)
    dst_img.write_bytes(out_bytes)

    return {
        "source_spec": spec_str,
        "ephemeral_raw_path": str(dst_img),
        "oem_id": oem_id,
        "pc_profile": meta["pc_profile"],
        "pc_bios_bootable": meta["pc_bios_bootable"],
        "orig_boot_sig_hex": orig_sig_hex,
        "patched_boot_sig_hex": f"{out_bytes[510]:02x}{out_bytes[511]:02x}",
        "boot_sig_patched": sig_patched,
        "orig_raw_sha256": meta["raw_sha256"],
        "ephemeral_sha256": hashlib.sha256(out_bytes).hexdigest(),
    }


def load_flex386_sym_table(
    zip_path: pathlib.Path,
    member: str,
) -> dict[str, Any]:
    """Read-only parser for DRI `FLEX386.SYM` (`0000 LABELS` / `0000 VARIABLES` tables)."""
    if not zip_path.is_file():
        return {"loaded": False, "error": f"ZIP not found: {zip_path}", "symbol_count": 0, "by_name": {}, "by_addr": {}}
    with zipfile.ZipFile(zip_path, "r") as zf:
        text = zf.read(member).decode("ascii", errors="replace")

    section = "UNKNOWN"
    by_name: dict[str, dict[str, Any]] = {}
    by_addr: dict[int, list[str]] = {}
    total_entries = 0

    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("0000 LABELS"):
            section = "LABELS"
            continue
        if s.startswith("0000 VARIABLES"):
            section = "VARIABLES"
            continue
        for m in _SYM_PAIR_RE.finditer(s):
            addr = int(m.group(1), 16)
            sym = m.group(2)
            if sym in ("CODE", "DATA", "LABELS", "VARIABLES"):
                continue
            total_entries += 1
            by_name[sym.upper()] = {"name": sym, "addr_hex": f"0x{addr:04x}", "addr": addr, "section": section}
            by_addr.setdefault(addr, []).append(sym)

    return {
        "loaded": True,
        "source": f"{zip_path.name}::{member}",
        "symbol_count": total_entries,
        "unique_names": len(by_name),
        "by_name": by_name,
        "by_addr": by_addr,
    }


def reconcile_com0_output_with_sym(
    com0_text: str,
    sym_table: Mapping[str, Any],
) -> dict[str, Any]:
    """Reconcile hex offsets and symbol mentions observed in COM0 output against `FLEX386.SYM`."""
    by_name = sym_table.get("by_name") or {}
    by_addr = sym_table.get("by_addr") or {}

    matched_addresses: list[dict[str, Any]] = []
    seen_addrs: set[int] = set()
    for m in _HEX4_RE.finditer(com0_text):
        val = int(m.group(1), 16)
        if val in by_addr and val not in seen_addrs:
            seen_addrs.add(val)
            matched_addresses.append({"addr_hex": f"0x{val:04x}", "symbols": list(by_addr[val][:6])})

    key_symbols = {}
    for k in ("SYSPD", "CURASR", "SASID_DR0", "SASID_DR6", "SASID_DR7", "GOTOV86", "EXGATE", "MRANGE_V86", "SYSPT", "LOADCR3"):
        if k in by_name:
            key_symbols[k] = by_name[k]["addr_hex"]

    return {
        "sym_source": sym_table.get("source"),
        "sym_total_count": int(sym_table.get("symbol_count", 0)),
        "key_kernel_symbols": key_symbols,
        "com0_matched_addr_count": len(matched_addresses),
        "com0_matched_addresses": matched_addresses[:24],
    }


def run_flexos_interactive_shell_lab(
    floppy_a: str | pathlib.Path | None = None,
    *,
    variant: str = "flexos386",
    commands: Sequence[str] = ("VER", "DIR"),
    boot_wait_s: float = 5.0,
    post_cmd_wait_s: float = 1.2,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    screendump_png: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Boot ephemeral FlexOS 386/286 on Core-0 VT-x KVM, inject QMP shell commands, capture PNG + receipt."""
    target = str(floppy_a or FLEXOS_DEFAULT_IMAGES.get(variant, FLEXOS_DEFAULT_IMAGES["flexos386"]))
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": FLEXOS_KVM_LAB_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    zips_before = snapshot_flexos_source_zips()
    cfg = RealModeGuestConfig(
        floppy_a=target,
        memory_mb=4,
        pin_core0=pin_core0,
        use_hugepages=True,
        allow_tcg=allow_tcg,
        boot_wait_s=boot_wait_s,
        floppy_readonly=False,  # ephemeral /tmp copy + QEMU -snapshot
    )
    guest = RealModeKvmGuest(cfg)
    start_info = guest.start()
    transcript: list[dict[str, Any]] = []
    png_info: dict[str, Any] | None = None
    ppm_info: dict[str, Any] | None = None

    try:
        cpu_boot = guest.inspect_cpu_mode()
        scr_boot = guest.read_vga_text_screen()
        transcript.append({"stage": "post_boot", "vga_text": scr_boot["text"], "non_empty_lines": scr_boot["non_empty_lines"]})

        # If FlexOS prompts for date/time or press-enter on boot, send a gentle newline first
        boot_low = scr_boot["text"].lower()
        if "enter new date" in boot_low or "enter new time" in boot_low or "press return" in boot_low:
            guest.send_text("\n", execute_authorized=True, hold_ms=30, inter_key_s=0.06)
            time.sleep(0.8)
            guest.send_text("\n", execute_authorized=True, hold_ms=30, inter_key_s=0.06)
            time.sleep(0.8)

        for cmd in commands:
            clean_cmd = str(cmd).strip()
            send_res = guest.send_text(clean_cmd + "\n", execute_authorized=True, hold_ms=30, inter_key_s=0.055)
            time.sleep(max(0.4, float(post_cmd_wait_s)))
            scr_now = guest.read_vga_text_screen()
            transcript.append(
                {
                    "stage": f"cmd:{clean_cmd}",
                    "send": send_res,
                    "vga_text": scr_now["text"],
                    "non_empty_lines": scr_now["non_empty_lines"],
                }
            )

        cpu_final = guest.inspect_cpu_mode()
        scr_final = guest.read_vga_text_screen()
        with tempfile.TemporaryDirectory(prefix="gem_flexos_shell_ppm_") as td_ppm:
            ppm_path = pathlib.Path(td_ppm) / "flexos_shell.ppm"
            ppm_info = guest.capture_screendump_ppm(ppm_path)
            if screendump_png is not None and ppm_path.is_file():
                png_info = convert_ppm_to_png(ppm_path, pathlib.Path(screendump_png))
    finally:
        stop_info = guest.stop()

    zips_after = snapshot_flexos_source_zips()
    zips_unchanged = zips_before == zips_after
    boot_unchanged = bool(stop_info["host_boot_proof"]["unchanged"])
    pe_active = bool(cpu_final.get("pe_protected_mode") or cpu_boot.get("pe_protected_mode"))
    pg_active = bool(cpu_final.get("pg_paging_enabled") or cpu_boot.get("pg_paging_enabled"))
    ok = bool(
        start_info.get("started")
        and boot_unchanged
        and zips_unchanged
        and pe_active
        and scr_final["non_empty_lines"] > 0
    )
    report: dict[str, Any] = {
        "contract": FLEXOS_KVM_LAB_CONTRACT,
        "lab": "flexos_interactive_shell",
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": variant,
        "source_image": target,
        "accel": guest.accel_used,
        "memory_mb": cfg.memory_mb,
        "memory_backend": guest.memory_backend_used,
        "pin_core0": pin_core0,
        "protected_mode_verified": pe_active,
        "paging_enabled_verified": pg_active,
        "cpu_mode_boot": cpu_boot,
        "cpu_mode_final": cpu_final,
        "commands_injected": list(commands),
        "transcript": transcript,
        "screen_final": scr_final,
        "framebuffer_ppm": ppm_info,
        "screendump_png": png_info,
        "host_boot_proof": stop_info["host_boot_proof"],
        "source_zips_unchanged": zips_unchanged,
        "source_zip_count": len(zips_after),
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report


def _drain_unix_serial(sock: socket.socket, duration_s: float) -> bytes:
    """Read all bytes arriving on a connected UNIX serial socket for up to `duration_s`."""
    out = bytearray()
    deadline = time.monotonic() + max(0.05, float(duration_s))
    while time.monotonic() < deadline:
        rem = max(0.01, deadline - time.monotonic())
        r, _, _ = select.select([sock], [], [], min(0.15, rem))
        if not r:
            continue
        try:
            chunk = sock.recv(4096)
            if not chunk:
                break
            out.extend(chunk)
        except BlockingIOError:
            continue
        except OSError:
            break
    return bytes(out)


def _send_qmp_text(qmp: QmpClient, text: str, *, hold_ms: int = 30, inter_key_s: float = 0.05) -> None:
    for combo in text_to_qmp_key_sequences(text):
        keys_arg = [{"type": "qcode", "data": k} for k in combo]
        qmp.execute("send-key", {"keys": keys_arg, "hold-time": int(hold_ms)})
        if inter_key_s > 0:
            time.sleep(inter_key_s)


def run_flexos_sasid_serial_lab(
    floppy_a: str | pathlib.Path | None = None,
    *,
    variant: str = "386sbk5",
    serial_probes: Sequence[str] = ("?", "x", "h.SYSPD"),
    boot_wait_s: float = 6.5,
    probe_wait_s: float = 1.0,
    allow_tcg: bool = False,
    pin_core0: bool = True,
    screendump_png: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Boot ephemeral DRI 5.0 `386SBK5.IMD` (or `386DBG.IMD`) on Core-0 VT-x KVM with live COM0 serial.

    Strictly verifies bytes `510..511 == 0x0000` on unpacked disk before stamping `0x55AA`
    only in volatile `/tmp`. Captures exact measured COM0 bytes + VGA text + PNG screendump
    and reconciles output against read-only `FLEX386.SYM`. Never fabricates COM0 output.
    """
    target = str(floppy_a or FLEXOS_DEBUG_IMAGES.get(variant, FLEXOS_DEBUG_IMAGES["386sbk5"]))
    host = probe_realmode_kvm_host()
    if not allow_tcg and not host["realmode_kvm_ready"]:
        return {
            "contract": FLEXOS_KVM_LAB_CONTRACT,
            "ok": False,
            "variant": variant,
            "error": "Intel VT-x KVM not ready on this host",
            "host": host,
            "constitutional": constitutional_metadata(),
        }

    boot_before = snapshot_host_boot()
    zips_before = snapshot_flexos_source_zips()

    sym_spec = FLEXOS_SYM_MEMBERS.get(variant, FLEXOS_SYM_MEMBERS["386sbk5"])
    sym_table = load_flex386_sym_table(sym_spec[0], sym_spec[1])

    qemu_bin = shutil.which("qemu-system-i386") or "qemu-system-i386"
    taskset_bin = shutil.which("taskset")

    com0_all = bytearray()
    probe_transcript: list[dict[str, Any]] = []
    vga_stages: list[dict[str, Any]] = []
    cpu_mode: dict[str, Any] = {}
    ppm_info: dict[str, Any] | None = None
    png_info: dict[str, Any] | None = None
    disk_meta: dict[str, Any] = {}
    accel_used = "tcg" if allow_tcg else "kvm"
    started = False
    com0_connected = False

    with tempfile.TemporaryDirectory(prefix="gem_flexos_sasid_com0_") as td:
        eph_dir = pathlib.Path(td)
        img_path = eph_dir / "floppy_a.img"
        qmp_sock = eph_dir / "qmp.sock"
        com0_sock_path = eph_dir / "com0.sock"

        disk_meta = prepare_ephemeral_dri50_debug_floppy(target, img_path)

        cmd: list[str] = []
        if pin_core0 and taskset_bin:
            cmd.extend([taskset_bin, "-c", "0"])
        cmd.extend([qemu_bin, "-machine", "pc", "-mem-prealloc"])
        if allow_tcg:
            cmd.extend(["-accel", "tcg"])
        else:
            cmd.append("-enable-kvm")
        cmd.extend(
            [
                "-m", "4M",
                "-smp", "1",
                "-boot", "order=a",
                "-drive", f"format=raw,file={img_path},if=floppy,index=0,readonly=off",
                "-vga", "std",
                "-display", "none",
                "-nic", "none",
                "-no-reboot",
                "-snapshot",
                "-serial", f"unix:{com0_sock_path},server=on,wait=off",
                "-qmp", f"unix:{qmp_sock},server=on,wait=off",
            ]
        )
        validate_realmode_qemu_cmd(cmd, eph_dir, allow_tcg=allow_tcg)

        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        qmp = QmpClient(qmp_sock, timeout_s=6.0)
        com0_cli: socket.socket | None = None
        try:
            qmp.connect(wait_s=6.0)
            started = True

            # Connect COM0 UNIX serial client immediately so early boot bytes are captured
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if com0_sock_path.exists():
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    try:
                        s.connect(str(com0_sock_path))
                        s.setblocking(False)
                        com0_cli = s
                        com0_connected = True
                        break
                    except OSError:
                        s.close()
                time.sleep(0.05)

            # Wait for DOS + AUTOEXEC.BAT + LD386 -> SASID386 boot, polling COM0 and handling date/time prompt if present
            elapsed = 0.0
            sent_date_enter = 0
            while elapsed < boot_wait_s:
                step = min(1.0, boot_wait_s - elapsed)
                if com0_cli is not None:
                    chunk = _drain_unix_serial(com0_cli, step)
                    if chunk:
                        com0_all.extend(chunk)
                else:
                    time.sleep(step)
                elapsed += step

                vga_raw = qmp.hmp("xp /2000hx 0xb8000")
                vga_lines = decode_vga_text_words(vga_raw)
                vga_txt = "\n".join(ln for ln in vga_lines if ln.strip())
                low_vga = vga_txt.lower()
                if sent_date_enter < 2 and (
                    "enter new date" in low_vga
                    or "enter new time" in low_vga
                    or "current date" in low_vga
                    or "current time" in low_vga
                ):
                    _send_qmp_text(qmp, "\n")
                    sent_date_enter += 1

                # Stop waiting early if SASID386 prompt or banner has arrived on COM0
                if b"#" in com0_all or b"SASID" in com0_all.upper() or b"SID" in com0_all.upper():
                    break

            vga_raw = qmp.hmp("xp /2000hx 0xb8000")
            vga_lines = decode_vga_text_words(vga_raw)
            vga_boot_txt = "\n".join(ln for ln in vga_lines if ln.strip())
            vga_stages.append({"stage": "post_boot", "vga_text": vga_boot_txt, "com0_bytes_so_far": len(com0_all)})

            # If DOS landed at A> without running AUTOEXEC/LD386, invoke ld386 cleanly on VGA
            if len(com0_all) == 0 and ("a>" in vga_boot_txt.lower() or "a:\\>" in vga_boot_txt.lower()):
                _send_qmp_text(qmp, "ld386\n")
                if com0_cli is not None:
                    chunk = _drain_unix_serial(com0_cli, 3.0)
                    if chunk:
                        com0_all.extend(chunk)
                vga_raw2 = qmp.hmp("xp /2000hx 0xb8000")
                vga_lines2 = decode_vga_text_words(vga_raw2)
                vga_stages.append(
                    {
                        "stage": "after_ld386",
                        "vga_text": "\n".join(ln for ln in vga_lines2 if ln.strip()),
                        "com0_bytes_so_far": len(com0_all),
                    }
                )

            # Send read-only SASID386 COM0 probes when COM0 socket is connected
            if com0_cli is not None:
                for pcmd in serial_probes:
                    wire = (str(pcmd) + "\r").encode("ascii", errors="replace")
                    try:
                        com0_cli.sendall(wire)
                    except OSError as exc:
                        probe_transcript.append({"probe": pcmd, "sent": False, "error": str(exc), "reply_text": ""})
                        continue
                    reply = _drain_unix_serial(com0_cli, probe_wait_s)
                    com0_all.extend(reply)
                    probe_transcript.append(
                        {
                            "probe": pcmd,
                            "sent": True,
                            "reply_bytes": len(reply),
                            "reply_hex": reply[:128].hex(),
                            "reply_text": reply.decode("ascii", errors="replace"),
                        }
                    )

            cpu_mode = parse_cpu_mode_from_registers(qmp.hmp("info registers"))
            cpu_mode["accel"] = accel_used
            vga_final_lines = decode_vga_text_words(qmp.hmp("xp /2000hx 0xb8000"))
            vga_final_non_empty = [ln for ln in vga_final_lines if ln.strip()]
            vga_final = {
                "non_empty_lines": len(vga_final_non_empty),
                "lines": vga_final_lines,
                "text": "\n".join(vga_final_non_empty),
            }

            ppm_path = eph_dir / "sasid386_fb.ppm"
            qmp.execute("screendump", {"filename": str(ppm_path)})
            ppm_info = inspect_ppm_framebuffer(ppm_path)
            if screendump_png is not None and ppm_path.is_file():
                png_info = convert_ppm_to_png(ppm_path, pathlib.Path(screendump_png))
        finally:
            if com0_cli is not None:
                try:
                    com0_cli.close()
                except OSError:
                    pass
            try:
                qmp.execute("quit")
            except Exception:
                pass
            qmp.close()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)

    boot_after = snapshot_host_boot()
    boot_proof = verify_host_boot_unchanged(boot_before, boot_after)
    zips_after = snapshot_flexos_source_zips()
    zips_unchanged = zips_before == zips_after

    com0_bytes = bytes(com0_all)
    com0_text = com0_bytes.decode("ascii", errors="replace")
    sym_reconcile = reconcile_com0_output_with_sym(com0_text, sym_table)

    ok = bool(
        started
        and com0_connected
        and boot_proof["unchanged"]
        and zips_unchanged
        and disk_meta.get("orig_boot_sig_hex") == "0000"
        and disk_meta.get("boot_sig_patched") is True
        and vga_final["non_empty_lines"] > 0
    )

    report: dict[str, Any] = {
        "contract": FLEXOS_KVM_LAB_CONTRACT,
        "lab": "flexos_sasid386_com0_serial",
        "verified_utc": _utc_now_iso(),
        "ok": ok,
        "variant": variant,
        "source_image": target,
        "accel": accel_used,
        "pin_core0": pin_core0,
        "disk_a_ephemeral": disk_meta,
        "com0_connected": com0_connected,
        "com0_total_bytes": len(com0_bytes),
        "com0_sha256": hashlib.sha256(com0_bytes).hexdigest(),
        "com0_transcript_text": com0_text,
        "com0_probe_transcript": probe_transcript,
        "flex386_sym_reconciliation": sym_reconcile,
        "cpu_mode": cpu_mode,
        "vga_stages": vga_stages,
        "screen_final": vga_final,
        "framebuffer_ppm": ppm_info,
        "screendump_png": png_info,
        "host_boot_proof": boot_proof,
        "source_zips_unchanged": zips_unchanged,
        "source_zip_count": len(zips_after),
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report
