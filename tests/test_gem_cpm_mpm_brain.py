"""Verification suite for CP/M 2.2 + MP/M-II 599 GiB Cortical Weight Brain & GEM-N PT/VDI/AES App."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from caustic.gem_cpm_mpm_brain import (
    CODEC_GGUF_QUANT,
    CODEC_SVD_CSPC_CPW,
    CONSTITUTIONAL_FLAGS,
    CPM_MPM_BRAIN_CONTRACT,
    CPM_MPM_ERR_CLIFF_FLIP,
    CPM_MPM_ERR_F16_ECHO,
    CPM_MPM_ERR_MX_BUSY,
    CPM_MPM_ERR_RAM_CEILING,
    CPM_MPM_ERR_RPL_GATE,
    CPM_MPM_OK,
    CPM_MPM_SECTOR_BYTES,
    CpmMpmBrainKernel,
    FAM_GEMMA,
    FAM_GRANITE,
    FAM_QWEN,
    LOBE_BIOMED_SAFETY,
    LOBE_CODE_MATH,
    LOBE_HEAVY_COLD,
    LOBE_THALAMUS,
    REPO_ROOT,
    SFLAG_COLD_STUB_G,
    SFLAG_PINNED_THALAMUS,
    SFLAG_VERIFIED_DIGEST,
    STORE_BICAMERAL,
    STORE_OLLAMA,
    WKIND_COLD_STUB,
    WKIND_EXACT_DUP,
    WKIND_HOT_BASE,
    WKIND_SLERP_RECIPE,
    compile_cpm_mpm_cortical_brain,
)


def test_c99_abi_sector_size_and_constitutional_mask() -> None:
    k = CpmMpmBrainKernel(max_host_ram_mib=16384)
    assert int(k._lib.gem_cpm_mpm_sector_size()) == 128
    assert int(k._lib.gem_cpm_mpm_constitutional_mask()) == 0x09
    assert CONSTITUTIONAL_FLAGS["advisory_only"] is True
    assert CONSTITUTIONAL_FLAGS["sentience_claimed"] is False
    assert CONSTITUTIONAL_FLAGS["l5_agi_qualified"] is False


def test_cpm_sector_crc32c_and_exact_128_byte_catalog() -> None:
    k = CpmMpmBrainKernel(max_host_ram_mib=16384)
    dig = bytes(range(16))
    i0 = k.add_sector(
        drive_code=3,
        name8="FUNCGEM0",
        ext3="GGF",
        short_label="functiongemma",
        kind=WKIND_HOT_BASE,
        family_id=FAM_GEMMA,
        lobe_id=LOBE_THALAMUS,
        sister_id=0,
        store_id=STORE_OLLAMA,
        quant_bits_x10=45,
        logical_bytes=300 * 1024**2,
        physical_hot_bytes=300 * 1024**2,
        physical_cold_bytes=0,
        ram_req_mib=400,
        flags=SFLAG_PINNED_THALAMUS | SFLAG_VERIFIED_DIGEST,
        digest16=dig,
    )
    i1 = k.add_sector(
        drive_code=3,
        name8="DUP00001",
        ext3="DUP",
        short_label="dup-funcgemma",
        kind=WKIND_EXACT_DUP,
        family_id=FAM_GEMMA,
        lobe_id=LOBE_THALAMUS,
        sister_id=0,
        store_id=STORE_BICAMERAL,
        quant_bits_x10=45,
        logical_bytes=300 * 1024**2,
        physical_hot_bytes=0,
        physical_cold_bytes=0,
        parent_a=i0,
        ram_req_mib=0,
        digest16=dig,
    )
    assert i0 == 0 and i1 == 1
    cat = k.export_catalog()
    assert len(cat) == 2 * CPM_MPM_SECTOR_BYTES
    ok, total = k.verify_catalog_crc32c(cat)
    assert ok == 2 and total == 2

    # Corrupt 1 byte -> Castagnoli CRC-32C must catch it
    corrupted = bytearray(cat)
    corrupted[50] ^= 0xFF
    ok2, total2 = k.verify_catalog_crc32c(bytes(corrupted))
    assert ok2 == 1 and total2 == 2


def test_mpm_invariants_i1_i4_i6_and_f16_zero_lineage() -> None:
    k = CpmMpmBrainKernel(max_host_ram_mib=16384)
    dig = b"\xAA" * 16
    i_qw = k.add_sector(
        drive_code=3, name8="QWEN35B4", ext3="GGF", short_label="qwen3.5:4b",
        kind=WKIND_HOT_BASE, family_id=FAM_QWEN, lobe_id=LOBE_CODE_MATH, sister_id=6,
        store_id=STORE_OLLAMA, quant_bits_x10=45,
        logical_bytes=3400 * 1024**2, physical_hot_bytes=3400 * 1024**2, physical_cold_bytes=0,
        ram_req_mib=4000, digest16=dig,
    )
    i_qw2 = k.add_sector(
        drive_code=3, name8="CLAIRE01", ext3="REC", short_label="claire:q8",
        kind=WKIND_SLERP_RECIPE, family_id=FAM_QWEN, lobe_id=LOBE_CODE_MATH, sister_id=6,
        store_id=STORE_OLLAMA, quant_bits_x10=80,
        logical_bytes=5200 * 1024**2, physical_hot_bytes=0, physical_cold_bytes=0,
        parent_a=i_qw, parent_b=i_qw, slerp_t_q15=16384, ram_req_mib=5600, digest16=dig,
    )
    i_gr = k.add_sector(
        drive_code=3, name8="GRANIT02", ext3="GGF", short_label="granite4:3b",
        kind=WKIND_HOT_BASE, family_id=FAM_GRANITE, lobe_id=LOBE_BIOMED_SAFETY, sister_id=3,
        store_id=STORE_OLLAMA, quant_bits_x10=45,
        logical_bytes=2100 * 1024**2, physical_hot_bytes=2100 * 1024**2, physical_cold_bytes=0,
        ram_req_mib=2500, digest16=dig,
    )
    i_big = k.add_sector(
        drive_code=7, name8="GEMMA26B", ext3="STB", short_label="gemma4:26b",
        kind=WKIND_COLD_STUB, family_id=FAM_GEMMA, lobe_id=LOBE_HEAVY_COLD, sister_id=2,
        store_id=STORE_OLLAMA, quant_bits_x10=45,
        logical_bytes=18000 * 1024**2, physical_hot_bytes=0, physical_cold_bytes=18000 * 1024**2,
        ram_req_mib=19500, flags=SFLAG_COLD_STUB_G, digest16=dig,
    )

    p1 = k.spawn_pd("QWEN_PD ", priority=100, console_id=1, taint_level=0)
    p2 = k.spawn_pd("GRAN_PD ", priority=90, console_id=2, taint_level=0)
    p_bad = k.spawn_pd("FAULT_PD", priority=80, console_id=3, taint_level=1)

    rc_q, b_q = k.page_in_lobe(p1, i_qw)
    assert rc_q == CPM_MPM_OK
    # F16 same-family echo MUST be blocked
    rc_f16, _ = k.page_in_lobe(p2, i_qw2, enforce_zero_lineage_against_bank=True, peer_bank_id=b_q)
    assert rc_f16 == CPM_MPM_ERR_F16_ECHO
    # Zero-lineage Granite verifier passes
    rc_g, _ = k.page_in_lobe(p2, i_gr, enforce_zero_lineage_against_bank=True, peer_bank_id=b_q)
    assert rc_g == CPM_MPM_OK
    # RAM ceiling blocks oversized 19.5 GiB cold model
    rc_oom, _ = k.page_in_lobe(p_bad, i_big)
    assert rc_oom == CPM_MPM_ERR_RAM_CEILING

    # Invariant I1: MXRAM abort reclamation
    assert k.mx_acquire("MXRAM   ", p_bad) == CPM_MPM_OK
    assert k.mx_acquire("MXRAM   ", p1) == CPM_MPM_ERR_MX_BUSY
    rc_ab, reclaimed = k.abort_pd(p_bad)
    assert rc_ab == CPM_MPM_OK and reclaimed >= 1
    assert k.mx_release("MXRAM   ", p1) == CPM_MPM_OK

    # Invariant I6: Kloster RPL Fn 151 gate
    assert k.call_rpl(p1, a_tau=2, phi4_q15=25000, target_sector=i_qw) == CPM_MPM_ERR_RPL_GATE
    assert k.call_rpl(p_bad, a_tau=1, phi4_q15=28000, target_sector=i_qw) == CPM_MPM_ERR_RPL_GATE
    assert k.call_rpl(p1, a_tau=1, phi4_q15=28000, target_sector=i_qw) == CPM_MPM_OK

    s = k.compute_summary()
    assert s["inv_i1_mx_conservation"] is True
    assert s["inv_i4_ram_and_common"] is True
    assert s["inv_b1_mass_conserved"] is True
    assert s["f16_echo_blocks"] == 1
    assert s["rpl_gate_blocks"] == 2


def test_com_and_relocated_prl_execution_and_4backend_vdi(tmp_path: Path) -> None:
    # Synthetic mini-fleet testing exact dedup, SLERP recipe, LoRA delta, hot base & cold stub
    d_ollama = tmp_path / "ollama"
    d_bic = tmp_path / "bicameral"
    d_ollama.mkdir()
    d_bic.mkdir()

    payload_qwen = (b"QWEN35_BASE_WEIGHTS_" * 70000)  # ~1.4 MB
    payload_gemma = (b"GEMMA4_BASE_WEIGHTS_" * 70000)
    payload_func = (b"FUNCTIONGEMMA_ROUTER" * 60000)
    payload_claire = (b"CLAIRE_SLERP_BRAIN__" * 70000)

    (d_ollama / "functiongemma.gguf").write_bytes(payload_func)
    (d_ollama / "qwen3.5-4b.gguf").write_bytes(payload_qwen)
    (d_ollama / "gemma4-e4b.gguf").write_bytes(payload_gemma)
    (d_ollama / "claire-brain-q8.gguf").write_bytes(payload_claire)
    # Exact bit-for-bit duplicate inside bicameral store
    (d_bic / "claire-brain-q8-copy.gguf").write_bytes(payload_claire)

    out_dir = tmp_path / "out"
    res = compile_cpm_mpm_cortical_brain(
        out_dir=out_dir,
        roots_override=[(STORE_OLLAMA, d_ollama), (STORE_BICAMERAL, d_bic)],
        render_vdi=True,
    )
    assert res["contract"] == CPM_MPM_BRAIN_CONTRACT
    assert res["crc32c_verified"] == {"ok": 5, "total": 5}
    assert res["summary"]["kind_counts"]["EXACT_DUP"] == 1
    assert res["summary"]["kind_counts"]["SLERP_RECIPE"] == 1
    assert res["summary"]["inv_i1_mx_conservation"] is True
    assert res["summary"]["inv_i4_ram_and_common"] is True
    assert res["summary"]["inv_b1_mass_conserved"] is True

    # Real Intel 8080 BRAIN.COM & relocated MP/M-II BRAIN.PRL execution
    ex = res["cpu_8080_execution"]
    assert ex["com_load_rc"] == 0 and ex["com_run_rc"] == 0 and ex["com_bytes"] == 256
    assert ex["prl_load_rc"] == 0 and ex["prl_run_rc"] == 0 and ex["prl_bytes"] == 688
    assert ex["prl_load_addr_hex"] == "0x4000" and ex["prl_relocations_applied"] == 6

    # 4-backend C99 VDI + PT 2.0 BRAINPT.PTP verification
    vdi = res["artifacts"]["vdi_4backends"]
    assert Path(vdi["argb32"]["path"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert Path(vdi["mono1"]["path"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert vdi["mono1"]["ink_pixels"] > 1000
    assert vdi["metafile_gem"]["eof_marker"] is True and vdi["metafile_gem"]["record_count"] > 40
    assert vdi["svg"]["has_svg_root"] is True and vdi["svg"]["ellipse_count"] == 0
    assert res["artifacts"]["pt2_deck"]["ptp_verified"] is True
    assert Path(res["artifacts"]["pt2_deck"]["ptp_path"]).is_file()


def test_pt_aes_vdi_space_registration_and_sympy_proofs(tmp_path: Path) -> None:
    from caustic.gem_aes_vdi_wm import GemAesVdiDesktop
    from caustic.gem_panel_pt import PANEL_PT_BY_ID, extract_panel_pt_bundle, normalize_panel_id

    assert normalize_panel_id("brain") == "cpm_mpm_brain"
    assert "cpm_mpm_brain" in PANEL_PT_BY_ID
    assert PANEL_PT_BY_ID["cpm_mpm_brain"].dos_name == "BRAINPT"

    bundle = extract_panel_pt_bundle("cpm_mpm_brain", events=[], session_id="test-cpm-mpm", probe_network=False)
    desk = GemAesVdiDesktop(width=960, height=600, app_id="cpm_mpm_brain", bundle=bundle, base_workspace=tmp_path)
    desk.layout_cascade()
    st = desk.render()
    assert st["app_id"] == "cpm_mpm_brain"
    assert st["dos_name"] == "BRAINPT"
    assert st["slide_count"] >= 3
    assert len(st["windows"]) >= 4
    assert len(st["framebuffer_sha384"]) == 96

    # SymPy B1-B8 proofs
    script = REPO_ROOT / "proofs" / "verify_cpm_mpm_brain_theorems.py"
    p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=True)
    data = json.loads(p.stdout)
    assert data["all_proved"] is True and data["passed"] == 8 and data["total"] == 8


def test_c99_v2_eq18_djs_cliff_and_cspc_roundtrip() -> None:
    import numpy as np

    k = CpmMpmBrainKernel(max_host_ram_mib=16384)
    eq_sharp = k.eq18_eval([0.94, 0.03, 0.02, 0.01], tau=0.12)
    eq_unif2 = k.eq18_eval([0.50, 0.50, 0.0, 0.0], tau=0.12)
    assert eq_sharp["a_tau"] == 1 and eq_sharp["phi4"] > 0.93
    assert eq_unif2["a_tau"] == 2 and abs(eq_unif2["phi4"] - (2.0 ** -0.75)) < 0.002

    dj_safe = k.djs_eval([0.94, 0.03, 0.02, 0.01], [0.91, 0.05, 0.03, 0.01])
    dj_flip = k.djs_eval([0.94, 0.03, 0.02, 0.01], [0.02, 0.94, 0.02, 0.02])
    assert dj_safe["cliff_safe"] is True and dj_safe["djs"] < 0.05
    assert dj_flip["cliff_safe"] is False and dj_flip["djs"] > 0.75

    idx = k.add_sector(
        drive_code=3, name8="HERMES32", ext3="LOR", short_label="hermes3-r32",
        kind=WKIND_HOT_BASE, family_id=FAM_QWEN, lobe_id=LOBE_CODE_MATH, sister_id=6,
        store_id=STORE_OLLAMA, quant_bits_x10=80,
        logical_bytes=100 * 1024**2, physical_hot_bytes=100 * 1024**2, physical_cold_bytes=0,
        ram_req_mib=512, digest16=b"\x33" * 16,
    )
    assert k.certify_sector(idx, phi4_q15=eq_sharp["phi4_q15"], djs_q15=dj_safe["djs_q15"], codec_id=CODEC_SVD_CSPC_CPW) == CPM_MPM_OK
    assert k.certify_sector(idx, phi4_q15=eq_unif2["phi4_q15"], djs_q15=dj_flip["djs_q15"], codec_id=CODEC_GGUF_QUANT) == CPM_MPM_ERR_CLIFF_FLIP
    ok, tot = k.verify_catalog_crc32c(k.export_catalog())
    assert ok == 1 and tot == 1

    # Real CSPC lossless (tau=0) and deadzone (tau=2) compression + CRC-32C tamper check
    rng = np.random.default_rng(7)
    arr = np.zeros(8192, dtype=np.int8)
    arr[::19] = rng.integers(-6, 7, size=arr[::19].size, dtype=np.int8)
    arr[400:460] = rng.integers(-7, 8, size=60, dtype=np.int8)
    arr[::257] = 68
    raw = arr.tobytes()

    c0, st0 = k.spectral_compress_i8(raw, deadzone_tau=0)
    assert st0["ratio"] > 5.0 and st0["energy_retained"] == 1.0
    assert k.spectral_decompress_i8(c0, len(raw)) == raw

    c2, st2 = k.spectral_compress_i8(raw, deadzone_tau=2)
    assert len(c2) < len(c0) and st2["energy_retained"] > 0.90
    dec2 = k.spectral_decompress_i8(c2, len(raw))
    assert len(dec2) == len(raw)

    tampered = bytearray(c0)
    tampered[-1] ^= 0x01
    with pytest.raises(RuntimeError):
        k.spectral_decompress_i8(bytes(tampered), len(raw))
