"""Automated tests for git-tracked Rome OS (`tools/rome_os/`) + 6-studio GEM binary I/O + 4-plane .IMG RLE charts."""
from __future__ import annotations

import ast
from pathlib import Path
import py_compile
import re
import shutil
import subprocess

from caustic.gem_artline_studio import build_halbwachs_wrapper_scene
from caustic.gem_desktop_publisher import PublisherDocument
from caustic.gem_first_word import FirstWordBuffer
from caustic.gem_formats import (
    compile_cern_img_charts,
    decode_gem_img,
    decode_gem_metafile,
    encode_gem_img_rle,
    export_artline_gem_formats,
    export_firstword_1stdoc,
    export_graph_gem_and_img,
    export_publisher_gem_formats,
    export_wordchart_pts_and_gem,
    import_1stdoc_to_text,
    import_gem_into_draw_shapes,
    render_bar_chart_img,
)
from caustic.gem_wordchart_studio import build_wordchart_from_telemetry

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_rome_os_tracked_scripts_compile_cleanly() -> None:
    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    lnch = REPO_ROOT / "tools" / "rome_os" / "gem-rome-os"
    sync = REPO_ROOT / "tools" / "rome_os" / "sync_rome_os.py"
    assert desk.is_file() and lnch.is_file() and sync.is_file()
    py_compile.compile(str(desk), doraise=True)
    py_compile.compile(str(lnch), doraise=True)
    py_compile.compile(str(sync), doraise=True)
    txt = desk.read_text(encoding="utf-8")
    assert "/api/rome/cern/status" in txt
    assert "/api/rome/merged/search" in txt
    assert "/api/rome/pt2/slide" in txt
    assert "/api/rome/unified/status" in txt
    assert "/api/rome/fleet" in txt
    assert "/api/rome/fleet/enroll" in txt
    assert "/api/rome/symbiote" in txt
    assert "/api/rome/silicon" in txt
    assert "/api/rome/knowledgeset" in txt
    assert "/api/rome/vault" in txt
    assert "/api/rome/pt2/project-rome" in txt
    assert "Nuclide Research |||" in txt
    assert "K:\\\\CERN_PT2" in txt
    assert "U:\\\\UNIFIED_OS" in txt
    assert "for _extra_p in reversed((" in txt
    assert "\u2014" not in txt


def test_rome_os_v2_handlers_and_canonical_imports() -> None:
    """Verify Rome OS v2 loads canonical Zoe gemz_os_unifier and serves Unified OS payloads."""
    import importlib.util

    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    spec = importlib.util.spec_from_file_location("rome_os_v2_tracked", str(desk))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.CONTRACT == "zoe-gem-desktop-os/v1"
    assert mod.ROME_OS_VERSION == "2.0.0"
    assert mod.zgu is not None, "Canonical Zoe gemz_os_unifier must import cleanly"
    assert mod.gfc is not None
    assert mod.gus is not None
    assert mod.gls is not None
    assert mod.gsb is not None

    fg = mod._normalize_freegem_catalog(limit=10)
    assert fg["ok"] is True
    assert isinstance(fg["archives"], list)
    if fg["count"] > 0:
        assert len(fg["archives"]) > 0

    uni = mod._build_unified_rome_status()
    assert uni["ok"] is True
    assert uni["rome_os_version"] == "2.0.0"
    assert uni["brand"] == "Nuclide Research |||"
    assert uni["advisory_only"] is True
    assert uni["clinical_action_authorized"] is False
    assert uni["auto_flash_allowed"] is False
    assert uni["sentience_claimed"] is False
    assert uni["fleet"]["targets_total"] == 4
    assert len(uni["foundry_cores"]) >= 6
    assert len(uni["receipt_sha384"]) == 96

    bar0 = mod._run_rome_bar0_verify()
    assert bar0["ok"] is True
    assert bar0["bar0"]["bar0_bytes"] == 4160
    assert bar0["bar0"]["magic_hex"] == "0x44524931"

    vault = mod._build_rome_vault_payload()
    assert vault["ok"] is True
    assert vault["total_ideas"] >= 20

    h_llm = mod._build_helios_llm_telemetry_event(index=0)
    assert h_llm["mode"] == "llm_telemetry_projection"
    if h_llm.get("ok"):
        assert len(h_llm["event"]["layers"]) == 8
        assert len(h_llm["event"]["particles"]) >= 1
        assert h_llm["event"]["readout"]["ring_magic"] == "0x44524931"

    lcb_clean = mod._build_lcb_llm_wire_payload(limit=8, inject_fault=False)
    if lcb_clean.get("ok"):
        assert lcb_clean["all_wire_bytes_popcount_4"] is True
        assert lcb_clean["error_frame_indices"] == []
        assert lcb_clean["codebook_proof"]["single_bit_detection_rate"] == 1.0

    lcb_fault = mod._build_lcb_llm_wire_payload(limit=8, inject_fault=True, fault_frame=2)
    if lcb_fault.get("ok"):
        assert lcb_fault["fault_detected_zero_cycle"] is True
        assert 2 in lcb_fault["error_frame_indices"]


