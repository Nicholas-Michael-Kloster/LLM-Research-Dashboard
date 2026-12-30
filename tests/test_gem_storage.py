"""End-to-End Verification Suite for GEM Storage & Storage Inside Presentation Team.

Covers:
  1. Freestanding zero-libc C99 kernel (`libdri_gem_storage.so`, nm -u == 0, bss == 0):
     Q12 Shannon H_0(X), Kloster Byte-Simplex A_tau/Phi_4, shift-invariant FastCDC,
     PackBits lossless RLE, and 1990 PT 2.0 0x53 TLV scanning.
  2. SymPy 5/5 symbolic theorems (`proofs/verify_gem_storage_theorems.py`).
  3. Multi-tier pool probing, FastCDC SHA-384 CAS Vault deduplication/restore/audit,
     bounded single-filesystem scanner, and verified cold-tier `.gemstub.json` offload/recall.
  4. Presentation Team `.PTP` CAS Archive pack/unpack + 4-way empirical PT Storage
     Experiment (VDI vs 4K compactness, FastCDC .PTP ratio, Recursive .PTP nesting
     d=1..8 Shannon wall, and multi-tier pool virtualization).
  5. Native GTK3 `GemStorageView` + Embedded Slide 08 in `GemInsidePresentationTeamShell`
     + Embedded Slide 11 in `GemAgentPtShell` + Isolated C99 AES+VDI window (`STORAGPT.PTP`)
     + CLI `gem-dashboard storage` + Rome OS `S:\\STORAGE` endpoints + hygiene gates.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def test_c99_storage_kernel_symbols_and_math() -> None:
    from caustic.gem_storage import DEFAULT_STORAGE_SO, GemStorageKernel

    k = GemStorageKernel()
    assert k.abi_version == 1
    assert DEFAULT_STORAGE_SO.is_file()

    # Verify nm -u == 0 and bss == 0 on freestanding libdri_gem_storage.so
    nm_out = subprocess.check_output(["nm", "-u", str(DEFAULT_STORAGE_SO)], text=True)
    assert nm_out.strip() == ""
    size_out = subprocess.check_output(["size", str(DEFAULT_STORAGE_SO)], text=True).splitlines()
    bss = int(size_out[1].split()[2])
    assert bss == 0

    # Zero-entropy constant buffer -> H_0 == 0, A_tau == 1, Phi_4 == 1.0, COMPRESS_LOCAL
    st_zero = k.analyze_bytes(b"A" * 4096)
    assert st_zero["h0_bits_per_byte"] == 0.0
    assert st_zero["a_tau"] == 1
    assert st_zero["phi4"] == 1.0
    assert st_zero["tier_recommendation"] == "COMPRESS_LOCAL"

    # Uniform 256-byte stream -> H_0 ~ 8.0, A_tau == 0 at tau=1/256, Phi_4 ~ 1/64, OFFLOAD_COLD
    unif = bytes(i & 0xFF for i in range(4096))
    st_unif = k.analyze_bytes(unif, tau=1.0 / 256.0)
    assert 7.99 <= st_unif["h0_bits_per_byte"] <= 8.001
    assert st_unif["a_tau"] == 0
    assert abs(st_unif["phi4"] - (1.0 / 64.0)) < 0.002
    assert st_unif["tier_recommendation"] == "OFFLOAD_COLD"

    # PackBits roundtrip
    enc = k.packbits_encode(b"Z" * 2048 + b"hello-gem-storage" + b"\x00" * 512)
    assert len(enc) < 128
    dec = k.packbits_decode(enc, 2048 + 17 + 512)
    assert dec == (b"Z" * 2048 + b"hello-gem-storage" + b"\x00" * 512)


def test_sympy_storage_theorems_all_proved() -> None:
    proof = REPO_ROOT / "proofs" / "verify_gem_storage_theorems.py"
    proc = subprocess.run([sys.executable, str(proof)], capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)
    assert data["all_proved"] is True
    assert len(data["theorems"]) == 5


def test_fastcdc_cas_vault_dedup_and_cold_stub_offload(tmp_path: Path) -> None:
    from caustic.gem_storage import (
        GemStorageVault,
        offload_file_to_cold_tier,
        recall_file_from_stub,
        scan_directory_breakdown,
    )

    vault = GemStorageVault(tmp_path / "vault")

    # Deterministic structured data + shifted version + exact clone
    base = b"".join(f"record_{i:05d}: gem_storage_fastcdc_payload_data\n".encode("ascii") for i in range(1800))
    shifted = b"PREPEND_HEADER_SHIFT_73_BYTES_TO_TEST_FASTCDC_SHIFT_INVARIANCE___________" + base

    m1 = vault.ingest_bytes("base.log", base)
    m2 = vault.ingest_bytes("shifted.log", shifted)
    m3 = vault.ingest_bytes("clone.log", base)

    assert m1["chunk_count"] >= 2
    assert m2["dedup_hits"] >= 1  # FastCDC shift-invariance preserves tail chunks!
    assert m3["dedup_hits"] == m3["chunk_count"]  # Exact clone = 100% dedup hit!

    assert vault.restore_object(m1["object_id"]) == base
    assert vault.restore_object(m2["object_id"]) == shifted
    assert vault.restore_object(m3["object_id"]) == base

    summ = vault.summary()
    assert summ["object_count"] == 3
    assert summ["total_multiplier"] > 4.0
    assert summ["saved_pct"] > 75.0

    audit = vault.verify_all()
    assert audit["all_verified"] is True
    assert audit["checked_objects"] == 3

    # Verified cold-tier offload with local reclaim + bit-exact recall from stub
    hot_dir = tmp_path / "hot"
    hot_dir.mkdir()
    src_file = hot_dir / "cold_model_sample.bin"
    payload = os.urandom(65536)
    src_file.write_bytes(payload)
    # Also write a duplicate to verify bounded directory scanner
    (hot_dir / "dup_copy.bin").write_bytes(payload)

    scan = scan_directory_breakdown(hot_dir)
    assert scan["scanned_files"] == 2
    assert len(scan["duplicate_groups"]) == 1
    assert scan["reclaimable_dup_bytes"] == 65536

    cold_root = tmp_path / "cold_cloud_sim"
    off = offload_file_to_cold_tier(src_file, cold_root, delete_local=True)
    assert off["ok"] is True
    assert off["verified_remote_sha384"] is True
    assert not src_file.exists()  # Safely reclaimed ONLY after remote SHA-384 verified!
    stub_path = Path(off["stub_path"])
    assert stub_path.is_file()
    assert off["local_virtualization_mult"] > 50.0

    recalled = recall_file_from_stub(stub_path)
    assert recalled["ok"] is True
    assert src_file.read_bytes() == payload
    assert recalled["sha384"] == hashlib.sha384(payload).hexdigest()


def test_ptp_archive_pack_unpack_and_4way_pt_experiment(tmp_path: Path) -> None:
    from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest
    from caustic.gem_storage import (
        GemStorageKernel,
        pack_bytes_into_ptp_archive,
        project_storage_slide_to_pt2,
        run_pt_storage_experiment,
        unpack_bytes_from_ptp_archive,
    )

    items = {
        "a.txt": b"Nuclide Research ||| GEM Storage inside Presentation Team\n" * 400,
        "b_clone.txt": b"Nuclide Research ||| GEM Storage inside Presentation Team\n" * 400,
        "c_bin.dat": bytes((i * 37) & 0xFF for i in range(8192)),
    }
    packed = pack_bytes_into_ptp_archive(items, tmp_path / "ptp_out", deck_name="TESTSTR")
    ptp_path = Path(packed["ptp_path"])
    assert ptp_path.is_file()
    assert packed["c99_tlv_scan"]["valid_tlv"] is True
    assert packed["c99_tlv_scan"]["has_pt2_header"] is True
    assert packed["c99_tlv_scan"]["cas_records"] >= 1
    assert packed["end_to_end_ratio"] > 5.0

    # Standard 1990 PT 2.0 manifest parser still reads cover slide cleanly!
    parsed = parse_pt2_ptp_manifest(ptp_path.read_bytes())
    assert len(parsed["slides"]) >= 1

    # Bit-exact unpack from .PTP
    unpacked = unpack_bytes_from_ptp_archive(ptp_path, kernel=GemStorageKernel())
    assert unpacked == items

    # 4-way empirical experiment (Theorem S1-S4)
    exp = run_pt_storage_experiment(work_dir=tmp_path / "exp", nesting_depth=5)
    assert exp["exp_a_vdi_kolmogorov"]["compactness_ratio"] > 1000.0
    assert exp["exp_b_fastcdc_ptp_cas"]["roundtrip_sha384_ok"] is True
    assert exp["exp_b_fastcdc_ptp_cas"]["end_to_end_ratio"] > 3.0
    # Honest Shannon wall: recursive .PTP nesting on random high-entropy bytes strictly grows!
    assert exp["exp_c_recursive_ptp_nesting"]["random_strictly_grew"] is True
    assert exp["exp_c_recursive_ptp_nesting"]["random_h0_bits"] > 7.9

    # Project STORAGE.PTS + STORLIVE.PTP
    proj = project_storage_slide_to_pt2(pt2_root=tmp_path / "pt2_root")
    assert Path(proj["pts_path"]).is_file()
    assert Path(proj["ptp_path"]).is_file()
    assert proj["bytes"] > 500


def test_storage_inside_presentation_team_aes_vdi_and_cli(tmp_path: Path) -> None:
    from caustic.gem_aes_vdi_wm import GemAesVdiDesktop
    from caustic.gem_agent_pt_protocol import AGENT_SLIDE_SPECS, AgentGemPtKernel
    from caustic.gem_in_pt_shell import GemInsidePresentationTeamShell
    from caustic.gem_panel_pt import PANEL_PT_BY_ID, extract_panel_pt_bundle, normalize_panel_id
    from caustic.gem_storage_ui import STORAGE_CSS, GemStorageView

    # 1. CSS hygiene (theme-neutral, zero background-color, zero em dashes)
    assert "background-color" not in STORAGE_CSS.lower()
    assert "\u2014" not in STORAGE_CSS

    # 2. Standalone GemStorageView smoke + sync experiment
    sv = GemStorageView(vault_root=tmp_path / "ui_vault")
    exp = sv.run_experiment_sync()
    assert exp["exp_b_fastcdc_ptp_cas"]["roundtrip_sha384_ok"] is True
    rec_pt2 = sv.project_to_pt2(pt2_root=tmp_path / "pt2_ui")
    assert Path(rec_pt2["pts_path"]).is_file()

    # 3. Embedded directly inside Presentation Team Slide 08 (right next to Rome OS Slide 07!)
    shell = GemInsidePresentationTeamShell(pt2_root=tmp_path / "pt2_shell")
    slide_ids = [s[0] for s in shell.SLIDE_SPECS]
    assert "rome_os" in slide_ids and "storage" in slide_ids
    assert shell._storage_view is None  # Lazy O(0)-boot invariant!
    st_snap = shell.open_storage()
    assert shell._storage_view is not None
    assert "pools" in st_snap
    rec_shell = shell.project_storage_slide(pt2_root=tmp_path / "pt2_shell")
    assert Path(rec_shell["pts_path"]).is_file()

    # 4. Agent PT Slide 11 + live VDI slide bytes
    ag_ids = [s[0] for s in AGENT_SLIDE_SPECS]
    assert "storage" in ag_ids
    agk = AgentGemPtKernel(pt2_root=tmp_path / "pt2_ag")
    vdi_bytes = agk.vdi_bytes_for_slide("storage")
    assert vdi_bytes[:2] == b"\xff\xff" and len(vdi_bytes) > 500

    # 5. Isolated 42nd/43rd C99 AES+VDI Presentation Team Window (`STORAGPT.PTP`)
    assert normalize_panel_id("storage") == "storage"
    assert normalize_panel_id("disk") == "storage"
    assert "storage" in PANEL_PT_BY_ID
    bundle = extract_panel_pt_bundle("storage", events=[], session_id="test_stor", probe_network=False)
    desk = GemAesVdiDesktop(width=960, height=600, app_id="storage", bundle=bundle, base_workspace=tmp_path / "aes_ws")
    rendered = desk.render()
    assert rendered["framebuffer_sha384"] and len(desk.slides) >= 3
    assert rendered["dos_name"] == "STORAGPT"

    # 6. CLI `gem-dashboard storage experiment --json`
    from caustic.cli import main as cli_main

    rc = cli_main(["storage", "pools", "--json"])
    assert rc == 0


def test_rome_os_storage_routes_and_clean_js() -> None:
    from caustic.spatial_layout import APP_ROLE_CUES, STUDIO_AND_KERNEL_APP_IDS

    assert "storage" in STUDIO_AND_KERNEL_APP_IDS
    assert "storage" in APP_ROLE_CUES
    gtk_src = (REPO_ROOT / "src" / "caustic" / "gtk_app.py").read_text(encoding="utf-8")
    assert 'id="storage"' in gtk_src and "_build_storage_panel" in gtk_src

    desk = REPO_ROOT / "tools" / "rome_os" / "zoe_gem_desktop.py"
    txt = desk.read_text(encoding="utf-8")
    assert "/api/rome/storage/status" in txt
    assert "/api/rome/storage/experiment" in txt
    assert "/api/rome/storage/project-pt2" in txt
    assert "openStorageDesk" in txt
    assert "\u2014" not in (REPO_ROOT / "src" / "caustic" / "gem_storage.py").read_text(encoding="utf-8")
    assert "\u2014" not in (REPO_ROOT / "src" / "caustic" / "gem_storage_ui.py").read_text(encoding="utf-8")
