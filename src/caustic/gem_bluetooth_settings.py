"""Native Ubuntu-style #3 Bluetooth Settings Panel for GEM OS (GTK 3 + BlueZ).

Matches modern Ubuntu / libadwaita Bluetooth Settings layout and behavior:
  - Centered `Bluetooth` header + live status subtitle
  - Primary boxed-list group: Bluetooth power switch (`bluetoothctl power`)
    with `Visible as "<Alias>"` status + Discoverable toggle
  - `Devices` section with inline scan spinner + non-blocking 5s BlueZ
    discovery rescan button (`bluetoothctl --timeout 5 scan on`)
  - Device rows sorted Connected -> Paired -> Discovered (`Not Set Up`),
    mapped to native Yaru category symbolic icons (`phone`, `audio-headset`,
    `audio-headphones`, `input-mouse`, `input-keyboard`, `computer`, etc.)
  - Clicking a paired device opens an Ubuntu-style Device Details modal with
    live Connection toggle, Trusted toggle, Battery %, MAC address, and
    `Remove Device`; clicking an unpaired device initiates Pair + Connect.

All `bluetoothctl` and `rfkill` operations run asynchronously on daemon
threads and remain strictly guarded under PYTEST_CURRENT_TEST /
GEM_NO_EXTERNAL_LAUNCH=1. Zero privilege bypasses, zero U+2014 em dashes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import re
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
# Pure-Python BlueZ / rfkill parsers & helpers (100% unit-testable)
# ---------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_BAT_PAREN_RE = re.compile(r"\((\d{1,3})\)")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", str(text or ""))


@dataclass
class BluetoothController:
    address: str = ""
    name: str = ""
    alias: str = ""
    powered: bool = False
    discoverable: bool = False
    pairable: bool = False
    discovering: bool = False
    present: bool = False


@dataclass
class BluetoothDevice:
    mac: str
    name: str
    icon: str = ""
    paired: bool = False
    bonded: bool = False
    trusted: bool = False
    blocked: bool = False
    connected: bool = False
    battery_pct: int | None = None


@dataclass
class BluetoothSnapshot:
    controller: BluetoothController = field(default_factory=BluetoothController)
    devices: list[BluetoothDevice] = field(default_factory=list)
    soft_blocked: bool = False
    hard_blocked: bool = False
    bluez_available: bool = True


_ICON_MAP: dict[str, tuple[str, str]] = {
    "phone": ("phone-symbolic", "Phone"),
    "audio-headset": ("audio-headset-symbolic", "Headset"),
    "audio-headphones": ("audio-headphones-symbolic", "Headphones"),
    "audio-card": ("audio-speakers-symbolic", "Audio Device"),
    "audio-speakers": ("audio-speakers-symbolic", "Speaker"),
    "input-mouse": ("input-mouse-symbolic", "Mouse"),
    "input-keyboard": ("input-keyboard-symbolic", "Keyboard"),
    "input-gaming": ("input-gaming-symbolic", "Controller"),
    "computer": ("computer-symbolic", "Computer"),
    "printer": ("printer-symbolic", "Printer"),
    "camera-photo": ("camera-photo-symbolic", "Camera"),
}


def device_icon_name(bluez_icon: str) -> str:
    key = str(bluez_icon or "").strip().lower()
    if key in _ICON_MAP:
        return _ICON_MAP[key][0]
    if "headset" in key:
        return "audio-headset-symbolic"
    if "headphone" in key or "earbud" in key:
        return "audio-headphones-symbolic"
    if "audio" in key or "speaker" in key:
        return "audio-speakers-symbolic"
    if "mouse" in key:
        return "input-mouse-symbolic"
    if "keyboard" in key:
        return "input-keyboard-symbolic"
    if "phone" in key:
        return "phone-symbolic"
    if "computer" in key or "laptop" in key:
        return "computer-symbolic"
    return "bluetooth-active-symbolic"


def device_type_label(bluez_icon: str) -> str:
    key = str(bluez_icon or "").strip().lower()
    if key in _ICON_MAP:
        return _ICON_MAP[key][1]
    return "Bluetooth Device"


def device_status_label(dev: BluetoothDevice) -> str:
    if dev.connected:
        if dev.battery_pct is not None:
            return f"Connected ({dev.battery_pct}%)"
        return "Connected"
    if dev.paired:
        return "Disconnected"
    return "Not Set Up"


def parse_bluetooth_controller(raw: str) -> BluetoothController:
    """Parse `bluetoothctl show` output."""
    clean = strip_ansi(raw)
    ctrl = BluetoothController()
    for line in clean.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("Controller "):
            parts = s.split()
            if len(parts) >= 2:
                ctrl.address = parts[1].strip().upper()
                ctrl.present = True
            continue
        if ":" not in s:
            continue
        k, v = s.split(":", 1)
        kl = k.strip().lower()
        val = v.strip()
        if kl == "name":
            ctrl.name = val
            ctrl.present = True
        elif kl == "alias":
            ctrl.alias = val
            ctrl.present = True
        elif kl == "powered":
            ctrl.powered = val.lower() == "yes"
        elif kl == "discoverable":
            ctrl.discoverable = val.lower() == "yes"
        elif kl == "pairable":
            ctrl.pairable = val.lower() == "yes"
        elif kl == "discovering":
            ctrl.discovering = val.lower() == "yes"
    if not ctrl.alias and ctrl.name:
        ctrl.alias = ctrl.name
    return ctrl


def parse_bluetooth_devices_list(raw: str) -> list[tuple[str, str]]:
    """Parse `bluetoothctl devices` into ordered (MAC, Name) tuples."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for line in strip_ansi(raw).splitlines():
        s = line.strip()
        if not s.startswith("Device "):
            continue
        parts = s.split(None, 2)
        if len(parts) < 2:
            continue
        mac = parts[1].strip().upper()
        name = parts[2].strip() if len(parts) >= 3 else mac
        if mac and mac not in seen:
            seen.add(mac)
            out.append((mac, name))
    return out


