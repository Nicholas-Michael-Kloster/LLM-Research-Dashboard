"""Comprehensive tests for the native GEM IBM Hub app (`gem_ibm` + `gem_ibm_app_view`)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import struct

import pytest

from caustic.ai_os_spine import RWEDMask
from caustic.cli import main as cli_main
from caustic.desktop_install import IBM_APP_ID, ibm_desktop_entry_text, install_desktop_integration
from caustic.gem_ibm import (
    ABLATION_IBM_PACKAGES,
    GDriveIbmBridge,
    IBM_CONTRACT,
    IBM_MODEL_CATALOG,
    IBM_PAPERS_AND_PQC,
    IBM_RE_SESSIONS,
    IBM_SPINE_AND_HERITAGE,
    IbmHubEngine,
    OMR_IBM_BENCHMARKS,
    classify_gdrive_ibm_category,
    compute_token_optics,
    format_human_bytes,
    ibm_hub_status,
    render_gem_ibm_icon_png,
    render_gem_ibm_icon_svg,
)
from caustic.gem_ibm_app_view import GEM_IBM_APP_CONTRACT, IBM_APP_CSS
from caustic.gem_icon_packs import BUILTIN_APP_ICON_FILES
from caustic.gem_mcp_server import call_mcp_tool, list_mcp_tools
from caustic.gem_os_shell import GEM_APP_BY_ID, default_canvas_layout
from caustic.gem_panel_pt import PANEL_PT_BY_ID
from caustic.spatial_layout import AI_AND_WEB_APP_IDS, ALL_GEM_PAGE_IDS, APP_ROLE_CUES

ROOT = Path(__file__).resolve().parent.parent


def test_ibm_hygiene_and_constitutional_invariants() -> None:
    core_src = (ROOT / "src" / "caustic" / "gem_ibm.py").read_text(encoding="utf-8")
    view_src = (ROOT / "src" / "caustic" / "gem_ibm_app_view.py").read_text(encoding="utf-8")

    # Pure-Python headless core: zero module-level GTK imports
    assert "from gi.repository" not in core_src
    assert "import gi" not in core_src

    # Zero em dashes, zero hardcoded user home path, zero legacy product name
    for blob in (core_src, view_src, IBM_APP_CSS):
        assert "\u2014" not in blob
        assert "/home/" + "cowboy" not in blob
        assert "GEM " + "Dashboard" not in blob

    # Strict theme-neutral GTK3 CSS contract
    assert "background-color" not in IBM_APP_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in IBM_APP_CSS.lower()

    st = ibm_hub_status(check_live_ollama=False)
    assert st["ok"] is True
    assert st["contract"] == IBM_CONTRACT
    const = st["constitutional"]
    assert const["advisory_only"] is True
    assert const["clinical_action_authorized"] is False
    assert const["cure_claim"] is False
    assert const["wet_lab_validation_required"] is True
    assert const["sentience_claimed"] is False
    assert const["zoe_clone_claimed"] is False
    assert const["l5_agi_qualified"] is False


def test_ibm_inventory_and_search_across_all_domains(tmp_path: Path) -> None:
    # Create a mock mounted IBM-RE corpus to verify live archive search integration
    re_dir = tmp_path / "IBM-RE" / "research"
    (re_dir / "targets").mkdir(parents=True)
    (re_dir / "STATUS.md").write_text("# IBM-RE Archive\nVerified AS/400 TIMI and WPAR analysis.\n", encoding="utf-8")
    (re_dir / "targets" / "aix_wpar.md").write_text("AIX WPAR RBAC static verification note.\n", encoding="utf-8")

    eng = IbmHubEngine(ibm_re_research_dir=re_dir, data_dir=tmp_path / "ibm_data")
    inv = eng.build_inventory(check_live_ollama=False)
    c = inv["counts"]
    assert c["catalog_models"] == len(IBM_MODEL_CATALOG) == 9
    assert c["omr_benchmarks"] == len(OMR_IBM_BENCHMARKS) == 11
    assert c["ablation_packages"] == len(ABLATION_IBM_PACKAGES) == 7
    assert c["re_sessions"] == len(IBM_RE_SESSIONS) == 5
    assert c["spine_and_heritage"] == len(IBM_SPINE_AND_HERITAGE) == 8
    assert c["papers_and_pqc"] == len(IBM_PAPERS_AND_PQC) == 7
    assert c["ibm_re_drive_mounted"] is True
    assert c["ibm_re_target_monographs"] == 1
    assert len(inv["receipt_sha384"]) == 96

    # Search across each domain + mounted IBM-RE corpus
    r_all = eng.search("TIMI", domain="all", check_live_ollama=False)
    assert r_all["ok"] is True
    assert r_all["tokens_used"] == 0
    assert r_all["total_matches"] >= 3
    assert r_all["mounted_archive_hits"] >= 1

    for dom, kw in (
        ("models", "granite"),
        ("benchmarks", "Entry 040"),
        ("ablation", "ibm_zos"),
        ("sessions", "Session 128"),
        ("spine", "HACMP"),
        ("papers", "ML-KEM"),
    ):
        res = eng.search(kw, domain=dom, check_live_ollama=False)
        assert res["ok"] is True and res["total_matches"] >= 1, f"domain={dom} kw={kw}"
        assert all(item["domain"] == dom for item in res["results"])

    # Export SHA-384 receipt
    exp = eng.export_receipt(check_live_ollama=False)
    assert exp["ok"] is True
    out_p = Path(exp["path"])
    assert out_p.is_file()
    loaded = json.loads(out_p.read_text(encoding="utf-8"))
    assert loaded["receipt_sha384"] == exp["receipt_sha384"]


def test_ibm_optics_timi_hacmp_and_briefing(tmp_path: Path) -> None:
    # Sharp token distribution: p = [0.95, 0.05] -> A_0.12 = 1, Phi_4 > 0.94
    sharp_lps = [
        {"top_logprobs": [{"logprob": math.log(0.95)}, {"logprob": math.log(0.05)}]},
    ]
    sharp = compute_token_optics(sharp_lps, tau=0.12)
    assert sharp["tokens_evaluated"] == 1
    assert sharp["mean_a_tau"] == 1.0
    assert sharp["mean_phi4"] > 0.94
    assert sharp["decision_hint"] == "COMMIT_SHARP"

    # Multi-modal token distribution: p = [0.34, 0.33, 0.33] -> A_0.12 = 3
    split_lps = [
        {"top_logprobs": [{"logprob": math.log(0.34)}, {"logprob": math.log(0.33)}, {"logprob": math.log(0.33)}]},
    ]
    split = compute_token_optics(split_lps, tau=0.12)
    assert split["mean_a_tau"] == 3.0
    assert split["decision_hint"] == "GATHER_MORE_MULTI_MODAL"

    # TIMI typed single-level capability guard & AIX HACMP split-brain fence
    eng = IbmHubEngine(data_dir=tmp_path / "ibm_data")
    ok_call = eng.timi_store.invoke(
        name="IBM_GRANITE_FLEET",
        method="evaluate",
        caller_rwed=int(RWEDMask.OWNER_ALL),
        caller_pid=0,
    )
    assert ok_call["ok"] is True
    deny_call = eng.timi_store.invoke(
        name="IBM_OMR_BENCHMARKS",
        method="evaluate",
        caller_rwed=int(RWEDMask.OWNER_ALL),
        caller_pid=0,
    )
    assert deny_call["ok"] is False and "TIMI type enforcement" in deny_call["error"]

    st0 = eng.hacmp_quorum.status()
    assert st0["quorum_ok"] is True and st0["fence_mode"] == "ACTIVE_RW"
    for n in list(st0["nodes"].keys())[:3]:
        eng.hacmp_quorum.set_node_alive(n, False)
    st1 = eng.hacmp_quorum.status()
    assert st1["quorum_ok"] is False and st1["fence_mode"] == "FENCE_READONLY"

    brief = eng.build_executive_briefing_text(check_live_ollama=False)
    assert "Granite" in brief and "z/OS" in brief and "\u2014" not in brief


def test_ibm_icons_desktop_shell_cli_and_mcp(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Icon SVG & PNG generators
    svg = render_gem_ibm_icon_svg()
    assert "<svg" in svg and "viewBox=\"0 0 256 256\"" in svg and "\u2014" not in svg
    png_out = render_gem_ibm_icon_png(128, tmp_path / "ibm-128.png")
    raw = png_out.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", raw[16:24])
    assert (w, h) == (128, 128)

    # GEM Shell, Spatial Layout, Icon Pack, Panel PT, Desktop Entry wiring
    # Optional GEM App Center Store Catalog entry (zero default Canvas clutter)
    from caustic.gem_app_store_registry import BUNDLED_CATALOG_PATH, verify_catalog_document

    assert "ibm" not in GEM_APP_BY_ID
    cat_ver = verify_catalog_document(json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8")))
    assert cat_ver["ok"] is True
    ibm_entry = {e.app_id: e for e in cat_ver["entries"]}["ibm"]
    assert ibm_entry.title == "IBM" and ibm_entry.default_on_canvas is False
    assert "ibm" in ALL_GEM_PAGE_IDS
    assert "ibm" in APP_ROLE_CUES
    assert "ibm" in PANEL_PT_BY_ID and PANEL_PT_BY_ID["ibm"].dos_name == "IBMPT"
    assert "ibm" in BUILTIN_APP_ICON_FILES and BUILTIN_APP_ICON_FILES["ibm"].is_file()

    dtxt = ibm_desktop_entry_text()
    assert "Name=IBM" in dtxt and f"Icon={IBM_APP_ID}" in dtxt
    inst = install_desktop_integration(data_home=tmp_path / "xdg_share")
    assert Path(inst["ibm"]["desktop_file"]).is_file()
    assert Path(inst["ibm"]["svg_icon"]).is_file()
    assert len(inst["ibm"]["png_icons"]) == 6

    # CLI subcommands (offline deterministic)
    assert cli_main(["ibm", "status", "--offline", "--json"]) == 0
    s_out = json.loads(capsys.readouterr().out)
    assert s_out["ok"] is True and s_out["counts"]["ablation_packages"] == 7

    assert cli_main(["ibm", "search", "z/OS", "--offline", "--json"]) == 0
    q_out = json.loads(capsys.readouterr().out)
    assert q_out["ok"] is True and q_out["total_matches"] >= 1

    assert cli_main(["ibm", "briefing", "--offline", "--json"]) == 0
    b_out = json.loads(capsys.readouterr().out)
    assert b_out["ok"] is True and "Granite" in b_out["briefing"]

    # MCP tools
    names = {t["name"] for t in list_mcp_tools()}
    assert {"gem_ibm_status", "gem_ibm_search", "gem_ibm_probe", "gem_ibm_drive"} <= names
    m_st_env = call_mcp_tool("gem_ibm_status", {"check_live_ollama": False})
    assert m_st_env["isError"] is False
    m_st = json.loads(m_st_env["content"][0]["text"])
    assert m_st["ok"] is True and m_st["counts"]["omr_benchmarks"] == 11
    m_sr_env = call_mcp_tool("gem_ibm_search", {"query": "Granite", "domain": "models", "check_live_ollama": False})
    assert m_sr_env["isError"] is False
    m_sr = json.loads(m_sr_env["content"][0]["text"])
    assert m_sr["ok"] is True and m_sr["total_matches"] >= 5
    m_br_env = call_mcp_tool("gem_ibm_probe", {"action": "briefing", "check_live_ollama": False})
    assert m_br_env["isError"] is False
    m_br = json.loads(m_br_env["content"][0]["text"])
    assert m_br["ok"] is True and "IBM" in m_br["briefing"]


def test_ibm_gtk3_compartment_and_caustic_window(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No graphical display available for GTK3 test")
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from caustic.events import CausticSession
    from caustic.gem_ibm_app_view import GemIbmAppView
    from caustic.gtk_app import CausticWindow

    assert GEM_IBM_APP_CONTRACT == "gem-ibm-app-compartment/v1.0"

    view = GemIbmAppView(engine=IbmHubEngine(data_dir=tmp_path / "ibm_gui"))
    assert view.widget is view.root
    for tab in ("overview", "gdrive", "models", "benchmarks", "ablation", "lab"):
        view.switch_tab(tab)
        assert view.stack.get_visible_child_name() == tab

    view._search_entry.set_text("OS/2")
    view._run_overview_search()
    assert len(view._search_results_box.get_children()) >= 1
    view._test_timi_guard()
    assert "ok=True" in view._spine_log_lbl.get_text()
    assert "ok=False" in view._spine_log_lbl.get_text()
    view._toggle_hacmp_quorum()
    assert "FENCE_READONLY" in view._spine_log_lbl.get_text()

    # Full CausticWindow activation & popout guard
    cfg_dir = tmp_path / "cfg_ibm"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_ibm")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.activate_shell_app("ibm")
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        assert win.bp_stack.get_visible_child_name() == "ibm"
        assert win.gem_ibm_view is not None
        win.popout_shell_app("ibm")
    finally:
        win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_gdrive_ibm_bridge_classification_security_and_local_cache(tmp_path: Path) -> None:
    assert classify_gdrive_ibm_category("IBM-RE/eserver/zseries/db2") == "zseries"
    assert classify_gdrive_ibm_category("IBM-RE/eserver/iseries/toolbox") == "iseries"
    assert classify_gdrive_ibm_category("IBM-RE/eserver/pseries/firmware") == "pseries"
    assert classify_gdrive_ibm_category("IBM-UrbanCode-Velocity/1.1.14") == "urbancode"
    assert classify_gdrive_ibm_category("public.dhe.ibm.com/mqseries") == "middleware"
    assert classify_gdrive_ibm_category("public.dhe.ibm.com/lotus/domino") == "lotus_rational"
    assert classify_gdrive_ibm_category("IBM-RE/commserver/downloads") == "comm_hod"
    assert classify_gdrive_ibm_category("Books/GSX/GSX-86_IBM_PC.pdf") == "linux_cell_pc"
    assert format_human_bytes(1536) == "1.5 KiB"

    gd = GDriveIbmBridge(remote="gdrive", data_dir=tmp_path / "gd_ibm", rclone_bin="/nonexistent/rclone")
    # Strict traversal and remote-name guards
    with pytest.raises(ValueError):
        GDriveIbmBridge(remote="bad remote;rm -rf /", data_dir=tmp_path)
    bad = gd.list_dir("../etc/passwd")
    assert bad["ok"] is False and "Unsafe" in bad["error"]
    bad_prev = gd.preview_text_file("../../secret.txt")
    assert bad_prev["ok"] is False and "Unsafe" in bad_prev["error"]
    bin_skip = gd.preview_text_file("IBM-RE/eserver/zseries/sample.bin")
    assert bin_skip["ok"] is False and bin_skip.get("binary_skipped") is True

    # Pin roots & verify 0600 permissions + instant 0-token search over local cache
    added = gd.add_root("IBM-RE/eserver", label="IBM eServer")
    assert added["ok"] is True and added["count"] == 1
    assert (gd.roots_file.stat().st_mode & 0o777) == 0o600

    # Write synthetic cached index and verify engine unified search + gdrive search
    sample_idx = {
        "contract": IBM_CONTRACT,
        "remote": "gdrive:",
        "synced_utc": "2027-01-01T10:00:00+00:00",
        "roots": added["roots"],
        "root_summaries": [{"path": "IBM-RE/eserver", "label": "IBM eServer", "files": 2, "dirs": 1, "bytes": 4096}],
        "total_items": 3,
        "total_dirs": 1,
        "total_files": 2,
        "total_bytes": 4096,
        "total_human": "4.0 KiB",
        "category_counts": {"zseries": 2, "iseries": 1},
        "receipt_sha384": "0" * 96,
        "items": [
            {"path": "IBM-RE/eserver/zseries", "name": "zseries", "is_dir": True, "size_bytes": 0, "size_human": "DIR", "mime_type": "inode/directory", "mod_time": "", "category": "zseries", "root": "IBM-RE/eserver", "root_label": "IBM eServer"},
            {"path": "IBM-RE/eserver/zseries/mvs_readme.txt", "name": "mvs_readme.txt", "is_dir": False, "size_bytes": 2048, "size_human": "2.0 KiB", "mime_type": "text/plain", "mod_time": "", "category": "zseries", "root": "IBM-RE/eserver", "root_label": "IBM eServer"},
            {"path": "IBM-RE/eserver/iseries/iSeriesAccess.rpm", "name": "iSeriesAccess.rpm", "is_dir": False, "size_bytes": 2048, "size_human": "2.0 KiB", "mime_type": "application/x-rpm", "mod_time": "", "category": "iseries", "root": "IBM-RE/eserver", "root_label": "IBM eServer"},
        ],
    }
    gd.index_file.write_text(json.dumps(sample_idx), encoding="utf-8")
    sr = gd.search_index("mvs", category="zseries")
    assert sr["ok"] is True and sr["total_matches"] == 1 and sr["tokens_used"] == 0

    eng = IbmHubEngine(data_dir=tmp_path / "gd_ibm")
    inv = eng.build_inventory(check_live_ollama=False)
    assert inv["counts"]["gdrive_synced"] is True
    assert inv["counts"]["gdrive_indexed_items"] == 3
    u_sr = eng.search("iSeriesAccess", domain="gdrive", check_live_ollama=False)
    assert u_sr["ok"] is True and u_sr["total_matches"] == 1

