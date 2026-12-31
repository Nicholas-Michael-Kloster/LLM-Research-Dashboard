"""Unit and GTK3 integration tests for Ubuntu-style #3 Bluetooth Settings Panel."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from caustic.gem_bluetooth_settings import (
    BluetoothController,
    BluetoothDevice,
    BluetoothSnapshot,
    device_icon_name,
    device_status_label,
    device_type_label,
    parse_bluetooth_controller,
    parse_bluetooth_device_info,
    parse_bluetooth_devices_list,
    parse_rfkill_bluetooth,
    sort_bluetooth_devices,
)


def test_bluetooth_module_hygiene() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_bluetooth_settings.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt


def test_parse_bluetooth_controller_devices_info_and_rfkill() -> None:
    show_raw = "\n".join(
        [
            "Controller AA:BB:CC:DD:EE:FF (public)",
            "\tName: GEM-Workstation",
            "\tAlias: GEM",
            "\tPowered: yes",
            "\tDiscoverable: no",
            "\tPairable: yes",
            "\tDiscovering: no",
        ]
    )
    ctrl = parse_bluetooth_controller(show_raw)
    assert ctrl.present is True
    assert ctrl.address == "AA:BB:CC:DD:EE:FF"
    assert ctrl.alias == "GEM"
    assert ctrl.powered is True
    assert ctrl.discoverable is False

    devs_raw = "\n".join(
        [
            "Device 11:22:33:44:55:01 Studio Headphones",
            "Device 11:22:33:44:55:02 Wireless Mouse",
            "Device 11:22:33:44:55:01 Studio Headphones",
        ]
    )
    listed = parse_bluetooth_devices_list(devs_raw)
    assert listed == [
        ("11:22:33:44:55:01", "Studio Headphones"),
        ("11:22:33:44:55:02", "Wireless Mouse"),
    ]

    info_raw = "\n".join(
        [
            "Device 11:22:33:44:55:01 (public)",
            "\tName: Studio Headphones",
            "\tAlias: Studio Headphones",
            "\tIcon: audio-headphones",
            "\tPaired: yes",
            "\tBonded: yes",
            "\tTrusted: yes",
            "\tBlocked: no",
            "\tConnected: yes",
            "\tBattery Percentage: 0x55 (85)",
        ]
    )
    dev = parse_bluetooth_device_info(info_raw, mac="11:22:33:44:55:01")
    assert dev.connected is True
    assert dev.paired is True
    assert dev.trusted is True
    assert dev.battery_pct == 85
    assert device_icon_name(dev.icon) == "audio-headphones-symbolic"
    assert device_type_label(dev.icon) == "Headphones"
    assert device_status_label(dev) == "Connected (85%)"

    d_unpaired = BluetoothDevice(mac="00:00:00:00:00:03", name="Nearby Speaker", icon="audio-card", paired=False, connected=False)
    d_paired = BluetoothDevice(mac="00:00:00:00:00:02", name="Office Phone", icon="phone", paired=True, connected=False)
    ordered = sort_bluetooth_devices([d_unpaired, d_paired, dev])
    assert [d.name for d in ordered] == ["Studio Headphones", "Office Phone", "Nearby Speaker"]
    assert device_status_label(d_paired) == "Disconnected"
    assert device_status_label(d_unpaired) == "Not Set Up"

    assert parse_rfkill_bluetooth('{"rfkilldevices":[{"type":"bluetooth","soft":"unblocked","hard":"unblocked"}]}') == (False, False)
    assert parse_rfkill_bluetooth('{"rfkilldevices":[{"type":"bluetooth","soft":"blocked","hard":"unblocked"}]}') == (True, False)


def test_gtk_ubuntu_bluetooth_settings_panel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_bt")
    win = CausticWindow(sess)
    try:
        win.show_all()
        win.activate_shell_app("settings")
        pump(timeout=0.10)

        sv = win.gem_settings_view
        sv.select_category("bluetooth")
        pump(timeout=0.08)
        assert sv.stack.get_visible_child_name() == "bluetooth"

        bp = sv._bluetooth_panel
        assert bp is not None

        bp.apply_snapshot_for_test(
            BluetoothSnapshot(
                controller=BluetoothController(address="AA:BB:CC:DD:EE:FF", name="GEM", alias="GEM", powered=True, discoverable=False, present=True),
                devices=[
                    BluetoothDevice(mac="11:22:33:44:55:01", name="Lab Mouse", icon="input-mouse", paired=True, trusted=True, connected=True, battery_pct=100),
                    BluetoothDevice(mac="11:22:33:44:55:02", name="Studio Headphones", icon="audio-headphones", paired=True, connected=False),
                    BluetoothDevice(mac="11:22:33:44:55:03", name="Nearby Keyboard", icon="input-keyboard", paired=False, connected=False),
                ],
            )
        )
        pump(timeout=0.05)
        assert bp._status_sub_lbl.get_text() == "1 Connected"
        assert bp._bt_switch.get_active() is True
        # 3 device rows + 2 hairline separators
        assert len(bp._devices_group.get_children()) == 5

        # Bluetooth turned off -> clean empty state
        bp.apply_snapshot_for_test(
            BluetoothSnapshot(
                controller=BluetoothController(address="AA:BB:CC:DD:EE:FF", name="GEM", alias="GEM", powered=False, present=True),
                devices=[],
            )
        )
        pump(timeout=0.04)
        assert bp._status_sub_lbl.get_text() == "Off"
        assert bp._bt_switch.get_active() is False
        assert len(bp._devices_group.get_children()) == 1
    finally:
        win.destroy()
        pump(timeout=0.05)