def parse_bluetooth_device_info(raw: str, *, mac: str = "", fallback_name: str = "") -> BluetoothDevice:
    """Parse `bluetoothctl info <MAC>` output into a structured BluetoothDevice."""
    clean = strip_ansi(raw)
    dev = BluetoothDevice(mac=mac.upper(), name=fallback_name or mac.upper())
    for line in clean.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("Device ") and not dev.mac:
            parts = s.split()
            if len(parts) >= 2:
                dev.mac = parts[1].strip().upper()
            continue
        if ":" not in s:
            continue
        k, v = s.split(":", 1)
        kl = k.strip().lower()
        val = v.strip()
        if kl == "alias" and val:
            dev.name = val
        elif kl == "name" and val and (not dev.name or dev.name == dev.mac):
            dev.name = val
        elif kl == "icon":
            dev.icon = val
        elif kl == "paired":
            dev.paired = val.lower() == "yes"
        elif kl == "bonded":
            dev.bonded = val.lower() == "yes"
        elif kl == "trusted":
            dev.trusted = val.lower() == "yes"
        elif kl == "blocked":
            dev.blocked = val.lower() == "yes"
        elif kl == "connected":
            dev.connected = val.lower() == "yes"
        elif kl == "battery percentage":
            m = _BAT_PAREN_RE.search(val)
            if m:
                dev.battery_pct = max(0, min(100, int(m.group(1))))
            else:
                digits = "".join(ch for ch in val if ch.isdigit())
                if digits:
                    dev.battery_pct = max(0, min(100, int(digits)))
    return dev


def sort_bluetooth_devices(devices: list[BluetoothDevice]) -> list[BluetoothDevice]:
    """Order Connected first, Paired second, Unpaired third, then alphabetical."""
    return sorted(
        devices,
        key=lambda d: (0 if d.connected else (1 if d.paired else 2), d.name.lower()),
    )


def parse_rfkill_bluetooth(rfkill_json: str) -> tuple[bool, bool]:
    """Return (soft_blocked, hard_blocked) for Bluetooth from `rfkill -J`."""
    if not str(rfkill_json or "").strip():
        return (False, False)
    try:
        payload = json.loads(rfkill_json)
        devs = payload.get("rfkilldevices") if isinstance(payload, dict) else None
        if isinstance(devs, list):
            bt_rows = [d for d in devs if isinstance(d, dict) and str(d.get("type", "")).lower() == "bluetooth"]
            if bt_rows:
                soft = all(str(d.get("soft", "")).lower() == "blocked" for d in bt_rows)
                hard = any(str(d.get("hard", "")).lower() == "blocked" for d in bt_rows)
                return (soft, hard)
    except Exception:
        pass
    return (False, False)


