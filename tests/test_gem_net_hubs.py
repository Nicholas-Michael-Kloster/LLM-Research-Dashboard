"""Comprehensive tests for Cisco, Fortinet, DARPA Internet (GEM-N), Camera/FW Vault & shared GDriveVaultBridge."""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct

import pytest

from caustic.cli import main as cli_main
from caustic.desktop_install import install_desktop_integration
from caustic.gem_cisco import (
    CISCO_CONTRACT,
    CiscoHubEngine,
    classify_cisco_gdrive_category,
    render_gem_cisco_icon_png,
    render_gem_cisco_icon_svg,
)
from caustic.gem_darpa_internet import (
    DARPA_INTERNET_CONTRACT,
    DarpaInternetEngine,
    DarpaInternetSimulator,
    classify_camera_fw_gdrive_category,
    render_gem_darpa_internet_icon_png,
    render_gem_darpa_internet_icon_svg,
)
from caustic.gem_fortinet import (
    FORTINET_CONTRACT,
    FortinetHubEngine,
    SAMPLE_FORTIOS_POLICY,
    audit_fortios_policy_config,
    classify_firmware_magic,
    classify_fortinet_gdrive_category,
    render_gem_fortinet_icon_png,
    render_gem_fortinet_icon_svg,
)
from caustic.gem_icon_packs import BUILTIN_APP_ICON_FILES
from caustic.gem_mcp_server import call_mcp_tool, list_mcp_tools
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.gem_panel_pt import PANEL_PT_BY_ID
from caustic.spatial_layout import AI_AND_WEB_APP_IDS, ALL_GEM_PAGE_IDS

ROOT = Path(__file__).resolve().parent.parent


