"""End-to-end tests for the 5-Phase Unified GEM OS Stack:
  Phase 1: Zero-heap C99 SPSC ring + BAR0 lease + SHA-384 WAL + KnowledgeSet FTS5
  Phase 2: Clean-room .GEM VDI metafile + .PTP parser & 4K PyCairo PNG/SVG render
  Phase 3: Rome OS 4-OS & Hardware Fleet Control Bridge (loopback-only)
  Phase 4: Linux XDG .desktop discovery, hardware dials, Wayland kit, eBPF-LSM C check
  Phase 5: KVM Core-Pin + Core-47 SystemVerilog RTL Verilator lint bridge
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from caustic.gem_fleet_control import FLEET_CONTROL_CONTRACT, probe_four_os_fleet, publish_fleet_snapshot_to_spine
from caustic.gem_linux_symbiote import (
    LINUX_SYMBIOTE_CONTRACT,
    discover_linux_desktop_apps,
    generate_wayland_session_kit,
    publish_symbiote_to_spine,
    sample_linux_hardware_dials,
)
from caustic.gem_silicon_bridge import (
    BAR0_REGISTER_MAP,
    SILICON_BRIDGE_CONTRACT,
    probe_silicon_and_kvm_bridge,
    run_core47_rtl_sim,
    verify_core47_rtl_lint,
)
from caustic.gem_unified_spine import (
    CHAN_GEM_SHELL,
    CHAN_PRESENTATION_TEAM,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_HEARTBEAT,
    OP_VDI_IMPORT,
    UnifiedRingBackend,
)
from caustic.gem_vdi_metafile import (
    GEM_VDI_ENGINE_CONTRACT,
    build_synthetic_test_gem_metafile,
    export_gem_metafile_png,
    export_gem_metafile_svg,
    parse_gem_metafile_bytes,
    parse_ptp_manifest_bytes,
)


def test_phase1_c99_ring_lease_wal_and_knowledgeset(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "spine")
    regs = spine.ring.bar0_registers()
    assert regs["magic"] == "0x44524931"
    assert regs["slot_bytes"] == 64
    assert regs["constitutional_mask"] == "0x9"
    assert CONSTITUTIONAL_FLAGS["advisory_only"] is True
    assert CONSTITUTIONAL_FLAGS["clinical_action_authorized"] is False

    # Fail-closed mutual liveness lease transition & recovery
    assert spine.ring.heartbeat(0, now_us=1_000_000) == "ACTIVE"
    assert spine.ring.heartbeat(1, now_us=1_000_200) == "ACTIVE"
    assert spine.ring.check_lease(now_us=2_000_000) == "ACTIVE"
    assert spine.ring.check_lease(now_us=9_000_000) == "FAIL_CLOSED"
    assert spine.ring.heartbeat(0, now_us=9_000_100) == "RECOVERING"
    assert spine.ring.heartbeat(1, now_us=9_000_200) == "ACTIVE"

    # Ring push/pop + SHA-384 chained WAL + KnowledgeSet FTS5
    rec1 = spine.publish(CHAN_GEM_SHELL, OP_HEARTBEAT, "symbiotic boot complete", data={"node": "host"}, index_in_knowledgeset=True)
    rec2 = spine.publish(CHAN_PRESENTATION_TEAM, OP_VDI_IMPORT, "imported GEM vector slide", data={"ops": 66}, index_in_knowledgeset=True)
    assert rec2["prev_sha384"] == rec1["entry_sha384"]
    assert spine.verify_wal_chain()["ok"] is True
    assert spine.verify_wal_chain()["entries"] == 2
    ev1 = spine.ring.pop()
    assert ev1 is not None and ev1.seq == 1
    hits = spine.knowledge.search("vector slide")
    assert len(hits) == 1 and hits[0]["source"] == "presentation_team"

    # Tampered WAL is detected loudly
    raw = spine.wal_path.read_text(encoding="utf-8").replace("vector slide", "tampered slide")
    spine.wal_path.write_text(raw, encoding="utf-8")
    chk = spine.verify_wal_chain()
    assert chk["ok"] is False and chk["broken_line"] == 2

    # Python lockstep fallback matches BAR0 contract when .so path is missing
    py_ring = UnifiedRingBackend(so_path=tmp_path / "nonexistent.so")
    assert py_ring.backend_mode == "python_lockstep"
    assert py_ring.push(CHAN_GEM_SHELL, OP_HEARTBEAT, "py-test") == 1
    assert py_ring.pop() is not None


def test_phase2_cleanroom_gem_vdi_and_ptp_engine(tmp_path: Path) -> None:
    blob = build_synthetic_test_gem_metafile()
    doc = parse_gem_metafile_bytes(blob, source_name="unit_test.gem")
    assert doc.header.magic == 0xFFFF
    assert doc.header.version == 310
    assert len(doc.records) == 7
    assert doc.summary()["contract"] == GEM_VDI_ENGINE_CONTRACT

    gem_file = tmp_path / "unit_test.gem"
    gem_file.write_bytes(blob)
    png_out = tmp_path / "unit_test.png"
    svg_out = tmp_path / "unit_test.svg"
    res_png = export_gem_metafile_png(gem_file, png_out, width=640, height=480)
    res_svg = export_gem_metafile_svg(gem_file, svg_out, width=640, height=480)
    assert res_png["primitives_drawn"] >= 4
    assert png_out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert res_svg["primitives_drawn"] >= 4
    assert b"<svg" in svg_out.read_bytes()[:512]

    sample_ptp = b"PRESENTATION TEAM VERSION 2.0 A:\\SAMPLE01.PTP\\VISUAL01.PTS A:\\SAMPLE01.PTP\\VISUAL02.PTS GRAPH01.GRF"
    ptp = parse_ptp_manifest_bytes(sample_ptp, source_name="TEST.PTP")
    assert ptp["pt_version"] == "2.0"
    assert ptp["visual_count"] == 2
    assert ptp["graphs"] == ["GRAPH01.GRF"]


def test_phase3_rome_four_os_fleet_bridge(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "fleet_spine")
    snap = publish_fleet_snapshot_to_spine(spine, probe_network=False)
    assert snap["contract"] == FLEET_CONTROL_CONTRACT
    assert snap["loopback_only"] is True
    assert snap["targets_total"] == 4
    assert len(snap["sha384"]) == 96
    ids = {t["id"] for t in snap["targets"]}
    assert ids == {"host_linux_gem", "baremetal_x86_kvm", "pixel7_arm64", "silicon_riscv_rtl"}
    assert spine.verify_wal_chain()["entries"] == 1


def test_phase4_linux_symbiote_xdg_dials_kit_and_ebpf_syntax(tmp_path: Path) -> None:
    app_dir = tmp_path / "apps"
    app_dir.mkdir()
    (app_dir / "demo.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Demo Terminal\nExec=/usr/bin/env bash %u\nIcon=terminal\nCategories=System;Utility;\n",
        encoding="utf-8",
    )
    (app_dir / "hidden.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Hidden\nExec=/bin/true\nNoDisplay=true\n",
        encoding="utf-8",
    )
    apps = discover_linux_desktop_apps(search_dirs=(app_dir,))
    assert len(apps) == 1
    assert apps[0].name == "Demo Terminal"
    assert "%u" not in apps[0].exec_cmd

    dials = sample_linux_hardware_dials()
    assert dials["contract"] == LINUX_SYMBIOTE_CONTRACT
    assert len(dials["sha384"]) == 96

    kit = generate_wayland_session_kit(tmp_path / "wayland-kit")
    assert kit["ubuntu_fallback_preserved"] is True
    assert "gem.desktop" in kit["files"]
    assert "labwc/rc.xml" in kit["files"]
    assert "systemd-user/gem-symbiote-watchdog.service" in kit["files"]

    spine = GemUnifiedSpine(spine_dir=tmp_path / "sym_spine")
    publish_symbiote_to_spine(spine)
    assert spine.verify_wal_chain()["ok"] is True

    ebpf_c = Path(__file__).resolve().parents[1] / "native" / "c99" / "gem_ebpf_lsm_gate.bpf.c"
    assert ebpf_c.is_file()
    if shutil.which("gcc"):
        res = subprocess.run(["gcc", "-fsyntax-only", "-Wall", "-Wextra", "-Werror", str(ebpf_c)], check=False)
        assert res.returncode == 0


def test_phase5_silicon_bridge_bar0_and_verilator_rtl_lint(tmp_path: Path) -> None:
    assert BAR0_REGISTER_MAP["MAGIC"] == 0x0000
    assert BAR0_REGISTER_MAP["RING_SLOTS_BASE"] == 0x0040
    spine = GemUnifiedSpine(spine_dir=tmp_path / "sil_spine")
    run_lint = bool(shutil.which("verilator"))
    rep = probe_silicon_and_kvm_bridge(run_rtl_lint=run_lint, spine=spine)
    assert rep["contract"] == SILICON_BRIDGE_CONTRACT
    assert rep["bar0_total_bytes"] == 0x1040
    if run_lint:
        assert rep["backends"]["rtl_core47_ai"]["lint"]["ok"] is True
        assert verify_core47_rtl_lint()["returncode"] == 0
    if shutil.which("gcc") and shutil.which("iverilog") and shutil.which("vvp"):
        sim = run_core47_rtl_sim()
        assert sim["ok"] is True
        assert sim["vectors"] == 10000
        assert sim["mismatches"] == 0
    assert spine.verify_wal_chain()["entries"] == 1


def test_phase2_gtk_vdi_vector_viewer_and_live_monitor_controls(tmp_path: Path) -> None:
    import os

    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No GUI display available")
    from caustic.gem_vdi_viewer_ui import GemVdiVectorViewer, open_vdi_viewer_window

    gem_f = tmp_path / "demo_vdi.gem"
    gem_f.write_bytes(build_synthetic_test_gem_metafile())
    win = open_vdi_viewer_window(gem_f, run_main_loop=False)
    try:
        viewer: GemVdiVectorViewer = win._viewer  # type: ignore[attr-defined]
        assert viewer._doc is not None and viewer._doc.source_name == "demo_vdi.gem"
        res_png = viewer.export_current(fmt="png")
        res_svg = viewer.export_current(fmt="svg")
        assert res_png["ok"] is True and Path(res_png["out_path"]).is_file()
        assert res_svg["ok"] is True and Path(res_svg["out_path"]).is_file()
    finally:
        win.destroy()