# ---------------------------------------------------------------------------
# Live BlueZ / rfkill probe & control wrappers (test-guarded)
# ---------------------------------------------------------------------------


def probe_bluetooth_snapshot(*, scan: bool = False, scan_seconds: int = 4) -> BluetoothSnapshot:
    """Read live Bluetooth controller and device state via BlueZ `bluetoothctl`."""
    if _in_test_runner():
        return BluetoothSnapshot(
            controller=BluetoothController(name="GEM", alias="GEM", powered=True, present=True),
            devices=[],
            bluez_available=True,
        )
    if not shutil.which("bluetoothctl"):
        return BluetoothSnapshot(bluez_available=False)

    _, rf_out, _ = _run_cmd(["rfkill", "-J"], timeout=1.5)
    soft_b, hard_b = parse_rfkill_bluetooth(rf_out)

    _, show_out, _ = _run_cmd(["bluetoothctl", "show"], timeout=2.5)
    ctrl = parse_bluetooth_controller(show_out)

    if scan and ctrl.present and ctrl.powered and not soft_b and not hard_b:
        _run_cmd(["bluetoothctl", "--timeout", str(max(2, min(10, int(scan_seconds)))), "scan", "on"], timeout=float(scan_seconds) + 3.0)

    devices: list[BluetoothDevice] = []
    if ctrl.present:
        _, dev_list_out, _ = _run_cmd(["bluetoothctl", "devices"], timeout=2.5)
        for mac, name in parse_bluetooth_devices_list(dev_list_out)[:32]:
            _, info_out, _ = _run_cmd(["bluetoothctl", "info", mac], timeout=2.0)
            devices.append(parse_bluetooth_device_info(info_out, mac=mac, fallback_name=name))
        devices = sort_bluetooth_devices(devices)

    return BluetoothSnapshot(
        controller=ctrl,
        devices=devices,
        soft_blocked=soft_b,
        hard_blocked=hard_b,
        bluez_available=True,
    )


def set_bluetooth_power(enabled: bool) -> tuple[bool, str]:
    if enabled and shutil.which("rfkill") and not _in_test_runner():
        _run_cmd(["rfkill", "unblock", "bluetooth"], timeout=2.0)
    state = "on" if enabled else "off"
    rc, out, err = _run_cmd(["bluetoothctl", "power", state], timeout=5.0)
    return (rc == 0, strip_ansi(err or out) or f"Bluetooth turned {state}.")


def set_bluetooth_discoverable(enabled: bool) -> tuple[bool, str]:
    state = "on" if enabled else "off"
    rc, out, err = _run_cmd(["bluetoothctl", "discoverable", state], timeout=4.0)
    return (rc == 0, strip_ansi(err or out) or f"Discoverable turned {state}.")


def connect_bluetooth_device(mac: str, *, connect: bool = True) -> tuple[bool, str]:
    action = "connect" if connect else "disconnect"
    rc, out, err = _run_cmd(["bluetoothctl", action, mac], timeout=14.0)
    return (rc == 0, strip_ansi(err or out) or f"Device {action}ed.")


def pair_and_connect_bluetooth_device(mac: str) -> tuple[bool, str]:
    rc, out, err = _run_cmd(["bluetoothctl", "pair", mac], timeout=18.0)
    if rc != 0:
        return (False, strip_ansi(err or out) or "Pairing failed.")
    _run_cmd(["bluetoothctl", "trust", mac], timeout=4.0)
    rc2, out2, err2 = _run_cmd(["bluetoothctl", "connect", mac], timeout=14.0)
    return (rc2 == 0, strip_ansi(err2 or out2) or "Paired and connected.")


def set_bluetooth_trusted(mac: str, trusted: bool) -> tuple[bool, str]:
    action = "trust" if trusted else "untrust"
    rc, out, err = _run_cmd(["bluetoothctl", action, mac], timeout=4.0)
    return (rc == 0, strip_ansi(err or out) or f"Device {action}ed.")


