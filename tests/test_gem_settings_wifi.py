"""Unit and GTK3 integration tests for Ubuntu-style #1 Wi-Fi Settings Panel."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from caustic.gem_os_settings_panels import OS_SETTINGS_CSS
from caustic.gem_settings_adw import ADW_SETTINGS_CSS
from caustic.gem_wifi_settings import (
    SavedWifiProfile,
    WifiAccessPoint,
    WifiSnapshot,
    build_wifi_qr_uri,
    escape_wifi_qr_field,
    format_freq_band,
    parse_airplane_mode,
    parse_saved_wifi_connections,
    parse_show_password_output,
    parse_wifi_device_details,
    parse_wifi_device_status,
    parse_wifi_scan_lines,
    signal_icon_name,
    signal_quality_label,
    split_nmcli_terse,
)


def test_adw_and_wifi_modules_css_and_hygiene() -> None:
    assert "background-color" not in ADW_SETTINGS_CSS.lower()
    assert "background-color" not in OS_SETTINGS_CSS.lower()
    assert "\u2014" not in ADW_SETTINGS_CSS
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in ("gem_settings_adw.py", "gem_wifi_settings.py", "gem_os_settings_panels.py"):
        txt = (src_dir / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {fname}"


def test_split_nmcli_terse_handles_escaped_colons_and_bssid() -> None:
    line = r"*:Lab\:Net:72:866 Mbit/s:WPA2:5240 MHz:AA\:BB\:CC\:DD\:EE\:FF"
    parts = split_nmcli_terse(line)
    assert parts == ["*", "Lab:Net", "72", "866 Mbit/s", "WPA2", "5240 MHz", "AA:BB:CC:DD:EE:FF"]


def test_parse_wifi_scan_deduplicates_prefers_active_and_counts_hidden() -> None:
    raw = "\n".join(
        [
            r" :OfficeNet:98:300 Mbit/s:WPA2:2412 MHz:11\:22\:33\:44\:55\:66",
            r"*:OfficeNet:71:1170 Mbit/s:WPA2:5240 MHz:11\:22\:33\:44\:55\:77",
            r" :GuestOpen:64:144 Mbit/s:--:2437 MHz:AA\:BB\:CC\:00\:00\:01",
            r" :Lab5G:85:866 Mbit/s:WPA3:5745 MHz:AA\:BB\:CC\:00\:00\:02",
            r" :Lab5G:42:144 Mbit/s:WPA3:2412 MHz:AA\:BB\:CC\:00\:00\:03",
            r" ::45:130 Mbit/s:WPA2:5200 MHz:FA\:E2\:C6\:AA\:8F\:0A",
            r" :--:39:130 Mbit/s:WPA2:2462 MHz:FA\:E2\:C6\:AA\:8F\:0B",
        ]
    )
    aps, hidden = parse_wifi_scan_lines(raw, saved_ssids={"OfficeNet", "Lab5G"})
    assert hidden == 2
    assert [a.ssid for a in aps] == ["OfficeNet", "Lab5G", "GuestOpen"]
    # Connected AP must stay pinned first and retain connected 5 GHz BSSID metrics
    assert aps[0].in_use is True
    assert aps[0].band == "5 GHz"
    assert aps[0].rate == "1170 Mbit/s"
    assert aps[0].is_saved is True
    # Duplicate SSID picks strongest signal (85 over 42)
    assert aps[1].signal == 85
    assert aps[1].encrypted is True
    # Open network marks encrypted=False
    assert aps[2].encrypted is False
    assert aps[2].is_saved is False


def test_parse_saved_wifi_connections_and_device_status() -> None:
    dev_raw = "\n".join(
        [
            "wlan0:wifi:connected:OfficeNet",
            "eth0:ethernet:unavailable:",
            "lo:loopback:connected (externally):lo",
        ]
    )
    assert parse_wifi_device_status(dev_raw) == ("wlan0", "connected", "OfficeNet")

    con_raw = "\n".join(
        [
            "OfficeNet:uuid-1:802-11-wireless:yes:wlan0",
            "Wired connection 1:uuid-2:802-3-ethernet:yes:--",
            "CafeWifi:uuid-3:802-11-wireless:no:--",
            "AlphaLab:uuid-4:802-11-wireless:yes:--",
        ]
    )
    saved = parse_saved_wifi_connections(con_raw)
    assert [p.name for p in saved] == ["OfficeNet", "AlphaLab", "CafeWifi"]
    assert saved[0].active is True
    assert saved[1].autoconnect is True
    assert saved[2].autoconnect is False


def test_parse_airplane_mode_details_and_qr_uri() -> None:
    rf_off = '{"rfkilldevices":[{"type":"bluetooth","soft":"unblocked"},{"type":"wlan","soft":"unblocked"}]}'
    rf_on = '{"rfkilldevices":[{"type":"bluetooth","soft":"blocked"},{"type":"wlan","soft":"blocked"}]}'
    assert parse_airplane_mode(rf_off) is False
    assert parse_airplane_mode(rf_on) is True
    assert parse_airplane_mode("", "disabled:disabled") is True
    assert parse_airplane_mode("", "enabled:disabled") is False

    ap = WifiAccessPoint(ssid="OfficeNet", signal=82, security="WPA2", encrypted=True, freq="5240 MHz", band="5 GHz", rate="1170 Mbit/s", in_use=True)
    dev_raw = "\n".join(
        [
            "GENERAL.CONNECTION:OfficeNet",
            "GENERAL.STATE:100 (connected)",
            "GENERAL.HWADDR:AA:BB:CC:DD:EE:FF",
            "IP4.ADDRESS[1]:192.168.10.25/24",
            "IP4.GATEWAY:192.168.10.1",
            "IP4.DNS[1]:192.168.10.1",
            "IP6.ADDRESS[1]:2001:db8::25/64",
            "IP6.ADDRESS[2]:fe80::1/64",
        ]
    )
    con_raw = "\n".join(
        [
            "connection.autoconnect:yes",
            "802-11-wireless.mode:infrastructure",
            "802-11-wireless-security.key-mgmt:wpa-psk",
        ]
    )
    det = parse_wifi_device_details(dev_raw, con_raw, device="wlan0", active_ap=ap)
    assert det.ipv4 == "192.168.10.25"
    assert det.gateway4 == "192.168.10.1"
    assert det.dns4 == ["192.168.10.1"]
    assert det.ipv6 == ["2001:db8::25"]
    assert det.autoconnect is True
    assert det.hwaddr == "AA:BB:CC:DD:EE:FF"

    assert format_freq_band("2412 MHz") == "2.4 GHz"
    assert format_freq_band("5240 MHz") == "5 GHz"
    assert format_freq_band("6175 MHz") == "6 GHz"
    assert signal_icon_name(90) == "network-wireless-signal-excellent-symbolic"
    assert signal_icon_name(60) == "network-wireless-signal-good-symbolic"
    assert signal_icon_name(35) == "network-wireless-signal-ok-symbolic"
    assert signal_icon_name(12) == "network-wireless-signal-weak-symbolic"
    assert "Excellent" in signal_quality_label(85)

    assert escape_wifi_qr_field(r'A;B:C"D') == r'A\;B\:C\"D'
    assert build_wifi_qr_uri("My;Net", "sec:ret", "WPA2") == r"WIFI:T:WPA;S:My\;Net;P:sec\:ret;;"
    assert build_wifi_qr_uri("OpenCafe", "", "Open") == "WIFI:T:nopass;S:OpenCafe;P:;;"
    parsed_qr = parse_show_password_output("SSID: DemoNet\nSecurity: WPA\nPassword: demo-pass-value\n")
    assert parsed_qr == {"ssid": "DemoNet", "security": "WPA", "password": "demo-pass-value"}


def test_gtk_ubuntu_wifi_settings_panel_and_sidebar_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_wifi")
    win = CausticWindow(sess)
    try:
        win.show_all()
        win.activate_shell_app("settings")
        pump(timeout=0.12)

        sv = win.gem_settings_view
        # Settings opens directly on #1 Wi-Fi
        assert sv.stack.get_visible_child_name() == "wifi"
        wp = sv._wifi_panel
        assert wp is not None

        snap = WifiSnapshot(
            adapter="wlan0",
            adapter_state="connected",
            active_connection="LabMesh",
            wifi_enabled=True,
            airplane_mode=False,
            access_points=[
                WifiAccessPoint(ssid="LabMesh", signal=88, security="WPA2", encrypted=True, freq="5240 MHz", band="5 GHz", rate="1170 Mbit/s", in_use=True, is_saved=True),
                WifiAccessPoint(ssid="Neighbor5G", signal=65, security="WPA2", encrypted=True, freq="5745 MHz", band="5 GHz", is_saved=False),
                WifiAccessPoint(ssid="OpenLobby", signal=40, security="", encrypted=False, freq="2412 MHz", band="2.4 GHz", is_saved=False),
            ],
            saved_profiles=[
                SavedWifiProfile(name="LabMesh", uuid="u1", autoconnect=True, active=True, device="wlan0"),
                SavedWifiProfile(name="StudioWifi", uuid="u2", autoconnect=False, active=False),
            ],
        )
        wp.apply_snapshot_for_test(snap)
        pump(timeout=0.05)

        assert wp._status_sub_lbl.get_text() == "Connected"
        assert wp._wifi_switch.get_active() is True
        assert wp._airplane_switch.get_active() is False
        # 3 network rows + 2 hairline separators inside Visible Networks group
        assert len(wp._networks_group.get_children()) == 5

        # Switch to Saved Networks sub-page and back
        wp._open_saved_subpage()
        assert wp.widget.get_visible_child_name() == "saved"
        assert "2 saved" in wp._saved_sub_lbl.get_text()
        wp._back_to_main()
        assert wp.widget.get_visible_child_name() == "main"

        # Airplane Mode renders empty card cleanly
        wp.apply_snapshot_for_test(WifiSnapshot(adapter="wlan0", wifi_enabled=False, airplane_mode=True))
        assert wp._status_sub_lbl.get_text() == "Airplane Mode"
        assert wp._airplane_switch.get_active() is True

        # Sidebar Search filters categories dynamically and restores on clear
        sv._rail_search_toggle.set_active(True)
        sv._rail_search_entry.set_text("power")
        pump(timeout=0.04)
        assert sv._nav_buttons["power"].get_visible() is True
        assert sv._nav_buttons["wifi"].get_visible() is False
        sv._rail_search_toggle.set_active(False)
        pump(timeout=0.04)
        assert sv._nav_buttons["wifi"].get_visible() is True
    finally:
        win.destroy()
        pump(timeout=0.05)