def test_net_hubs_hygiene_privacy_and_constitutional() -> None:
    files = [
        "src/caustic/gem_gdrive_vault.py",
        "src/caustic/gem_cisco.py",
        "src/caustic/gem_cisco_app_view.py",
        "src/caustic/gem_fortinet.py",
        "src/caustic/gem_fortinet_app_view.py",
        "src/caustic/gem_darpa_internet.py",
        "src/caustic/gem_darpa_internet_app_view.py",
    ]
    for rel in files:
        txt = (ROOT / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"em dash in {rel}"
        assert "/home/" + "cowboy" not in txt, f"hardcoded home in {rel}"
        assert "GEM " + "Dashboard" not in txt, f"legacy name in {rel}"
        assert "04 - Security, RE" not in txt, f"private Drive path in {rel}"
        if not rel.endswith("_view.py") and not rel.endswith("gem_gdrive_vault.py"):
            assert "from gi.repository" not in txt


def test_cisco_fortinet_and_darpa_core_logic(tmp_path: Path) -> None:
    # Cisco engine
    c_eng = CiscoHubEngine(data_dir=tmp_path / "cisco")
    c_inv = c_eng.build_inventory()
    assert c_inv["contract"] == CISCO_CONTRACT
    assert c_inv["counts"]["gem_subsystems"] == 5
    assert c_inv["constitutional"]["advisory_only"] is True
    cli_r = c_eng.run_cli_command("show version")
    assert cli_r["ok"] is True and len(cli_r["output"]) > 20
    assert classify_cisco_gdrive_category("cisco-asa/lina/asa.bin") == "lina_asa"
    assert classify_cisco_gdrive_category("ucs-hyperflex/hxdp.iso") == "hyperflex_ucs"

    # Fortinet engine + 0-token FortiOS policy shadowing auditor + firmware magic
    f_eng = FortinetHubEngine(data_dir=tmp_path / "fortinet")
    f_inv = f_eng.build_inventory()
    assert f_inv["contract"] == FORTINET_CONTRACT
    assert f_inv["counts"]["product_families"] == 21
    aud = audit_fortios_policy_config(SAMPLE_FORTIOS_POLICY)
    assert aud["ok"] is True and aud["rules_parsed"] == 2
    codes = {x["code"] for x in aud["findings"]}
    assert {"FG-ANY-ALL-ACCEPT", "FG-RULE-SHADOWED", "FG-LOG-DISABLED"} <= codes
    assert classify_firmware_magic(b"FGT60F-header")["format"] == "Fortinet FortiOS image header"
    assert classify_firmware_magic(b"hsqs\x00\x00")["format"] == "SquashFS filesystem"
    assert classify_fortinet_gdrive_category("fortinet-vault/FortiGate/x.out") == "fortigate"

    # DARPA Internet (GEM-N) simulator: ARPANET routing, link-cut rerouting, TCP AIMD, BGP RPKI, DNS
    sim = DarpaInternetSimulator()
    r1 = sim.route_packet("IMP-1-UCLA", "EDGE-GEM-N")
    assert r1["ok"] is True and r1["halbwachs_invariants"]["never_route_loop"] is True
    assert r1["kloster_a_tau_routes"] >= 1
    sim.set_link_state("IMP-3-UCSB", "IXP-DARPA-CORE", False)
    r2 = sim.route_packet("IMP-1-UCLA", "EDGE-GEM-N")
    assert r2["ok"] is True and "IMP-3-UCSB" not in r2["path"][1:-1]
    tcp = sim.simulate_tcp_aimd(rtts=8, loss_at_rtt=5)
    assert len(tcp["handshake"]) == 3 and tcp["trace"][4]["event"] == "3-DUP-ACK_FAST_RECOVERY"
    bgp_ok = sim.validate_bgp_announcement("10.196.9.0/24", 64501, [64512, 64501])
    bgp_hijack = sim.validate_bgp_announcement("10.196.9.0/24", 64999, [64512, 64999])
    assert bgp_ok["route_accepted"] is True and bgp_hijack["route_accepted"] is False
    dns = sim.trace_dns_resolution("www.nuclide-research.com")
    assert dns["ok"] is True and len(dns["steps"]) == 4
    assert classify_camera_fw_gdrive_category("AXIS/AXISCameraStationPro_SBOM.zip") == "axis_camera"

    d_eng = DarpaInternetEngine(data_dir=tmp_path / "darpa")
    assert d_eng.build_inventory()["contract"] == DARPA_INTERNET_CONTRACT


def test_icons_desktop_shell_cli_and_mcp(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for aid, dos in (("cisco", "CISCOPT"), ("fortinet", "FORTIPT"), ("darpa_internet", "DARPAPT")):
        assert aid not in GEM_APP_BY_ID  # Optional App Store Catalog apps (zero default Canvas clutter)
        assert aid in ALL_GEM_PAGE_IDS
        assert aid in PANEL_PT_BY_ID and PANEL_PT_BY_ID[aid].dos_name == dos
        assert aid in BUILTIN_APP_ICON_FILES and BUILTIN_APP_ICON_FILES[aid].is_file()

    # App Store Catalog verification: Available -> Install (0 Canvas push) -> Offload -> Restore
    from caustic.gem_app_store_registry import BUNDLED_CATALOG_PATH, GemAppStoreRegistry, verify_catalog_document

    cat_raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(cat_raw)
    assert ver["ok"] is True, ver
    by_aid = {e.app_id: e for e in ver["entries"]}
    assert {"cisco", "fortinet", "darpa_internet"} <= set(by_aid.keys())
    for aid in ("cisco", "fortinet", "darpa_internet"):
        assert by_aid[aid].default_on_canvas is False

    reg = GemAppStoreRegistry(store_root=tmp_path / "store")
    for aid in ("cisco", "fortinet", "darpa_internet"):
        assert reg.app_state(aid) == "available"
        inst_res = reg.install_store_app(aid)
        assert inst_res["ok"] is True and inst_res["added_to_canvas"] is False
        assert reg.app_state(aid) == "installed"
        off_res = reg.offload_app(aid)
        assert off_res["ok"] is True and off_res["user_data_preserved"] is True
        assert reg.app_state(aid) == "offloaded"
        rest_res = reg.restore_app(aid)
        assert rest_res["ok"] is True and reg.app_state(aid) == "installed"

    # Zero generic fallback icons across all 75 Store Catalog apps + 4-vault unifier CLI
    icon_src = (ROOT / "src" / "caustic" / "gem_icon_packs.py").read_text(encoding="utf-8")
    for entry in ver["entries"]:
        aid = entry.app_id
        assert (aid in BUILTIN_APP_ICON_FILES) or (f'"{aid}"' in icon_src) or (f"'{aid}'" in icon_src), f"Missing bespoke icon for {aid}"

    from caustic.gem_gdrive_vault import (
        GDriveVaultBridge,
        unified_drive_vaults_search,
        unified_drive_vaults_status,
    )
    import re as _re

    (tmp_path / "v1").mkdir(parents=True, exist_ok=True)
    (tmp_path / "v2").mkdir(parents=True, exist_ok=True)
    b1 = GDriveVaultBridge(slug="v1", contract="t/1", path_regex=_re.compile("."), classifier=lambda _: "c", categories=(("all", "All"),), data_dir=tmp_path / "v1")
    b2 = GDriveVaultBridge(slug="v2", contract="t/1", path_regex=_re.compile("."), classifier=lambda _: "c", categories=(("all", "All"),), data_dir=tmp_path / "v2")
    (tmp_path / "v1" / "gdrive_v1_index.json").write_text(json.dumps({
        "synced": True, "roots": [{"path": "R1"}], "total_items": 1, "total_files": 1, "total_dirs": 0, "total_bytes": 100,
        "items": [{"path": "R1/cisco_asa.bin", "name": "cisco_asa.bin", "is_dir": False, "size_bytes": 100, "size_human": "100 B", "category": "c"}],
    }), encoding="utf-8")
    (tmp_path / "v2" / "gdrive_v2_index.json").write_text(json.dumps({
        "synced": True, "roots": [{"path": "R2"}], "total_items": 1, "total_files": 1, "total_dirs": 0, "total_bytes": 200,
        "items": [{"path": "R2/forti_cfg.conf", "name": "forti_cfg.conf", "is_dir": False, "size_bytes": 200, "size_human": "200 B", "category": "c"}],
    }), encoding="utf-8")
    ust = unified_drive_vaults_status([("ibm", b1), ("fortinet", b2)])
    assert ust["ok"] is True and ust["total_items"] == 2 and ust["total_bytes"] == 300
    usr = unified_drive_vaults_search("forti", vault_bridges=[("ibm", b1), ("fortinet", b2)])
    assert usr["ok"] is True and usr["total_matches"] == 1 and usr["items"][0]["vault"] == "fortinet"

    for svg_fn, png_fn, nm in (
        (render_gem_cisco_icon_svg, render_gem_cisco_icon_png, "cisco"),
        (render_gem_fortinet_icon_svg, render_gem_fortinet_icon_png, "fortinet"),
        (render_gem_darpa_internet_icon_svg, render_gem_darpa_internet_icon_png, "darpa"),
    ):
        assert "<svg" in svg_fn()
        p = png_fn(64, tmp_path / f"{nm}.png")
        raw = p.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", raw[16:24]) == (64, 64)

    inst = install_desktop_integration(data_home=tmp_path / "xdg")
    for k in ("cisco", "fortinet", "darpa_internet"):
        assert Path(inst[k]["desktop_file"]).is_file()
        assert len(inst[k]["png_icons"]) == 6

    # CLI checks
    assert cli_main(["cisco", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert cli_main(["fortinet", "audit-policy"]) == 0
    assert json.loads(capsys.readouterr().out)["finding_count"] >= 3
    assert cli_main(["internet", "route"]) == 0
    assert json.loads(capsys.readouterr().out)["reachable"] is True

    # MCP checks
    names = {t["name"] for t in list_mcp_tools()}
    assert {"gem_cisco", "gem_fortinet", "gem_darpa_internet"} <= names
    for tool, args in (
        ("gem_cisco", {"action": "cli", "command": "show version"}),
        ("gem_fortinet", {"action": "audit_policy"}),
        ("gem_darpa_internet", {"action": "bgp", "origin_asn": 64999}),
    ):
        env = call_mcp_tool(tool, args)
        assert env["isError"] is False
        assert json.loads(env["content"][0]["text"])["ok"] is True


def test_gtk3_compartments_and_caustic_window(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No graphical display available")
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from caustic.events import CausticSession
    from caustic.gem_cisco_app_view import GemCiscoAppView
    from caustic.gem_darpa_internet_app_view import GemDarpaInternetAppView
    from caustic.gem_fortinet_app_view import GemFortinetAppView
    from caustic.gtk_app import CausticWindow

    cv = GemCiscoAppView(engine=CiscoHubEngine(data_dir=tmp_path / "c_ui"))
    for tab in ("overview", "gdrive", "server", "ablation"):
        cv.switch_tab(tab)
        assert cv.stack.get_visible_child_name() == tab

    fv = GemFortinetAppView(engine=FortinetHubEngine(data_dir=tmp_path / "f_ui"))
    for tab in ("overview", "gdrive", "ablation", "policy"):
        fv.switch_tab(tab)
        assert fv.stack.get_visible_child_name() == tab

    dv = GemDarpaInternetAppView(engine=DarpaInternetEngine(data_dir=tmp_path / "d_ui"))
    for tab in ("atlas", "sim", "camera_fw", "bridge"):
        dv.switch_tab(tab)
        assert dv.stack.get_visible_child_name() == tab

    from caustic import gem_app_store_registry as reg_mod
    from caustic import gem_app_store_view as store_mod

    cfg_dir = tmp_path / "cfg_all"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    old_store_root = reg_mod.DEFAULT_STORE_ROOT
    old_view_store_root = store_mod.DEFAULT_STORE_ROOT
    old_offloaded = store_mod.OFFLOADED_STORE_PATH
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    reg_mod.DEFAULT_STORE_ROOT = tmp_path / "win_store"
    store_mod.DEFAULT_STORE_ROOT = tmp_path / "win_store"
    store_mod.OFFLOADED_STORE_PATH = tmp_path / "offloaded_apps.json"
    win = CausticWindow(CausticSession(session_dir=tmp_path / "sess_all"), embed_terminal=False)
    try:
        before_canvas = list(win._get_shell_prefs()["shell_canvas_icons"])
        for aid in ("cisco", "fortinet", "darpa_internet"):
            # Install from App Store -> zero forced Canvas clutter, then open native GTK3 panel
            inst = win.install_store_app(aid)
            assert inst["ok"] is True and inst["added_to_canvas"] is False
            assert list(win._get_shell_prefs()["shell_canvas_icons"]) == before_canvas
            win.activate_shell_app(aid)
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            assert win.bp_stack.get_visible_child_name() == aid
            win.popout_shell_app(aid)
            # Offload -> frees live GTK panel cleanly
            assert win.offload_shell_app(aid) is True
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            assert aid not in win._lazy_panels
    finally:
        win.destroy()
        reg_mod.DEFAULT_STORE_ROOT = old_store_root
        store_mod.DEFAULT_STORE_ROOT = old_view_store_root
        store_mod.OFFLOADED_STORE_PATH = old_offloaded
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
