#!/usr/bin/env python3
"""Nuclide Research ||| - Reversible BlueZ Bluetooth NAP Bridge & GEM Core-47 Server.

Creates an isolated Linux bridge `bt-pan0` (10.47.47.1/24), registers BlueZ
`org.bluez.NetworkServer1` ("nap", "bt-pan0") so paired Bluetooth devices
(configured via `--peer-mac` or `GEM_BT_PEER_MAC`) can connect via BNEP PAN,
serves DHCP/DNS via an isolated `dnsmasq` bound strictly to `bt-pan0`, NATs
outbound traffic via `wlp0s20f3`, and serves the SHA-384-verified GEM Core-47
bundle read-only at `http://10.47.47.1:8747/`.

Full cleanup runs automatically on SIGINT/SIGTERM or via `--down`.
Constitutional scope: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading
import time
from typing import Any

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from push_core47_commodore64 import verify_local_bundle  # noqa: E402

BRIDGE = "bt-pan0"
BRIDGE_IP = "10.47.47.1"
BRIDGE_CIDR = "10.47.47.1/24"
SUBNET_CIDR = "10.47.47.0/24"
UPLINK_IF = os.environ.get("GEM_BT_UPLINK_IF", "wlp0s20f3")
DEFAULT_PEER_MAC = os.environ.get("GEM_BT_PEER_MAC", "")
DEFAULT_DNS_UPSTREAM = os.environ.get("GEM_BT_DNS_UPSTREAM", "1.1.1.1")
HTTP_PORT = 8747
PID_FILE = pathlib.Path("/tmp/bt_nap_commodore64.pid")
DNSMASQ_PID = pathlib.Path("/tmp/bt_pan0_dnsmasq.pid")
DNSMASQ_LEASES = pathlib.Path("/tmp/bt_pan0_dnsmasq.leases")
LOG_FILE = pathlib.Path("/tmp/bt_nap_commodore64.log")

UFW_RULES: tuple[list[str], ...] = (
    ["allow", "in", "on", BRIDGE, "to", "any", "port", "53", "proto", "udp"],
    ["allow", "in", "on", BRIDGE, "to", "any", "port", "67", "proto", "udp"],
    ["allow", "in", "on", BRIDGE, "from", SUBNET_CIDR, "to", "any", "port", str(HTTP_PORT), "proto", "tcp"],
    ["route", "allow", "in", "on", BRIDGE, "out", "on", UPLINK_IF],
)


def _run(cmd: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def _log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)


def teardown() -> dict[str, Any]:
    """Idempotently remove BlueZ NAP, dnsmasq, NAT MASQUERADE, temporary UFW rules, and bt-pan0."""
    # Stop running daemon if invoked via --down from another process
    if PID_FILE.is_file():
        try:
            pid = int(PID_FILE.read_text(encoding="utf-8").strip())
            if pid != os.getpid():
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.5)
        except Exception:
            pass

    # Unregister BlueZ NAP
    try:
        import dbus  # type: ignore

        bus = dbus.SystemBus()
        srv = dbus.Interface(bus.get_object("org.bluez", "/org/bluez/hci0"), "org.bluez.NetworkServer1")
        srv.Unregister("nap")
    except Exception:
        pass

    # Stop isolated dnsmasq
    if DNSMASQ_PID.is_file():
        try:
            dpid = int(DNSMASQ_PID.read_text(encoding="utf-8").strip())
            os.kill(dpid, signal.SIGTERM)
        except Exception:
            pass
        DNSMASQ_PID.unlink(missing_ok=True)
    _run(["pkill", "-f", f"interface={BRIDGE}"])

    # Remove iptables MASQUERADE rule (idempotent loop)
    for _ in range(4):
        res = _run(["iptables", "-t", "nat", "-D", "POSTROUTING", "-s", SUBNET_CIDR, "-o", UPLINK_IF, "-j", "MASQUERADE"])
        if res.returncode != 0:
            break

    # Remove scoped UFW rules (route rules require `ufw route delete ...`)
    for rule in UFW_RULES:
        if rule and rule[0] == "route":
            _run(["ufw", "--force", "route", "delete", *rule[1:]])
        else:
            _run(["ufw", "--force", "delete", *rule])

    # Remove bridge interface
    _run(["ip", "link", "set", BRIDGE, "down"])
    _run(["ip", "link", "delete", BRIDGE, "type", "bridge"])
    PID_FILE.unlink(missing_ok=True)
    return {"ok": True, "bridge_present": pathlib.Path(f"/sys/class/net/{BRIDGE}").exists()}


def status(peer_mac: str = DEFAULT_PEER_MAC) -> dict[str, Any]:
    """Inspect live bt-pan0 bridge, attached bnep* peers, DHCP leases, and NAP UUID."""
    br_exists = pathlib.Path(f"/sys/class/net/{BRIDGE}").exists()
    bnep_ifaces = [p.name for p in sorted(pathlib.Path("/sys/class/net").glob("bnep*"))]
    leases = DNSMASQ_LEASES.read_text(encoding="utf-8").strip().splitlines() if DNSMASQ_LEASES.is_file() else []
    bt_show = _run(["bluetoothctl", "show"]).stdout
    nap_advertised = "00001116-0000-1000-8000-00805f9b34fb" in bt_show.lower()
    c64_connected = False
    if peer_mac:
        bt_dev = _run(["bluetoothctl", "info", peer_mac]).stdout
        c64_connected = "Connected: yes" in bt_dev
    return {
        "bridge_up": br_exists,
        "bridge_ip": BRIDGE_IP if br_exists else None,
        "nap_uuid_advertised": nap_advertised,
        "commodore64_bt_connected": c64_connected,
        "bnep_interfaces": bnep_ifaces,
        "dhcp_leases": leases,
        "http_url": f"http://{BRIDGE_IP}:{HTTP_PORT}/" if br_exists else None,
    }


def serve_nap(bundle_dir: pathlib.Path, *, timeout_s: int = 600) -> int:
    """Bring up bt-pan0 NAP bridge + dnsmasq + NAT + read-only Core-47 HTTP server."""
    if os.geteuid() != 0:
        raise PermissionError("bt_nap_commodore64.py --serve requires root (run with sudo).")

    # 1. Pre-verify sealed Core-47 bundle integrity
    entries = verify_local_bundle(bundle_dir)
    _log(f"Verified local Core-47 bundle: {len(entries)} SHA-384 entries OK")

    # Clean any stale state first
    teardown()
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

    import dbus  # type: ignore
    from dbus.mainloop.glib import DBusGMainLoop  # type: ignore
    from gi.repository import GLib  # type: ignore

    DBusGMainLoop(set_as_default=True)
    stop_event = threading.Event()
    httpd: http.server.ThreadingHTTPServer | None = None
    dns_proc: subprocess.Popen[bytes] | None = None

    def _on_signal(signum: int, _frame: Any) -> None:
        _log(f"Received signal {signum}; shutting down cleanly...")
        stop_event.set()
        if httpd is not None:
            threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    try:
        # 2. Create bridge bt-pan0 (10.47.47.1/24)
        _run(["ip", "link", "add", BRIDGE, "type", "bridge"], check=True)
        _run(["ip", "addr", "add", BRIDGE_CIDR, "dev", BRIDGE], check=True)
        _run(["ip", "link", "set", BRIDGE, "up"], check=True)
        _run(["sysctl", "-w", "net.ipv4.ip_forward=1"], check=True)
        _log(f"Bridge {BRIDGE} UP at {BRIDGE_CIDR}")

        # 3. Configure scoped UFW rules + MASQUERADE NAT out wlp0s20f3
        for rule in UFW_RULES:
            _run(["ufw", *rule], check=True)
        _run(
            ["iptables", "-t", "nat", "-A", "POSTROUTING", "-s", SUBNET_CIDR, "-o", UPLINK_IF, "-j", "MASQUERADE"],
            check=True,
        )
        _log(f"Scoped UFW + NAT MASQUERADE active ({SUBNET_CIDR} -> {UPLINK_IF})")

        # 4. Launch isolated dnsmasq bound ONLY to bt-pan0
        DNSMASQ_LEASES.write_text("", encoding="utf-8")
        dns_cmd = [
            "/usr/sbin/dnsmasq",
            "--no-daemon",
            "--keep-in-foreground",
            "--conf-file=/dev/null",
            "--bind-interfaces",
            f"--interface={BRIDGE}",
            f"--listen-address={BRIDGE_IP}",
            "--dhcp-range=10.47.47.10,10.47.47.50,255.255.255.0,12h",
            f"--dhcp-option=3,{BRIDGE_IP}",
            f"--dhcp-option=6,{BRIDGE_IP}",
            f"--server={DEFAULT_DNS_UPSTREAM}",
            f"--dhcp-leasefile={DNSMASQ_LEASES}",
            f"--pid-file={DNSMASQ_PID}",
            "--log-dhcp",
        ]
        dns_proc = subprocess.Popen(dns_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _log(f"Isolated dnsmasq running on {BRIDGE} (pid={dns_proc.pid})")

        # 5. Register BlueZ NAP server on /org/bluez/hci0
        bus = dbus.SystemBus()
        adapter_props = dbus.Interface(bus.get_object("org.bluez", "/org/bluez/hci0"), "org.freedesktop.DBus.Properties")
        adapter_props.Set("org.bluez.Adapter1", "Discoverable", dbus.Boolean(True))
        adapter_props.Set("org.bluez.Adapter1", "Pairable", dbus.Boolean(True))
        net_srv = dbus.Interface(bus.get_object("org.bluez", "/org/bluez/hci0"), "org.bluez.NetworkServer1")
        net_srv.Register("nap", BRIDGE)
        _log(f"BlueZ NetworkServer1.Register('nap', '{BRIDGE}') ACTIVE (UUID 0x1116)")

        # Also attempt proactive BlueZ Network1 Connect if Commodore64 exposes NAP
        # (non-fatal; primary flow is Commodore64 connecting to our NAP server)

        # 6. Start read-only Core-47 HTTP server on 10.47.47.1:8747
        class QuietCore47Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                _log(f"HTTP {self.address_string()} - {fmt % args}")

        handler = functools.partial(QuietCore47Handler, directory=str(bundle_dir))
        httpd = http.server.ThreadingHTTPServer((BRIDGE_IP, HTTP_PORT), handler)
        http_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        http_thread.start()
        _log(f"GEM Core-47 HTTP server live at http://{BRIDGE_IP}:{HTTP_PORT}/ (timeout={timeout_s}s)")

        # 7. Monitor live bnep0 & DHCP leases while keeping D-Bus NAP registration alive
        loop = GLib.MainLoop()
        start_t = time.time()
        last_bnep: list[str] = []
        last_leases = ""

        def _tick() -> bool:
            nonlocal last_bnep, last_leases
            if stop_event.is_set() or (time.time() - start_t) >= timeout_s:
                loop.quit()
                return False
            cur_bnep = [p.name for p in sorted(pathlib.Path("/sys/class/net").glob("bnep*"))]
            if cur_bnep != last_bnep:
                _log(f"BNEP interfaces changed: {cur_bnep}")
                last_bnep = cur_bnep
            cur_leases = DNSMASQ_LEASES.read_text(encoding="utf-8").strip() if DNSMASQ_LEASES.is_file() else ""
            if cur_leases != last_leases:
                _log(f"DHCP leases updated:\n{cur_leases}")
                last_leases = cur_leases
            return True

        GLib.timeout_add(1000, _tick)
        loop.run()
    finally:
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass
        if dns_proc is not None and dns_proc.poll() is None:
            dns_proc.terminate()
            try:
                dns_proc.wait(timeout=3)
            except Exception:
                dns_proc.kill()
        teardown()
        _log("Clean teardown complete: bt-pan0, NAT, dnsmasq, and temporary UFW rules removed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Reversible BlueZ Bluetooth NAP bridge + GEM Core-47 server for Commodore64.")
    ap.add_argument("--serve", action="store_true", help="Bring up bt-pan0 NAP bridge + dnsmasq + NAT + Core-47 HTTP server")
    ap.add_argument("--status", action="store_true", help="Inspect live bt-pan0 / bnep0 / DHCP / NAP status")
    ap.add_argument("--down", action="store_true", help="Teardown bt-pan0, dnsmasq, NAT, and temporary UFW rules")
    ap.add_argument("--bundle", default="/tmp/gem_core47_commodore64", help="Sealed Core-47 bundle directory")
    ap.add_argument("--peer-mac", default=DEFAULT_PEER_MAC, help="Optional paired Bluetooth peer MAC address (or GEM_BT_PEER_MAC)")
    ap.add_argument("--timeout", type=int, default=600, help="Auto-teardown timeout seconds (default 600)")
    args = ap.parse_args(argv)

    if args.status:
        print(json.dumps(status(peer_mac=args.peer_mac), indent=2))
        return 0
    if args.down:
        print(json.dumps(teardown(), indent=2))
        return 0
    if args.serve:
        return serve_nap(pathlib.Path(args.bundle), timeout_s=args.timeout)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
