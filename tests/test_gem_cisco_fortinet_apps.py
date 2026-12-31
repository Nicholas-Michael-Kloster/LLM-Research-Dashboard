"""Comprehensive tests for Cisco & Fortinet GEM Apps, Settings Network VPN, App Center, and BYOI KVM Lab."""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct

import pytest

from caustic.cli import main as cli_main
from caustic.gem_app_store_registry import BUNDLED_CATALOG_PATH, verify_catalog_document
from caustic.gem_icon_packs import BUILTIN_BRAND_ICON_FILES, GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_netsec_apps import (
    BYOI_ZERO_REDISTRIBUTION_NOTICE,
    FREE_NETSEC_TOOLS,
    NETSEC_LAB_CSS,
    EnterpriseVpnProfile,
    build_isolated_kvm_plan,
    build_vpn_connect_argv,
    classify_appliance_filename,
    delete_enterprise_vpn_profile,
    inspect_appliance_image,
    load_enterprise_vpn_profiles,
    probe_netsec_environment,
    save_enterprise_vpn_profile,
    scan_local_appliance_images,
    validate_vpn_gateway,
)
from caustic.gem_network_settings import (
    VpnProfile,
    add_enterprise_vpn_profile,
    build_nmcli_enterprise_vpn_args,
    vpn_type_label,
)
from caustic.gem_os_apps_suite import OS_DESKTOP_APP_BY_ID
from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
from caustic.spatial_layout import app_role_cue, evaluate_spatial_layout


def _write_minimal_qcow2(path: Path, *, version: int = 3, virtual_size: int = 256 * 1024 * 1024) -> None:
    hdr = bytearray(72)
    hdr[0:4] = b"QFI\xfb"
    struct.pack_into(">I", hdr, 4, version)
    struct.pack_into(">Q", hdr, 24, virtual_size)
    path.write_bytes(bytes(hdr))


def test_netsec_module_hygiene_and_zero_redistribution_policy() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_netsec_apps.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "background-color" not in NETSEC_LAB_CSS.lower()
    assert "zero proprietary vendor firmware" in BYOI_ZERO_REDISTRIBUTION_NOTICE.lower()
    # Ensure zero private personal Drive folders are hardcoded in public source
    assert "Fortinet-Ablation" not in txt
    assert "research drive-october-10" not in txt
    assert len(FREE_NETSEC_TOOLS) >= 7


def test_cisco_and_fortinet_built_in_apps_and_store_catalog_sealed() -> None:
    for aid in ("cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex", "cisco_cml", "netsec_lab"):
        assert aid in GEM_APP_BY_ID
        assert aid in OS_DESKTOP_APP_BY_ID
        assert aid in BUILTIN_BRAND_ICON_FILES
        assert app_role_cue(aid) != ""
        for pack in GEM_ICON_PACKS:
            surf = render_packed_app_icon(aid, GEM_APP_BY_ID[aid].accent, size=44, scale=2, pack_id=pack.id)
            assert surf.get_width() == 88 and surf.get_height() == 88
            assert any(b != 0 for b in bytes(surf.get_data()))

    assert any(s.id == "cisco_vpn" for s in filter_app_catalog("cisco asa"))
    assert any(s.id == "cisco_webex" for s in filter_app_catalog("webex"))
    assert any(s.id == "cisco_cml" for s in filter_app_catalog("modeling labs"))
    assert any(s.id == "forticlient_vpn" for s in filter_app_catalog("forticlient"))
    assert any(s.id == "cisco_packet_tracer" for s in filter_app_catalog("packet tracer"))
    assert any(s.id == "netsec_lab" for s in filter_app_catalog("fortigate kvm"))

    # Bundled App Center catalog contains all 9 free Cisco/Fortinet optional store apps, sealed SHA-384
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    store_ids = {e.app_id for e in ver["entries"]}
    for sid in (
        "cisco_talos", "cisco_devnet", "cisco_meraki", "cisco_duo",
        "cisco_umbrella", "cisco_thousandeyes", "cisco_u",
        "fortiguard_labs", "fortinet_docs",
    ):
        assert sid in store_ids
        assert sid in BUILTIN_BRAND_ICON_FILES

    spatial = evaluate_spatial_layout()
    assert spatial["laws_passed_count"] == 9
    assert spatial["all_invariants_passed"] is True