def test_four_plane_gem_img_rle_encoder_and_cern_charts(tmp_path: Path) -> None:
    grid = [[(x + y) % 16 for x in range(32)] for y in range(16)]
    raw = encode_gem_img_rle(32, 16, grid, planes=4)
    dec = decode_gem_img(raw)
    assert dec["format"] == "GEM_IMG"
    assert dec["dimensions"] == [32, 16]
    assert dec["planes"] == 4
    assert dec["rle"]["complete"] is True
    assert dec["rle"]["rle_errors"] == 0

    chart = render_bar_chart_img("TEST CHART", "SUB", [("A", 10, "10", 4), ("B", 5, "5", 7)])
    dec_c = decode_gem_img(chart)
    assert dec_c["dimensions"] == [320, 200]
    assert dec_c["rle"]["complete"] is True

    receipts = compile_cern_img_charts(tmp_path / "img_out")
    assert len(receipts) == 3
    assert {r["name"] for r in receipts} == {"CERN_SEC.IMG", "WUP_DMA.IMG", "GEM_ABI.IMG"}
    assert all(r["rle_complete"] is True for r in receipts)


def test_all_six_native_gem_studios_binary_io_bridge(tmp_path: Path) -> None:
    # 1. Artline -> .GEM / .COO / .EPS
    r_art = export_artline_gem_formats(build_halbwachs_wrapper_scene("Wrapper P'", "P", "B"), tmp_path)
    assert r_art["ok"] is True
    assert decode_gem_metafile(Path(r_art["gem_path"]).read_bytes())["eof_marker"] is True
    assert Path(r_art["eps_path"]).read_text(encoding="utf-8").startswith("%!PS-Adobe-3.0 EPSF-3.0")
    assert "<< /PageSize" in Path(r_art["coo_path"]).read_text(encoding="utf-8")

    # 2. Desktop Publisher -> .GEM / .EPS
    r_pub = export_publisher_gem_formats(PublisherDocument(title="GEM Publisher Proof"), tmp_path)
    assert r_pub["ok"] is True and r_pub["record_count"] >= 5

    # 3. Draw Studio <- Import .GEM
    r_dr = import_gem_into_draw_shapes(Path(r_art["gem_path"]))
    assert r_dr["ok"] is True and r_dr["shape_count"] >= 2

    # 4. 1st Word Plus -> authentic 0x1F ruler .DOC round-trip
    r_fw = export_firstword_1stdoc(FirstWordBuffer(title="Brief", text="First line\nSecond line"), tmp_path / "BRIEF.DOC")
    assert r_fw["ok"] is True and r_fw["decoded"]["ruler_count"] == 1
    imp = import_1stdoc_to_text(Path(r_fw["doc_path"]))
    assert "First line" in imp["text"] and "Second line" in imp["text"]

    # 5. Graph Gallery -> .GEM + 4-plane .IMG RLE
    r_gr = export_graph_gem_and_img({"title": "Calibration", "categories": ["Qwen", "Gemma"], "values": [88.4, 92.1]}, tmp_path)
    assert r_gr["ok"] is True and r_gr["img_rle_complete"] is True and r_gr["gem_records"] > 10

    # 6. WordChart Studio -> authentic 1990 PT 2.0 .PTS slide
    r_wc = export_wordchart_pts_and_gem(build_wordchart_from_telemetry([], None), tmp_path)
    assert r_wc["ok"] is True and Path(r_wc["pts_path"]).suffix == ".PTS"
    assert decode_gem_metafile(Path(r_wc["pts_path"]).read_bytes())["version"] == 400


def test_rome_os_desktop_inline_js_passes_node_check(tmp_path: Path) -> None:
    """Hermetically guard against raw newlines or syntax errors inside Rome OS inline <script>."""
    node_bin = shutil.which("node")
    if not node_bin:
        return
    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    tree = ast.parse(desk.read_text(encoding="utf-8"), filename=str(desk))
    html_literals: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "<script" in node.value and "<!DOCTYPE html>" in node.value:
            html_literals.append(node.value)
    assert html_literals, "Expected HTML document template string in tools/rome_os/zoe_gem_desktop.py"
    html_txt = html_literals[0].replace("__ZOE_GEM_BUNDLE__", "{}")
    scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", html_txt, flags=re.S)
    assert scripts, "Expected at least one inline <script> in Rome OS desktop HTML"
    js_path = tmp_path / "rome_desktop_inline.js"
    js_path.write_text("\n;\n".join(scripts), encoding="utf-8")
    proc = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Rome OS inline JS syntax error:\n{proc.stderr}"