def remove_bluetooth_device(mac: str) -> tuple[bool, str]:
    rc, out, err = _run_cmd(["bluetoothctl", "remove", mac], timeout=6.0)
    return (rc == 0, strip_ansi(err or out) or "Device removed.")


# ---------------------------------------------------------------------------
# Native GTK 3 Ubuntu-Style Bluetooth Panel
# ---------------------------------------------------------------------------


class UbuntuBluetoothSettingsPanel:
    """Full native Ubuntu-style #3 Bluetooth Settings panel."""

    def __init__(self, *, pin_button: Any | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._destroyed = False
        self._suppress_switches = False
        self._busy_scan = False
        self._snapshot = BluetoothSnapshot()

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.connect("destroy", self._on_destroy)

        self._hdr, self._title_lbl, self._status_sub_lbl = make_page_header(
            "Bluetooth",
            "Checking...",
            pin_button=pin_button,
        )
        self.widget.pack_start(self._hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.set_margin_top(6)
        content.set_margin_bottom(28)

        # Primary group: Bluetooth power switch + Discoverable switch
        self._bt_sub_lbl: Any = None
        self._bt_row, self._bt_switch, self._bt_sub_lbl = self._build_power_row()
        self._disc_row, self._disc_switch = make_switch_row(
            "Visible to Other Devices",
            "Allow nearby Bluetooth devices to find this computer",
            active=False,
            on_toggled=self._on_discoverable_toggled,
        )
        self._primary_group = make_boxed_group((self._bt_row, self._disc_row))
        content.pack_start(self._primary_group, False, False, 0)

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

        # Section header: Devices + inline spinner + Scan button
        self._scan_spinner = Gtk.Spinner()
        self._scan_spinner.set_size_request(15, 15)
        self._scan_spinner.set_no_show_all(True)
        self._scan_spinner.hide()
        self._scan_btn = make_icon_button(
            "view-refresh-symbolic",
            tooltip="Scan for nearby Bluetooth devices",
            on_click=lambda: self.refresh(scan=True),
            size=15,
            accessible_name="gem-bluetooth:scan",
        )
        self._devices_hdr = make_section_header(
            "Devices",
            inline_widgets=(self._scan_spinner, self._scan_btn),
        )
        content.pack_start(self._devices_hdr, False, False, 0)

        self._devices_group = make_boxed_group(())
        content.pack_start(self._devices_group, False, False, 0)

        sw.add(make_clamp_bin(content, max_width=600, margin_h=24))
        self.widget.pack_start(sw, True, True, 0)

        self._render_snapshot(self._snapshot)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _parent_window(self) -> Any | None:
        top = self.widget.get_toplevel()
        return top if isinstance(top, self._Gtk.Window) else None

    def _build_power_row(self) -> tuple[Any, Any, Any]:
        Gtk = self._Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.get_style_context().add_class("gem-adw-row")
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tbox.set_valign(Gtk.Align.CENTER)
        tl = Gtk.Label(label="Bluetooth", xalign=0)
        tl.get_style_context().add_class("gem-adw-row-title")
        sl = Gtk.Label(label="", xalign=0)
        sl.set_line_wrap(True)
        sl.get_style_context().add_class("gem-adw-row-sub")
        tbox.pack_start(tl, False, False, 0)
        tbox.pack_start(sl, False, False, 0)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("state-set", lambda _w, st: (self._on_power_toggled(bool(st)), False)[1])
        row.pack_start(tbox, True, True, 0)
        row.pack_end(sw, False, False, 0)
        return row, sw, sl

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

    def _set_scanning(self, active: bool) -> None:
        self._busy_scan = bool(active)
        if active:
            self._scan_btn.set_sensitive(False)
            self._scan_spinner.set_no_show_all(False)
            self._scan_spinner.show()
            self._scan_spinner.start()
        else:
            self._scan_spinner.stop()
            self._scan_spinner.hide()
            self._scan_btn.set_sensitive(True)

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

        threading.Thread(target=_worker, daemon=True, name="gem-bluetooth-worker").start()

    # ---- Public sync / test injection ----

    def refresh(self, *, scan: bool = False) -> None:
        if self._busy_scan and not scan:
            return
        self._set_scanning(True)

        def _done(res: Any) -> None:
            self._set_scanning(False)
            if isinstance(res, BluetoothSnapshot):
                self._snapshot = res
                self._render_snapshot(res)
            elif isinstance(res, Exception):
                self._set_banner(f"Bluetooth probe error: {res}", is_error=True)

        self._run_async(lambda: probe_bluetooth_snapshot(scan=scan), _done)

    def apply_snapshot_for_test(self, snapshot: BluetoothSnapshot) -> None:
        self._snapshot = snapshot
        self._render_snapshot(snapshot)

    # ---- Rendering ----

    def _header_status_text(self, snap: BluetoothSnapshot) -> str:
        if not snap.bluez_available:
            return "BlueZ unavailable"
        if snap.hard_blocked:
            return "Hardware Blocked"
        if not snap.controller.present:
            return "No Adapter"
        if snap.soft_blocked or not snap.controller.powered:
            return "Off"
        conn_n = sum(1 for d in snap.devices if d.connected)
        if conn_n == 1:
            return "1 Connected"
        if conn_n > 1:
            return f"{conn_n} Connected"
        return "On"

    def _render_snapshot(self, snap: BluetoothSnapshot) -> None:
        Gtk = self._Gtk
        ctrl = snap.controller
        is_on = bool(snap.bluez_available and ctrl.present and ctrl.powered and not snap.soft_blocked and not snap.hard_blocked)

        self._status_sub_lbl.set_text(self._header_status_text(snap))
        self._status_sub_lbl.set_no_show_all(False)
        self._status_sub_lbl.show()

        if is_on:
            alias = ctrl.alias or ctrl.name or "this computer"
            self._bt_sub_lbl.set_text(f'Visible as "{alias}" when discoverable')
        elif snap.hard_blocked:
            self._bt_sub_lbl.set_text("Hardware kill switch is active")
        else:
            self._bt_sub_lbl.set_text("Turn on to connect headphones, mice, keyboards, and phones")

        self._suppress_switches = True
        try:
            self._bt_switch.set_active(is_on)
            self._bt_switch.set_sensitive(bool(snap.bluez_available and ctrl.present and not snap.hard_blocked))
            self._disc_switch.set_active(bool(is_on and ctrl.discoverable))
            self._disc_switch.set_sensitive(is_on)
        finally:
            self._suppress_switches = False

        self._scan_btn.set_sensitive(is_on and not self._busy_scan)

        if not snap.bluez_available:
            self._render_empty_card(
                "BlueZ Not Found",
                "Install or start the Bluetooth service (bluetoothctl) to manage devices.",
            )
            return
        if snap.hard_blocked:
            self._render_empty_card(
                "Bluetooth Hardware Blocked",
                "Enable the physical wireless switch on your device to use Bluetooth.",
            )
            return
        if not ctrl.present:
            self._render_empty_card(
                "No Bluetooth Adapter Found",
                "Plug in a Bluetooth dongle or enable Bluetooth in system firmware.",
            )
            return
        if not is_on:
            self._render_empty_card(
                "Bluetooth Turned Off",
                "Turn on Bluetooth to connect headphones, keyboards, mice, and other devices.",
                action_label="Turn On Bluetooth",
                on_action=lambda: self._power_action(True),
            )
            return
        if not snap.devices:
            self._render_empty_card(
                "No Devices Found",
                "Put your accessory into pairing mode and click refresh to scan nearby devices.",
                action_label="Scan for Devices",
                on_action=lambda: self.refresh(scan=True),
            )
            return

        rows: list[Any] = []
        for dev in sort_bluetooth_devices(snap.devices):
            ico = make_symbolic_icon(device_icon_name(dev.icon), size=18)
            st_lbl = Gtk.Label(label=device_status_label(dev), xalign=1)
            st_lbl.get_style_context().add_class(
                "gem-adw-row-title" if dev.connected else "gem-adw-row-sub"
            )
            tip = f"{device_type_label(dev.icon)} | {dev.mac}"
            rows.append(
                make_action_row(
                    dev.name,
                    "",
                    prefix=ico,
                    suffix=st_lbl,
                    on_click=lambda d=dev: self._on_device_clicked(d),
                    tooltip=tip,
                )
            )
        populate_boxed_group(self._devices_group, rows)

    def _render_empty_card(
        self,
        title: str,
        subtitle: str,
        *,
        action_label: str = "",
        on_action: Callable[[], None] | None = None,
    ) -> None:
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
        populate_boxed_group(self._devices_group, (box,))

    # ---- Actions & Dialogs ----

    def _on_power_toggled(self, active: bool) -> None:
        if self._suppress_switches:
            return
        self._power_action(active)

    def _power_action(self, active: bool) -> None:
        self._set_banner("Turning Bluetooth on..." if active else "Turning Bluetooth off...")

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
            self.refresh(scan=False)

        self._run_async(lambda: set_bluetooth_power(active), _done)

    def _on_discoverable_toggled(self, active: bool) -> None:
        if self._suppress_switches:
            return

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            self.refresh(scan=False)

        self._run_async(lambda: set_bluetooth_discoverable(active), _done)

    def _on_device_clicked(self, dev: BluetoothDevice) -> None:
        if dev.paired:
            self._open_device_dialog(dev)
            return
        self._set_banner(f'Pairing and connecting to "{dev.name}"...')

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(f'Could not pair "{dev.name}": {msg}', is_error=True)
            else:
                self._clear_banner()
            self.refresh(scan=False)

        self._run_async(lambda: pair_and_connect_bluetooth_device(dev.mac), _done)

    def _open_device_dialog(self, dev: BluetoothDevice) -> None:
        Gtk = self._Gtk
        dlg = Gtk.Dialog(title=dev.name, transient_for=self._parent_window(), modal=True)
        dlg.set_default_size(440, -1)
        dlg.set_resizable(False)
        area = dlg.get_content_area()
        area.set_border_width(18)
        area.set_spacing(12)

        def _kv(label: str, val: str) -> Any:
            vl = Gtk.Label(label=val, xalign=1)
            vl.set_selectable(True)
            vl.get_style_context().add_class("gem-adw-row-val")
            return make_action_row(label, suffix=vl)

        conn_row, _ = make_switch_row(
            "Connection",
            active=dev.connected,
            on_toggled=lambda st: (
                self._set_banner(f'{"Connecting" if st else "Disconnecting"} "{dev.name}"...'),
                self._run_async(
                    lambda: connect_bluetooth_device(dev.mac, connect=st),
                    lambda res: (
                        self._set_banner(res[1], is_error=True) if (isinstance(res, tuple) and not res[0]) else self._clear_banner(),
                        self.refresh(scan=False),
                    ),
                ),
            ),
        )
        trust_row, _ = make_switch_row(
            "Trusted",
            "Allow automatic reconnection",
            active=dev.trusted,
            on_toggled=lambda st: self._run_async(
                lambda: set_bluetooth_trusted(dev.mac, st),
                lambda _r: self.refresh(scan=False),
            ),
        )
        info_rows = [
            conn_row,
            _kv("Paired", "Yes" if dev.paired else "No"),
            _kv("Type", device_type_label(dev.icon)),
            _kv("Address", dev.mac),
            trust_row,
        ]
        if dev.battery_pct is not None:
            info_rows.insert(4, _kv("Battery", f"{dev.battery_pct}%"))

        area.pack_start(make_boxed_group(info_rows), False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rm_b = Gtk.Button(label="Remove Device")
        rm_b.get_style_context().add_class("gem-adw-destructive-btn")
        rm_b.connect(
            "clicked",
            lambda *_: (
                dlg.destroy(),
                self._run_async(
                    lambda: remove_bluetooth_device(dev.mac),
                    lambda _r: self.refresh(scan=False),
                ),
            ),
        )
        close_b = Gtk.Button(label="Close")
        close_b.get_style_context().add_class("gem-adw-pill-btn")
        close_b.connect("clicked", lambda *_: dlg.destroy())
        btn_row.pack_start(rm_b, False, False, 0)
        btn_row.pack_end(close_b, False, False, 0)
        area.pack_start(btn_row, False, False, 4)
        dlg.show_all()