def test_vpn_gateway_validation_profile_persistence_and_nmcli_builders(tmp_path: Path) -> None:
    ok, gw = validate_vpn_gateway("https://vpn.example.org/portal")
    assert ok is True and gw == "vpn.example.org"

    for bad in ("", "-badflag", "vpn.example.org; rm -rf /", "http://insecure.example.org", "bad host name"):
        ok_b, _ = validate_vpn_gateway(bad)
        assert ok_b is False, f"Should reject malformed gateway {bad!r}"

    pfile = tmp_path / "vpn_profiles.json"
    res1 = save_enterprise_vpn_profile(
        name="Corp Cisco ASA",
        vendor="cisco_anyconnect",
        gateway="asa.example.org",
        port=443,
        username="analyst",
        authgroup="VPN-Staff",
        servercert="pin-sha256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        profiles_path=pfile,
    )
    assert res1["ok"] is True, res1
    assert (pfile.stat().st_mode & 0o777) == 0o600
    raw_doc = json.loads(pfile.read_text(encoding="utf-8"))
    assert raw_doc["passwords_stored"] is False

    res2 = save_enterprise_vpn_profile(
        name="Lab FortiGate",
        vendor="fortinet_ssl",
        gateway="fgt.example.org",
        port=10443,
        username="secops",
        authgroup="lab-realm",
        client_backend="openconnect",
        profiles_path=pfile,
    )
    assert res2["ok"] is True, res2

    loaded = load_enterprise_vpn_profiles(pfile)
    assert len(loaded) == 2

    cisco_prof = next(p for p in loaded if p.vendor == "cisco_anyconnect")
    forti_prof = next(p for p in loaded if p.vendor == "fortinet_ssl")
    c_argv = build_vpn_connect_argv(cisco_prof, use_sudo=False)
    f_argv = build_vpn_connect_argv(forti_prof, use_sudo=False)
    assert c_argv[0] == "openconnect" and "--protocol=anyconnect" in c_argv and "asa.example.org" in c_argv
    assert f_argv[0] == "openconnect" and "--protocol=fortinet" in f_argv and "fgt.example.org:10443" in f_argv

    forti_ofv = EnterpriseVpnProfile(
        profile_id="ofv_lab",
        name="OFV Lab",
        vendor="fortinet_ssl",
        gateway="fgt.example.org",
        port=10443,
        username="secops",
        authgroup="lab",
        client_backend="openfortivpn",
    )
    ofv_argv = build_vpn_connect_argv(forti_ofv, use_sudo=False)
    assert ofv_argv[0] == "openfortivpn" and "fgt.example.org:10443" in ofv_argv and "--realm" in ofv_argv

    # Settings -> Network nmcli builder & test-guarded execution
    ok_nm, argv_nm = build_nmcli_enterprise_vpn_args(
        name="FortiGate Lab",
        gateway="fgt.example.org",
        protocol="fortinet",
        port=10443,
        username="secops",
    )
    assert ok_nm is True and isinstance(argv_nm, list)
    assert "vpn-type" in argv_nm and "openconnect" in argv_nm
    assert any("protocol=fortinet" in a and "gateway=fgt.example.org:10443" in a for a in argv_nm)

    ok_add, msg_add = add_enterprise_vpn_profile(name="Cisco ASA Lab", gateway="asa.example.org", protocol="anyconnect")
    assert ok_add is True and "test guarded" in msg_add.lower()
    assert vpn_type_label("vpn", "org.freedesktop.NetworkManager.openconnect") == "Cisco AnyConnect / ASA"
    assert vpn_type_label("vpn", "fortinet") == "Fortinet SSL-VPN"
    assert vpn_type_label("wireguard") == "WireGuard"

    del_res = delete_enterprise_vpn_profile(cisco_prof.profile_id, profiles_path=pfile)
    assert del_res["ok"] is True
    assert len(load_enterprise_vpn_profiles(pfile)) == 1


