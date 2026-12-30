"""Automated verification tests for the 12-Track CERN Operational Metacognition & PT 2.0 Master Suite."""
from __future__ import annotations

from pathlib import Path

from caustic import cern_knowledge_pack as ckp
from caustic.gem_cern_12track import (
    CERN_12TRACK_CONTRACT,
    CORE47_BAR0_BYTES,
    analyze_fpga_fleet_and_felix_tomography,
    analyze_gmii_strobe_212k,
    build_wupper_vpk180_defense_blueprint,
    export_cernall_16slide_pt2_deck,
    package_standalone_cern_kit,
    resolve_cern_boutique_root,
    run_cern_elf_seismograph_core47_bridge,
    run_specs_alice_iverilog_proofs,
    sweep_cern_full_hdl_corpus,
)
from caustic.gem_cern_deep_hw_metacog import audit_all_hdl_and_run_iverilog
from caustic.gem_cern_hci_engine import CONSTITUTIONAL_INVARIANTS


def test_track6_specs_alice_live_iverilog_proofs(tmp_path: Path) -> None:
    res = run_specs_alice_iverilog_proofs(tmp_path / "rtl_proofs")
    assert res["ok"] is True
    assert res["iverilog_executed"] is True
    assert res["proven_count"] == 7
    assert res["total_proofs"] == 7
    assert all(p["proven_live"] is True for p in res["proofs"])
    assert res["constitutional"] == CONSTITUTIONAL_INVARIANTS
    for k in ("verilog_tb", "patches_md", "pt2_pts", "preview_png"):
        assert Path(res["artifacts"][k]).is_file()


def test_track10_standalone_cern_kit_self_verifies(tmp_path: Path) -> None:
    k3 = audit_all_hdl_and_run_iverilog(tmp_path / "k3")
    t6 = run_specs_alice_iverilog_proofs(tmp_path / "t6")
    kit = package_standalone_cern_kit(
        tmp_path / "kit_out",
        k3_tb_path=Path(k3["artifacts"]["verilog_tb"]),
        k3_patch_path=Path(k3["artifacts"]["vhdl_patch"]),
        specs_alice_tb_path=Path(t6["artifacts"]["verilog_tb"]),
        specs_alice_patches_md=Path(t6["artifacts"]["patches_md"]),
    )
    assert kit["ok"] is True
    assert Path(kit["tarball_path"]).is_file()
    assert kit["tarball_bytes"] > 2000
    assert kit["files_sealed"] >= 5
    assert "ALL_KIT_VERIFICATIONS_PASSED" in kit["verify_stdout"]
    assert kit["constitutional"] == CONSTITUTIONAL_INVARIANTS


def test_track3_cernall_16slide_pt2_deck_and_rome_os_decode(tmp_path: Path) -> None:
    pt_root = tmp_path / "pt2_dos"
    pt_root.mkdir(parents=True, exist_ok=True)
    panel = tmp_path / "panel"

    dummy_suite = {
        "track5_hdl_1464": {"total_hdl_files": 1464, "vhdl_files_scanned": 1308, "std_logic_signals_checked": 6000, "stuck_at_zero_non_tb_count": 3},
        "track6_specs_alice": {"proven_count": 7},
        "track4_gmii_212k": {"total_frames": 212418, "byte_slip_frames": 1200, "non_hsio_frames": 50, "min_window_phi4": 0.612, "regime_counts": [180000, 31000, 1200, 218]},
        "track7_fpga_felix": {
            "itsdaq_fleet": {"total_bit_files": 1294, "metacognition": {"a_tau": 3, "phi4": 0.49}},
            "ltx_debug_hubs": {"total_fw_manifests": 41, "total_probes": 1407, "writable_vio_probes": 40},
            "felix_32_builds": {"timing_failed": 26, "timing_met": 6, "with_git_diff": 29, "worst_wns_ns": -0.25},
        },
        "track12_elf_core47": {"firmware_elfs_analyzed": 7, "mean_a_tau": 1.4, "mean_phi4": 0.85, "emp_rootfs_partition": {"total_scoped_rootfs_elfs": 422}},
        "abcn_420": {"chips_scanned": 420, "qualified_chips": 290},
    }
    res = export_cernall_16slide_pt2_deck(panel, suite_data=dummy_suite, sync_pt2_dos_dir=pt_root)
    assert res["ok"] is True
    assert res["slide_count"] == 16
    assert Path(res["ptp_path"]).is_file()
    assert Path(res["pdf_path"]).is_file()
    assert res["dos_synced"] is not None
    assert res["dos_synced"]["slides_synced"] == 16

    listing = ckp.list_pt2_decks(pt2_root_dir=pt_root)
    cernall_hits = [d for d in listing["decks"] if d["deck_id"] == "cernall"]
    assert len(cernall_hits) == 1
    assert cernall_hits[0]["slide_count"] == 16

    for idx in (1, 8, 12, 16):
        dec = ckp.decode_pt2_slide_for_rome("cernall", f"VISUAL{idx:02d}.PTS", pt2_root_dir=pt_root)
        assert dec["deck_id"] == "cernall"
        assert dec["summary"]["version"] == 400
        assert dec["summary"]["record_count"] >= 12


def test_cern_boutique_real_tracks_when_mounted(tmp_path: Path) -> None:
    root = resolve_cern_boutique_root()
    if root is None:
        return

    t5 = sweep_cern_full_hdl_corpus(root, tau=0.12)
    assert t5["ok"] is True
    assert t5["total_hdl_files"] >= 1200
    assert t5["k3_in_progress_confirmed"] is True

    t7 = analyze_fpga_fleet_and_felix_tomography(tmp_path / "t7", boutique_root=root, tau=0.12)
    assert t7["ok"] is True
    assert t7["itsdaq_fleet"]["total_bit_files"] == 1294
    assert t7["ltx_debug_hubs"]["total_fw_manifests"] == 41
    assert t7["felix_32_builds"]["timing_failed"] == 26
    assert t7["exact_sorted_knot_max_abs_err"] < 1e-14

    t8 = build_wupper_vpk180_defense_blueprint(tmp_path / "t8", boutique_root=root, tau=0.12)
    assert t8["ok"] is True
    assert t8["wupper_pcie_dma"]["ioctls_audited"] == 32
    assert t8["versal_vpk180_xsa"]["bif_unauthenticated"] == 29
    assert len(t8["receipt_sha384"]) == 96

    t12 = run_cern_elf_seismograph_core47_bridge(tmp_path / "t12", boutique_root=root, tau=0.12)
    assert t12["ok"] is True
    assert t12["firmware_elfs_analyzed"] >= 5
    assert t12["core47_bar0"]["bar0_bytes"] == CORE47_BAR0_BYTES
    assert t12["core47_bar0"]["magic_hex"] == "0x44524931"

    t4 = analyze_gmii_strobe_212k(tmp_path / "t4", boutique_root=root, tau=0.12, windows=12)
    assert t4["ok"] is True
    assert t4["total_frames"] >= 200000
    assert t4["exact_sorted_knot_max_abs_err"] < 1e-14


def test_12track_hygiene_zero_em_dash_and_zero_user_paths() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_cern_12track.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "/home/cowboy" not in txt
    assert CERN_12TRACK_CONTRACT in txt
