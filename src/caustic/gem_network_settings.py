"""Native Ubuntu-style #2 Network Settings Panel for GEM OS (GTK 3 + NetworkManager).

Matches modern Ubuntu / libadwaita Network Settings layout and behavior:
  - Centered `Network` header
  - Wired section (auto-shown whenever Ethernet/USB NIC hardware is present)
    with toggle switch and Gear Details dialog
  - Bluetooth section (auto-shown for Bluetooth PAN tethering devices resolved
    to friendly names via bluetoothctl) with toggle switch and Gear Details
  - VPN section with right-aligned `+` add button (`Import .ovpn / .conf` via
    NetworkManager), centered `Not set up` placeholder when empty, and
    per-profile toggle switches + Gear Details when configured
  - Proxy section (`preferences-system-network-proxy-symbolic` + `Proxy` +
    live `Off / Manual / Automatic >` state) opening a full native GNOME
    `org.gnome.system.proxy` dialog with 1-click GEM Intercept Proxy preset
    (127.0.0.1:8790)

All `nmcli`, `bluetoothctl`, and `gsettings` calls run asynchronously on
background daemon threads and remain strictly test-guarded under
PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH=1. Zero U+2014 em dashes.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any, Callable

from .gem_settings_adw import (
    make_action_row,
    make_boxed_group,
    make_clamp_bin,
    make_icon_button,
    make_page_header,
    make_section_header,
    make_switch_row,
    make_symbolic_icon,
    populate_boxed_group,
)
from .gem_wifi_settings import split_nmcli_terse


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _run_cmd(argv: list[str], *, timeout: float = 4.0) -> tuple[int, str, str]:
    """Run a standard userspace CLI safely (strictly guarded during tests)."""
    if _in_test_runner():
        return (0, "", "")
    exe = shutil.which(argv[0]) if argv else None
    if not exe:
        return (127, "", f"{argv[0]} not found")
    try:
        proc = subprocess.run(
            [exe, *argv[1:]],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return (int(proc.returncode), (proc.stdout or "").strip(), (proc.stderr or "").strip())
    except subprocess.TimeoutExpired:
        return (124, "", "Command timed out")
    except Exception as exc:
        return (1, "", str(exc))


# ---------------------------------------------------------------------------
# Pure-Python NetworkManager / BlueZ / gsettings parsers (100% unit-testable)
# ---------------------------------------------------------------------------


@dataclass
class WiredDevice:
    device: str
    state: str = "disconnected"
    connection: str = ""
    connected: bool = False
    speed: str = ""


@dataclass
class BluetoothNetDevice:
    mac: str
    name: str
    state: str = "disconnected"
    connection: str = ""
    connected: bool = False


@dataclass
class VpnProfile:
    name: str
    uuid: str
    vpn_type: str = "vpn"
    autoconnect: bool = False
    active: bool = False
    device: str = ""
    service_type: str = ""


def vpn_type_label(vpn_type: str, service_type: str = "") -> str:
    """Return concise human-readable VPN protocol label for Network Settings rows."""
    vt = str(vpn_type or "").strip().lower()
    st = str(service_type or "").strip().lower()
    if vt == "wireguard":
        return "WireGuard"
    if "fortinet" in st or "fortisslvpn" in st or vt == "fortinet":
        return "Fortinet SSL-VPN"
    if "openconnect" in st or "anyconnect" in st or "vpnc" in st or vt in ("openconnect", "cisco", "anyconnect"):
        return "Cisco AnyConnect / ASA"
    return "VPN"


@dataclass
class ProxyConfig:
    mode: str = "none"  # "none" | "manual" | "auto"
    http_host: str = ""
    http_port: int = 8080
    https_host: str = ""
    https_port: int = 0
    ftp_host: str = ""
    ftp_port: int = 0
    socks_host: str = ""
    socks_port: int = 0
    autoconfig_url: str = ""
    ignore_hosts: list[str] = field(default_factory=lambda: ["localhost", "127.0.0.0/8", "::1"])


@dataclass
class NetworkSnapshot:
    wired_devices: list[WiredDevice] = field(default_factory=list)
    bluetooth_devices: list[BluetoothNetDevice] = field(default_factory=list)
    vpn_profiles: list[VpnProfile] = field(default_factory=list)
    proxy: ProxyConfig = field(default_factory=ProxyConfig)
    nmcli_available: bool = True


def proxy_mode_label(mode: str) -> str:
    m = str(mode or "none").strip().lower()
    if m == "manual":
        return "Manual"
    if m == "auto":
        return "Automatic"
    return "Off"


def parse_gsettings_string(raw: str) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    try:
        val = ast.literal_eval(txt)
        if isinstance(val, str):
            return val
    except Exception:
        pass
    return txt.strip("'\"")


def parse_gsettings_int(raw: str, default: int = 0) -> int:
    txt = str(raw or "").strip()
    if not txt:
        return default
    try:
        return max(0, min(65535, int(txt)))
    except ValueError:
        return default


def parse_gsettings_strv(raw: str) -> list[str]:
    txt = str(raw or "").strip()
    if not txt:
        return []
    if txt.startswith("@as "):
        txt = txt[4:].strip()
    try:
        val = ast.literal_eval(txt)
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
    except Exception:
        pass
    return [p.strip().strip("'\"") for p in txt.strip("[]").split(",") if p.strip().strip("'\"")]


def format_gsettings_strv(items: list[str]) -> str:
    clean = [str(x).strip() for x in items if str(x).strip()]
    if not clean:
        return "@as []"
    escaped = ", ".join("'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'" for s in clean)
    return f"[{escaped}]"


def parse_bluetooth_device_names(raw: str) -> dict[str, str]:
    """Parse `bluetoothctl devices` lines (`Device AA:BB:... Friendly Name`)."""
    out: dict[str, str] = {}
    for line in str(raw or "").splitlines():
        s = line.strip()
        if not s.startswith("Device "):
            continue
        parts = s.split(None, 2)
        if len(parts) >= 3:
            mac = parts[1].strip().upper()
            name = parts[2].strip()
            if mac and name:
                out[mac] = name
    return out


def parse_network_devices(
    dev_raw: str,
    bt_names: dict[str, str] | None = None,
) -> tuple[list[WiredDevice], list[BluetoothNetDevice]]:
    """Parse `nmcli -t -f DEVICE,TYPE,STATE,CONNECTION dev status` for Wired & BT PAN."""
    names = bt_names or {}
    wired: list[WiredDevice] = []
    bt_devs: list[BluetoothNetDevice] = []

    for line in str(dev_raw or "").splitlines():
        if not line.strip():
            continue
        parts = split_nmcli_terse(line)
        if len(parts) < 3:
            continue
        dev = parts[0].strip()
        dtype = parts[1].strip().lower()
        state = parts[2].strip().lower()
        conn = parts[3].strip() if len(parts) >= 4 else ""
        if conn == "--":
            conn = ""
        connected = state == "connected" or state.startswith("connected ")

        if dtype == "ethernet":
            wired.append(
                WiredDevice(
                    device=dev,
                    state=state,
                    connection=conn,
                    connected=connected,
                )
            )
        elif dtype == "bt":
            mac_key = dev.upper()
            friendly = names.get(mac_key) or conn or dev
            bt_devs.append(
                BluetoothNetDevice(
                    mac=dev,
                    name=friendly,
                    state=state,
                    connection=conn,
                    connected=connected,
                )
            )

    wired.sort(key=lambda w: (0 if w.connected else 1, w.device.lower()))
    bt_devs.sort(key=lambda b: (0 if b.connected else 1, b.name.lower()))
    return wired, bt_devs


def parse_vpn_connections(con_raw: str) -> list[VpnProfile]:
    """Parse `nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,DEVICE con show` for VPN / WireGuard."""
    out: list[VpnProfile] = []
    for line in str(con_raw or "").splitlines():
        if not line.strip():
            continue
        parts = split_nmcli_terse(line)
        if len(parts) < 4:
            continue
        name = parts[0].strip()
        uuid = parts[1].strip()
        ctype = parts[2].strip().lower()
        auto = parts[3].strip().lower() in ("yes", "true", "1")
        dev = parts[4].strip() if len(parts) >= 5 else ""
        if dev == "--":
            dev = ""
        if ctype not in ("vpn", "wireguard") or not name:
            continue
        out.append(
            VpnProfile(
                name=name,
                uuid=uuid,
                vpn_type=ctype,
                autoconnect=auto,
                active=bool(dev),
                device=dev,
            )
        )
    out.sort(key=lambda p: (0 if p.active else 1, p.name.lower()))
    return out


def parse_network_device_details(dev_raw: str, con_raw: str = "") -> dict[str, Any]:
    """Parse `nmcli -t dev show <dev>` + `nmcli -t con show <con>` into clean key-values."""
    det: dict[str, Any] = {
        "device": "",
        "connection": "",
        "state": "",
        "hwaddr": "",
        "speed": "",
        "ipv4": "",
        "gateway4": "",
        "dns4": [],
        "ipv6": [],
        "autoconnect": True,
    }
    for line in str(dev_raw or "").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if not v or v == "--":
            continue
        if k == "GENERAL.DEVICE":
            det["device"] = v
        elif k == "GENERAL.CONNECTION":
            det["connection"] = v
        elif k == "GENERAL.STATE":
            det["state"] = v
        elif k == "GENERAL.HWADDR":
            det["hwaddr"] = v
        elif k == "WIRED-PROPERTIES.CARRIER" and not det["speed"]:
            det["speed"] = "Carrier On" if v.lower() == "on" else "Cable Unplugged"
        elif k == "GENERAL.MTU" and not det["speed"]:
            det["speed"] = f"MTU {v}"
        elif k.startswith("IP4.ADDRESS") and not det["ipv4"]:
            det["ipv4"] = v.split("/", 1)[0]
        elif k == "IP4.GATEWAY" and not det["gateway4"]:
            det["gateway4"] = v
        elif k.startswith("IP4.DNS"):
            if v not in det["dns4"]:
                det["dns4"].append(v)
        elif k.startswith("IP6.ADDRESS"):
            ip6 = v.split("/", 1)[0]
            if ip6 and not ip6.startswith("fe80:") and ip6 not in det["ipv6"]:
                det["ipv6"].append(ip6)

    for line in str(con_raw or "").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        if k.strip() == "connection.autoconnect":
            det["autoconnect"] = v.strip().lower() in ("yes", "true", "1")
    return det


def detect_vpn_import_type(file_path: str) -> str:
    """Infer NetworkManager VPN import type from file extension."""
    suf = Path(str(file_path or "")).suffix.lower()
    if suf in (".conf", ".wg"):
        return "wireguard"
    return "openvpn"


# ---------------------------------------------------------------------------
# Live NetworkManager / BlueZ / gsettings probes & controls (test-guarded)
# ---------------------------------------------------------------------------


def probe_proxy_config() -> ProxyConfig:
    """Read standard GNOME proxy settings (`org.gnome.system.proxy`)."""
    if _in_test_runner() or not shutil.which("gsettings"):
        return ProxyConfig()

    def _get(schema: str, key: str) -> str:
        rc, out, _ = _run_cmd(["gsettings", "get", schema, key], timeout=1.5)
        return out if rc == 0 else ""

    mode = parse_gsettings_string(_get("org.gnome.system.proxy", "mode")).lower()
    if mode not in ("none", "manual", "auto"):
        mode = "none"
    return ProxyConfig(
        mode=mode,
        http_host=parse_gsettings_string(_get("org.gnome.system.proxy.http", "host")),
        http_port=parse_gsettings_int(_get("org.gnome.system.proxy.http", "port"), 8080),
        https_host=parse_gsettings_string(_get("org.gnome.system.proxy.https", "host")),
        https_port=parse_gsettings_int(_get("org.gnome.system.proxy.https", "port"), 0),
        ftp_host=parse_gsettings_string(_get("org.gnome.system.proxy.ftp", "host")),
        ftp_port=parse_gsettings_int(_get("org.gnome.system.proxy.ftp", "port"), 0),
        socks_host=parse_gsettings_string(_get("org.gnome.system.proxy.socks", "host")),
        socks_port=parse_gsettings_int(_get("org.gnome.system.proxy.socks", "port"), 0),
        autoconfig_url=parse_gsettings_string(_get("org.gnome.system.proxy", "autoconfig-url")),
        ignore_hosts=parse_gsettings_strv(_get("org.gnome.system.proxy", "ignore-hosts"))
        or ["localhost", "127.0.0.0/8", "::1"],
    )


def apply_proxy_config(cfg: ProxyConfig) -> tuple[bool, str]:
    """Apply GNOME desktop proxy settings via standard userspace `gsettings`."""
    if _in_test_runner():
        return (True, "Proxy updated (test guarded).")
    if not shutil.which("gsettings"):
        return (False, "gsettings is not available on this host.")

    mode = cfg.mode if cfg.mode in ("none", "manual", "auto") else "none"
    cmds: list[list[str]] = [
        ["gsettings", "set", "org.gnome.system.proxy", "mode", mode],
        ["gsettings", "set", "org.gnome.system.proxy", "autoconfig-url", str(cfg.autoconfig_url or "").strip()],
        ["gsettings", "set", "org.gnome.system.proxy", "ignore-hosts", format_gsettings_strv(cfg.ignore_hosts)],
        ["gsettings", "set", "org.gnome.system.proxy.http", "host", str(cfg.http_host or "").strip()],
        ["gsettings", "set", "org.gnome.system.proxy.http", "port", str(max(0, min(65535, int(cfg.http_port))))],
        ["gsettings", "set", "org.gnome.system.proxy.https", "host", str(cfg.https_host or "").strip()],
        ["gsettings", "set", "org.gnome.system.proxy.https", "port", str(max(0, min(65535, int(cfg.https_port))))],
        ["gsettings", "set", "org.gnome.system.proxy.ftp", "host", str(cfg.ftp_host or "").strip()],
        ["gsettings", "set", "org.gnome.system.proxy.ftp", "port", str(max(0, min(65535, int(cfg.ftp_port))))],
        ["gsettings", "set", "org.gnome.system.proxy.socks", "host", str(cfg.socks_host or "").strip()],
        ["gsettings", "set", "org.gnome.system.proxy.socks", "port", str(max(0, min(65535, int(cfg.socks_port))))],
    ]
    for cmd in cmds:
        rc, _, err = _run_cmd(cmd, timeout=2.0)
        if rc != 0:
            return (False, err or f"Failed applying {cmd[2]} {cmd[3]}")
    return (True, f"Proxy set to {proxy_mode_label(mode)}.")


def probe_network_snapshot() -> NetworkSnapshot:
    """Gather live Wired, Bluetooth PAN, VPN, and Proxy state asynchronously."""
    if _in_test_runner():
        return NetworkSnapshot(nmcli_available=True)
    nm_ok = bool(shutil.which("nmcli"))
    wired: list[WiredDevice] = []
    bt_devs: list[BluetoothNetDevice] = []
    vpns: list[VpnProfile] = []

    if nm_ok:
        _, dev_out, _ = _run_cmd(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status"], timeout=2.5)
        _, bt_out, _ = _run_cmd(["bluetoothctl", "devices"], timeout=2.0)
        bt_names = parse_bluetooth_device_names(bt_out)
        wired, bt_devs = parse_network_devices(dev_out, bt_names)

        _, con_out, _ = _run_cmd(["nmcli", "-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,DEVICE", "con", "show"], timeout=2.5)
        vpns = parse_vpn_connections(con_out)

    proxy = probe_proxy_config()
    return NetworkSnapshot(
        wired_devices=wired,
        bluetooth_devices=bt_devs,
        vpn_profiles=vpns,
        proxy=proxy,
        nmcli_available=nm_ok,
    )


def probe_interface_details(device: str, connection: str = "") -> dict[str, Any]:
    if _in_test_runner():
        return parse_network_device_details("", "")
    dev_out = ""
    if device:
        _, dev_out, _ = _run_cmd(
            [
                "nmcli",
                "-t",
                "-f",
                "GENERAL.DEVICE,GENERAL.CONNECTION,GENERAL.STATE,GENERAL.HWADDR,GENERAL.MTU,WIRED-PROPERTIES.CARRIER,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP6.ADDRESS",
                "dev",
                "show",
                device,
            ],
            timeout=3.0,
        )
    con_out = ""
    if connection:
        _, con_out, _ = _run_cmd(
            ["nmcli", "-t", "-f", "connection.autoconnect", "con", "show", connection],
            timeout=2.0,
        )
    return parse_network_device_details(dev_out, con_out)


def toggle_device_connection(device: str, connect: bool) -> tuple[bool, str]:
    if not device:
        return (False, "No network device specified.")
    action = "connect" if connect else "disconnect"
    rc, out, err = _run_cmd(["nmcli", "dev", action, device], timeout=18.0)
    return (rc == 0, err or out or f"Device {action}ed.")


def toggle_vpn_connection(uuid: str, activate: bool) -> tuple[bool, str]:
    if not uuid:
        return (False, "No VPN profile specified.")
    action = "up" if activate else "down"
    rc, out, err = _run_cmd(["nmcli", "con", action, "uuid", uuid], timeout=20.0)
    return (rc == 0, err or out or f"VPN {action}.")


def import_vpn_file(file_path: str, vpn_type: str | None = None) -> tuple[bool, str]:
    p = str(file_path or "").strip()
    if not p:
        return (False, "No VPN file selected.")
    vtype = vpn_type or detect_vpn_import_type(p)
    rc, out, err = _run_cmd(["nmcli", "connection", "import", "type", vtype, "file", p], timeout=10.0)
    return (rc == 0, err or out or f"Imported {vtype} VPN profile.")


def build_nmcli_enterprise_vpn_args(
    *,
    name: str,
    gateway: str,
    protocol: str = "anyconnect",
    port: int = 443,
    username: str = "",
    authgroup: str = "",
    servercert: str = "",
) -> tuple[bool, list[str] | str]:
    """Build sanitized `nmcli` arguments for Cisco ASA/AnyConnect or Fortinet SSL-VPN."""
    from .gem_netsec_apps import (
        _sanitize_cert_pin,
        _sanitize_profile_token,
        normalize_vpn_port,
        validate_vpn_gateway,
    )

    clean_name = str(name or "").strip()[:64]
    if not clean_name:
        return (False, "VPN profile name is required.")
    ok_gw, gw_or_err = validate_vpn_gateway(gateway)
    if not ok_gw:
        return (False, gw_or_err)
    proto = str(protocol or "anyconnect").strip().lower()
    if proto not in ("anyconnect", "fortinet"):
        return (False, f"Unsupported OpenConnect VPN protocol: {protocol!r}")
    p = normalize_vpn_port(port, 443)
    endpoint = f"{gw_or_err}:{p}" if p != 443 else gw_or_err

    ok_u, uname = _sanitize_profile_token(username)
    if not ok_u:
        return (False, f"Invalid username: {uname}")
    ok_g, agroup = _sanitize_profile_token(authgroup)
    if not ok_g:
        return (False, f"Invalid auth group / realm: {agroup}")
    ok_c, cert = _sanitize_cert_pin(servercert)
    if not ok_c:
        return (False, cert)

    vpn_kv: list[str] = [
        f"gateway={endpoint}",
        f"protocol={proto}",
        "authtype=password",
    ]
    if uname:
        vpn_kv.append(f"username={uname}")
    if agroup:
        vpn_kv.append(f"authgroup={agroup}")
    if cert:
        vpn_kv.append(f"servercert={cert}")

    argv = [
        "nmcli",
        "connection",
        "add",
        "type",
        "vpn",
        "con-name",
        clean_name,
        "vpn-type",
        "openconnect",
        "autoconnect",
        "no",
        "--",
        "vpn.data",
        ", ".join(vpn_kv),
    ]
    return (True, argv)


def add_enterprise_vpn_profile(
    *,
    name: str,
    gateway: str,
    protocol: str = "anyconnect",
    port: int = 443,
    username: str = "",
    authgroup: str = "",
    servercert: str = "",
) -> tuple[bool, str]:
    """Create a Cisco ASA/AnyConnect or Fortinet SSL-VPN NetworkManager profile (zero saved passwords)."""
    ok, argv_or_err = build_nmcli_enterprise_vpn_args(
        name=name,
        gateway=gateway,
        protocol=protocol,
        port=port,
        username=username,
        authgroup=authgroup,
        servercert=servercert,
    )
    if not ok or not isinstance(argv_or_err, list):
        return (False, str(argv_or_err))

    label = "Fortinet SSL-VPN" if protocol == "fortinet" else "Cisco ASA / AnyConnect"
    if _in_test_runner():
        return (True, f"Created {label} profile {name!r} (test guarded).")
    rc, out, err = _run_cmd(argv_or_err, timeout=10.0)
    if rc != 0:
        hint = " Install plugin with: sudo apt install network-manager-openconnect-gnome"
        return (False, f"{err or out or 'nmcli failed'}.{hint}")
    return (True, out or f"Added {label} profile {name!r} to NetworkManager.")


def delete_network_connection(identifier: str, *, is_uuid: bool = True) -> tuple[bool, str]:
    if not identifier:
        return (False, "No connection specified.")
    argv = ["nmcli", "con", "delete", "uuid", identifier] if is_uuid else ["nmcli", "con", "delete", "id", identifier]
    rc, out, err = _run_cmd(argv, timeout=8.0)
    return (rc == 0, err or out or "Connection removed.")


def set_network_autoconnect(identifier: str, enabled: bool, *, is_uuid: bool = False) -> tuple[bool, str]:
    val = "yes" if enabled else "no"
    argv = (
        ["nmcli", "con", "mod", "uuid", identifier, "connection.autoconnect", val]
        if is_uuid
        else ["nmcli", "con", "mod", "id", identifier, "connection.autoconnect", val]
    )
    rc, out, err = _run_cmd(argv, timeout=5.0)
    return (rc == 0, err or out or f"Auto-connect set to {val}.")


# ---------------------------------------------------------------------------
# Native GTK 3 Ubuntu-Style Network Panel
# ---------------------------------------------------------------------------


class UbuntuNetworkSettingsPanel:
    """Full native Ubuntu-style #2 Network Settings panel (Wired, BT PAN, VPN, Proxy)."""

    def __init__(self, *, pin_button: Any | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._destroyed = False
        self._suppress_switches = False
        self._busy_probe = False
        self._snapshot = NetworkSnapshot()

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.connect("destroy", self._on_destroy)

        self._hdr, self._title_lbl, _ = make_page_header(
            "Network",
            "",
            pin_button=pin_button,
        )
        self.widget.pack_start(self._hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.set_margin_top(6)
        content.set_margin_bottom(28)

        # Inline status banner (hidden when idle)
        self._banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._banner.set_margin_bottom(10)
        self._banner.get_style_context().add_class("gem-adw-status-banner")
        self._banner_lbl = Gtk.Label(label="", xalign=0)
        self._banner_lbl.set_line_wrap(True)
        self._banner_dismiss = make_icon_button(
            "window-close-symbolic",
            tooltip="Dismiss",
            on_click=self._clear_banner,
            size=13,
        )
        self._banner.pack_start(self._banner_lbl, True, True, 0)
        self._banner.pack_end(self._banner_dismiss, False, False, 0)
        self._banner.set_no_show_all(True)
        self._banner.hide()
        content.pack_start(self._banner, False, False, 0)

        # Section 1: Wired (auto-hidden when no Ethernet adapter present, matching Ubuntu)
        self._wired_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._wired_hdr = make_section_header("Wired")
        self._wired_hdr.set_margin_top(4)
        self._wired_group = make_boxed_group(())
        self._wired_section.pack_start(self._wired_hdr, False, False, 0)
        self._wired_section.pack_start(self._wired_group, False, False, 0)
        self._wired_section.set_no_show_all(True)
        self._wired_section.hide()
        content.pack_start(self._wired_section, False, False, 0)

        # Section 2: Bluetooth (PAN tethering devices, matching Ubuntu screenshot 2)
        self._bt_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._bt_hdr = make_section_header("Bluetooth")
        self._bt_hdr.set_margin_top(4)
        self._bt_group = make_boxed_group(())
        self._bt_section.pack_start(self._bt_hdr, False, False, 0)
        self._bt_section.pack_start(self._bt_group, False, False, 0)
        self._bt_section.set_no_show_all(True)
        self._bt_section.hide()
        content.pack_start(self._bt_section, False, False, 0)

        # Section 3: VPN (+ button on right of heading, "Not set up" when empty)
        self._vpn_add_btn = make_icon_button(
            "list-add-symbolic",
            tooltip="Add VPN",
            on_click=self._open_add_vpn_dialog,
            size=16,
            accessible_name="gem-network:add-vpn",
        )
        self._vpn_hdr = make_section_header("VPN", end_widgets=(self._vpn_add_btn,))
        self._vpn_group = make_boxed_group(())
        content.pack_start(self._vpn_hdr, False, False, 0)
        content.pack_start(self._vpn_group, False, False, 0)

        # Section 4: Proxy (icon + Proxy + live Off/Manual/Automatic + chevron)
        self._proxy_hdr = make_section_header("Proxy")
        self._proxy_val_lbl = Gtk.Label(label="Off", xalign=1)
        self._proxy_val_lbl.get_style_context().add_class("gem-adw-row-val")
        proxy_ico = make_symbolic_icon("preferences-system-network-proxy-symbolic", size=17)
        self._proxy_row = make_action_row(
            "Proxy",
            "",
            prefix=proxy_ico,
            suffix=self._proxy_val_lbl,
            show_chevron=True,
            on_click=self._open_proxy_dialog,
            tooltip="Configure system HTTP, HTTPS, FTP, SOCKS, or Automatic (PAC) proxy",
        )
        self._proxy_group = make_boxed_group((self._proxy_row,))
        content.pack_start(self._proxy_hdr, False, False, 0)
        content.pack_start(self._proxy_group, False, False, 0)

        sw.add(make_clamp_bin(content, max_width=600, margin_h=24))
        self.widget.pack_start(sw, True, True, 0)

        self._render_snapshot(self._snapshot)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _parent_window(self) -> Any | None:
        top = self.widget.get_toplevel()
        return top if isinstance(top, self._Gtk.Window) else None

    def _set_banner(self, message: str, *, is_error: bool = False) -> None:
        txt = str(message or "").strip()
        if not txt:
            self._banner.hide()
            return
        self._banner_lbl.set_text(txt)
        sc = self._banner.get_style_context()
        sc.add_class("gem-adw-status-err") if is_error else sc.remove_class("gem-adw-status-err")
        self._banner.set_no_show_all(False)
        self._banner.show_all()

    def _clear_banner(self) -> None:
        self._set_banner("", is_error=False)

    def _run_async(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        if _in_test_runner():
            res = fn()
            if not self._destroyed:
                on_done(res)
            return

        def _worker() -> None:
            try:
                res = fn()
            except Exception as exc:
                res = exc

            def _finish() -> bool:
                if not self._destroyed:
                    on_done(res)
                return False

            self._GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True, name="gem-network-worker").start()

    # ---- Public sync / test injection ----

    def refresh(self) -> None:
        if self._busy_probe:
            return
        self._busy_probe = True

        def _done(res: Any) -> None:
            self._busy_probe = False
            if isinstance(res, NetworkSnapshot):
                self._snapshot = res
                self._render_snapshot(res)
            elif isinstance(res, Exception):
                self._set_banner(f"Network probe error: {res}", is_error=True)

        self._run_async(probe_network_snapshot, _done)

    def apply_snapshot_for_test(self, snapshot: NetworkSnapshot) -> None:
        """Inject a deterministic NetworkSnapshot directly for unit/UI testing."""
        self._snapshot = snapshot
        self._render_snapshot(snapshot)

    # ---- Rendering ----

    def _render_snapshot(self, snap: NetworkSnapshot) -> None:
        Gtk = self._Gtk
        self._suppress_switches = True
        try:
            # 1. Wired section
            if snap.wired_devices:
                w_rows = []
                for wd in snap.wired_devices:
                    sub = "Connected" if wd.connected else ("Cable unplugged" if "unavailable" in wd.state else wd.state.capitalize())
                    title = wd.connection or f"Wired ({wd.device})"
                    ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    ctrl.set_valign(Gtk.Align.CENTER)
                    sw = Gtk.Switch()
                    sw.set_active(bool(wd.connected))
                    sw.set_sensitive("unavailable" not in wd.state)
                    sw.set_valign(Gtk.Align.CENTER)
                    sw.connect(
                        "state-set",
                        lambda _w, st, d=wd: (self._on_wired_toggled(d, bool(st)), False)[1],
                    )
                    gear = make_icon_button(
                        "emblem-system-symbolic",
                        tooltip="Wired Connection Details",
                        on_click=lambda d=wd: self._open_device_details_dialog(title=title, device=d.device, connection=d.connection),
                        size=16,
                    )
                    ctrl.pack_start(sw, False, False, 0)
                    ctrl.pack_start(gear, False, False, 0)
                    w_rows.append(make_action_row(title, sub, suffix=ctrl))
                populate_boxed_group(self._wired_group, w_rows)
                self._wired_section.set_no_show_all(False)
                self._wired_section.show_all()
            else:
                self._wired_section.set_no_show_all(True)
                self._wired_section.hide()

            # 2. Bluetooth PAN section
            if snap.bluetooth_devices:
                b_rows = []
                for bd in snap.bluetooth_devices:
                    sub = "Connected" if bd.connected else ""
                    ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    ctrl.set_valign(Gtk.Align.CENTER)
                    sw = Gtk.Switch()
                    sw.set_active(bool(bd.connected))
                    sw.set_valign(Gtk.Align.CENTER)
                    sw.connect(
                        "state-set",
                        lambda _w, st, b=bd: (self._on_bt_toggled(b, bool(st)), False)[1],
                    )
                    gear = make_icon_button(
                        "emblem-system-symbolic",
                        tooltip=f"{bd.name} Network Details",
                        on_click=lambda b=bd: self._open_device_details_dialog(title=b.name, device=b.mac, connection=b.connection),
                        size=16,
                    )
                    ctrl.pack_start(sw, False, False, 0)
                    ctrl.pack_start(gear, False, False, 0)
                    b_rows.append(make_action_row(bd.name, sub, suffix=ctrl))
                populate_boxed_group(self._bt_group, b_rows)
                self._bt_section.set_no_show_all(False)
                self._bt_section.show_all()
            else:
                self._bt_section.set_no_show_all(True)
                self._bt_section.hide()

            # 3. VPN section
            if snap.vpn_profiles:
                v_rows = []
                for vp in snap.vpn_profiles:
                    tlabel = vpn_type_label(vp.vpn_type, vp.service_type)
                    sub = f"Connected - {tlabel}" if vp.active else tlabel
                    ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    ctrl.set_valign(Gtk.Align.CENTER)
                    sw = Gtk.Switch()
                    sw.set_active(bool(vp.active))
                    sw.set_valign(Gtk.Align.CENTER)
                    sw.connect(
                        "state-set",
                        lambda _w, st, v=vp: (self._on_vpn_toggled(v, bool(st)), False)[1],
                    )
                    gear = make_icon_button(
                        "emblem-system-symbolic",
                        tooltip=f"{vp.name} Settings",
                        on_click=lambda v=vp: self._open_vpn_details_dialog(v),
                        size=16,
                    )
                    ctrl.pack_start(sw, False, False, 0)
                    ctrl.pack_start(gear, False, False, 0)
                    v_rows.append(make_action_row(vp.name, sub, suffix=ctrl))
                populate_boxed_group(self._vpn_group, v_rows)
            else:
                empty_lbl = Gtk.Label(label="Not set up")
                empty_lbl.set_halign(Gtk.Align.CENTER)
                empty_lbl.get_style_context().add_class("gem-adw-row-sub")
                empty_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
                empty_row.get_style_context().add_class("gem-adw-row")
                empty_row.set_center_widget(empty_lbl)
                populate_boxed_group(self._vpn_group, (empty_row,))

            # 4. Proxy value
            self._proxy_val_lbl.set_text(proxy_mode_label(snap.proxy.mode))
        finally:
            self._suppress_switches = False

    # ---- Device & VPN Actions ----

    def _on_wired_toggled(self, wd: WiredDevice, active: bool) -> None:
        if self._suppress_switches:
            return
        self._set_banner(f"{'Connecting' if active else 'Disconnecting'} {wd.device}...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh()

        self._run_async(lambda: toggle_device_connection(wd.device, active), _done)

    def _on_bt_toggled(self, bd: BluetoothNetDevice, active: bool) -> None:
        if self._suppress_switches:
            return
        self._set_banner(f"{'Connecting' if active else 'Disconnecting'} Bluetooth network \"{bd.name}\"...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh()

        self._run_async(lambda: toggle_device_connection(bd.mac, active), _done)

    def _on_vpn_toggled(self, vp: VpnProfile, active: bool) -> None:
        if self._suppress_switches:
            return
        self._set_banner(f"{'Connecting' if active else 'Disconnecting'} VPN \"{vp.name}\"...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh()

        self._run_async(lambda: toggle_vpn_connection(vp.uuid, active), _done)

    # ---- Native Ubuntu Modal Dialogs ----

    def _make_dialog(self, title: str, width: int = 460) -> tuple[Any, Any]:
        Gtk = self._Gtk
        dlg = Gtk.Dialog(title=title, transient_for=self._parent_window(), modal=True)
        dlg.set_default_size(width, -1)
        dlg.set_resizable(False)
        area = dlg.get_content_area()
        area.set_border_width(18)
        area.set_spacing(12)
        return dlg, area

    def _open_device_details_dialog(self, *, title: str, device: str, connection: str = "") -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog(title, width=460)
        loading = Gtk.Label(label="Loading interface details...")
        loading.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(loading, False, False, 10)
        dlg.show_all()

        def _done(det: Any) -> None:
            if not dlg.get_visible():
                return
            for ch in list(area.get_children()):
                area.remove(ch)
            d = det if isinstance(det, dict) else {}

            def _kv(label: str, val: str) -> Any:
                vl = Gtk.Label(label=val or "Unavailable", xalign=1)
                vl.set_selectable(True)
                vl.set_ellipsize(3)
                vl.get_style_context().add_class("gem-adw-row-val")
                return make_action_row(label, suffix=vl)

            rows = [
                _kv("Device", d.get("device") or device),
                _kv("State", d.get("state") or "Disconnected"),
                _kv("Hardware Address", d.get("hwaddr") or "Unknown"),
                _kv("IPv4 Address", d.get("ipv4") or "None"),
                _kv("Default Route", d.get("gateway4") or "None"),
                _kv("DNS", ", ".join(d.get("dns4") or []) or "Automatic"),
            ]
            if d.get("ipv6"):
                rows.insert(4, _kv("IPv6 Address", d["ipv6"][0]))
            area.pack_start(make_boxed_group(rows), False, False, 0)

            con_id = d.get("connection") or connection
            if con_id:
                auto_row, _ = make_switch_row(
                    "Connect automatically",
                    active=bool(d.get("autoconnect", True)),
                    on_toggled=lambda st: self._run_async(
                        lambda: set_network_autoconnect(con_id, st, is_uuid=False),
                        lambda _r: self.refresh(),
                    ),
                )
                area.pack_start(make_boxed_group((auto_row,)), False, False, 2)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            if con_id:
                rm_b = Gtk.Button(label="Remove Connection Profile")
                rm_b.get_style_context().add_class("gem-adw-destructive-btn")
                rm_b.connect(
                    "clicked",
                    lambda *_: (
                        dlg.destroy(),
                        self._run_async(
                            lambda: delete_network_connection(con_id, is_uuid=False),
                            lambda _r: self.refresh(),
                        ),
                    ),
                )
                btn_row.pack_start(rm_b, False, False, 0)
            close_b = Gtk.Button(label="Close")
            close_b.get_style_context().add_class("gem-adw-pill-btn")
            close_b.connect("clicked", lambda *_: dlg.destroy())
            btn_row.pack_end(close_b, False, False, 0)
            area.pack_start(btn_row, False, False, 4)
            dlg.show_all()

        self._run_async(lambda: probe_interface_details(device, connection), _done)

    def _open_vpn_details_dialog(self, vp: VpnProfile) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog(vp.name, width=460)
        loading = Gtk.Label(label="Loading VPN details...")
        loading.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(loading, False, False, 10)
        dlg.show_all()

        def _done(det: Any) -> None:
            if not dlg.get_visible():
                return
            for ch in list(area.get_children()):
                area.remove(ch)
            d = det if isinstance(det, dict) else {}

            def _kv(label: str, val: str) -> Any:
                vl = Gtk.Label(label=val or "None", xalign=1)
                vl.set_selectable(True)
                vl.get_style_context().add_class("gem-adw-row-val")
                return make_action_row(label, suffix=vl)

            rows = [
                _kv("Type", vpn_type_label(vp.vpn_type, vp.service_type)),
                _kv("Status", "Connected" if vp.active else "Disconnected"),
                _kv("Interface", vp.device or "Inactive"),
                _kv("IPv4 Address", d.get("ipv4") or "None"),
                _kv("DNS", ", ".join(d.get("dns4") or []) or "Automatic"),
            ]
            area.pack_start(make_boxed_group(rows), False, False, 0)

            auto_row, _ = make_switch_row(
                "Connect automatically",
                active=vp.autoconnect,
                on_toggled=lambda st: self._run_async(
                    lambda: set_network_autoconnect(vp.uuid, st, is_uuid=True),
                    lambda _r: self.refresh(),
                ),
            )
            area.pack_start(make_boxed_group((auto_row,)), False, False, 2)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            del_b = Gtk.Button(label="Remove VPN")
            del_b.get_style_context().add_class("gem-adw-destructive-btn")
            del_b.connect(
                "clicked",
                lambda *_: (
                    dlg.destroy(),
                    self._run_async(
                        lambda: delete_network_connection(vp.uuid, is_uuid=True),
                        lambda _r: self.refresh(),
                    ),
                ),
            )
            close_b = Gtk.Button(label="Close")
            close_b.get_style_context().add_class("gem-adw-pill-btn")
            close_b.connect("clicked", lambda *_: dlg.destroy())
            btn_row.pack_start(del_b, False, False, 0)
            btn_row.pack_end(close_b, False, False, 0)
            area.pack_start(btn_row, False, False, 4)
            dlg.show_all()

        self._run_async(lambda: probe_interface_details(vp.device, vp.name), _done)

    def _open_add_vpn_dialog(self) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog("Add VPN", width=440)
        sub = Gtk.Label(
            label="Import WireGuard/OpenVPN or add a Cisco ASA / Fortinet SSL-VPN profile into NetworkManager.",
            xalign=0,
        )
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(sub, False, False, 0)

        def _pick_and_import(vtype: str) -> None:
            dlg.destroy()
            if _in_test_runner():
                return
            fc = Gtk.FileChooserDialog(
                title=f"Select {vtype.capitalize()} Config File",
                parent=self._parent_window(),
                action=Gtk.FileChooserAction.OPEN,
            )
            fc.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Import", Gtk.ResponseType.OK)
            flt = Gtk.FileFilter()
            if vtype == "wireguard":
                flt.set_name("WireGuard Config (*.conf)")
                flt.add_pattern("*.conf")
            else:
                flt.set_name("OpenVPN Config (*.ovpn)")
                flt.add_pattern("*.ovpn")
            fc.add_filter(flt)
            all_flt = Gtk.FileFilter()
            all_flt.set_name("All Files")
            all_flt.add_pattern("*")
            fc.add_filter(all_flt)
            resp = fc.run()
            fpath = fc.get_filename() if resp == Gtk.ResponseType.OK else ""
            fc.destroy()
            if fpath:
                self._set_banner(f"Importing {Path(fpath).name}...")

                def _done(res: Any) -> None:
                    ok, msg = res if isinstance(res, tuple) else (False, str(res))
                    self._set_banner(msg, is_error=not ok)
                    self.refresh()

                self._run_async(lambda: import_vpn_file(fpath, vtype), _done)

        from .gem_os_settings_panels import open_gnome_settings_panel

        rows = (
            make_action_row(
                "Import WireGuard Profile (.conf)...",
                "Import standard WireGuard tunnel configuration",
                show_chevron=True,
                on_click=lambda: _pick_and_import("wireguard"),
            ),
            make_action_row(
                "Import OpenVPN Profile (.ovpn)...",
                "Import standard OpenVPN client configuration",
                show_chevron=True,
                on_click=lambda: _pick_and_import("openvpn"),
            ),
            make_action_row(
                "Cisco AnyConnect / ASA SSL-VPN...",
                "Add Cisco ASA / Firepower gateway via OpenConnect",
                show_chevron=True,
                on_click=lambda: (dlg.destroy(), self._open_enterprise_vpn_dialog("anyconnect")),
            ),
            make_action_row(
                "Fortinet FortiGate SSL-VPN...",
                "Add FortiGate SSL-VPN gateway via OpenConnect / Fortinet protocol",
                show_chevron=True,
                on_click=lambda: (dlg.destroy(), self._open_enterprise_vpn_dialog("fortinet")),
            ),
            make_action_row(
                "More VPN Plugins (GNOME Network)...",
                "Configure PPTP, L2TP, IPsec, or enterprise VPN plugins",
                show_chevron=True,
                on_click=lambda: (dlg.destroy(), open_gnome_settings_panel("network")),
            ),
        )
        area.pack_start(make_boxed_group(rows), False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.destroy())
        btn_row.pack_start(cancel_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.show_all()

    def _open_enterprise_vpn_dialog(self, protocol: str = "anyconnect") -> None:
        Gtk = self._Gtk
        is_forti = str(protocol or "").strip().lower() == "fortinet"
        title = "Add Fortinet FortiGate SSL-VPN" if is_forti else "Add Cisco AnyConnect / ASA VPN"
        dlg, area = self._make_dialog(title, width=480)

        sub = Gtk.Label(
            label=(
                "Creates a NetworkManager OpenConnect profile and saves non-secret gateway metadata "
                "for GEM NetSec Lab. Passwords are prompted at connect time and never stored on disk."
            ),
            xalign=0,
        )
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(sub, False, False, 0)

        def _field_row(label: str, placeholder: str, default: str = "") -> tuple[Any, Any]:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=label, xalign=0)
            lbl.set_size_request(116, -1)
            lbl.get_style_context().add_class("gem-adw-row-title")
            ent = Gtk.Entry()
            ent.set_placeholder_text(placeholder)
            if default:
                ent.set_text(default)
            r.pack_start(lbl, False, False, 0)
            r.pack_start(ent, True, True, 0)
            return r, ent

        r_name, e_name = _field_row(
            "Profile Name",
            "FortiGate Lab VPN" if is_forti else "Cisco ASA Corp VPN",
            "FortiGate SSL-VPN" if is_forti else "Cisco ASA VPN",
        )
        r_gw, e_gw = _field_row("Gateway Host", "vpn.example.org")
        r_port_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_lbl = Gtk.Label(label="Port", xalign=0)
        p_lbl.set_size_request(116, -1)
        p_lbl.get_style_context().add_class("gem-adw-row-title")
        e_port = Gtk.SpinButton.new_with_range(1, 65535, 1)
        e_port.set_value(10443 if is_forti else 443)
        r_port_box.pack_start(p_lbl, False, False, 0)
        r_port_box.pack_start(e_port, False, False, 0)
        r_user, e_user = _field_row("Username", "Optional login user")
        r_grp, e_grp = _field_row(
            "Realm" if is_forti else "Auth Group",
            "Optional realm" if is_forti else "Optional tunnel group",
        )
        r_cert, e_cert = _field_row("ServerCert Pin", "Optional pin-sha256:...")

        for w in (r_name, r_gw, r_port_box, r_user, r_grp, r_cert):
            area.pack_start(w, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.destroy())
        add_b = Gtk.Button(label="Add VPN")
        add_b.get_style_context().add_class("gem-adw-suggested-btn")

        def _on_submit(*_a: Any) -> None:
            pname = e_name.get_text().strip()
            gw = e_gw.get_text().strip()
            port = int(e_port.get_value())
            uname = e_user.get_text().strip()
            grp = e_grp.get_text().strip()
            cert = e_cert.get_text().strip()
            dlg.destroy()

            def _do_add() -> tuple[bool, str]:
                from .gem_netsec_apps import save_enterprise_vpn_profile

                save_enterprise_vpn_profile(
                    name=pname,
                    vendor="fortinet_ssl" if is_forti else "cisco_anyconnect",
                    gateway=gw,
                    port=port,
                    username=uname,
                    authgroup=grp,
                    servercert=cert,
                )
                return add_enterprise_vpn_profile(
                    name=pname,
                    gateway=gw,
                    protocol="fortinet" if is_forti else "anyconnect",
                    port=port,
                    username=uname,
                    authgroup=grp,
                    servercert=cert,
                )

            def _done(res: Any) -> None:
                ok, msg = res if isinstance(res, tuple) else (False, str(res))
                self._set_banner(msg, is_error=not ok)
                self.refresh()

            self._run_async(_do_add, _done)

        add_b.connect("clicked", _on_submit)
        btn_row.pack_start(cancel_b, False, False, 0)
        btn_row.pack_start(add_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.show_all()

    def _open_proxy_dialog(self) -> None:
        Gtk = self._Gtk
        cfg = self._snapshot.proxy
        dlg, area = self._make_dialog("Proxy", width=500)

        mode_state = {"mode": cfg.mode if cfg.mode in ("none", "manual", "auto") else "none"}
        mode_btns: dict[str, Any] = {}

        seg_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        seg_row.set_homogeneous(True)

        # Manual fields
        manual_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        def _host_port_row(label: str, host: str, port: int) -> tuple[Any, Any, Any]:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=label, xalign=0)
            lbl.set_size_request(104, -1)
            lbl.get_style_context().add_class("gem-adw-row-title")
            he = Gtk.Entry()
            he.set_text(str(host or ""))
            he.set_placeholder_text("Host (e.g. 127.0.0.1)")
            pe = Gtk.SpinButton.new_with_range(0, 65535, 1)
            pe.set_value(max(0, min(65535, int(port))))
            pe.set_size_request(88, -1)
            r.pack_start(lbl, False, False, 0)
            r.pack_start(he, True, True, 0)
            r.pack_end(pe, False, False, 0)
            return r, he, pe

        r_http, e_http_h, e_http_p = _host_port_row("HTTP Proxy", cfg.http_host, cfg.http_port)
        r_https, e_https_h, e_https_p = _host_port_row("HTTPS Proxy", cfg.https_host, cfg.https_port)
        r_ftp, e_ftp_h, e_ftp_p = _host_port_row("FTP Proxy", cfg.ftp_host, cfg.ftp_port)
        r_socks, e_socks_h, e_socks_p = _host_port_row("SOCKS Host", cfg.socks_host, cfg.socks_port)

        ign_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ign_lbl = Gtk.Label(label="Ignore Hosts", xalign=0)
        ign_lbl.set_size_request(104, -1)
        ign_lbl.get_style_context().add_class("gem-adw-row-title")
        e_ign = Gtk.Entry()
        e_ign.set_text(", ".join(cfg.ignore_hosts))
        e_ign.set_placeholder_text("localhost, 127.0.0.0/8, ::1")
        ign_row.pack_start(ign_lbl, False, False, 0)
        ign_row.pack_start(e_ign, True, True, 0)

        gem_preset = Gtk.Button(label="Fill GEM Intercept Proxy (127.0.0.1:8790)")
        gem_preset.set_halign(Gtk.Align.START)
        gem_preset.get_style_context().add_class("gem-adw-pill-btn")

        def _fill_gem(*_a: Any) -> None:
            e_http_h.set_text("127.0.0.1")
            e_http_p.set_value(8790)
            e_https_h.set_text("127.0.0.1")
            e_https_p.set_value(8790)

        gem_preset.connect("clicked", _fill_gem)

        for w in (r_http, r_https, r_ftp, r_socks, ign_row, gem_preset):
            manual_box.pack_start(w, False, False, 0)

        # Automatic PAC URL field
        auto_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        auto_lbl = Gtk.Label(label="Configuration URL (PAC)", xalign=0)
        auto_lbl.get_style_context().add_class("gem-adw-row-title")
        e_pac = Gtk.Entry()
        e_pac.set_text(str(cfg.autoconfig_url or ""))
        e_pac.set_placeholder_text("https://example.org/proxy.pac")
        auto_box.pack_start(auto_lbl, False, False, 0)
        auto_box.pack_start(e_pac, False, False, 0)

        none_lbl = Gtk.Label(label="Direct connection without a system proxy.", xalign=0)
        none_lbl.get_style_context().add_class("gem-adw-row-sub")

        def _sync_mode_ui() -> None:
            m = mode_state["mode"]
            for mk, mb in mode_btns.items():
                sc = mb.get_style_context()
                if mk == m:
                    sc.add_class("gem-adw-suggested-btn")
                    sc.remove_class("gem-adw-pill-btn")
                else:
                    sc.remove_class("gem-adw-suggested-btn")
                    sc.add_class("gem-adw-pill-btn")
            none_lbl.set_visible(m == "none")
            manual_box.set_visible(m == "manual")
            auto_box.set_visible(m == "auto")

        for mk, mlbl in (("none", "Disabled"), ("manual", "Manual"), ("auto", "Automatic")):
            b = Gtk.Button(label=mlbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-adw-pill-btn")
            b.connect("clicked", lambda _w, k=mk: (mode_state.__setitem__("mode", k), _sync_mode_ui()))
            seg_row.pack_start(b, True, True, 0)
            mode_btns[mk] = b

        area.pack_start(seg_row, False, False, 0)
        area.pack_start(none_lbl, False, False, 4)
        area.pack_start(manual_box, False, False, 4)
        area.pack_start(auto_box, False, False, 4)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.destroy())
        apply_b = Gtk.Button(label="Apply")
        apply_b.get_style_context().add_class("gem-adw-suggested-btn")

        def _on_apply(*_a: Any) -> None:
            ign_list = [p.strip() for p in e_ign.get_text().split(",") if p.strip()]
            new_cfg = ProxyConfig(
                mode=mode_state["mode"],
                http_host=e_http_h.get_text().strip(),
                http_port=int(e_http_p.get_value()),
                https_host=e_https_h.get_text().strip(),
                https_port=int(e_https_p.get_value()),
                ftp_host=e_ftp_h.get_text().strip(),
                ftp_port=int(e_ftp_p.get_value()),
                socks_host=e_socks_h.get_text().strip(),
                socks_port=int(e_socks_p.get_value()),
                autoconfig_url=e_pac.get_text().strip(),
                ignore_hosts=ign_list,
            )
            dlg.destroy()

            def _done(res: Any) -> None:
                ok, msg = res if isinstance(res, tuple) else (False, str(res))
                if not ok:
                    self._set_banner(msg, is_error=True)
                else:
                    self._clear_banner()
                self.refresh()

            self._run_async(lambda: apply_proxy_config(new_cfg), _done)

        apply_b.connect("clicked", _on_apply)
        btn_row.pack_start(cancel_b, False, False, 0)
        btn_row.pack_start(apply_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)

        dlg.show_all()
        _sync_mode_ui()