def test_byoi_appliance_inspection_and_loopback_only_kvm_overlay_plan(tmp_path: Path) -> None:
    imgs_dir = tmp_path / "byoi_imgs"
    ov_dir = tmp_path / "overlays"
    imgs_dir.mkdir()

    # Synthetic FortiGate-VM x86_64 QCOW2
    fgt_qcow = imgs_dir / "FGT_VM64_KVM-v7.4.12.M-build2902-FORTINET.qcow2"
    _write_minimal_qcow2(fgt_qcow, version=3, virtual_size=512 * 1024 * 1024)

    # Synthetic FortiGate-VM ARM64 QCOW2
    fgt_arm = imgs_dir / "FGT_ARM64_KVM-v8.0.0.F-build0167-FORTINET.qcow2"
    _write_minimal_qcow2(fgt_arm, version=3, virtual_size=512 * 1024 * 1024)

    # Synthetic Cisco ASA ELF firmware image
    asa_bin = imgs_dir / "asa9-16-4-84-smp-k8.bin"
    asa_bin.write_bytes(b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 120)

    assert classify_appliance_filename(fgt_qcow.name)[:2] == ("Fortinet", "FortiGate-VM (x86_64 KVM)")
    assert classify_appliance_filename("FFW_VM64_KVM-v8.0.0.F-build0167-FORTINET.qcow2")[:2] == (
        "Fortinet",
        "FortiFirewall-VM (x86_64 KVM)",
    )
    assert classify_appliance_filename(asa_bin.name)[:2] == ("Cisco", "Cisco ASA Firewall Firmware (LINA)")
    assert classify_appliance_filename("asav9-18-2.qcow2")[:2] == ("Cisco", "Cisco ASAv Virtual Firewall (KVM)")

    scanned = scan_local_appliance_images(imgs_dir, compute_sha384=True)
    assert len(scanned) == 3

    fgt_info = inspect_appliance_image(fgt_qcow, compute_sha384=True)
    assert fgt_info.image_format == "qcow2"
    assert fgt_info.bootable_kvm is True
    assert fgt_info.qcow2_version == 3
    assert len(fgt_info.sha384) == 96

    asa_info = inspect_appliance_image(asa_bin, compute_sha384=True)
    assert asa_info.image_format == "elf_bin"
    assert asa_info.bootable_kvm is False
    assert len(asa_info.sha384) == 96

    # x86_64 FortiGate QCOW2 produces strictly loopback-only overlay KVM plan
    plan = build_isolated_kvm_plan(fgt_qcow, overlays_dir=ov_dir, enable_kvm=True)
    assert plan["ok"] is True
    assert plan["loopback_only"] is True
    assert plan["overlay_path"].endswith(".overlay.qcow2")
    assert plan["overlay_path"] != str(fgt_qcow)
    assert "hostfwd=tcp:127.0.0.1:10022-:22" in plan["shell_preview"]
    assert "hostfwd=tcp:127.0.0.1:10443-:443" in plan["shell_preview"]
    assert "0.0.0.0" not in plan["shell_preview"]

    # Non-QCOW2 Cisco ASA .bin refuses direct KVM boot cleanly with guidance
    bad_plan = build_isolated_kvm_plan(asa_bin, overlays_dir=ov_dir)
    assert bad_plan["ok"] is False
    assert "qcow2" in bad_plan["error"].lower()

    # ARM64 QCOW2 refuses x86_64 KVM boot cleanly
    arm_plan = build_isolated_kvm_plan(fgt_arm, overlays_dir=ov_dir)
    assert arm_plan["ok"] is False


def test_cli_netsec_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env = probe_netsec_environment()
    assert env["constitutional"]["advisory_only"] is True

    assert cli_main(["netsec", "probe", "--json"]) == 0
    probe_out = json.loads(capsys.readouterr().out)
    assert probe_out["contract"] == "gem-netsec-lab/v1.0"
    assert "cisco" in probe_out and "fortinet" in probe_out and "kvm_lab" in probe_out

    pfile = tmp_path / "cli_vpns.json"
    assert cli_main([
        "netsec", "vpn-add",
        "--name", "CLI-FortiGate",
        "--vendor", "fortinet_ssl",
        "--gateway", "fgt.example.org",
        "--port", "10443",
        "--profiles-path", str(pfile),
        "--json",
    ]) == 0
    add_out = json.loads(capsys.readouterr().out)
    assert add_out["ok"] is True

    assert cli_main(["netsec", "vpn-list", "--profiles-path", str(pfile), "--json"]) == 0
    list_out = json.loads(capsys.readouterr().out)
    assert len(list_out["profiles"]) == 1

    qcow = tmp_path / "FGT_VM64_KVM-v8.0.0.F-build0167-FORTINET.qcow2"
    _write_minimal_qcow2(qcow)
    assert cli_main(["netsec", "inspect", str(qcow), "--json"]) == 0
    insp_out = json.loads(capsys.readouterr().out)
    assert insp_out["ok"] is True and insp_out["image"]["vendor"] == "Fortinet"

    assert cli_main(["netsec", "kvm-plan", str(qcow), "--json"]) == 0
    kvm_out = json.loads(capsys.readouterr().out)
    assert kvm_out["ok"] is True and kvm_out["loopback_only"] is True


