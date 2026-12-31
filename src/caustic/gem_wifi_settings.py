"""Native Ubuntu-style #1 Wi-Fi Settings Panel for GEM OS (GTK 3 + NetworkManager).

Matches modern Ubuntu / libadwaita Wi-Fi Settings layout and behavior:
  - Centered header (`Wi-Fi` + live status subtitle)
  - Primary boxed-list group: Wi-Fi toggle, Saved Networks sub-page,
    Connect to Hidden Network dialog, Turn On / Off Wi-Fi Hotspot dialog
  - Airplane Mode card (`Disables Wi-Fi, Bluetooth and mobile broadband`)
  - Visible Networks section with inline scan spinner + rescan button,
    deduplicated AP rows with Wi-Fi + lock composite icons, pinned Connected
    network with QR Code share dialog and Gear Details dialog (IPv4/IPv6,
    MAC, DNS, gateway, link speed, auto-connect, Disconnect, Forget)

All NetworkManager (`nmcli`) and `rfkill` probes/actions run asynchronously on
background daemon threads so the GTK UI never blocks, and stay strictly guarded
under PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH=1. Zero privilege bypasses,
zero persisted credentials, zero U+2014 em dashes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import secrets
import shutil
import socket
import string
import subprocess
import threading
from typing import Any, Callable

from .gem_settings_adw import (
    make_action_row,
    make_boxed_group,
    make_clamp_bin,
    make_composite_wifi_icon,
    make_icon_button,
    make_page_header,
    make_section_header,
    make_switch_row,
    make_symbolic_icon,
    populate_boxed_group,
)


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
# Pure-Python NetworkManager / rfkill parsers & helpers (100% unit-testable)
# ---------------------------------------------------------------------------


def split_nmcli_terse(line: str) -> list[str]:
    """Split a single `nmcli -t` colon-delimited line honoring backslash escapes."""
    fields: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in line:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == ":":
            fields.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append("\\")
    fields.append("".join(buf))
    return fields


def format_freq_band(freq_str: str) -> str:
    """Convert frequency text like '5240 MHz' into a clean band label ('5 GHz')."""
    raw = str(freq_str or "").strip()
    digits = "".join(ch for ch in raw.split()[0] if ch.isdigit()) if raw else ""
    if not digits:
        return ""
    try:
        mhz = int(digits)
    except ValueError:
        return ""
    if 2400 <= mhz <= 2500:
        return "2.4 GHz"
    if 4900 <= mhz <= 5900:
        return "5 GHz"
    if 5925 <= mhz <= 7125:
        return "6 GHz"
    return f"{mhz} MHz"


def signal_icon_name(signal: int) -> str:
    """Map Wi-Fi signal strength (0..100) to standard GNOME/Yaru symbolic icon."""
    s = max(0, min(100, int(signal)))
    if s >= 78:
        return "network-wireless-signal-excellent-symbolic"
    if s >= 54:
        return "network-wireless-signal-good-symbolic"
    if s >= 30:
        return "network-wireless-signal-ok-symbolic"
    if s > 0:
        return "network-wireless-signal-weak-symbolic"
    return "network-wireless-signal-none-symbolic"


def signal_quality_label(signal: int) -> str:
    """Map numeric signal percentage to a concise human label."""
    s = max(0, min(100, int(signal)))
    if s >= 78:
        return f"Excellent ({s}%)"
    if s >= 54:
        return f"Good ({s}%)"
    if s >= 30:
        return f"Fair ({s}%)"
    if s > 0:
        return f"Weak ({s}%)"
    return "No Signal (0%)"


def escape_wifi_qr_field(value: str) -> str:
    """Escape special delimiters per ZXing Wi-Fi QR specification."""
    out = []
    for ch in str(value or ""):
        if ch in ("\\", ";", ",", ":", '"'):
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def build_wifi_qr_uri(ssid: str, password: str, security: str) -> str:
    """Build standard scannable WIFI QR payload (WIFI:T:...;S:...;P:...;;)."""
    sec_u = str(security or "").upper()
    if not sec_u or sec_u in ("NONE", "OPEN", "--"):
        sec_tok = "nopass"
    elif "WEP" in sec_u:
        sec_tok = "WEP"
    else:
        sec_tok = "WPA"
    esc_s = escape_wifi_qr_field(ssid)
    esc_p = escape_wifi_qr_field(password) if sec_tok != "nopass" else ""
    return f"WIFI:T:{sec_tok};S:{esc_s};P:{esc_p};;"


def parse_show_password_output(raw: str) -> dict[str, str]:
    """Parse `nmcli dev wifi show-password` key-value header lines cleanly."""
    res = {"ssid": "", "security": "", "password": ""}
    for line in str(raw or "").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        kl = k.strip().lower()
        val = v.strip()
        if kl == "ssid" and not res["ssid"]:
            res["ssid"] = val
        elif kl == "security" and not res["security"]:
            res["security"] = val
        elif kl == "password" and not res["password"]:
            res["password"] = val
    return res


@dataclass
class WifiAccessPoint:
    ssid: str
    signal: int = 0
    security: str = ""
    encrypted: bool = False
    freq: str = ""
    band: str = ""
    rate: str = ""
    bssid: str = ""
    in_use: bool = False
    is_saved: bool = False


@dataclass
class SavedWifiProfile:
    name: str
    uuid: str
    autoconnect: bool = True
    active: bool = False
    device: str = ""


@dataclass
class WifiDeviceDetails:
    device: str = ""
    connection: str = ""
    state: str = ""
    hwaddr: str = ""
    ipv4: str = ""
    gateway4: str = ""
    dns4: list[str] = field(default_factory=list)
    ipv6: list[str] = field(default_factory=list)
    autoconnect: bool = True
    mode: str = "infrastructure"
    security: str = ""
    signal: int = 0
    rate: str = ""
    freq: str = ""
    band: str = ""


@dataclass
class WifiSnapshot:
    adapter: str = ""
    adapter_state: str = "unavailable"
    active_connection: str = ""
    wifi_enabled: bool = True
    airplane_mode: bool = False
    hotspot_active: bool = False
    hotspot_name: str = ""
    access_points: list[WifiAccessPoint] = field(default_factory=list)
    saved_profiles: list[SavedWifiProfile] = field(default_factory=list)
    hidden_count: int = 0
    nmcli_available: bool = True


def parse_wifi_device_status(raw: str) -> tuple[str, str, str]:
    """Parse `nmcli -t -f DEVICE,TYPE,STATE,CONNECTION dev status` for primary Wi-Fi adapter."""
    fallback: tuple[str, str, str] | None = None
    for line in str(raw or "").splitlines():
        if not line.strip():
            continue
        parts = split_nmcli_terse(line)
        if len(parts) < 3:
            continue
        dev = parts[0].strip()
        dtype = parts[1].strip().lower()
        state = parts[2].strip().lower()
        conn = parts[3].strip() if len(parts) >= 4 else ""
        if dtype != "wifi":
            continue
        if state == "connected":
            return (dev, state, conn)
        if fallback is None:
            fallback = (dev, state, conn)
    return fallback if fallback is not None else ("", "unavailable", "")


def parse_wifi_scan_lines(
    raw: str,
    *,
    saved_ssids: set[str] | None = None,
) -> tuple[list[WifiAccessPoint], int]:
    """Parse & deduplicate `nmcli -t -f IN-USE,SSID,SIGNAL,RATE,SECURITY,FREQ,BSSID dev wifi list`."""
    saved = saved_ssids or set()
    by_ssid: dict[str, WifiAccessPoint] = {}
    hidden_count = 0

    for line in str(raw or "").splitlines():
        if not line.strip():
            continue
        parts = split_nmcli_terse(line)
        if len(parts) < 3:
            continue
        in_use = parts[0].strip() == "*"
        ssid = parts[1].strip()
        if not ssid or ssid == "--":
            hidden_count += 1
            continue
        try:
            sig = max(0, min(100, int(parts[2].strip() or "0")))
        except ValueError:
            sig = 0
        rate = parts[3].strip() if len(parts) >= 4 else ""
        sec = parts[4].strip() if len(parts) >= 5 else ""
        if sec == "--":
            sec = ""
        freq = parts[5].strip() if len(parts) >= 6 else ""
        bssid = parts[6].strip() if len(parts) >= 7 else ""
        encrypted = bool(sec)
        ap = WifiAccessPoint(
            ssid=ssid,
            signal=sig,
            security=sec,
            encrypted=encrypted,
            freq=freq,
            band=format_freq_band(freq),
            rate=rate,
            bssid=bssid,
            in_use=in_use,
            is_saved=(ssid in saved),
        )
        prev = by_ssid.get(ssid)
        if prev is None:
            by_ssid[ssid] = ap
        elif ap.in_use and not prev.in_use:
            by_ssid[ssid] = ap
        elif prev.in_use and not ap.in_use:
            # Keep active AP as representative, preserve encryption if any band reports it
            if ap.encrypted and not prev.encrypted:
                prev.encrypted = True
        elif ap.signal > prev.signal:
            by_ssid[ssid] = ap

    aps = sorted(
        by_ssid.values(),
        key=lambda a: (0 if a.in_use else 1, -a.signal, a.ssid.lower()),
    )
    return aps, hidden_count


def parse_saved_wifi_connections(raw: str) -> list[SavedWifiProfile]:
    """Parse `nmcli -t -f NAME,UUID,TYPE,AUTOCONNECT,DEVICE con show` for wireless profiles."""
    out: list[SavedWifiProfile] = []
    for line in str(raw or "").splitlines():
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
        if ctype != "802-11-wireless" or not name:
            continue
        out.append(
            SavedWifiProfile(
                name=name,
                uuid=uuid,
                autoconnect=auto,
                active=bool(dev),
                device=dev,
            )
        )
    out.sort(key=lambda p: (0 if p.active else 1, p.name.lower()))
    return out


def parse_airplane_mode(rfkill_json: str, nmcli_radio_raw: str = "") -> bool:
    """Detect whether all wireless radios are soft/hard blocked (Airplane Mode)."""
    if rfkill_json.strip():
        try:
            payload = json.loads(rfkill_json)
            devs = payload.get("rfkilldevices") if isinstance(payload, dict) else None
            if isinstance(devs, list):
                wireless = [
                    d for d in devs
                    if isinstance(d, dict) and str(d.get("type", "")).lower() in ("wlan", "bluetooth", "wwan")
                ]
                if wireless:
                    return all(
                        str(d.get("soft", "")).lower() == "blocked"
                        or str(d.get("hard", "")).lower() == "blocked"
                        for d in wireless
                    )
        except Exception:
            pass
    txt = str(nmcli_radio_raw or "").strip().lower()
    if txt:
        parts = split_nmcli_terse(txt.splitlines()[0])
        if len(parts) >= 2:
            return parts[0] == "disabled" and parts[1] == "disabled"
    return False


def parse_wifi_device_details(
    dev_raw: str,
    con_raw: str,
    *,
    device: str = "",
    active_ap: WifiAccessPoint | None = None,
) -> WifiDeviceDetails:
    """Parse `nmcli -t dev show <dev>` + `nmcli -t con show <con>` into structured details."""
    det = WifiDeviceDetails(device=device)
    if active_ap is not None:
        det.signal = active_ap.signal
        det.rate = active_ap.rate
        det.freq = active_ap.freq
        det.band = active_ap.band
        det.security = active_ap.security or ("Open" if not active_ap.encrypted else "WPA/WPA2")

    for line in str(dev_raw or "").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if not v or v == "--":
            continue
        if k == "GENERAL.CONNECTION":
            det.connection = v
        elif k == "GENERAL.STATE":
            det.state = v
        elif k == "GENERAL.HWADDR":
            det.hwaddr = v
        elif k.startswith("IP4.ADDRESS") and not det.ipv4:
            det.ipv4 = v.split("/", 1)[0]
        elif k == "IP4.GATEWAY" and not det.gateway4:
            det.gateway4 = v
        elif k.startswith("IP4.DNS"):
            if v not in det.dns4:
                det.dns4.append(v)
        elif k.startswith("IP6.ADDRESS"):
            ip6 = v.split("/", 1)[0]
            if ip6 and not ip6.startswith("fe80:") and ip6 not in det.ipv6:
                det.ipv6.append(ip6)

    for line in str(con_raw or "").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if k == "connection.autoconnect":
            det.autoconnect = v.lower() in ("yes", "true", "1")
        elif k == "802-11-wireless.mode" and v:
            det.mode = v.lower()
        elif k == "802-11-wireless-security.key-mgmt" and v and not det.security:
            km = v.lower()
            if km == "sae":
                det.security = "WPA3 Personal"
            elif km == "wpa-psk":
                det.security = "WPA / WPA2 Personal"
            elif km == "wpa-eap":
                det.security = "WPA / WPA2 Enterprise"
            else:
                det.security = v
    return det


# ---------------------------------------------------------------------------
# Live NetworkManager / rfkill probe & control wrappers (test-guarded)
# ---------------------------------------------------------------------------


def probe_wifi_snapshot(*, rescan: bool = False) -> WifiSnapshot:
    """Gather complete live Wi-Fi snapshot using read-only nmcli/rfkill queries."""
    if _in_test_runner():
        return WifiSnapshot(
            adapter="wlan0",
            adapter_state="disconnected",
            wifi_enabled=True,
            airplane_mode=False,
            nmcli_available=True,
        )
    if not shutil.which("nmcli"):
        return WifiSnapshot(nmcli_available=False, wifi_enabled=False)

    _, radio_wifi, _ = _run_cmd(["nmcli", "radio", "wifi"], timeout=2.0)
    wifi_enabled = radio_wifi.strip().lower() == "enabled"

    _, rfkill_out, _ = _run_cmd(["rfkill", "-J"], timeout=1.5)
    _, radio_all, _ = _run_cmd(["nmcli", "-t", "-f", "WIFI,WWAN", "radio", "all"], timeout=2.0)
    airplane = parse_airplane_mode(rfkill_out, radio_all)

    _, dev_out, _ = _run_cmd(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev", "status"], timeout=2.5)
    adapter, adapter_state, active_conn = parse_wifi_device_status(dev_out)

    _, saved_out, _ = _run_cmd(["nmcli", "-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,DEVICE", "con", "show"], timeout=2.5)
    saved_profiles = parse_saved_wifi_connections(saved_out)
    saved_names = {p.name for p in saved_profiles}

    hotspot_active = False
    hotspot_name = ""
    if active_conn:
        _, mode_out, _ = _run_cmd(
            ["nmcli", "-t", "-f", "802-11-wireless.mode,802-11-wireless.ssid", "con", "show", active_conn],
            timeout=2.0,
        )
        mode_val = ""
        ssid_val = active_conn
        for ln in mode_out.splitlines():
            if ":" in ln:
                mk, mv = ln.split(":", 1)
                if mk.strip() == "802-11-wireless.mode":
                    mode_val = mv.strip().lower()
                elif mk.strip() == "802-11-wireless.ssid" and mv.strip():
                    ssid_val = mv.strip()
        if mode_val == "ap":
            hotspot_active = True
            hotspot_name = ssid_val

    aps: list[WifiAccessPoint] = []
    hidden_count = 0
    if wifi_enabled and not airplane and adapter:
        rescan_arg = "yes" if rescan else "no"
        _, scan_out, _ = _run_cmd(
            [
                "nmcli",
                "-t",
                "-f",
                "IN-USE,SSID,SIGNAL,RATE,SECURITY,FREQ,BSSID",
                "dev",
                "wifi",
                "list",
                "--rescan",
                rescan_arg,
            ],
            timeout=8.0 if rescan else 3.0,
        )
        aps, hidden_count = parse_wifi_scan_lines(scan_out, saved_ssids=saved_names)

    return WifiSnapshot(
        adapter=adapter,
        adapter_state=adapter_state,
        active_connection=active_conn,
        wifi_enabled=wifi_enabled,
        airplane_mode=airplane,
        hotspot_active=hotspot_active,
        hotspot_name=hotspot_name,
        access_points=aps,
        saved_profiles=saved_profiles,
        hidden_count=hidden_count,
        nmcli_available=True,
    )


def probe_active_wifi_details(
    device: str,
    connection: str,
    *,
    active_ap: WifiAccessPoint | None = None,
) -> WifiDeviceDetails:
    """Query live NetworkManager details for the active Wi-Fi interface."""
    if _in_test_runner() or not device:
        return parse_wifi_device_details("", "", device=device, active_ap=active_ap)
    _, dev_out, _ = _run_cmd(
        [
            "nmcli",
            "-t",
            "-f",
            "GENERAL.CONNECTION,GENERAL.STATE,GENERAL.HWADDR,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP6.ADDRESS",
            "dev",
            "show",
            device,
        ],
        timeout=3.0,
    )
    con_out = ""
    if connection:
        _, con_out, _ = _run_cmd(
            [
                "nmcli",
                "-t",
                "-f",
                "connection.autoconnect,802-11-wireless.mode,802-11-wireless-security.key-mgmt",
                "con",
                "show",
                connection,
            ],
            timeout=2.5,
        )
    return parse_wifi_device_details(dev_out, con_out, device=device, active_ap=active_ap)


def probe_wifi_qr_credentials(device: str = "") -> dict[str, str]:
    """Read active Wi-Fi QR credentials transiently via standard `nmcli dev wifi show-password`."""
    if _in_test_runner():
        return {"ssid": "", "security": "", "password": ""}
    argv = ["nmcli", "dev", "wifi", "show-password"]
    if device:
        argv.extend(["ifname", device])
    rc, out, _ = _run_cmd(argv, timeout=3.0)
    if rc != 0 or not out:
        return {"ssid": "", "security": "", "password": ""}
    return parse_show_password_output(out)


def set_wifi_radio(enabled: bool) -> tuple[bool, str]:
    state = "on" if enabled else "off"
    rc, out, err = _run_cmd(["nmcli", "radio", "wifi", state], timeout=5.0)
    return (rc == 0, err or out or f"Wi-Fi turned {state}.")


def set_airplane_mode(enabled: bool) -> tuple[bool, str]:
    state = "off" if enabled else "on"
    rc, out, err = _run_cmd(["nmcli", "radio", "all", state], timeout=5.0)
    if shutil.which("rfkill") and not _in_test_runner():
        _run_cmd(["rfkill", "block" if enabled else "unblock", "bluetooth"], timeout=3.0)
    return (rc == 0, err or out or ("Airplane Mode enabled." if enabled else "Airplane Mode disabled."))


def connect_wifi_network(
    ssid: str,
    *,
    password: str = "",
    hidden: bool = False,
    saved_profile_name: str = "",
) -> tuple[bool, str]:
    if saved_profile_name and not password and not hidden:
        rc, out, err = _run_cmd(["nmcli", "con", "up", "id", saved_profile_name], timeout=22.0)
        return (rc == 0, err or out or f"Connected to {saved_profile_name}.")
    argv = ["nmcli", "dev", "wifi", "connect", ssid]
    if password:
        argv.extend(["password", password])
    if hidden:
        argv.extend(["hidden", "yes"])
    rc, out, err = _run_cmd(argv, timeout=25.0)
    return (rc == 0, err or out or f"Connected to {ssid}.")


def disconnect_wifi_device(device: str) -> tuple[bool, str]:
    if not device:
        return (False, "No active Wi-Fi adapter.")
    rc, out, err = _run_cmd(["nmcli", "dev", "disconnect", device], timeout=8.0)
    return (rc == 0, err or out or "Disconnected.")


def forget_wifi_connection(identifier: str, *, is_uuid: bool = False) -> tuple[bool, str]:
    if not identifier:
        return (False, "No connection specified.")
    argv = ["nmcli", "con", "delete", "uuid", identifier] if is_uuid else ["nmcli", "con", "delete", "id", identifier]
    rc, out, err = _run_cmd(argv, timeout=8.0)
    return (rc == 0, err or out or "Connection forgotten.")


def set_wifi_autoconnect(identifier: str, enabled: bool, *, is_uuid: bool = False) -> tuple[bool, str]:
    val = "yes" if enabled else "no"
    argv = (
        ["nmcli", "con", "mod", "uuid", identifier, "connection.autoconnect", val]
        if is_uuid
        else ["nmcli", "con", "mod", "id", identifier, "connection.autoconnect", val]
    )
    rc, out, err = _run_cmd(argv, timeout=5.0)
    return (rc == 0, err or out or f"Auto-connect set to {val}.")


def start_wifi_hotspot(device: str, ssid: str, password: str) -> tuple[bool, str]:
    argv = ["nmcli", "dev", "wifi", "hotspot"]
    if device:
        argv.extend(["ifname", device])
    if ssid:
        argv.extend(["ssid", ssid])
    if password:
        argv.extend(["password", password])
    rc, out, err = _run_cmd(argv, timeout=15.0)
    return (rc == 0, err or out or f"Hotspot {ssid} started.")


def stop_wifi_hotspot(con_name: str = "Hotspot") -> tuple[bool, str]:
    rc, out, err = _run_cmd(["nmcli", "con", "down", "id", con_name or "Hotspot"], timeout=8.0)
    return (rc == 0, err or out or "Hotspot stopped.")


def _generate_hotspot_password(length: int = 10) -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(max(8, int(length))))


# ---------------------------------------------------------------------------
# Crisp Cairo QR Code renderer for Wi-Fi sharing dialog
# ---------------------------------------------------------------------------


def _build_qr_matrix(payload: str) -> list[list[bool]] | None:
    try:
        import qrcode

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=1,
            border=2,
        )
        qr.add_data(payload)
        qr.make(fit=True)
        return [[bool(cell) for cell in row] for row in qr.get_matrix()]
    except Exception:
        return None


def _make_qr_drawing_area(payload: str, *, size_px: int = 216) -> Any:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    matrix = _build_qr_matrix(payload)
    if not matrix:
        lbl = Gtk.Label(label="QR rendering library unavailable on this host.")
        lbl.set_line_wrap(True)
        return lbl

    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    frame.set_halign(Gtk.Align.CENTER)
    frame.get_style_context().add_class("gem-adw-qr-frame")

    da = Gtk.DrawingArea()
    da.set_size_request(size_px, size_px)
    n = len(matrix)

    def _on_draw(_w: Any, cr: Any) -> bool:
        alloc = da.get_allocation()
        side = float(min(alloc.width, alloc.height))
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.rectangle(0, 0, alloc.width, alloc.height)
        cr.fill()
        if n <= 0:
            return False
        cell = side / float(n)
        ox = (alloc.width - side) * 0.5
        oy = (alloc.height - side) * 0.5
        cr.set_source_rgb(0.06, 0.06, 0.08)
        for r_idx, row in enumerate(matrix):
            y = oy + r_idx * cell
            for c_idx, dark in enumerate(row):
                if dark:
                    x = ox + c_idx * cell
                    cr.rectangle(x, y, cell + 0.35, cell + 0.35)
        cr.fill()
        return False

    da.connect("draw", _on_draw)
    frame.pack_start(da, False, False, 0)
    return frame


# ---------------------------------------------------------------------------
# Native GTK 3 Ubuntu-Style Wi-Fi Panel
# ---------------------------------------------------------------------------


class UbuntuWifiSettingsPanel:
    """Full native Ubuntu-style Wi-Fi Settings panel with async NetworkManager control."""

    def __init__(self, *, pin_button: Any | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._destroyed = False
        self._suppress_switches = False
        self._busy_scan = False
        self._snapshot = WifiSnapshot()
        self._status_message = ""
        self._status_is_error = False

        self.widget = Gtk.Stack()
        self.widget.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.widget.set_transition_duration(140)
        self.widget.set_hhomogeneous(False)
        self.widget.set_vhomogeneous(False)
        self.widget.connect("destroy", self._on_destroy)

        # ---- Main Page ("main") ----
        main_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._hdr, self._title_lbl, self._status_sub_lbl = make_page_header(
            "Wi-Fi",
            "Checking...",
            pin_button=pin_button,
        )
        main_outer.pack_start(self._hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.set_margin_top(6)
        content.set_margin_bottom(28)

        # Group 1: Wi-Fi toggle, Saved Networks, Connect to Hidden Network, Hotspot
        self._wifi_row, self._wifi_switch = make_switch_row(
            "Wi-Fi",
            active=True,
            on_toggled=self._on_wifi_switch_toggled,
        )
        self._saved_row = make_action_row(
            "Saved Networks",
            show_chevron=True,
            on_click=self._open_saved_subpage,
        )
        self._hidden_row = make_action_row(
            "Connect to Hidden Network...",
            show_chevron=True,
            on_click=self._open_hidden_network_dialog,
        )
        self._hotspot_title_lbl: Any = None
        self._hotspot_sub_lbl: Any = None
        self._hotspot_row = self._build_hotspot_row()

        self._primary_group = make_boxed_group(
            (self._wifi_row, self._saved_row, self._hidden_row, self._hotspot_row)
        )
        content.pack_start(self._primary_group, False, False, 0)

        # Group 2: Airplane Mode
        self._airplane_row, self._airplane_switch = make_switch_row(
            "Airplane Mode",
            "Disables Wi-Fi, Bluetooth and mobile broadband",
            active=False,
            on_toggled=self._on_airplane_switch_toggled,
        )
        self._airplane_group = make_boxed_group((self._airplane_row,))
        self._airplane_group.set_margin_top(16)
        content.pack_start(self._airplane_group, False, False, 0)

        # Inline status banner (hidden when idle)
        self._banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._banner.set_margin_top(12)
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

        # Section header: Visible Networks + inline spinner + flat rescan button
        self._scan_spinner = Gtk.Spinner()
        self._scan_spinner.set_size_request(15, 15)
        self._scan_spinner.set_no_show_all(True)
        self._scan_spinner.hide()

        self._rescan_btn = make_icon_button(
            "view-refresh-symbolic",
            tooltip="Rescan nearby Wi-Fi networks",
            on_click=lambda: self.refresh(rescan=True),
            size=15,
            accessible_name="gem-wifi:rescan",
        )
        self._visible_hdr = make_section_header(
            "Visible Networks",
            inline_widgets=(self._scan_spinner, self._rescan_btn),
        )
        content.pack_start(self._visible_hdr, False, False, 0)

        # Group 3: Visible Networks list
        self._networks_group = make_boxed_group(())
        content.pack_start(self._networks_group, False, False, 0)

        clamp = make_clamp_bin(content, max_width=600, margin_h=24)
        sw.add(clamp)
        main_outer.pack_start(sw, True, True, 0)
        self.widget.add_named(main_outer, "main")

        # ---- Saved Networks Sub-Page ("saved") ----
        saved_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        back_btn = make_icon_button(
            "go-previous-symbolic",
            tooltip="Back to Wi-Fi",
            on_click=self._back_to_main,
            size=16,
            accessible_name="gem-wifi:saved-back",
        )
        self._saved_hdr, _, self._saved_sub_lbl = make_page_header(
            "Saved Networks",
            "0 saved wireless networks",
            back_button=back_btn,
        )
        saved_outer.pack_start(self._saved_hdr, False, False, 0)

        saved_sw = Gtk.ScrolledWindow()
        saved_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        saved_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        saved_content.set_margin_top(8)
        saved_content.set_margin_bottom(28)
        self._saved_group = make_boxed_group(())
        saved_content.pack_start(self._saved_group, False, False, 0)
        saved_sw.add(make_clamp_bin(saved_content, max_width=600, margin_h=24))
        saved_outer.pack_start(saved_sw, True, True, 0)
        self.widget.add_named(saved_outer, "saved")

        self.widget.set_visible_child_name("main")
        self._render_snapshot(self._snapshot)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _parent_window(self) -> Any | None:
        top = self.widget.get_toplevel()
        return top if isinstance(top, self._Gtk.Window) else None

    def _build_hotspot_row(self) -> Any:
        Gtk = self._Gtk
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.get_style_context().add_class("gem-adw-row-btn")
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tbox.set_valign(Gtk.Align.CENTER)
        self._hotspot_title_lbl = Gtk.Label(label="Turn On Wi-Fi Hotspot...", xalign=0)
        self._hotspot_title_lbl.get_style_context().add_class("gem-adw-row-title")
        self._hotspot_sub_lbl = Gtk.Label(label="", xalign=0)
        self._hotspot_sub_lbl.get_style_context().add_class("gem-adw-row-sub")
        self._hotspot_sub_lbl.set_no_show_all(True)
        self._hotspot_sub_lbl.hide()
        tbox.pack_start(self._hotspot_title_lbl, False, False, 0)
        tbox.pack_start(self._hotspot_sub_lbl, False, False, 0)
        chev = make_symbolic_icon("go-next-symbolic", size=15)
        chev.get_style_context().add_class("gem-adw-chevron")
        inner.pack_start(tbox, True, True, 0)
        inner.pack_end(chev, False, False, 0)
        btn.add(inner)
        btn.connect("clicked", lambda *_: self._open_hotspot_dialog())
        return btn

    def _set_banner(self, message: str, *, is_error: bool = False) -> None:
        self._status_message = message.strip()
        self._status_is_error = bool(is_error)
        if not self._status_message:
            self._banner.hide()
            return
        self._banner_lbl.set_text(self._status_message)
        sc = self._banner.get_style_context()
        if is_error:
            sc.add_class("gem-adw-status-err")
        else:
            sc.remove_class("gem-adw-status-err")
        self._banner.set_no_show_all(False)
        self._banner.show_all()

    def _clear_banner(self) -> None:
        self._set_banner("", is_error=False)

    def _set_scanning(self, active: bool) -> None:
        self._busy_scan = bool(active)
        if active:
            self._rescan_btn.set_sensitive(False)
            self._scan_spinner.set_no_show_all(False)
            self._scan_spinner.show()
            self._scan_spinner.start()
        else:
            self._scan_spinner.stop()
            self._scan_spinner.hide()
            self._rescan_btn.set_sensitive(True)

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

        threading.Thread(target=_worker, daemon=True, name="gem-wifi-worker").start()

    # ---- Public sync/refresh API ----

    def refresh(self, *, rescan: bool = False) -> None:
        """Refresh Wi-Fi state and visible networks without blocking GTK."""
        if self._busy_scan and not rescan:
            return
        self._set_scanning(True)

        def _done(res: Any) -> None:
            self._set_scanning(False)
            if isinstance(res, WifiSnapshot):
                self._snapshot = res
                self._render_snapshot(res)
            elif isinstance(res, Exception):
                self._set_banner(f"Wi-Fi probe error: {res}", is_error=True)

        self._run_async(lambda: probe_wifi_snapshot(rescan=rescan), _done)

    def apply_snapshot_for_test(self, snapshot: WifiSnapshot) -> None:
        """Inject a deterministic WifiSnapshot directly for unit/UI testing."""
        self._snapshot = snapshot
        self._render_snapshot(snapshot)

    # ---- State rendering ----

    def _header_status_text(self, snap: WifiSnapshot) -> str:
        if not snap.nmcli_available:
            return "NetworkManager unavailable"
        if snap.airplane_mode:
            return "Airplane Mode"
        if not snap.wifi_enabled:
            return "Off"
        if snap.hotspot_active:
            return f"Hotspot Active ({snap.hotspot_name})" if snap.hotspot_name else "Hotspot Active"
        if not snap.adapter:
            return "No Wi-Fi Adapter"
        st = snap.adapter_state.lower()
        if st == "connected" or any(ap.in_use for ap in snap.access_points):
            return "Connected"
        if "connecting" in st:
            return "Connecting..."
        return "Disconnected"

    def _render_snapshot(self, snap: WifiSnapshot) -> None:
        status_txt = self._header_status_text(snap)
        self._status_sub_lbl.set_text(status_txt)
        self._status_sub_lbl.set_no_show_all(False)
        self._status_sub_lbl.show()

        self._suppress_switches = True
        try:
            self._wifi_switch.set_active(bool(snap.wifi_enabled and not snap.airplane_mode))
            self._wifi_switch.set_sensitive(bool(snap.nmcli_available and snap.adapter))
            self._airplane_switch.set_active(bool(snap.airplane_mode))
            self._airplane_switch.set_sensitive(bool(snap.nmcli_available))
        finally:
            self._suppress_switches = False

        can_wifi = bool(snap.nmcli_available and snap.adapter and snap.wifi_enabled and not snap.airplane_mode)
        self._hidden_row.set_sensitive(can_wifi)
        self._hotspot_row.set_sensitive(can_wifi or snap.hotspot_active)
        if snap.hotspot_active:
            self._hotspot_title_lbl.set_text("Wi-Fi Hotspot Active")
            self._hotspot_sub_lbl.set_text(
                f"Broadcasting \"{snap.hotspot_name}\" - Click to view QR or turn off"
                if snap.hotspot_name
                else "Broadcasting local hotspot - Click to turn off"
            )
            self._hotspot_sub_lbl.set_no_show_all(False)
            self._hotspot_sub_lbl.show()
        else:
            self._hotspot_title_lbl.set_text("Turn On Wi-Fi Hotspot...")
            self._hotspot_sub_lbl.hide()

        self._render_visible_networks(snap)
        self._render_saved_networks(snap)

    def _render_empty_card(self, title: str, subtitle: str, *, action_label: str = "", on_action: Callable[[], None] | None = None) -> None:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_halign(Gtk.Align.CENTER)
        box.get_style_context().add_class("gem-adw-empty-box")
        tl = Gtk.Label(label=title)
        tl.get_style_context().add_class("gem-adw-empty-title")
        sl = Gtk.Label(label=subtitle)
        sl.set_line_wrap(True)
        sl.set_justify(Gtk.Justification.CENTER)
        sl.get_style_context().add_class("gem-adw-empty-sub")
        box.pack_start(tl, False, False, 0)
        box.pack_start(sl, False, False, 0)
        if action_label and on_action is not None:
            btn = Gtk.Button(label=action_label)
            btn.set_halign(Gtk.Align.CENTER)
            btn.set_can_focus(False)
            btn.set_margin_top(6)
            btn.get_style_context().add_class("gem-adw-pill-btn")
            btn.connect("clicked", lambda *_: on_action())
            box.pack_start(btn, False, False, 0)
        populate_boxed_group(self._networks_group, (box,))

    def _render_visible_networks(self, snap: WifiSnapshot) -> None:
        if not snap.nmcli_available:
            self._render_empty_card(
                "NetworkManager Not Found",
                "Install or start NetworkManager (nmcli) to manage wireless networks.",
            )
            return
        if snap.airplane_mode:
            self._render_empty_card(
                "Airplane Mode is On",
                "Wi-Fi, Bluetooth, and mobile broadband are turned off.",
                action_label="Turn Off Airplane Mode",
                on_action=lambda: self._toggle_airplane_action(False),
            )
            return
        if not snap.wifi_enabled:
            self._render_empty_card(
                "Wi-Fi is Off",
                "Turn on Wi-Fi to scan and connect to nearby wireless networks.",
                action_label="Turn On Wi-Fi",
                on_action=lambda: self._toggle_wifi_action(True),
            )
            return
        if not snap.adapter:
            self._render_empty_card(
                "No Wi-Fi Adapter Found",
                "Connect a wireless adapter or check hardware switches.",
            )
            return
        if snap.hotspot_active:
            self._render_empty_card(
                f"Hotspot Active: {snap.hotspot_name or 'Hotspot'}",
                "Other devices can join this computer's Wi-Fi hotspot. Stop the hotspot to browse networks.",
                action_label="Turn Off Hotspot",
                on_action=self._stop_hotspot_action,
            )
            return
        if not snap.access_points:
            self._render_empty_card(
                "No Networks Found",
                "No nearby Wi-Fi networks were detected. Click refresh to scan again.",
                action_label="Scan Again",
                on_action=lambda: self.refresh(rescan=True),
            )
            return

        rows: list[Any] = []
        for ap in snap.access_points:
            if ap.in_use:
                rows.append(self._make_connected_network_row(ap))
            else:
                rows.append(self._make_available_network_row(ap))
        populate_boxed_group(self._networks_group, rows)

    def _make_connected_network_row(self, ap: WifiAccessPoint) -> Any:
        Gtk = self._Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.get_style_context().add_class("gem-adw-row")

        icon_w = make_composite_wifi_icon(signal_icon_name(ap.signal), encrypted=ap.encrypted, size=18)
        row.pack_start(icon_w, False, False, 0)

        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        tbox.set_valign(Gtk.Align.CENTER)
        tl = Gtk.Label(label=ap.ssid, xalign=0)
        tl.set_ellipsize(3)
        tl.get_style_context().add_class("gem-adw-row-title")
        sl = Gtk.Label(label="Connected", xalign=0)
        sl.get_style_context().add_class("gem-adw-row-sub")
        tbox.pack_start(tl, False, False, 0)
        tbox.pack_start(sl, False, False, 0)
        row.pack_start(tbox, True, True, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        actions.set_valign(Gtk.Align.CENTER)
        qr_btn = make_icon_button(
            "qr-code-symbolic",
            tooltip="Share Wi-Fi via QR Code",
            on_click=lambda a=ap: self._open_qr_dialog(a),
            size=16,
            accessible_name="gem-wifi:connected-qr",
        )
        gear_btn = make_icon_button(
            "emblem-system-symbolic",
            tooltip="Connection Details",
            on_click=lambda a=ap: self._open_network_details_dialog(a),
            size=16,
            accessible_name="gem-wifi:connected-details",
        )
        actions.pack_start(qr_btn, False, False, 0)
        actions.pack_start(gear_btn, False, False, 0)
        row.pack_end(actions, False, False, 0)

        tip_parts = [f"Signal: {ap.signal}%"]
        if ap.band:
            tip_parts.append(ap.band)
        if ap.security:
            tip_parts.append(ap.security)
        row.set_tooltip_text(" | ".join(tip_parts))
        return row

    def _make_available_network_row(self, ap: WifiAccessPoint) -> Any:
        icon_w = make_composite_wifi_icon(signal_icon_name(ap.signal), encrypted=ap.encrypted, size=18)
        tip_parts = [f"Signal: {ap.signal}%"]
        if ap.band:
            tip_parts.append(ap.band)
        tip_parts.append(ap.security or "Open")
        if ap.is_saved:
            tip_parts.append("Saved")
        return make_action_row(
            ap.ssid,
            "",
            prefix=icon_w,
            on_click=lambda a=ap: self._on_network_clicked(a),
            tooltip=" | ".join(tip_parts),
        )

    def _render_saved_networks(self, snap: WifiSnapshot) -> None:
        Gtk = self._Gtk
        profiles = snap.saved_profiles
        cnt = len(profiles)
        self._saved_sub_lbl.set_text(f"{cnt} saved wireless network" + ("" if cnt == 1 else "s"))
        self._saved_sub_lbl.set_no_show_all(False)
        self._saved_sub_lbl.show()

        if not profiles:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.set_halign(Gtk.Align.CENTER)
            box.get_style_context().add_class("gem-adw-empty-box")
            tl = Gtk.Label(label="No Saved Wi-Fi Networks")
            tl.get_style_context().add_class("gem-adw-empty-title")
            sl = Gtk.Label(label="Networks you join will appear here for auto-connect or removal.")
            sl.get_style_context().add_class("gem-adw-empty-sub")
            box.pack_start(tl, False, False, 0)
            box.pack_start(sl, False, False, 0)
            populate_boxed_group(self._saved_group, (box,))
            return

        rows: list[Any] = []
        for prof in profiles:
            sub_txt = "Connected" if prof.active else ("Auto-connect on" if prof.autoconnect else "Manual connect")
            controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            controls.set_valign(Gtk.Align.CENTER)

            if not prof.active:
                conn_btn = Gtk.Button(label="Connect")
                conn_btn.set_can_focus(False)
                conn_btn.get_style_context().add_class("gem-adw-pill-btn")
                conn_btn.connect("clicked", lambda _w, p=prof: self._connect_saved_profile(p))
                controls.pack_start(conn_btn, False, False, 0)

            auto_sw = Gtk.Switch()
            auto_sw.set_active(bool(prof.autoconnect))
            auto_sw.set_valign(Gtk.Align.CENTER)
            auto_sw.set_tooltip_text("Connect automatically")
            auto_sw.connect(
                "state-set",
                lambda _w, st, p=prof: (self._toggle_saved_autoconnect(p, bool(st)), False)[1],
            )
            controls.pack_start(auto_sw, False, False, 0)

            forget_btn = make_icon_button(
                "user-trash-symbolic",
                tooltip=f"Forget {prof.name}",
                on_click=lambda p=prof: self._forget_saved_profile(p),
                size=15,
            )
            controls.pack_start(forget_btn, False, False, 0)

            ico = make_symbolic_icon("network-wireless-signal-excellent-symbolic", size=16)
            rows.append(make_action_row(prof.name, sub_txt, prefix=ico, suffix=controls))
        populate_boxed_group(self._saved_group, rows)

    # ---- Navigation & User Actions ----

    def _open_saved_subpage(self) -> None:
        self._render_saved_networks(self._snapshot)
        self.widget.set_visible_child_name("saved")

    def _back_to_main(self) -> None:
        self.widget.set_visible_child_name("main")

    def _on_wifi_switch_toggled(self, active: bool) -> None:
        if self._suppress_switches:
            return
        self._toggle_wifi_action(active)

    def _toggle_wifi_action(self, active: bool) -> None:
        self._set_banner("Turning Wi-Fi on..." if active else "Turning Wi-Fi off...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh(rescan=active)

        self._run_async(lambda: set_wifi_radio(active), _done)

    def _on_airplane_switch_toggled(self, active: bool) -> None:
        if self._suppress_switches:
            return
        self._toggle_airplane_action(active)

    def _toggle_airplane_action(self, active: bool) -> None:
        self._set_banner("Enabling Airplane Mode..." if active else "Disabling Airplane Mode...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh(rescan=not active)

        self._run_async(lambda: set_airplane_mode(active), _done)

    def _on_network_clicked(self, ap: WifiAccessPoint) -> None:
        if ap.is_saved:
            self._perform_connect(ap.ssid, saved_profile_name=ap.ssid)
            return
        if not ap.encrypted:
            self._perform_connect(ap.ssid)
            return
        self._open_password_dialog(ap)

    def _perform_connect(
        self,
        ssid: str,
        *,
        password: str = "",
        hidden: bool = False,
        saved_profile_name: str = "",
    ) -> None:
        self._set_banner(f"Connecting to \"{ssid}\"...")
        self._status_sub_lbl.set_text("Connecting...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if ok:
                self._clear_banner()
            else:
                self._set_banner(f"Could not connect to \"{ssid}\": {msg}", is_error=True)
            self.refresh(rescan=False)

        self._run_async(
            lambda: connect_wifi_network(
                ssid,
                password=password,
                hidden=hidden,
                saved_profile_name=saved_profile_name,
            ),
            _done,
        )

    def _connect_saved_profile(self, prof: SavedWifiProfile) -> None:
        self._back_to_main()
        self._perform_connect(prof.name, saved_profile_name=prof.name)

    def _toggle_saved_autoconnect(self, prof: SavedWifiProfile, enabled: bool) -> None:
        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            self.refresh(rescan=False)

        self._run_async(lambda: set_wifi_autoconnect(prof.uuid or prof.name, enabled, is_uuid=bool(prof.uuid)), _done)

    def _forget_saved_profile(self, prof: SavedWifiProfile) -> None:
        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            self.refresh(rescan=False)

        self._run_async(lambda: forget_wifi_connection(prof.uuid or prof.name, is_uuid=bool(prof.uuid)), _done)

    def _stop_hotspot_action(self) -> None:
        cname = self._snapshot.active_connection or "Hotspot"
        self._set_banner("Stopping Wi-Fi Hotspot...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh(rescan=True)

        self._run_async(lambda: stop_wifi_hotspot(cname), _done)

    # ---- Native Ubuntu Modal Dialogs ----

    def _make_dialog(self, title: str, width: int = 420) -> Any:
        Gtk = self._Gtk
        dlg = Gtk.Dialog(title=title, transient_for=self._parent_window(), modal=True)
        dlg.set_default_size(width, -1)
        dlg.set_resizable(False)
        area = dlg.get_content_area()
        area.set_border_width(18)
        area.set_spacing(12)
        return dlg, area

    def _open_password_dialog(self, ap: WifiAccessPoint) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog(f"Connect to {ap.ssid}", width=410)
        hdr = Gtk.Label(label=f"Authentication required by \"{ap.ssid}\"", xalign=0)
        hdr.set_line_wrap(True)
        hdr.get_style_context().add_class("gem-adw-row-title")
        sub = Gtk.Label(label=f"Security: {ap.security or 'WPA / WPA2 Personal'}", xalign=0)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(hdr, False, False, 0)
        area.pack_start(sub, False, False, 0)

        pw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pw_entry = Gtk.Entry()
        pw_entry.set_visibility(False)
        pw_entry.set_placeholder_text("Wi-Fi Password")
        pw_entry.set_activates_default(True)
        eye_btn = make_icon_button("view-reveal-symbolic", tooltip="Show / Hide Password", size=15)

        def _toggle_eye(*_a: Any) -> None:
            vis = not pw_entry.get_visibility()
            pw_entry.set_visibility(vis)
            eye_btn.set_image(make_symbolic_icon("view-conceal-symbolic" if vis else "view-reveal-symbolic", size=15))

        eye_btn.connect("clicked", _toggle_eye)
        pw_row.pack_start(pw_entry, True, True, 0)
        pw_row.pack_end(eye_btn, False, False, 0)
        area.pack_start(pw_row, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.response(Gtk.ResponseType.CANCEL))
        conn_b = Gtk.Button(label="Connect")
        conn_b.set_can_default(True)
        conn_b.get_style_context().add_class("gem-adw-suggested-btn")
        conn_b.connect("clicked", lambda *_: dlg.response(Gtk.ResponseType.OK))
        btn_row.pack_start(cancel_b, False, False, 0)
        btn_row.pack_start(conn_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.set_default(conn_b)
        dlg.show_all()

        def _on_resp(_d: Any, resp: int) -> None:
            pw = pw_entry.get_text()
            dlg.destroy()
            if resp == Gtk.ResponseType.OK and pw:
                self._perform_connect(ap.ssid, password=pw)

        dlg.connect("response", _on_resp)

    def _open_hidden_network_dialog(self) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog("Connect to Hidden Wi-Fi Network", width=430)
        sub = Gtk.Label(
            label="Enter the name and security details of a hidden wireless network.",
            xalign=0,
        )
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(sub, False, False, 0)

        ssid_entry = Gtk.Entry()
        ssid_entry.set_placeholder_text("Network Name (SSID)")
        area.pack_start(ssid_entry, False, False, 0)

        sec_combo = Gtk.ComboBoxText()
        sec_combo.append("wpa", "WPA & WPA2 / WPA3 Personal")
        sec_combo.append("none", "None (Open Network)")
        sec_combo.set_active(0)
        area.pack_start(sec_combo, False, False, 0)

        pw_entry = Gtk.Entry()
        pw_entry.set_visibility(False)
        pw_entry.set_placeholder_text("Password")
        pw_entry.set_activates_default(True)
        area.pack_start(pw_entry, False, False, 0)

        def _on_sec_changed(*_a: Any) -> None:
            is_open = sec_combo.get_active_id() == "none"
            pw_entry.set_sensitive(not is_open)
            if is_open:
                pw_entry.set_text("")

        sec_combo.connect("changed", _on_sec_changed)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.response(Gtk.ResponseType.CANCEL))
        conn_b = Gtk.Button(label="Connect")
        conn_b.set_can_default(True)
        conn_b.get_style_context().add_class("gem-adw-suggested-btn")
        conn_b.connect("clicked", lambda *_: dlg.response(Gtk.ResponseType.OK))
        btn_row.pack_start(cancel_b, False, False, 0)
        btn_row.pack_start(conn_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.set_default(conn_b)
        dlg.show_all()

        def _on_resp(_d: Any, resp: int) -> None:
            ssid = ssid_entry.get_text().strip()
            pw = "" if sec_combo.get_active_id() == "none" else pw_entry.get_text()
            dlg.destroy()
            if resp == Gtk.ResponseType.OK and ssid:
                self._perform_connect(ssid, password=pw, hidden=True)

        dlg.connect("response", _on_resp)

    def _open_hotspot_dialog(self) -> None:
        Gtk = self._Gtk
        if self._snapshot.hotspot_active:
            dlg, area = self._make_dialog("Wi-Fi Hotspot Active", width=400)
            info = Gtk.Label(
                label=f"Hotspot \"{self._snapshot.hotspot_name or 'Hotspot'}\" is currently active.",
                xalign=0,
            )
            info.set_line_wrap(True)
            info.get_style_context().add_class("gem-adw-row-title")
            area.pack_start(info, False, False, 0)
            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_row.set_halign(Gtk.Align.END)
            close_b = Gtk.Button(label="Close")
            close_b.get_style_context().add_class("gem-adw-pill-btn")
            close_b.connect("clicked", lambda *_: dlg.destroy())
            stop_b = Gtk.Button(label="Turn Off Hotspot")
            stop_b.get_style_context().add_class("gem-adw-destructive-btn")
            stop_b.connect("clicked", lambda *_: (dlg.destroy(), self._stop_hotspot_action()))
            btn_row.pack_start(close_b, False, False, 0)
            btn_row.pack_start(stop_b, False, False, 0)
            area.pack_start(btn_row, False, False, 4)
            dlg.show_all()
            return

        dlg, area = self._make_dialog("Turn On Wi-Fi Hotspot", width=430)
        sub = Gtk.Label(
            label="Share your internet connection over Wi-Fi. Turning on a hotspot disconnects your current Wi-Fi network.",
            xalign=0,
        )
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(sub, False, False, 0)

        ssid_entry = Gtk.Entry()
        ssid_entry.set_text(socket.gethostname() or "GEM-Hotspot")
        ssid_entry.set_placeholder_text("Network Name")
        area.pack_start(ssid_entry, False, False, 0)

        pw_entry = Gtk.Entry()
        pw_entry.set_text(_generate_hotspot_password(10))
        pw_entry.set_placeholder_text("Password (minimum 8 characters)")
        area.pack_start(pw_entry, False, False, 0)

        err_lbl = Gtk.Label(label="", xalign=0)
        err_lbl.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(err_lbl, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.get_style_context().add_class("gem-adw-pill-btn")
        cancel_b.connect("clicked", lambda *_: dlg.destroy())
        on_b = Gtk.Button(label="Turn On")
        on_b.get_style_context().add_class("gem-adw-suggested-btn")

        def _try_start(*_a: Any) -> None:
            ssid = ssid_entry.get_text().strip()
            pw = pw_entry.get_text().strip()
            if not ssid:
                err_lbl.set_text("Enter a hotspot network name.")
                return
            if len(pw) < 8:
                err_lbl.set_text("Password must be at least 8 characters.")
                return
            dlg.destroy()
            self._set_banner(f"Starting hotspot \"{ssid}\"...")

            def _done(res: Any) -> None:
                ok, msg = res if isinstance(res, tuple) else (False, str(res))
                if not ok:
                    self._set_banner(f"Hotspot error: {msg}", is_error=True)
                else:
                    self._clear_banner()
                self.refresh(rescan=False)

            self._run_async(lambda: start_wifi_hotspot(self._snapshot.adapter, ssid, pw), _done)

        on_b.connect("clicked", _try_start)
        btn_row.pack_start(cancel_b, False, False, 0)
        btn_row.pack_start(on_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.show_all()

    def _open_qr_dialog(self, ap: WifiAccessPoint) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog("Share Wi-Fi Network", width=360)
        loading = Gtk.Label(label=f"Preparing QR code for \"{ap.ssid}\"...")
        loading.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(loading, False, False, 12)
        dlg.show_all()

        def _done(creds: Any) -> None:
            if not dlg.get_visible():
                return
            for ch in list(area.get_children()):
                area.remove(ch)
            data = creds if isinstance(creds, dict) else {}
            ssid = str(data.get("ssid") or ap.ssid)
            sec = str(data.get("security") or ap.security or ("WPA" if ap.encrypted else "nopass"))
            pw = str(data.get("password") or "")
            uri = build_wifi_qr_uri(ssid, pw, sec)

            title_l = Gtk.Label(label=ssid)
            title_l.get_style_context().add_class("gem-adw-empty-title")
            sub_l = Gtk.Label(label="Scan with your phone camera to join this Wi-Fi network.")
            sub_l.set_line_wrap(True)
            sub_l.set_justify(Gtk.Justification.CENTER)
            sub_l.get_style_context().add_class("gem-adw-row-sub")
            area.pack_start(title_l, False, False, 0)
            area.pack_start(sub_l, False, False, 0)
            area.pack_start(_make_qr_drawing_area(uri, size_px=216), False, False, 6)

            if pw:
                pw_lbl = Gtk.Label(label="Password: ********")
                pw_lbl.get_style_context().add_class("gem-adw-row-sub")
                pw_lbl.set_selectable(True)
                rev_btn = Gtk.ToggleButton(label="Show Password")
                rev_btn.set_halign(Gtk.Align.CENTER)
                rev_btn.get_style_context().add_class("gem-adw-pill-btn")

                def _on_rev(tb: Any) -> None:
                    shown = bool(tb.get_active())
                    pw_lbl.set_text(f"Password: {pw}" if shown else "Password: ********")
                    tb.set_label("Hide Password" if shown else "Show Password")

                rev_btn.connect("toggled", _on_rev)
                area.pack_start(pw_lbl, False, False, 0)
                area.pack_start(rev_btn, False, False, 0)
            elif ap.encrypted:
                note = Gtk.Label(label="NetworkManager did not disclose the saved passphrase for this connection.")
                note.set_line_wrap(True)
                note.set_justify(Gtk.Justification.CENTER)
                note.get_style_context().add_class("gem-adw-row-sub")
                area.pack_start(note, False, False, 0)

            close_b = Gtk.Button(label="Close")
            close_b.set_halign(Gtk.Align.CENTER)
            close_b.get_style_context().add_class("gem-adw-pill-btn")
            close_b.connect("clicked", lambda *_: dlg.destroy())
            area.pack_start(close_b, False, False, 4)
            dlg.show_all()

        self._run_async(lambda: probe_wifi_qr_credentials(self._snapshot.adapter), _done)

    def _open_network_details_dialog(self, ap: WifiAccessPoint) -> None:
        Gtk = self._Gtk
        dlg, area = self._make_dialog(ap.ssid, width=480)
        loading = Gtk.Label(label="Loading connection details...")
        loading.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(loading, False, False, 12)
        dlg.show_all()

        con_name = self._snapshot.active_connection or ap.ssid
        dev_name = self._snapshot.adapter

        def _done(det_obj: Any) -> None:
            if not dlg.get_visible():
                return
            for ch in list(area.get_children()):
                area.remove(ch)
            det = det_obj if isinstance(det_obj, WifiDeviceDetails) else WifiDeviceDetails(device=dev_name, connection=con_name)

            def _kv_row(label: str, value: str) -> Any:
                val_l = Gtk.Label(label=value or "Unavailable", xalign=1)
                val_l.set_selectable(True)
                val_l.set_ellipsize(3)
                val_l.get_style_context().add_class("gem-adw-row-val")
                return make_action_row(label, suffix=val_l)

            freq_txt = f"{det.band} ({det.freq})" if (det.band and det.freq) else (det.freq or det.band or "Unknown")
            info_rows = [
                _kv_row("Signal Strength", signal_quality_label(det.signal)),
                _kv_row("Link Speed", det.rate or "Unknown"),
                _kv_row("Frequency", freq_txt),
                _kv_row("Security", det.security or ap.security or "Open"),
                _kv_row("IPv4 Address", det.ipv4 or "None"),
                _kv_row("Hardware Address", det.hwaddr or "Unknown"),
                _kv_row("Default Route", det.gateway4 or "None"),
                _kv_row("DNS", ", ".join(det.dns4) if det.dns4 else "Automatic"),
            ]
            if det.ipv6:
                info_rows.insert(5, _kv_row("IPv6 Address", det.ipv6[0]))

            area.pack_start(make_boxed_group(info_rows), False, False, 0)

            auto_row, _ = make_switch_row(
                "Connect automatically",
                active=det.autoconnect,
                on_toggled=lambda st: self._run_async(
                    lambda: set_wifi_autoconnect(con_name, st, is_uuid=False),
                    lambda _r: self.refresh(rescan=False),
                ),
            )
            area.pack_start(make_boxed_group((auto_row,)), False, False, 2)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            forget_b = Gtk.Button(label="Forget Connection")
            forget_b.get_style_context().add_class("gem-adw-destructive-btn")
            forget_b.connect(
                "clicked",
                lambda *_: (
                    dlg.destroy(),
                    self._run_async(
                        lambda: forget_wifi_connection(con_name, is_uuid=False),
                        lambda _r: self.refresh(rescan=True),
                    ),
                ),
            )
            disc_b = Gtk.Button(label="Disconnect")
            disc_b.get_style_context().add_class("gem-adw-pill-btn")
            disc_b.connect(
                "clicked",
                lambda *_: (
                    dlg.destroy(),
                    self._run_async(
                        lambda: disconnect_wifi_device(dev_name),
                        lambda _r: self.refresh(rescan=True),
                    ),
                ),
            )
            close_b = Gtk.Button(label="Close")
            close_b.get_style_context().add_class("gem-adw-pill-btn")
            close_b.connect("clicked", lambda *_: dlg.destroy())

            btn_row.pack_start(forget_b, False, False, 0)
            btn_row.pack_end(close_b, False, False, 0)
            btn_row.pack_end(disc_b, False, False, 0)
            area.pack_start(btn_row, False, False, 4)
            dlg.show_all()

        self._run_async(
            lambda: probe_active_wifi_details(dev_name, con_name, active_ap=ap),
            _done,
        )
