#!/usr/bin/env python3
"""Nuclide Research ||| - Direct USB AFC / HouseArrest Deployer & SHA-384 Verifier for Commodore64.

Uses documented libimobiledevice-1.0.so.6 (usbmuxd + lockdownd + com.apple.afc +
com.apple.mobile.house_arrest) strictly via sanctioned Apple/iOS pairing channels
(zero jailbreak, zero code-signing bypass, zero touch to /dev/sda or /dev/nvme*).

Capabilities:
  --inspect            Read-only probe of connected iPhone (DeviceName, model,
                       chip, iOS version, File-Sharing apps).
  --push --bundle DIR  Verifies local SHA384SUMS.commodore64, uploads bundle over
                       USB to /Downloads/GEM47-Core47/ (and HouseArrest Documents/
                       for UTM SE / a-Shell when installed), and performs full
                       USB read-back SHA-384 verification of every single file.
  --serve-ios          Starts a bounded local HTTP transfer server with terminal
                       QR code so Commodore64 can open the OLED Cockpit in Safari
                       and save it offline into Home Screen / Apple Files.

Constitutional scope: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import argparse
import ctypes
import functools
import hashlib
import http.server
import json
import pathlib
import plistlib
import socket
import sys
import threading
import time
from typing import Any

CONSTITUTIONAL: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

AFC_FOPEN_RDONLY = 1
AFC_FOPEN_WRONLY = 3

TARGET_HOUSE_ARREST_APPS: dict[str, str] = {
    "com.utmapp.UTM-SE": "utm",
    "com.utmapp.UTM": "utm",
    "AsheKube.app.a-Shell": "ashell",
    "AsheKube.app.a-Shell-mini": "ashell",
}


class _LibIMobile:
    """Thin ctypes binding over Ubuntu's libimobiledevice-1.0.so.6 + libplist-2.0.so.4."""

    def __init__(self) -> None:
        self.imob = ctypes.CDLL("libimobiledevice-1.0.so.6")
        self.plist = ctypes.CDLL("libplist-2.0.so.4")
        vp = ctypes.c_void_p
        cp = ctypes.c_char_p
        u32 = ctypes.c_uint32
        u64 = ctypes.c_uint64
        i32 = ctypes.c_int

        self.imob.idevice_get_device_list.argtypes = [ctypes.POINTER(ctypes.POINTER(cp)), ctypes.POINTER(i32)]
        self.imob.idevice_device_list_free.argtypes = [ctypes.POINTER(cp)]
        self.imob.idevice_new.argtypes = [ctypes.POINTER(vp), cp]
        self.imob.idevice_free.argtypes = [vp]

        self.imob.lockdownd_client_new_with_handshake.argtypes = [vp, ctypes.POINTER(vp), cp]
        self.imob.lockdownd_client_free.argtypes = [vp]
        self.imob.lockdownd_get_value.argtypes = [vp, cp, cp, ctypes.POINTER(vp)]
        self.imob.lockdownd_start_service.argtypes = [vp, cp, ctypes.POINTER(vp)]
        self.imob.lockdownd_service_descriptor_free.argtypes = [vp]

        self.imob.instproxy_client_new.argtypes = [vp, vp, ctypes.POINTER(vp)]
        self.imob.instproxy_client_free.argtypes = [vp]
        self.imob.instproxy_client_options_new.restype = vp
        self.imob.instproxy_client_options_add.argtypes = [vp, cp, cp, vp]
        self.imob.instproxy_client_options_free.argtypes = [vp]
        self.imob.instproxy_browse.argtypes = [vp, vp, ctypes.POINTER(vp)]

        self.imob.afc_client_new.argtypes = [vp, vp, ctypes.POINTER(vp)]
        self.imob.afc_client_free.argtypes = [vp]
        self.imob.afc_make_directory.argtypes = [vp, cp]
        self.imob.afc_file_open.argtypes = [vp, cp, i32, ctypes.POINTER(u64)]
        self.imob.afc_file_write.argtypes = [vp, u64, ctypes.c_char_p, u32, ctypes.POINTER(u32)]
        self.imob.afc_file_read.argtypes = [vp, u64, ctypes.c_char_p, u32, ctypes.POINTER(u32)]
        self.imob.afc_file_close.argtypes = [vp, u64]
        self.imob.afc_get_file_info.argtypes = [vp, cp, ctypes.POINTER(ctypes.POINTER(cp))]
        self.imob.afc_dictionary_free.argtypes = [ctypes.POINTER(cp)]

        self.imob.house_arrest_client_new.argtypes = [vp, vp, ctypes.POINTER(vp)]
        self.imob.house_arrest_client_free.argtypes = [vp]
        self.imob.house_arrest_send_command.argtypes = [vp, cp, cp]
        self.imob.house_arrest_get_result.argtypes = [vp, ctypes.POINTER(vp)]
        self.imob.afc_client_new_from_house_arrest_client.argtypes = [vp, ctypes.POINTER(vp)]

        self.plist.plist_to_xml.argtypes = [vp, ctypes.POINTER(cp), ctypes.POINTER(u32)]
        self.plist.plist_free.argtypes = [vp]

    def plist_to_py(self, node: ctypes.c_void_p) -> Any:
        xp = ctypes.c_char_p()
        xl = ctypes.c_uint32(0)
        self.plist.plist_to_xml(node, ctypes.byref(xp), ctypes.byref(xl))
        return plistlib.loads(ctypes.string_at(xp, xl.value))

    def list_udids(self) -> list[str]:
        ptr = ctypes.POINTER(ctypes.c_char_p)()
        cnt = ctypes.c_int(0)
        rc = self.imob.idevice_get_device_list(ctypes.byref(ptr), ctypes.byref(cnt))
        if rc != 0 or cnt.value <= 0:
            return []
        out = [ptr[i].decode("utf-8", "replace") for i in range(cnt.value)]
        self.imob.idevice_device_list_free(ptr)
        return sorted(set(out))

    def inspect_device(self, udid: str) -> dict[str, Any]:
        dev = ctypes.c_void_p()
        if self.imob.idevice_new(ctypes.byref(dev), udid.encode()) != 0:
            return {"ok": False, "udid": udid, "error": "idevice_new failed"}
        try:
            client = ctypes.c_void_p()
            rc = self.imob.lockdownd_client_new_with_handshake(dev, ctypes.byref(client), b"gem47_inspect")
            if rc != 0:
                return {"ok": False, "udid": udid, "error": f"lockdownd handshake rc={rc} (unlock & tap Trust)"}
            try:
                node = ctypes.c_void_p()
                info: dict[str, Any] = {}
                if self.imob.lockdownd_get_value(client, None, None, ctypes.byref(node)) == 0 and node:
                    raw = self.plist_to_py(node)
                    self.plist.plist_free(node)
                    for k in (
                        "DeviceName",
                        "ProductName",
                        "ProductType",
                        "ProductVersion",
                        "BuildVersion",
                        "CPUArchitecture",
                        "HardwareModel",
                        "HardwarePlatform",
                        "ChipID",
                        "DeviceClass",
                        "PasswordProtected",
                        "DeveloperStatus",
                    ):
                        if k in raw:
                            info[k] = raw[k]

                apps: list[dict[str, Any]] = []
                svc = ctypes.c_void_p()
                if self.imob.lockdownd_start_service(client, b"com.apple.mobile.installation_proxy", ctypes.byref(svc)) == 0 and svc:
                    try:
                        ipc = ctypes.c_void_p()
                        if self.imob.instproxy_client_new(dev, svc, ctypes.byref(ipc)) == 0:
                            try:
                                opts = self.imob.instproxy_client_options_new()
                                self.imob.instproxy_client_options_add(opts, b"ApplicationType", b"User", None)
                                anode = ctypes.c_void_p()
                                if self.imob.instproxy_browse(ipc, opts, ctypes.byref(anode)) == 0 and anode:
                                    for a in self.plist_to_py(anode):
                                        apps.append(
                                            {
                                                "bundle_id": a.get("CFBundleIdentifier", ""),
                                                "name": a.get("CFBundleDisplayName") or a.get("CFBundleName") or "",
                                                "file_sharing": bool(a.get("UIFileSharingEnabled", False)),
                                            }
                                        )
                                    self.plist.plist_free(anode)
                                self.imob.instproxy_client_options_free(opts)
                            finally:
                                self.imob.instproxy_client_free(ipc)
                    finally:
                        self.imob.lockdownd_service_descriptor_free(svc)

                return {
                    "ok": True,
                    "udid": udid,
                    "info": info,
                    "user_apps": apps,
                    "file_sharing_apps": [a for a in apps if a["file_sharing"]],
                }
            finally:
                self.imob.lockdownd_client_free(client)
        finally:
            self.imob.idevice_free(dev)

    def _afc_mkdir_p(self, afc: ctypes.c_void_p, remote_dir: str) -> None:
        parts = [p for p in remote_dir.strip("/").split("/") if p]
        cur = ""
        for p in parts:
            cur = f"{cur}/{p}"
            self.imob.afc_make_directory(afc, cur.encode("utf-8"))

    def _afc_write_and_verify(
        self, afc: ctypes.c_void_p, local_path: pathlib.Path, remote_path: str, expected_sha384: str
    ) -> dict[str, Any]:
        parent = remote_path.rsplit("/", 1)[0]
        if parent:
            self._afc_mkdir_p(afc, parent)

        data = local_path.read_bytes()
        handle = ctypes.c_uint64(0)
        rc = self.imob.afc_file_open(afc, remote_path.encode("utf-8"), AFC_FOPEN_WRONLY, ctypes.byref(handle))
        if rc != 0:
            raise RuntimeError(f"afc_file_open write failed ({remote_path}): rc={rc}")
        try:
            offset = 0
            chunk_sz = 65536
            while offset < len(data):
                chunk = data[offset : offset + chunk_sz]
                written = ctypes.c_uint32(0)
                wrc = self.imob.afc_file_write(afc, handle, chunk, len(chunk), ctypes.byref(written))
                if wrc != 0 or written.value == 0:
                    raise RuntimeError(f"afc_file_write failed ({remote_path}): rc={wrc}")
                offset += written.value
        finally:
            self.imob.afc_file_close(afc, handle)

        # Mandatory read-back SHA-384 verification over USB
        rhandle = ctypes.c_uint64(0)
        rc2 = self.imob.afc_file_open(afc, remote_path.encode("utf-8"), AFC_FOPEN_RDONLY, ctypes.byref(rhandle))
        if rc2 != 0:
            raise RuntimeError(f"afc_file_open readback failed ({remote_path}): rc={rc2}")
        h = hashlib.sha384()
        read_total = 0
        try:
            buf = ctypes.create_string_buffer(65536)
            while True:
                got = ctypes.c_uint32(0)
                rrc = self.imob.afc_file_read(afc, rhandle, buf, 65536, ctypes.byref(got))
                if rrc != 0:
                    raise RuntimeError(f"afc_file_read readback failed ({remote_path}): rc={rrc}")
                if got.value == 0:
                    break
                h.update(buf.raw[: got.value])
                read_total += got.value
        finally:
            self.imob.afc_file_close(afc, rhandle)

        got_sha = h.hexdigest()
        if read_total != len(data) or got_sha != expected_sha384:
            raise RuntimeError(
                f"USB read-back SHA-384 mismatch on {remote_path}: "
                f"bytes {read_total}!={len(data)} sha {got_sha[:16]}!={expected_sha384[:16]}"
            )
        return {"remote": remote_path, "bytes": read_total, "sha384": got_sha, "verified": True}