def test_gtk3_netsec_lab_compartment_and_show_apps_activation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_netsec")
    win = CausticWindow(sess)
    try:
        win.show_all()
        pump(timeout=0.10)

        win.activate_shell_app("netsec_lab")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "netsec_lab"

        view = win.gem_netsec_lab_view
        view.set_mode("server")
        assert view._mode == "server"
        view.set_mode("tools")
        assert view._mode == "tools"
        view.set_mode("byoi")
        assert view._mode == "byoi"
        view.set_mode("vpn")
        assert view._mode == "vpn"

        # Clicking cisco_vpn / forticlient_vpn / cisco_webex / cisco_cml routes cleanly
        win.activate_shell_app("cisco_cml")
        pump(timeout=0.06)
        assert win.bp_stack.get_visible_child_name() == "netsec_lab"
        assert win.gem_netsec_lab_view._mode == "server"
        win.activate_shell_app("cisco_webex")
        pump(timeout=0.06)
        win.activate_shell_app("cisco_vpn")
        pump(timeout=0.06)
        win.activate_shell_app("forticlient_vpn")
        pump(timeout=0.06)
        win.activate_shell_app("cisco_packet_tracer")
        pump(timeout=0.06)
    finally:
        win.destroy()
        pump(timeout=0.05)


def test_live_cisco_virtual_server_restconf_console_and_multicore_stress() -> None:
    import socket
    import time
    import urllib.request
    from caustic.gem_cisco_server import (
        KVM_SERVER_PRESETS,
        CiscoLabServer,
        generate_ocserv_loopback_config,
        probe_host_compute_power,
        select_safe_overlay_dir,
    )

    src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_cisco_server.py"
    assert "\u2014" not in src.read_text(encoding="utf-8")
    assert len(KVM_SERVER_PRESETS) >= 5
    host = probe_host_compute_power()
    assert host["cpu_threads"] >= 1
    assert select_safe_overlay_dir()["path"]

    oc = generate_ocserv_loopback_config()
    assert "listen-host = 127.0.0.1" in oc
    assert "cisco-client-compat = true" in oc

    # Boot real ephemeral loopback RESTCONF + Cisco Console server + real multi-core IPsec/ACL workload
    srv = CiscoLabServer(restconf_port=0, console_port=0)
    try:
        st = srv.start(start_stress=True, workers=2)
        assert st["running"] is True
        assert st["loopback_only"] is True
        assert st["restconf_url"].startswith("http://127.0.0.1:")

        time.sleep(0.35)
        with urllib.request.urlopen(st["restconf_url"] + "restconf/data/Cisco-IOS-XE-native:native", timeout=3.0) as r:
            rc_data = json.loads(r.read().decode("utf-8"))
        assert rc_data["Cisco-IOS-XE-native:native"]["hostname"] == "gem-cisco-asa-core01"

        with urllib.request.urlopen(st["restconf_url"] + "api/telemetry/live", timeout=3.0) as r:
            tel = json.loads(r.read().decode("utf-8"))
        assert tel["dataplane"]["packets_classified"] > 0
        assert tel["dataplane"]["bytes_processed"] > 0
        assert tel["dataplane"]["throughput_gbps"] > 0.0

        # Connect live TCP console and execute Cisco CLI commands
        def _read_until_prompt(sock_obj: socket.socket) -> str:
            buf = ""
            while "gem-cisco-asa# " not in buf:
                chunk = sock_obj.recv(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="replace")
            return buf

        chost, cport_s = st["console_endpoint"].rsplit(":", 1)
        with socket.create_connection((chost, int(cport_s)), timeout=3.0) as sock:
            sock.settimeout(2.0)
            banner = _read_until_prompt(sock)
            assert "gem-cisco-asa#" in banner
            sock.sendall(b"show ip bgp summary\n")
            resp = _read_until_prompt(sock)
            assert "65100" in resp and "Established" in resp
            sock.sendall(b"show crypto ipsec sa\n")
            cresp = _read_until_prompt(sock)
            assert "Measured Throughput" in cresp
            sock.sendall(b"exit\n")
    finally:
        srv.stop()
        assert srv.is_running is False
