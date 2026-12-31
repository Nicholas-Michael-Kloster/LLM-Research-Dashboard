"""Unit and GTK3 integration tests for Ubuntu-style #2 Network Settings Panel."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from caustic.gem_network_settings import (
    BluetoothNetDevice,
    NetworkSnapshot,
    ProxyConfig,
    VpnProfile,
    WiredDevice,
    detect_vpn_import_type,
    format_gsettings_strv,
    parse_bluetooth_device_names,
    parse_gsettings_int,
    parse_gsettings_string,
    parse_gsettings_strv,
    parse_network_device_details,
    parse_network_devices,
    parse_vpn_connections,
    proxy_mode_label,
)


def test_network_module_hygiene() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_network_settings.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt


def test_parse_bluetooth_names_and_network_devices() -> None:
    bt_raw = "\n".join(
        [
            "Device AA:BB:CC:DD:EE:01 RetroPhone",
            "Device 11:22:33:44:55:66 StudioHeadphones",
        ]
    )
    bt_names = parse_bluetooth_device_names(bt_raw)
    assert bt_names["AA:BB:CC:DD:EE:01"] == "RetroPhone"

    dev_raw = "\n".join(
        [
            "enp3s0:ethernet:connected:Wired connection 1",
            "wlp0s20f3:wifi:connected:LabWifi",
            r"AA\:BB\:CC\:DD\:EE\:01:bt:disconnected:",
            "lo:loopback:connected (externally):lo",
        ]
    )
    wired, bt_devs = parse_network_devices(dev_raw, bt_names)
    assert len(wired) == 1
    assert wired[0].device == "enp3s0"
    assert wired[0].connected is True
    assert wired[0].connection == "Wired connection 1"

    assert len(bt_devs) == 1
    assert bt_devs[0].mac == "AA:BB:CC:DD:EE:01"
    assert bt_devs[0].name == "RetroPhone"
    assert bt_devs[0].connected is False


def test_parse_vpn_connections_and_import_types() -> None:
    con_raw = "\n".join(
        [
            "Office-WG:u-wg:wireguard:yes:wg0",
            "Backup-OVPN:u-ov:vpn:no:--",
            "LabWifi:u-wifi:802-11-wireless:yes:wlan0",
        ]
    )
    vpns = parse_vpn_connections(con_raw)
    assert [v.name for v in vpns] == ["Office-WG", "Backup-OVPN"]
    assert vpns[0].active is True
    assert vpns[0].vpn_type == "wireguard"
    assert vpns[1].active is False
    assert vpns[1].vpn_type == "vpn"

    assert detect_vpn_import_type("/tmp/tunnel.conf") == "wireguard"
    assert detect_vpn_import_type("/tmp/client.ovpn") == "openvpn"


def test_gsettings_proxy_parsers_and_details() -> None:
    assert proxy_mode_label("none") == "Off"
    assert proxy_mode_label("manual") == "Manual"
    assert proxy_mode_label("auto") == "Automatic"
    assert parse_gsettings_string("'none'") == "none"
    assert parse_gsettings_int("8790") == 8790
    assert parse_gsettings_int("99999") == 65535
    assert parse_gsettings_strv("['localhost', '127.0.0.0/8', '::1']") == ["localhost", "127.0.0.0/8", "::1"]
    assert parse_gsettings_strv("@as []") == []
    assert format_gsettings_strv(["localhost", "::1"]) == "['localhost', '::1']"
    assert format_gsettings_strv([]) == "@as []"

    det = parse_network_device_details(
        "\n".join(
            [
                "GENERAL.DEVICE:enp3s0",
                "GENERAL.CONNECTION:Wired connection 1",
                "GENERAL.STATE:100 (connected)",
                "GENERAL.HWADDR:AA:BB:CC:00:11:22",
                "IP4.ADDRESS[1]:10.0.0.12/24",
                "IP4.GATEWAY:10.0.0.1",
                "IP4.DNS[1]:10.0.0.1",
                "IP6.ADDRESS[1]:2001:db8::12/64",
            ]
        ),
        "connection.autoconnect:no\n",
    )
    assert det["ipv4"] == "10.0.0.12"
    assert det["gateway4"] == "10.0.0.1"
    assert det["dns4"] == ["10.0.0.1"]
    assert det["ipv6"] == ["2001:db8::12"]
    assert det["autoconnect"] is False


def test_gtk_ubuntu_network_settings_panel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_net")
    win = CausticWindow(sess)
    try:
        win.show_all()
        win.activate_shell_app("settings")
        pump(timeout=0.10)

        sv = win.gem_settings_view
        sv.select_category("network")
        pump(timeout=0.08)
        assert sv.stack.get_visible_child_name() == "network"

        np = sv._network_panel
        assert np is not None

        # Match Ubuntu screenshot state: 0 wired, 1 BT PAN device, 0 VPNs, Proxy Off
        np.apply_snapshot_for_test(
            NetworkSnapshot(
                wired_devices=[],
                bluetooth_devices=[BluetoothNetDevice(mac="AA:BB:CC:DD:EE:01", name="RetroPhone", connected=False)],
                vpn_profiles=[],
                proxy=ProxyConfig(mode="none"),
            )
        )
        pump(timeout=0.05)
        assert np._wired_section.get_visible() is False
        assert np._bt_section.get_visible() is True
        assert len(np._bt_group.get_children()) == 1
        assert len(np._vpn_group.get_children()) == 1
        assert np._proxy_val_lbl.get_text() == "Off"

        # With Wired + VPNs + Manual Proxy active
        np.apply_snapshot_for_test(
            NetworkSnapshot(
                wired_devices=[WiredDevice(device="enp3s0", state="connected", connection="Ethernet", connected=True)],
                bluetooth_devices=[],
                vpn_profiles=[
                    VpnProfile(name="Lab-WireGuard", uuid="u1", vpn_type="wireguard", autoconnect=True, active=True, device="wg0"),
                    VpnProfile(name="Work-OVPN", uuid="u2", vpn_type="vpn", autoconnect=False, active=False),
                ],
                proxy=ProxyConfig(mode="manual", http_host="127.0.0.1", http_port=8790),
            )
        )
        pump(timeout=0.05)
        assert np._wired_section.get_visible() is True
        assert np._bt_section.get_visible() is False
        # 2 VPN rows + 1 hairline divider
        assert len(np._vpn_group.get_children()) == 3
        assert np._proxy_val_lbl.get_text() == "Manual"
    finally:
        win.destroy()
        pump(timeout=0.05)