def verify_local_bundle(bundle_dir: pathlib.Path) -> list[tuple[str, pathlib.Path, str]]:
    """Verify SHA384SUMS.commodore64 locally before touching USB."""
    sums_path = bundle_dir / "SHA384SUMS.commodore64"
    if not sums_path.is_file():
        raise FileNotFoundError(f"Missing {sums_path}")
    entries: list[tuple[str, pathlib.Path, str]] = []
    for raw in sums_path.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if not ln:
            continue
        exp, rel = ln.split("  ", 1)
        fp = bundle_dir / rel
        if not fp.is_file():
            raise FileNotFoundError(f"Missing bundle file: {rel}")
        got = hashlib.sha384(fp.read_bytes()).hexdigest()
        if got != exp:
            raise ValueError(f"Local SHA-384 tamper detected on {rel}")
        entries.append((rel, fp, exp))
    entries.append(("SHA384SUMS.commodore64", sums_path, hashlib.sha384(sums_path.read_bytes()).hexdigest()))
    return entries


def push_bundle_to_commodore64(
    bundle_dir: pathlib.Path,
    *,
    expected_name: str = "Commodore64",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Push sealed Core-47 bundle over USB AFC + HouseArrest with full read-back SHA-384 proof."""
    entries = verify_local_bundle(bundle_dir)
    api = _LibIMobile()
    udids = api.list_udids()
    if not udids:
        return {
            "ok": False,
            "error": "No iOS device connected over USB (usbmuxd count=0). Plug in Commodore64 and unlock.",
            "constitutional": CONSTITUTIONAL,
        }

    chosen = None
    inspected: list[dict[str, Any]] = []
    for u in udids:
        det = api.inspect_device(u)
        inspected.append(det)
        if det.get("ok") and det["info"].get("DeviceName", "").lower() == expected_name.lower():
            chosen = det
            break
    if chosen is None:
        return {
            "ok": False,
            "error": f"Expected iOS device named {expected_name!r} not found among connected USB devices.",
            "detected_devices": inspected,
            "constitutional": CONSTITUTIONAL,
        }

    udid = chosen["udid"]
    remote_root = "/Downloads/GEM47-Core47"
    ha_targets = [
        a["bundle_id"]
        for a in chosen.get("file_sharing_apps", [])
        if a["bundle_id"] in TARGET_HOUSE_ARREST_APPS
    ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "device": chosen["info"],
            "udid": udid,
            "remote_afc_root": remote_root,
            "house_arrest_targets": ha_targets,
            "files_to_push": len(entries),
            "total_bytes": sum(fp.stat().st_size for _, fp, _ in entries),
            "constitutional": CONSTITUTIONAL,
        }

    dev = ctypes.c_void_p()
    if api.imob.idevice_new(ctypes.byref(dev), udid.encode()) != 0:
        raise RuntimeError("idevice_new failed during push")

    afc_results: list[dict[str, Any]] = []
    ha_results: dict[str, list[dict[str, Any]]] = {}

    try:
        client = ctypes.c_void_p()
        if api.imob.lockdownd_client_new_with_handshake(dev, ctypes.byref(client), b"gem47_push") != 0:
            raise RuntimeError("lockdownd handshake failed during push")
        try:
            # 1. Push full sealed bundle to /Downloads/GEM47-Core47 via com.apple.afc
            svc = ctypes.c_void_p()
            if api.imob.lockdownd_start_service(client, b"com.apple.afc", ctypes.byref(svc)) != 0:
                raise RuntimeError("com.apple.afc start_service failed")
            try:
                afc = ctypes.c_void_p()
                if api.imob.afc_client_new(dev, svc, ctypes.byref(afc)) != 0:
                    raise RuntimeError("afc_client_new failed")
                try:
                    for rel, fp, sha in entries:
                        res = api._afc_write_and_verify(afc, fp, f"{remote_root}/{rel}", sha)
                        afc_results.append(res)
                finally:
                    api.imob.afc_client_free(afc)
            finally:
                api.imob.lockdownd_service_descriptor_free(svc)

            # 2. Push directly into installed HouseArrest app Documents/ (UTM SE / a-Shell)
            for bid in ha_targets:
                mode = TARGET_HOUSE_ARREST_APPS[bid]
                hsvc = ctypes.c_void_p()
                if api.imob.lockdownd_start_service(client, b"com.apple.mobile.house_arrest", ctypes.byref(hsvc)) != 0:
                    continue
                try:
                    ha = ctypes.c_void_p()
                    if api.imob.house_arrest_client_new(dev, hsvc, ctypes.byref(ha)) != 0:
                        continue
                    try:
                        if api.imob.house_arrest_send_command(ha, b"VendDocuments", bid.encode()) != 0:
                            continue
                        rnode = ctypes.c_void_p()
                        if api.imob.house_arrest_get_result(ha, ctypes.byref(rnode)) != 0 or not rnode:
                            continue
                        rdict = api.plist_to_py(rnode)
                        api.plist.plist_free(rnode)
                        if rdict.get("Status") != "Complete":
                            continue
                        hafc = ctypes.c_void_p()
                        if api.imob.afc_client_new_from_house_arrest_client(ha, ctypes.byref(hafc)) != 0:
                            continue
                        try:
                            pushed_app: list[dict[str, Any]] = []
                            for rel, fp, sha in entries:
                                if mode == "utm" and (
                                    rel.startswith("GEM-Core47.utm/") or rel in ("GEM47-Core47-Commodore64.html", "SHA384SUMS.commodore64")
                                ):
                                    pushed_app.append(api._afc_write_and_verify(hafc, fp, f"/Documents/{rel}", sha))
                                elif mode == "ashell" and (
                                    rel.startswith("core47_c99_kit/") or rel in ("GEM47-Core47-Commodore64.html", "core47_c64.wasm", "SHA384SUMS.commodore64")
                                ):
                                    pushed_app.append(api._afc_write_and_verify(hafc, fp, f"/Documents/GEM47-Core47/{rel}", sha))
                            ha_results[bid] = pushed_app
                        finally:
                            api.imob.afc_client_free(hafc)
                    finally:
                        api.imob.house_arrest_client_free(ha)
                finally:
                    api.imob.lockdownd_service_descriptor_free(hsvc)
        finally:
            api.imob.lockdownd_client_free(client)
    finally:
        api.imob.idevice_free(dev)

    return {
        "ok": True,
        "dry_run": False,
        "device": chosen["info"],
        "udid": udid,
        "remote_afc_root": remote_root,
        "afc_files_verified": len(afc_results),
        "afc_bytes_verified": sum(r["bytes"] for r in afc_results),
        "readback_sha384_verified": all(r["verified"] for r in afc_results) and len(afc_results) == len(entries),
        "house_arrest_pushed": {k: len(v) for k, v in ha_results.items()},
        "constitutional": CONSTITUTIONAL,
    }


def _detect_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.5.1", 80))
        return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def serve_ios_bundle(bundle_dir: pathlib.Path, port: int = 8747, timeout_s: int = 180) -> None:
    """Serve the sealed bundle read-only on the local network for one-tap Safari launch."""
    verify_local_bundle(bundle_dir)
    lan_ip = _detect_lan_ip()
    url = f"http://{lan_ip}:{port}/"
    cockpit_url = f"http://{lan_ip}:{port}/GEM47-Core47-Commodore64.html"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(bundle_dir))
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    print(f"Nuclide Research ||| GEM Core-47 Local iOS Transfer Server")
    print(f"  Landing Hub   : {url}")
    print(f"  Direct Cockpit: {cockpit_url}")
    print(f"  Auto-stop in  : {timeout_s}s (Ctrl-C to exit early)")

    try:
        import qrcode  # type: ignore

        qr = qrcode.QRCode(border=1)
        qr.add_data(cockpit_url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass

    stopper = threading.Timer(timeout_s, httpd.shutdown)
    stopper.daemon = True
    stopper.start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stopper.cancel()
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Direct USB AFC/HouseArrest deployer & SHA-384 verifier for Commodore64.")
    ap.add_argument("--inspect", action="store_true", help="Inspect connected USB iOS devices (read-only)")
    ap.add_argument("--push", action="store_true", help="Push sealed bundle over USB to Commodore64")
    ap.add_argument("--bundle", default="/tmp/gem_core47_commodore64", help="Local sealed bundle directory")
    ap.add_argument("--device-name", default="Commodore64", help="Expected iOS DeviceName guard")
    ap.add_argument("--apply", action="store_true", help="Actually write to Commodore64 over USB (default: dry-run)")
    ap.add_argument("--serve-ios", action="store_true", help="Serve bundle locally for Safari Home-Screen launch")
    ap.add_argument("--port", type=int, default=8747, help="Port for --serve-ios")
    ap.add_argument("--timeout", type=int, default=180, help="Auto-shutdown timeout seconds for --serve-ios")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args(argv)

    if args.serve_ios:
        serve_ios_bundle(pathlib.Path(args.bundle), port=args.port, timeout_s=args.timeout)
        return 0

    if args.inspect:
        api = _LibIMobile()
        udids = api.list_udids()
        res = {
            "connected_count": len(udids),
            "devices": [api.inspect_device(u) for u in udids],
            "constitutional": CONSTITUTIONAL,
        }
        print(json.dumps(res, indent=2))
        return 0 if udids else 1

    if args.push:
        res = push_bundle_to_commodore64(
            pathlib.Path(args.bundle),
            expected_name=args.device_name,
            dry_run=not args.apply,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
