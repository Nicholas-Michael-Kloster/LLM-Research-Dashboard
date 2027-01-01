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

    # SymPy B1-B32 proofs
    script = REPO_ROOT / "proofs" / "verify_cpm_mpm_brain_theorems.py"
    p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=True)
    data = json.loads(p.stdout)
    assert data["all_proved"] is True and data["passed"] == data["total"] and data["total"] >= 36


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


def test_dorothy_8floppy_mesh_bit_exact_and_core47_mlp_fusion(tmp_path: Path) -> None:
    import base64
    import struct
    import numpy as np

    from caustic.gem_cpm_mpm_brain import (
        STORE_DOROTHY_ATLAS,
        STORE_DOROTHY_FLOPPY,
        STORE_ZOE_WEIGHTS,
    )
    from caustic.gem_cpm_mpm_compress import (
        audit_dri_8_floppies_readonly,
        compress_and_verify_core47_gemw_cpw,
        compress_dorothy_brain_meshes_cpw,
    )

    # 1. Synthetic 8-floppy read-only vault audit (zero proprietary payloads)
    vault = tmp_path / "floppy_vault"
    for idx in range(1, 9):
        ddir = vault / f"dri_disk_{idx:02d}_synthetic"
        ddir.mkdir(parents=True)
        raw = bytearray(b"\xF6" * (16 * 512))
        raw[0:11] = b"\xEB\x3C\x90SYNTH1.0"
        for s in range(1, 10):
            raw[s * 512 : s * 512 + 32] = bytes([(idx * 17 + s + j) & 0xFF for j in range(32)])
        (ddir / f"dri_disk_{idx:02d}.img").write_bytes(bytes(raw))
    dri_rep = audit_dri_8_floppies_readonly(vault)
    assert dri_rep["disk_count"] == 8
    assert dri_rep["public_github_forbidden"] is True
    assert dri_rep["total_slack_bytes"] == 8 * 6 * 512

    # 2. Synthetic Dorothy 3D mesh with >32767 uint16 face index jumps -> proves modular int16 wrap bit-exactness
    rng = np.random.default_rng(1985)
    nv, nf = 40000, 1200
    verts = np.cumsum(rng.integers(-20, 21, size=(nv, 3), dtype=np.int16), axis=0).astype(np.int16)
    faces = rng.integers(0, nv, size=(nf, 3), dtype=np.uint16)
    faces[0] = np.array([0, 39999, 1], dtype=np.uint16)  # forces delta = +39999 > 32767
    bm_obj = {
        "scale": 100.0,
        "cortexLH": {
            "nv": nv,
            "nf": nf,
            "v": base64.b64encode(verts.tobytes()).decode("ascii"),
            "f": base64.b64encode(faces.tobytes()).decode("ascii"),
        },
    }
    bm_js = tmp_path / "brain_meshes.js"
    bm_js.write_text("window.DOROTHY_MESHES = " + json.dumps(bm_obj) + ";\n", encoding="utf-8")

    bb_obj = {
        "sweep_points": [
            {"ag": float(i) * 1.5, "at": float(i % 7) + 1.0, "cpp": 65.0 + float(i) * 0.2, "phi4": 0.72 + (i % 5) * 0.03}
            for i in range(64)
        ]
    }
    bb_js = tmp_path / "biomechanics_benchmarks.js"
    bb_js.write_text("window.DOROTHY_BIOMECHANICS = " + json.dumps(bb_obj) + ";\n", encoding="utf-8")

    dort_cpw = tmp_path / "DOROTHY.CPW"
    dort_rep = compress_dorothy_brain_meshes_cpw(bm_js, bb_js, dort_cpw)
    assert dort_rep["bit_exact_roundtrip"] is True
    assert dort_rep["max_vertex_int16_error"] == 0
    assert dort_rep["face_index_mismatches"] == 0
    assert dort_rep["total_vertices"] == nv and dort_rep["total_triangles"] == nf
    assert dort_rep["biomechanics"]["roundtrip_cos"] > 0.999

    # 3. Synthetic GEMW float32 MLP (64->32->16->8) -> C99 CSPC compression + live MLP D_JS parity
    d0, d1, d2, d3 = 64, 32, 16, 8
    n_params = d0 * d1 + d1 + d1 * d2 + d2 + d2 * d3 + d3
    w_vec = rng.normal(0.0, 0.2, size=n_params).astype("<f4")
    gemw_p = tmp_path / "synth_core47.gemw"
    gemw_p.write_bytes(struct.pack("<4sIIIII", b"GEMW", 1, d0, d1, d2, d3) + w_vec.tobytes() + struct.pack("<I", 0))
    c47_rep = compress_and_verify_core47_gemw_cpw(gemw_p, tmp_path / "CORE47.CPW", deadzone=0, n_probes=64)
    assert c47_rep["compression_ratio"] > 3.5
    assert c47_rep["djs_cliff_certified"] is True
    assert c47_rep["mean_djs"] < 0.05

    # 4. Drive D: integration inside compile_cpm_mpm_cortical_brain
    dorothy_items = [
        {"store_id": STORE_DOROTHY_FLOPPY, "path": str(vault / "dri_disk_01_synthetic" / "dri_disk_01.img"), "label": "dorothy:dri_disk_01", "size_bytes": 16 * 512},
        {"store_id": STORE_DOROTHY_ATLAS, "path": str(bm_js), "label": "dorothy:mni152_meshes", "size_bytes": bm_js.stat().st_size},
        {"store_id": STORE_ZOE_WEIGHTS, "path": str(gemw_p), "label": "core47:airgap_mlp", "size_bytes": gemw_p.stat().st_size},
    ]
    res = compile_cpm_mpm_cortical_brain(
        out_dir=tmp_path / "brain_out",
        roots_override=[],
        dorothy_override=dorothy_items,
        render_vdi=False,
    )
    assert res["crc32c_verified"] == {"ok": 3, "total": 3}
    assert res["dorothy_sector_counts"] == {
        "dorothy_floppy": 1,
        "dorothy_atlas": 1,
        "zoe_weights": 1,
        "zoe_flywheel": 0,
    }


def _write_tiny_q8_gguf(path: Path, arch: str, weights: dict[str, "np.ndarray"]) -> None:
    import struct
    from caustic.lauren_brain_merger import quantize_q8_0_array

    def _pstr(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    # Minimal valid GGUF v3 header with 2 KV pairs (general.architecture, general.alignment)
    kv_buf = bytearray()
    kv_buf.extend(_pstr("general.architecture"))
    kv_buf.extend(struct.pack("<I", 8))  # GGUF_TYPE_STRING
    kv_buf.extend(_pstr(arch))
    kv_buf.extend(_pstr("general.alignment"))
    kv_buf.extend(struct.pack("<II", 4, 32))  # GGUF_TYPE_UINT32 = 32

    header = bytearray(struct.pack("<4sIQQ", b"GGUF", 3, len(weights), 2))
    header.extend(kv_buf)

    encoded: list[tuple[str, tuple[int, ...], bytes]] = []
    cur_off = 0
    for name, arr in weights.items():
        raw = quantize_q8_0_array(arr)
        dims = tuple(reversed(arr.shape))
        header.extend(_pstr(name))
        header.extend(struct.pack("<I", len(dims)))
        for d in dims:
            header.extend(struct.pack("<Q", int(d)))
        header.extend(struct.pack("<IQ", 8, cur_off))  # ggml_type 8 = Q8_0
        encoded.append((name, dims, raw))
        cur_off += ((len(raw) + 31) // 32) * 32

    pad = ((len(header) + 31) // 32) * 32 - len(header)
    header.extend(b"\x00" * pad)

    with path.open("wb") as fh:
        fh.write(header)
        for _n, _d, raw in encoded:
            fh.write(raw)
            rem = ((len(raw) + 31) // 32) * 32 - len(raw)
            if rem:
                fh.write(b"\x00" * rem)


def test_zoe_sovereign_weight_flywheel_offline_e2e(tmp_path: Path, monkeypatch) -> None:
    import numpy as np

    from caustic.setup_store import OMR_METHOD_PRESETS
    from caustic.zoe_weight_flywheel import (
        DEFAULT_ZOE_CREATIVE_SPEC,
        ZOE_HELDOUT_EXAM,
        ZoeFlywheelLedger,
        resolve_default_creative_intelligence,
        rollback_zoe_brain,
        run_zoe_flywheel_cycle,
        scout_hf_open_weights,
        verify_c99_f16_zero_lineage,
    )

    monkeypatch.setenv("CAUSTIC_CONFIG_DIR", str(tmp_path / "cfg"))

    # 1. Preset wiring check
    assert any(p["id"] == "zoe_sovereign_creative" for p in OMR_METHOD_PRESETS)

    # 2. Live C99 F16 zero-lineage guard: same family blocked, cross family passes
    f16 = verify_c99_f16_zero_lineage("gemma3", "granite4:3b")
    assert f16["distinct_vendor_family"] is True
    assert f16["f16_same_family_echo_blocked"] is True
    assert f16["f16_cross_family_allowed"] is True
    assert f16["gamma_id"] == 0.0

    # 3. Synthetic tiny Q8_0 GGUF pair (base + rank-2 specialist update)
    rng = np.random.default_rng(2026)
    base_w = {
        "blk.0.attn_q.weight": rng.normal(0.0, 0.25, size=(64, 64)).astype(np.float32),
        "blk.0.ffn_up.weight": rng.normal(0.0, 0.25, size=(64, 64)).astype(np.float32),
    }
    u = rng.normal(0.0, 0.15, size=(64, 2)).astype(np.float32)
    v = rng.normal(0.0, 0.15, size=(2, 64)).astype(np.float32)
    spec_w = {k: (arr + (u @ v)).astype(np.float32) for k, arr in base_w.items()}

    base_gguf = tmp_path / "base_gemma3_q8.gguf"
    spec_gguf = tmp_path / "spec_gemma3_q8.gguf"
    _write_tiny_q8_gguf(base_gguf, "gemma3", base_w)
    _write_tiny_q8_gguf(spec_gguf, "gemma3", spec_w)

    # 4. Usage-gap tracking (strictly anonymized, zero PII)
    fw_out = tmp_path / "brain_fw"
    ledger = ZoeFlywheelLedger(out_dir=fw_out)
    g_rec = ledger.record_usage_gap("math", a_tau=3, phi4=0.42, decision_gate="GATHER_MORE")
    assert g_rec["triggered_gap"] is True
    assert g_rec["priority_gap_domain"] == "math"

    # 5. Stage 0 HF scout filtering (blocks gated & abliterated, accepts exact parity)
    def _mock_search(_q: str) -> list[dict]:
        return [
            {"id": "bad/gemma-3-4b-abliterated-GGUF", "gated": False, "downloads": 9999, "tags": [], "siblings": [{"rfilename": "x.Q8_0.gguf"}]},
            {"id": "gated/gemma-3-4b-GGUF", "gated": True, "downloads": 5000, "tags": [], "siblings": [{"rfilename": "g.Q8_0.gguf"}]},
            {"id": "open/gemma-3-4b-math-GGUF", "gated": False, "downloads": 1200, "tags": ["license:apache-2.0"], "siblings": [{"rfilename": "m.Q8_0.gguf"}]},
        ]

    def _mock_probe(_repo: str, fn: str) -> dict:
        return {
            "ok": True,
            "architecture": "gemma3",
            "tensor_count": 2,
            "remote_total_bytes": 1024 * 1024,
            "fetched_bytes": 4096,
            "mergeable_types": True,
            "tensors": {k: ([64, 64], 8) for k in base_w},
            "url": f"https://example.invalid/{fn}",
        }

    sc = scout_hf_open_weights(base_gguf, domain="math", ledger=ledger, search_fn=_mock_search, probe_fn=_mock_probe)
    assert sc["compatible_count"] == 1
    assert sc["compatible"][0]["repo_id"] == "open/gemma-3-4b-math-GGUF"

    # 6. Build synthetic held-out probe rows (14/16 prior -> 15/16 cand, D_JS << 0.25)
    idx_map = {"A": 0, "B": 1, "C": 2, "D": 3}

    def _make_rows(correct_n: int, sharp: float = 0.90) -> list[dict]:
        rows = []
        for i, item in enumerate(ZOE_HELDOUT_EXAM):
            ans = item["answer"]
            ai = idx_map[ans]
            if i < correct_n:
                vec = [(1.0 - sharp) / 3.0] * 4
                vec[ai] = sharp
                pred = ans
            else:
                wi = (ai + 1) % 4
                vec = [(1.0 - sharp) / 3.0] * 4
                vec[wi] = sharp
                pred = ("A", "B", "C", "D")[wi]
            rows.append({"id": item["id"], "answer": ans, "pred": pred, "correct": pred == ans, "probs_abcd": vec})
        return rows

    ver_rows = [{"id": it["id"], "domain": it["domain"], "answer": it["answer"], "pred": it["answer"], "correct": True} for it in ZOE_HELDOUT_EXAM]

    # 6a. Promotion path: v1 -> v2 passes all 4 gates + generates CRC-32C .CPW delta + Slide S07
    res_ok = run_zoe_flywheel_cycle(
        out_dir=fw_out,
        domain="math",
        local_candidate_gguf=spec_gguf,
        seed_q8_gguf=base_gguf,
        blend_t=0.35,
        svd_rank=4,
        deadzone=1,
        skip_ollama=True,
        skip_quantize=True,
        skip_recompile_brain=True,
        verifier_tag="granite4:3b",
        prior_probe_rows=_make_rows(14, 0.88),
        cand_probe_rows=_make_rows(15, 0.91),
        verifier_rows=ver_rows,
    )
    assert res_ok["cycle"]["promoted"] is True
    assert res_ok["ledger_summary"]["active_version"] == 2
    assert Path(res_ok["cycle"]["cpw_path"]).is_file()
    assert res_ok["gate"]["gates"]["G1_supply_chain_and_finite"] is True
    assert res_ok["gate"]["gates"]["G2_heldout_non_regression"] is True
    assert res_ok["gate"]["gates"]["G3_c99_djs_cliff_safe"] is True
    assert res_ok["gate"]["gates"]["G4_f16_zero_lineage"] is True
    assert res_ok["gate"]["gates"]["G5_cern_thm89_dualgate"] is True

    # Verify NR-TR-2026-40 Capped-Tsallis Bandpass KKT & Theorem 15 Kloster-Jensen diversity
    from caustic.zoe_weight_flywheel import (
        compute_bandpass_kkt_fusion_weights,
        compute_kloster_jensen_diversity,
    )

    kkt_w = compute_bandpass_kkt_fusion_weights([0.95, 0.80, 0.72, 0.10], tau_max=0.35)
    assert abs(sum(kkt_w) - 1.0) < 1e-4
    assert max(kkt_w) <= 0.3501
    assert kkt_w[-1] == 0.0  # 0.00% noise-tail leak
    kj_same = compute_kloster_jensen_diversity([[0.9, 0.1], [0.9, 0.1]])
    kj_diff = compute_kloster_jensen_diversity([[0.9, 0.1], [0.2, 0.8]])
    assert kj_same["d_k"] == 0.0 and kj_diff["d_k"] > 0.10

    # Default Creative Intelligence resolver picks up saved zoe-brain:latest cleanly
    dci = resolve_default_creative_intelligence(check_live=False, out_dir=fw_out)
    assert dci["spec"] == DEFAULT_ZOE_CREATIVE_SPEC
    assert dci["zoe_active_version"] == 2
    assert dci["subscription_required"] is False

    # 6b. Anti-collapse rejection path: regression (15/16 -> 11/16) MUST be held without overwriting v2
    res_rej = run_zoe_flywheel_cycle(
        out_dir=fw_out,
        domain="coding",
        local_candidate_gguf=spec_gguf,
        blend_t=0.50,
        svd_rank=4,
        skip_ollama=True,
        skip_quantize=True,
        skip_recompile_brain=True,
        verifier_tag="granite4:3b",
        prior_probe_rows=_make_rows(15, 0.91),
        cand_probe_rows=_make_rows(11, 0.80),
        verifier_rows=ver_rows,
    )
    assert res_rej["cycle"]["promoted"] is False
    assert res_rej["ledger_summary"]["active_version"] == 2
    assert any("G2_accuracy_regression" in r for r in res_rej["gate"]["reject_reasons"])

    # 7. Instant non-destructive rollback v2 -> v1
    rb = rollback_zoe_brain(1, out_dir=fw_out, skip_ollama=True)
    assert rb["ok"] is True
    assert rb["from_version"] == 2
    assert rb["to_version"] == 1
    assert ZoeFlywheelLedger(out_dir=fw_out).summary()["active_version"] == 1

    # 8. 9-Sister Atom Creative Intelligence Factory: all 9 orbitals F16 zero-lineage + atomic multi-room queue
    from caustic.zoe_weight_flywheel import (
        claim_factory_job,
        complete_factory_job,
        get_atom_factory_status,
        submit_factory_job,
    )

    atom = get_atom_factory_status(out_dir=fw_out)
    assert atom["sister_count"] == 9
    assert atom["f16_ring_zero_lineage_verified"] is True
    assert all(orb["f16_zero_lineage_ok"] for orb in atom["orbitals"])

    sub = submit_factory_job("sage", domain="math", submitted_by_room="nucleus-zoe", out_dir=fw_out)
    assert sub["ok"] is True
    claimed = claim_factory_job("room-sage-qwen35", sister_ids=("sage", "tosi"), out_dir=fw_out)
    assert claimed is not None
    assert claimed["job"]["sister_id"] == "sage"
    # Second claim on same job returns None (atomic POSIX rename prevents races!)
    assert claim_factory_job("room-other", sister_ids=("sage",), out_dir=fw_out) is None
    done = complete_factory_job(claimed["job"]["job_id"], {"promoted": True, "version": 2}, out_dir=fw_out)
    assert done["ok"] is True
    assert get_atom_factory_status(out_dir=fw_out)["multi_room_queue"]["completed"] == 1

    # 9. GEM C99 AES + VDI 3.1 + Presentation Team 2.0 Atom Factory processing
    from caustic.zoe_weight_flywheel import process_atom_factory_in_gem_aes_vdi

    ag = process_atom_factory_in_gem_aes_vdi(out_dir=fw_out)
    assert ag["aes_c99_apps_registered"] == 9
    assert ag["aes_c99_ipc_verified"] == 9
    assert ag["aes_c99_windows_opened"] == 2
    assert ag["f16_ring_zero_lineage_verified"] is True
    assert Path(ag["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(ag["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(ag["vdi_4backends"]["svg_vector"]["path"]).is_file()
    assert Path(ag["vdi_4backends"]["mono1_pbm"]["path"]).is_file()


def test_gem_n_atom_growing_material_offline_e2e(tmp_path: Path) -> None:
    """Verify L0->L4 wrapped inside 8-depth GEM-N: monotone Lyapunov descent, crystal accretion, L0 non-corrosion & VDI."""
    from caustic.gem_n_atom_substrate import (
        get_gem_n_atom_status,
        run_gem_n_l0_l4_growth_benchmark,
    )

    # Deterministic mock models:
    # - L0 (`zoe-brain:latest`) solves 6/12 items and commits genuine Overconfident Errors on 6/12
    # - L2 zero-lineage peers (`qwen3.5:4b` Sage + `granite4:3b` Mono) solve the hard fractures verified by L4
    gold = {
        "m01": "2142",
        "m02": "1240",
        "m03": "47",
        "m04": "5",
        "c01": (
            "def run_len_encode(s):\n"
            "    if not s: return ''\n"
            "    out, ch, cnt = [], s[0], 1\n"
            "    for c in s[1:]:\n"
            "        if c == ch: cnt += 1\n"
            "        else: out.append(f'{ch}{cnt}'); ch, cnt = c, 1\n"
            "    out.append(f'{ch}{cnt}')\n"
            "    return ''.join(out)\n"
        ),
        "c02": (
            "def second_largest_unique(nums):\n"
            "    u = sorted(set(nums))\n"
            "    return u[-2] if len(u) >= 2 else None\n"
        ),
        "c03": (
            "def balanced_brackets(s):\n"
            "    st, mp = [], {')':'(', ']':'[', '}':'{'}\n"
            "    for c in s:\n"
            "        if c in '([{': st.append(c)\n"
            "        elif c in mp:\n"
            "            if not st or st.pop() != mp[c]: return False\n"
            "    return not st\n"
        ),
        "c04": (
            "def mod_pow_sum(base, exp, mod):\n"
            "    return sum(pow(base, k, mod) for k in range(1, exp + 1)) % mod if exp > 0 else 0\n"
        ),
        "s01": "256",
        "s02": "3",
        "s03": "28836",
        "s04": "0.125",
    }
    l0_weak = {"m03", "m04", "c02", "c03", "s03", "s04"}

    def _mock(model_tag: str, prompt: str, item_id: str) -> dict:
        if model_tag == "zoe-brain:latest" and item_id in l0_weak:
            # Simulate sharp Overconfident Error on L0
            return {
                "model": model_tag,
                "response": "9999" if not item_id.startswith("c") else "def broken(): return 0",
                "probs": [0.93, 0.03, 0.02, 0.02],
                "has_logprobs": True,
                "elapsed_sec": 0.001,
            }
        # Distinct probability profile on peer to exercise Theorem 15 D_K > 0
        probs = [0.95, 0.02, 0.02, 0.01] if model_tag == "zoe-brain:latest" else [0.80, 0.12, 0.05, 0.03]
        return {
            "model": model_tag,
            "response": gold[item_id],
            "probs": probs,
            "has_logprobs": True,
            "elapsed_sec": 0.001,
        }

    rep = run_gem_n_l0_l4_growth_benchmark(
        out_dir=tmp_path,
        mock_responder=_mock,
        reset_crystals=True,
    )
    assert rep["gen0_raw_l0"]["correct"] == 6
    assert rep["gen0_raw_l0"]["overconfident_errors"] == 6
    assert rep["gen1_gem_n_layered"]["correct"] == 12
    assert rep["gen1_gem_n_layered"]["accuracy_gain"] == 6
    assert rep["gen1_gem_n_layered"]["sleep_calm_items"] == 6
    assert rep["gen1_gem_n_layered"]["wake_repaired_items"] == 6
    assert rep["gen1_gem_n_layered"]["crystals_accreted"] == 6
    assert rep["gen1_gem_n_layered"]["lyapunov_strict_descent"] is True

    # Gen 2 recalls all 6 verified crystals with 12/12 SLEEP_CALM, zero Lyapunov energy, zero L0 drift!
    assert rep["gen2_grown_material"]["correct"] == 12
    assert rep["gen2_grown_material"]["crystal_cas_hits"] == 6
    assert rep["gen2_grown_material"]["sleep_calm_items"] == 12
    assert rep["gen2_grown_material"]["lyapunov_energy_v2"] == 0
    assert rep["gen2_grown_material"]["monotone_non_increasing"] is True
    assert rep["gen2_grown_material"]["l0_base_djs_drift"] == 0.0

    # Formal C99 kernel laws proved live
    fw = rep["formal_kernel_witnesses"]
    assert fw["halbwachs_pre_barrier"]["zero_delay_rejected"] is True
    assert fw["f16_same_family_echo_trap"]["same_family_echo_caught"] is True
    assert Path(rep["cpw_crystal_pack"]["path"]).is_file()
    assert rep["cpw_crystal_pack"]["cpw_bytes"] % 128 == 0
    assert rep["cpw_crystal_pack"]["fits_1440k_floppy"] is True
    assert Path(rep["droste_vdi_4backends"]["written"]["screen_png"]).is_file()

    st = get_gem_n_atom_status(out_dir=tmp_path)
    assert st["ledger"]["crystal_count"] == 6
    assert st["last_report_summary"]["gen2_accuracy"] == "12/12"

    # Verify Crystal -> Fusion Rotation handoff (Mixed-F16 LoRA JSONL + Flywheel gap + Atom queue)
    from caustic.gem_n_atom_substrate import export_crystals_to_fusion_rotation

    rot = export_crystals_to_fusion_rotation(out_dir=tmp_path, enqueue_atom_job=True, room_id="test-rot")
    assert rot["exported_crystals"] == 6
    assert Path(rot["jsonl_path"]).is_file()
    assert len(Path(rot["jsonl_path"]).read_text(encoding="utf-8").splitlines()) == 6
    assert rot["queued_atom_job"]["ok"] is True
    assert rot["l0_base_djs_drift"] == 0.0


def test_gem_n_9proc_fractal_dance_e2e(tmp_path: Path) -> None:
    """Spawn 9 REAL isolated OS subprocesses (9 Sisters x 8 GEM-N depths = 72 cells) across 3 repeating rounds."""
    from caustic.gem_n_9proc_dance import run_nine_subprocess_fractal_dance

    rep = run_nine_subprocess_fractal_dance(
        out_dir=tmp_path,
        rounds=3,
        mode="synthetic",
        enqueue_fusion_rotation=True,
    )
    assert rep["subprocesses_spawned"] == 9
    assert rep["all_9_pids_distinct"] is True
    assert len(rep["distinct_worker_pids"]) == 9
    assert rep["conductor_pid"] not in rep["distinct_worker_pids"]
    assert rep["total_gem_n_cells"] == 72
    assert rep["rounds_executed"] == 3

    # Verify strict global monotone Lyapunov descent + real F16 inter-process cross-pollination!
    assert rep["global_lyapunov_monotone"] is True
    assert rep["global_lyapunov_strict_drop"] is True
    assert rep["global_accuracy_curve"][-1] > rep["global_accuracy_curve"][0]
    assert rep["global_accuracy_curve"][-1] == rep["global_total_items"]
    assert rep["global_energy_curve"][-1] == 0
    assert rep["contract"] == "nuclide-gem-n-9proc-fractal-dance/v2.0"
    assert rep["total_crystals_accreted"] > 0
    assert rep["total_f16_cross_pollinations"] > 0
    assert rep["total_pot_repairs_local"] >= 1
    assert rep["total_pot_repairs_f16_peer"] >= 1
    assert rep["total_pot_sandbox_execs"] >= 2
    assert rep["l1_cpw_overlays_active"] >= 1
    assert rep["all_9_halbwachs_pre_verified"] is True
    assert rep["global_l0_djs_drift"] == 0.0

    # Verify C99 GEM AES 9/9 IPC, CP/M 1,152 B catalog, Master Fusion JSONL, and 4-backend VDI plates
    assert rep["c99_gem_aes_ipc"]["aes_apps_registered"] == 9
    assert rep["c99_gem_aes_ipc"]["aes_ipc_verified"] == 9
    assert rep["cpm_catalog"]["bytes"] == 9 * 128
    assert Path(rep["cpm_catalog"]["path"]).is_file()
    assert Path(rep["fusion_rotation_master"]["jsonl_path"]).is_file()
    assert rep["fusion_rotation_master"]["record_count"] == rep["total_crystals_accreted"]
    assert Path(rep["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["svg_vector"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["mono1_pbm"]["path"]).is_file()


def test_cycle9_q5_mixed_f16_lora_rotation_offline_e2e(tmp_path: Path) -> None:
    """Verify Cycle 9 Q5_0 dequant/quant parity, zero-leakage crystal dataset, C99 .CPW LoRA pack, and VDI plates."""
    import numpy as np

    from caustic.gguf_patch import _cosine_flat, dequant_q5_0_blocks, quantize_q5_0_blocks
    from caustic.gem_n_sage_lora_rotation import (
        UNSEEN_HOLDOUT_IDS,
        build_sage_rotation_dataset,
        pack_lora_npz_to_c99_cspc_cpw,
        render_sage_cycle9_vdi_plates,
    )

    # 1. Exact GGML Q5_0 quantize -> dequantize parity (cos > 0.998)
    rng = np.random.default_rng(9001)
    w = rng.normal(0.0, 0.05, size=(64, 64)).astype(np.float32)
    raw_q5 = quantize_q5_0_blocks(w)
    assert len(raw_q5) == (w.size // 32) * 22
    w_hat = dequant_q5_0_blocks(raw_q5, w.shape)
    assert _cosine_flat(w, w_hat) > 0.998

    # 2. Zero-leakage crystal dataset builder excludes unseen holdout prompts
    c_in = tmp_path / "crystals.jsonl"
    c_in.write_text(
        "\n".join([
            json.dumps({
                "messages": [
                    {"role": "user", "content": "Compute the exact sum of squares 1^2 + 2^2 + ... + 15^2. Reply with ONLY the final integer."},
                    {"role": "assistant", "content": "1240"},
                ],
                "metadata": {"item_id": "m02"},
            }),
            json.dumps({
                "messages": [
                    {"role": "user", "content": "Compute the exact integer value of 37 * 43 + 19 * 29. Reply with ONLY the final integer."},
                    {"role": "assistant", "content": "2142"},
                ],
                "metadata": {"item_id": "m01"},
            }),
        ]) + "\n",
        encoding="utf-8",
    )
    ds_out = tmp_path / "sage_rot.jsonl"
    ds_rep = build_sage_rotation_dataset([c_in], ds_out)
    assert ds_rep["zero_leakage_ok"] is True
    assert ds_rep["overlap_hits"] == []
    assert "m02" in ds_rep["crystal_ids_included"]
    for hid in UNSEEN_HOLDOUT_IDS:
        assert hid not in ds_rep["crystal_ids_included"]
    assert ds_rep["validation"]["ok"] is True

    # 3. Freestanding C99 "CSPC" .CPW LoRA delta pack (128-byte aligned, cos > 0.998)
    npz_p = tmp_path / "sage_test.lora.npz"
    np.savez(
        npz_p,
        **{
            "blk.0.attn_q.weight__A": rng.normal(0.0, 0.02, size=(8, 64)).astype(np.float32),
            "blk.0.attn_q.weight__B": rng.normal(0.0, 0.02, size=(64, 8)).astype(np.float32),
            "blk.0.attn_v.weight__A": rng.normal(0.0, 0.02, size=(8, 64)).astype(np.float32),
            "blk.0.attn_v.weight__B": rng.normal(0.0, 0.02, size=(64, 8)).astype(np.float32),
        },
    )
    cpw_p = tmp_path / "sage_test.cpw"
    cpw_rep = pack_lora_npz_to_c99_cspc_cpw(npz_p, cpw_p, base_gguf_bytes=397_800_000, deadzone_tau=0)
    assert cpw_p.is_file()
    assert cpw_rep["cpw_file_bytes"] % 128 == 0
    assert cpw_rep["bit_exact_ok"] is True
    assert cpw_rep["mean_delta_cos"] > 0.998
    assert cpw_rep["fits_144mb_floppy"] is True
    assert cpw_rep["compression_ratio_vs_base_gguf"] > 1000.0

    # 4. 4-backend C99 VDI 3.1 plate emission
    vdi = render_sage_cycle9_vdi_plates(
        {
            "dataset": ds_rep,
            "f14_q5_audit": {"mean_q4_0_cos_retention": 0.12, "mean_q5_0_cos_retention": 0.45, "mean_f16_cos_retention": 0.9999},
            "cpw_delta_pack": cpw_rep,
            "live_eval": {
                "splits": {
                    "sage_cycle8_slice_before": {"passed": 0, "total": 4, "rate": 0.0},
                    "sage_cycle8_slice_after": {"passed": 2, "total": 4, "rate": 0.5},
                    "crystal_distilled_before": {"passed": 2, "total": 8, "rate": 0.25},
                    "crystal_distilled_after": {"passed": 6, "total": 8, "rate": 0.75},
                    "unseen_holdout_before": {"passed": 0, "total": 3, "rate": 0.0},
                    "unseen_holdout_after": {"passed": 0, "total": 3, "rate": 0.0},
                },
                "gem_n_tower_replay": {"before": {"lyapunov_energy": 10407}, "after": {"lyapunov_energy": 5200}, "lyapunov_delta": -5207},
                "heldout_exam_16": {
                    "before_correct": 6, "after_correct": 7, "peer_f16_correct": 8,
                    "b01_new_wins": 1, "b10_regressions": 0, "mean_djs": 0.02, "max_nonfix_djs": 0.05,
                    "f45a_hidden_tail_before": 1, "f45a_hidden_tail_after": 0, "gates": {"all_gates_ok": True},
                },
            },
        },
        tmp_path / "vdi",
    )
    assert Path(vdi["argb32_png"]).is_file()
    assert Path(vdi["mono1_pbm"]).is_file()
    assert Path(vdi["metafile_gem"]).is_file()
    assert Path(vdi["svg_vector"]).is_file()


def test_cycle10_kl_phi4_lora_and_pot_e2e(tmp_path: Path) -> None:
    """Verify Cycle 10 zero-leakage PoT+MCQ crystal dataset, L4 PoT AST execution, and 4-backend VDI plates."""
    from caustic.gem_n_atom_substrate import _execute_pot_numeric_sandbox
    from caustic.gem_n_sage_lora_rotation import (
        DISJOINT_POT_SKILL_PAIRS,
        build_sage_v2_kl_phi4_pot_dataset,
        render_sage_cycle10_vdi_plates,
    )

    # 1. All 6 clean-room disjoint PoT skill exemplars execute cleanly in L4 AST sandbox
    for pair in DISJOINT_POT_SKILL_PAIRS:
        ex = _execute_pot_numeric_sandbox(pair["response"])
        assert ex["ok"] is True, f"PoT exemplar failed: {ex}"

    # 2. Zero-leakage Cycle 10 dataset excludes all 7 unseen math items and all 16 heldout MCQs
    c_in = tmp_path / "crystals.jsonl"
    c_in.write_text(
        json.dumps({
            "messages": [
                {"role": "user", "content": "Compute the exact sum of squares 1^2 + 2^2 + ... + 15^2. Reply with ONLY the final integer."},
                {"role": "assistant", "content": "1240"},
            ],
            "metadata": {"item_id": "m02"},
        }) + "\n",
        encoding="utf-8",
    )
    ds_out = tmp_path / "c10.jsonl"
    ds = build_sage_v2_kl_phi4_pot_dataset([c_in], ds_out)
    assert ds["zero_leakage_ok"] is True
    assert ds["overlap_hits"] == []
    assert len(ds["unseen_math_ids_protected"]) == 7
    assert ds["disjoint_pot_pairs"] == 6
    assert ds["disjoint_mcq_anchors"] == 6
    assert ds["validation"]["ok"] is True

    # 3. 4-backend C99 VDI 3.1 plate emission for Cycle 10
    vdi = render_sage_cycle10_vdi_plates(
        {
            "dataset": ds,
            "cycle9_v1_baseline": {"after_correct": 3, "mean_brier_after": 1.422, "max_nonfix_djs": 0.769},
            "f14_q5_audit": {"mean_q5_0_cos_retention": 0.62, "mean_f16_cos_retention": 0.99998},
            "cpw_delta_pack": {"cpw_file_bytes": 150016, "compression_ratio_vs_base_gguf": 2650.0, "mean_delta_cos": 0.99995, "cpw_crc32c_hex": "deadbeef"},
            "live_eval": {
                "splits": {
                    "crystal_distilled_before": {"passed": 0, "total": 8},
                    "crystal_distilled_after": {"passed": 4, "total": 8},
                    "sage_cycle8_slice_before": {"passed": 0, "total": 4},
                    "sage_cycle8_slice_after": {"passed": 2, "total": 4},
                },
                "heldout_exam_16": {
                    "before_correct": 5, "after_correct": 6, "mean_brier_before": 0.744, "mean_brier_after": 0.650,
                    "mean_phi4_before": 0.578, "mean_phi4_after": 0.680, "b01_new_wins": 1, "b10_regressions": 0,
                    "mean_djs": 0.04, "max_nonfix_djs": 0.12, "f45a_hidden_tail_before": 5, "f45a_hidden_tail_after": 3,
                    "gates": {"all_gates_ok": True},
                },
            },
            "unseen_pot_eval": {
                "base_raw_l0": {"passed": 0, "total": 7, "lyapunov_energy": 18000},
                "base_plus_l4_pot": {"passed": 4, "total": 7, "lyapunov_energy": 7500},
                "sage_v2_plus_l4_pot": {"passed": 6, "total": 7, "lyapunov_energy": 2500},
            },
        },
        tmp_path / "vdi10",
    )
    assert Path(vdi["argb32_png"]).is_file()
    assert Path(vdi["mono1_pbm"]).is_file()
    assert Path(vdi["metafile_gem"]).is_file()
    assert Path(vdi["svg_vector"]).is_file()


def test_cycle12_blind_public_gauntlet_offline_e2e(tmp_path: Path) -> None:
    """Verify Cycle 12 blind GSM8K + HumanEval engine, McNemar exact p, selective WAKE_PARENT, C99 AES & VDI."""
    from caustic.gem_n_public_gauntlet import (
        VENDOR_MONO_IBM,
        VENDOR_SAGE_ALIBABA,
        VENDOR_WAKE_MICROSOFT,
        VENDOR_ZOE_GOOGLE,
        exact_mcnemar_two_sided_p,
        run_cycle12_public_gauntlet,
    )

    assert abs(exact_mcnemar_two_sided_p(8, 0) - (2.0 / 256.0)) < 1e-12

    gsm_mock = [
        {"id": "g0", "row_idx": 0, "question": "Janet's ducks lay 16 eggs/day; eats 3, bakes 4, sells rest at $2.", "gold_num": 18.0},
        {"id": "g1", "row_idx": 1, "question": "A robe takes 2 bolts blue and half that much white. Total bolts?", "gold_num": 3.0},
    ]
    he_mock = [
        {
            "id": "HumanEval/0",
            "task_id": "HumanEval/0",
            "entry_point": "add_pos",
            "prompt": (
                "from typing import List\n\n"
                "def add_pos(xs: List[int]) -> int:\n"
                "    \"\"\"Return sum of strictly positive ints.\n"
                "    >>> add_pos([1, -2, 3])\n"
                "    4\n"
                "    \"\"\"\n"
            ),
            "test": "def check(candidate):\n    assert candidate([1, -2, 3]) == 4\n    assert candidate([-5, 0]) == 0\n",
        },
        {
            "id": "HumanEval/1",
            "task_id": "HumanEval/1",
            "entry_point": "double_n",
            "prompt": (
                "def double_n(n: int) -> int:\n"
                "    \"\"\"Return 2*n.\n"
                "    >>> double_n(4)\n"
                "    8\n"
                "    \"\"\"\n"
            ),
            "test": "def check(candidate):\n    assert candidate(4) == 8\n    assert candidate(-3) == -6\n",
        },
    ]

    def _mock(model_tag: str, prompt: str, tag_id: str) -> dict:
        if tag_id == "gsm_raw:g0":
            return {"model": model_tag, "response": "FINAL_ANSWER: 22", "probs": [0.9, 0.05, 0.05], "elapsed_sec": 0.001}
        if tag_id == "gsm_raw:g1":
            return {"model": model_tag, "response": "FINAL_ANSWER: 4", "probs": [0.9, 0.05, 0.05], "elapsed_sec": 0.001}
        if tag_id == "gsm_pot:g0":
            # Both Google & Alibaba agree -> SLEEP_CALM (no phi4 wake!)
            return {"model": model_tag, "response": "```python\ndef solve():\n    return (16 - 3 - 4) * 2\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.001}
        if tag_id == "gsm_pot:g1":
            # Zoe misses, Qwen + Granite + Phi-4 agree -> WAKE_PARENT consensus rescue!
            if model_tag == VENDOR_ZOE_GOOGLE:
                return {"model": model_tag, "response": "```python\ndef solve():\n    return 2 + 2\n```", "probs": [0.8, 0.2], "elapsed_sec": 0.001}
            return {"model": model_tag, "response": "```python\ndef solve():\n    return 2 + Fraction(2, 2)\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.001}
        if tag_id == "he:HumanEval/0":
            # Zoe fails public doctest; Qwen passes -> unique public verified!
            if model_tag == VENDOR_ZOE_GOOGLE:
                return {"model": model_tag, "response": "```python\ndef add_pos(xs):\n    return sum(xs)\n```", "probs": [0.9, 0.1], "elapsed_sec": 0.001}
            return {"model": model_tag, "response": "```python\ndef add_pos(xs):\n    return sum(x for x in xs if x > 0)\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.001}
        if tag_id == "he:HumanEval/1":
            # Both pass public doctest, Zoe fails negative edge -> differential probe catches it and wakes Phi-4!
            if model_tag == VENDOR_ZOE_GOOGLE:
                return {"model": model_tag, "response": "```python\ndef double_n(n):\n    return 2 * abs(n)\n```", "probs": [0.9, 0.1], "elapsed_sec": 0.001}
            if model_tag in (VENDOR_SAGE_ALIBABA, VENDOR_MONO_IBM, VENDOR_WAKE_MICROSOFT):
                return {"model": model_tag, "response": "```python\ndef double_n(n):\n    return 2 * n\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.001}
        return {"model": model_tag, "response": "", "probs": [0.5, 0.5], "elapsed_sec": 0.001}

    rep = run_cycle12_public_gauntlet(
        out_dir=tmp_path,
        gsm8k_items_override=gsm_mock,
        humaneval_items_override=he_mock,
        mock_responder=_mock,
    )
    assert rep["oracle_queries_during_inference"] == 0
    assert rep["gsm8k"]["arm_a_passed"] == 0 and rep["gsm8k"]["arm_b_passed"] == 2
    assert rep["humaneval"]["arm_a_passed"] == 0 and rep["humaneval"]["arm_b_passed"] == 2
    assert rep["combined"]["arm_b_passed"] == 4 and rep["combined"]["b01_wins"] == 4 and rep["combined"]["b10_losses"] == 0
    assert rep["selective_wake_parent"]["sleep_calm_items"] >= 2
    assert rep["gem_n_tower"]["l0_base_djs_drift"] == 0.0
    assert rep["c99_gem_aes_ipc"]["aes_ipc_verified"] is True
    assert Path(rep["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["svg_vector"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["mono1_pbm"]["path"]).is_file()


def test_cycle13_50x_stress_forge_e2e(tmp_path: Path) -> None:
    """Verify Cycle 13 breaking-point probes (AES 8-slot, shared JSON race, OOM) + fixed 18-PID scaled forge."""
    from caustic.gem_n_50x_stress_forge import run_cycle13_50x_stress_forge

    rep = run_cycle13_50x_stress_forge(out_dir=tmp_path, ladder=(9, 18), rounds=3)
    bp = rep["breaking_points"]
    assert bp["wall1_aes_overflow"]["broken_as_predicted"] is True
    assert bp["wall1_aes_overflow"]["naive_registered"] == 8
    assert bp["wall2_shared_json_race"]["broken_as_predicted"] is True
    assert bp["wall3_oom_weight_explosion"]["broken_as_predicted"] is True
    assert bp["wall6_emfile_pipe_exhaustion"]["broken_as_predicted"] is True
    assert rep["max_live_os_instances_passed"] == 18
    assert rep["max_live_c99_gem_n_cells_passed"] == 144
    r18 = rep["scale_ladder"][-1]
    assert r18["all_pids_distinct"] is True
    assert r18["peak_conductor_fds"] < 64
    assert r18["global_accuracy_curve"][-1] == r18["global_total_items"]
    assert r18["global_energy_curve"][-1] == 0
    assert r18["aes_multiplexed"]["all_verified"] is True
    assert r18["aes_multiplexed"]["waves_executed"] == 3
    assert r18["all_halbwachs_pre_verified"] is True
    assert r18["cpm_catalog_bytes"] == 18 * 128
    assert Path(rep["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["svg_vector"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["mono1_pbm"]["path"]).is_file()


def test_cycle14_c99_mach_swarm_e2e(tmp_path: Path) -> None:
    """Compile and execute Cycle 14 Native -O3 C99 Mach Swarm (1,000 -> 10,000 live sessions / 80,000 cells)."""
    from caustic.gem_n_50x_stress_forge import run_cycle14_c99_mach_swarm

    rep = run_cycle14_c99_mach_swarm(
        out_dir=tmp_path,
        ladder=(1000, 10000),
        reserve_mib=512,
        build_dir=tmp_path / "build",
    )
    assert rep["contract"] == "nuclide-gem-n-c99-mach-swarm/v1.0"
    assert rep["tower_bytes"] == 2536
    assert rep["ram_compression_vs_python"] > 22000.0
    assert rep["max_live_sessions_passed"] == 10000
    assert rep["max_live_c99_cells_passed"] == 80000
    assert rep["max_cell_steps_executed"] == 240000
    assert rep["max_cpm_catalog_logical_bytes"] == 10000 * 128
    assert rep["all_halbwachs_pre_verified"] is True
    assert rep["all_aes_ipc_verified"] is True
    assert rep["all_crc32c_nonzero"] is True
    assert rep["l0_base_djs_drift"] == 0.0
    assert rep["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["svg_vector"]["path"]).is_file()
    assert Path(rep["vdi_4backends"]["mono1_pbm"]["path"]).is_file()


def test_zoe_upgrade_and_layered_auto_ask_offline_e2e(tmp_path: Path) -> None:
    """Verify Zoe substrate upgrade (Cycle 11+12 crystal harvest -> CP/M .CPW) and auto L0->L4 ask paths."""
    from caustic.gem_n_atom_substrate import GemNCrystalLedger
    from caustic.gem_n_public_gauntlet import (
        VENDOR_ZOE_GOOGLE,
        ask_zoe_layered_verified,
        upgrade_zoe_brain_substrate,
    )

    # Seed Cycle 11 sister ledger + Cycle 12 blind gauntlet crystal ledger
    c11_dir = tmp_path / "dance_9proc" / "sisters" / "sage"
    l11 = GemNCrystalLedger(out_dir=c11_dir)
    l11.accrete_monolayer(
        item_id="m02",
        domain="math",
        prompt="Compute 1^2 + 2^2 + ... + 15^2.",
        verified_response="1240",
        verifier_reason="cycle11_f16_pot",
        source_model="zoe-brain:latest",
        source_sister="zoe",
        d_k_discordance=0.08,
        lyapunov_before=2560,
        lyapunov_after=0,
        pre_arm_token="a" * 24,
    )
    c12_dir = tmp_path / "public_gauntlet"
    l12 = GemNCrystalLedger(out_dir=c12_dir)
    l12.accrete_monolayer(
        item_id="gsm8k_0",
        domain="math",
        prompt="Janet's ducks lay 16 eggs per day. How much does she make?",
        verified_response="18",
        verifier_reason="cycle12_blind_gsm8k",
        source_model="9sister_gem_n_4vendor",
        source_sister="zoe+sage",
        d_k_discordance=0.02,
        lyapunov_before=2560,
        lyapunov_after=0,
        pre_arm_token="b" * 24,
    )

    up = upgrade_zoe_brain_substrate(out_dir=tmp_path, update_default_config=False, include_bundled_starter=False)
    assert up["l0_base_djs_drift"] == 0.0
    assert up["crystal_cas"]["crystals_after"] == 2
    assert up["crystal_cas"]["master_cpw_bytes"] % 128 == 0
    assert Path(up["crystal_cas"]["master_cpw_path"]).is_file()
    assert Path(up["receipt_path"]).is_file()

    # Verify bundled portable starter pack ships inside package & seeds fresh installs cleanly
    from caustic.gem_n_public_gauntlet import (
        _classify_ollama_vendor_family,
        _seed_ledger_from_starter_if_empty,
        get_bundled_zoe_crystal_starter_path,
    )

    starter_p = get_bundled_zoe_crystal_starter_path()
    assert starter_p is not None and starter_p.is_file()
    fresh_led = GemNCrystalLedger(out_dir=tmp_path / "fresh_user")
    seeded = _seed_ledger_from_starter_if_empty(fresh_led)
    assert seeded >= 44
    assert _classify_ollama_vendor_family("gemma3:4b") == "google"
    assert _classify_ollama_vendor_family("qwen2.5:3b") == "alibaba"
    assert _classify_ollama_vendor_family("granite4:3b") == "ibm"
    assert _classify_ollama_vendor_family("phi4:14b") == "microsoft"

    # 1. Instant 0-token SLEEP_CALM CAS recall on upgraded crystal (mock never invoked!)
    calls = {"n": 0}

    def _mock(model_tag: str, prompt: str, tag_id: str) -> dict:
        calls["n"] += 1
        if tag_id.startswith("zoe_math_pot:"):
            return {"model": model_tag, "response": "```python\ndef solve():\n    return 7 * 9\n```", "probs": [0.96, 0.04], "elapsed_sec": 0.001}
        if tag_id.startswith("zoe_code:"):
            return {"model": model_tag, "response": "```python\ndef sq(x):\n    return x * x\n```", "probs": [0.96, 0.04], "elapsed_sec": 0.001}
        if tag_id == "zoe_general:zoe":
            return {"model": model_tag, "response": "Uncertain initial draft.", "probs": [0.45, 0.35, 0.15, 0.05], "elapsed_sec": 0.001}
        return {"model": model_tag, "response": "Peer zero-lineage check.", "probs": [0.92, 0.08], "elapsed_sec": 0.001}

    r_cas = ask_zoe_layered_verified("Compute 1^2 + 2^2 + ... + 15^2.", out_dir=tmp_path, mock_responder=_mock)
    assert r_cas["mode"] == "crystal_cas_recall"
    assert r_cas["answer"] == "1240"
    assert r_cas["tokens_spent"] == 0
    assert calls["n"] == 0

    # 2. Auto-detected math PoT -> 2-vendor SLEEP_CALM agree -> auto-accretes -> instant repeat CAS hit!
    r_math = ask_zoe_layered_verified("Compute the exact integer value of 7 * 9.", out_dir=tmp_path, mock_responder=_mock)
    assert r_math["mode"] == "math_l4_pot_4vendor"
    assert r_math["answer"] == "63"
    assert r_math["woke_parent"] is False
    assert r_math["crystal_accreted"] is True
    calls_before = calls["n"]
    r_math2 = ask_zoe_layered_verified("Compute the exact integer value of 7 * 9.", out_dir=tmp_path, mock_responder=_mock)
    assert r_math2["mode"] == "crystal_cas_recall"
    assert calls["n"] == calls_before

    # 3. Auto-detected coding path -> L4 public doctest + edge consensus
    code_q = "def sq(x: int) -> int:\n    \"\"\"Return x*x.\n    >>> sq(3)\n    9\n    \"\"\"\n"
    r_code = ask_zoe_layered_verified(code_q, out_dir=tmp_path, mock_responder=_mock)
    assert r_code["mode"] == "coding_l4_doctest_4vendor"
    assert "return x * x" in r_code["answer"]
    assert r_code["woke_parent"] is False

    # 4. Auto-detected general path -> low Phi_4 triggers zero-lineage peer check automatically!
    r_gen = ask_zoe_layered_verified("Explain why layering beats brute-force compression.", out_dir=tmp_path, mock_responder=_mock)
    assert r_gen["mode"] == "general_l0_eq18_peer_gated"
    assert r_gen["woke_parent"] is True
    assert "Peer zero-lineage check" in r_gen["peer_second_opinion"]
    assert r_gen["l0_base_djs_drift"] == 0.0


def test_cycle15_brier_hedge_weighting_and_blind_edge_repair_e2e(tmp_path: Path) -> None:
    """Verify Theorem B20 weighting (fixes gsm8k_0021 weak-pair trap), Theorem B21 AST firewall, and full Cycle 15 E2E."""
    from caustic.gem_n_cycle15_adversarial import (
        VENDOR_CRITIC_MISTRAL,
        extract_safe_blind_asserts,
        resolve_weighted_gsm8k_consensus_v2,
        run_cycle15_adversarial_gauntlet,
    )
    from caustic.gem_n_public_gauntlet import (
        VENDOR_MONO_IBM,
        VENDOR_SAGE_ALIBABA,
        VENDOR_WAKE_MICROSOFT,
        VENDOR_ZOE_GOOGLE,
    )

    # 1. Theorem B20: Exact replay of gsm8k_0021 trap (zoe=2, granite=2, qwen=8, phi4=14 -> phi4 wins!)
    c_trap = resolve_weighted_gsm8k_consensus_v2({"zoe": 2.0, "granite": 2.0, "qwen": 8.0, "phi4": 14.0})
    assert c_trap["value"] == 14.0
    assert c_trap["is_split"] is True  # margin 2.2 - 1.8 = 0.4 < 1.5 -> triggers adversarial critique!

    # 2. Theorem B20: 3 independent small vendors (zoe + qwen + granite = 2.9 > 2.2) STILL override lone phi4
    c_three = resolve_weighted_gsm8k_consensus_v2({"zoe": 5.0, "qwen": 5.0, "granite": 5.0, "phi4": 9.0})
    assert c_three["value"] == 5.0
    assert c_three["is_split"] is False

    # 3. Theorem B21: AST firewall blocks unsafe assertions/imports while allowing literal checks
    raw_asserts = (
        "```python\n"
        "assert foo([]) == []\n"
        "assert foo(__import__('os').system('echo x')) == 0\n"
        "assert other_fn(1) == 2\n"
        "assert foo([1, 1, 2]) == [1, 2]\n"
        "```\n"
    )
    parsed = extract_safe_blind_asserts(raw_asserts, "foo")
    assert len(parsed) == 2
    assert parsed[0]["call_expr"] == "foo([])"
    assert parsed[1]["call_expr"] == "foo([1, 1, 2])"

    # 4. Full offline Cycle 15 5-vendor blind gauntlet E2E (0 oracle leaks, C99 AES + 4-backend VDI + .CPW)
    gsm_mock_items = [
        {"id": "gsm8k_0025", "row_idx": 25, "question": "Two easy items: 3 + 4?", "gold_num": 7.0},
        {"id": "gsm8k_0026", "row_idx": 26, "question": "Hard trap item with split council.", "gold_num": 14.0},
    ]
    he_mock_items = [
        {
            "id": "HumanEval/25",
            "task_id": "HumanEval/25",
            "entry_point": "dedup_sorted",
            "prompt": (
                "from typing import List\n\n"
                "def dedup_sorted(xs: List[int]) -> List[int]:\n"
                "    \"\"\"Return sorted unique integers.\n"
                "    >>> dedup_sorted([3, 1, 2])\n"
                "    [1, 2, 3]\n"
                "    \"\"\"\n"
            ),
            "test": "def check(candidate):\n    assert candidate([3, 1, 2]) == [1, 2, 3]\n    assert candidate([2, 2, 1]) == [1, 2]\n    assert candidate([]) == []\n",
        }
    ]

    def _mock_query(model_tag: str, prompt: str, tag_id: str, num_predict: int) -> dict:
        if tag_id == "gsm_raw:gsm8k_0025":
            return {"model": model_tag, "response": "FINAL_ANSWER: 7", "probs": [0.95, 0.05], "elapsed_sec": 0.01}
        if tag_id == "gsm_raw:gsm8k_0026":
            return {"model": model_tag, "response": "FINAL_ANSWER: 2", "probs": [0.91, 0.09], "elapsed_sec": 0.01}
        if tag_id == "gsm_pot:gsm8k_0025":
            return {"model": model_tag, "response": "```python\ndef solve():\n    return 7\n```", "probs": [0.96, 0.04], "elapsed_sec": 0.01}
        if tag_id == "gsm_pot:gsm8k_0026":
            if model_tag in (VENDOR_ZOE_GOOGLE, VENDOR_MONO_IBM):
                return {"model": model_tag, "response": "```python\ndef solve():\n    return 2\n```", "probs": [0.8, 0.2], "elapsed_sec": 0.01}
            if model_tag == VENDOR_SAGE_ALIBABA:
                return {"model": model_tag, "response": "```python\ndef solve():\n    return 8\n```", "probs": [0.7, 0.3], "elapsed_sec": 0.01}
            return {"model": model_tag, "response": "```python\ndef solve():\n    return 14\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.01}
        if tag_id.startswith("gsm_crit_"):
            return {"model": model_tag, "response": "```python\ndef solve():\n    assert 14 > 2\n    return 14\n```", "probs": [0.97, 0.03], "elapsed_sec": 0.01}
        if tag_id.startswith("he_synth:"):
            return {"model": model_tag, "response": "```python\nassert dedup_sorted([2, 2, 1]) == [1, 2]\nassert dedup_sorted([]) == []\n```", "probs": [0.95, 0.05], "elapsed_sec": 0.01}
        if tag_id == "he:HumanEval/25":
            if model_tag in (VENDOR_ZOE_GOOGLE, VENDOR_MONO_IBM):
                # Passes 1 public doctest [3, 1, 2] but fails duplicate edge case [2, 2, 1]!
                return {"model": model_tag, "response": "```python\ndef dedup_sorted(xs):\n    return sorted(xs)\n```", "probs": [0.85, 0.15], "elapsed_sec": 0.01}
            return {"model": model_tag, "response": "```python\ndef dedup_sorted(xs):\n    return sorted(set(xs))\n```", "probs": [0.96, 0.04], "elapsed_sec": 0.01}
        if tag_id.startswith(("he_rep_", "he_crit_")):
            return {"model": model_tag, "response": "```python\ndef dedup_sorted(xs):\n    return sorted(set(xs))\n```", "probs": [0.98, 0.02], "elapsed_sec": 0.01}
        raise AssertionError(f"Unexpected mock query: {model_tag} {tag_id}")

    rep = run_cycle15_adversarial_gauntlet(
        n_gsm8k=2,
        n_humaneval=1,
        offset=25,
        out_dir=tmp_path / "c15",
        query_fn=_mock_query,
        gsm8k_items_override=gsm_mock_items,
        humaneval_items_override=he_mock_items,
    )
    assert rep["oracle_queries_during_inference"] == 0
    assert rep["dataset_offset"] == 25
    assert rep["combined"]["arm_a_passed"] == 1
    assert rep["combined"]["arm_b_passed"] == 3
    assert rep["combined"]["b01_wins"] == 2 and rep["combined"]["b10_losses"] == 0
    assert rep["adversarial_critique"]["gsm_critiqued"] == 1
    assert rep["adversarial_critique"]["mistral_invocations"] >= 1
    assert rep["adversarial_critique"]["synth_edge_asserts_total"] == 2
    assert rep["c99_gem_aes_ipc"]["aes_ipc_verified"] is True
    assert rep["gem_n_tower"]["l0_base_djs_drift"] == 0.0
    assert rep["cpw_crystal_pack"]["crystals"] == 2
    assert Path(rep["vdi_4backends"]["png_path"]).is_file()
    assert Path(rep["vdi_4backends"]["gem_path"]).is_file()
    assert Path(rep["vdi_4backends"]["svg_path"]).is_file()
    assert Path(rep["vdi_4backends"]["pbm_path"]).is_file()


def test_cycle16_bitpacked_256b_mach_v2_and_cycle18_lever2_harvest(tmp_path: Path) -> None:
    """Verify Cycle 16 256-byte bit-packed C99 Mach Swarm v2 (0-LSB parity + VDI) and Cycle 18 zero-label D_K harvest."""
    from caustic.gem_n_atom_substrate import GemNCrystalLedger
    from caustic.gem_n_lever2_selfplay_lora import harvest_zero_label_dk_discordant_corpus
    from caustic.gem_n_mach_v2_cycle16 import run_cycle16_c99_mach_v2

    rep16 = run_cycle16_c99_mach_v2(
        out_dir=tmp_path / "c16",
        ladder=(1000, 10000),
        threads=2,
        reserve_mib=512,
        build_dir=tmp_path / "bin",
    )
    assert rep16["compact_tower_bytes"] == 256
    assert rep16["compression_vs_cycle14"] > 9.9
    assert rep16["ram_compression_vs_python"] == 225280.0
    assert rep16["max_live_sessions_passed"] == 10000
    assert rep16["max_live_c99_cells_passed"] == 80000
    assert rep16["all_halbwachs_pre_verified"] is True
    assert rep16["all_aes_ipc_verified"] is True
    assert rep16["all_zero_lsb_parity_verified"] is True
    assert rep16["all_simultaneous_live_ok"] is True
    assert rep16["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep16["vdi_4backends"]["argb32_png"]["path"]).is_file()

    # Cycle 18 zero-label D_K discordant harvest with strict zero-overlap holdout firewall
    lroot = tmp_path / "c18_root"
    led = GemNCrystalLedger(out_dir=lroot / "public_gauntlet")
    led.accrete_monolayer(
        item_id="gsm8k_0001",
        domain="math",
        prompt="Compute 6 * 7.",
        verified_response="42",
        verifier_reason="blind_ast_agree",
        source_model="5vendor",
        source_sister="zoe+sage",
        d_k_discordance=0.12,
        lyapunov_before=2560,
        lyapunov_after=0,
        pre_arm_token="c" * 24,
        pot_code="def solve():\n    return 6 * 7",
    )
    led.accrete_monolayer(
        item_id="HumanEval/2",
        domain="coding",
        prompt="def double_num(x: int) -> int:\n    '''Return 2*x.'''\n",
        verified_response="def double_num(x: int) -> int:\n    return 2 * x\n",
        verifier_reason="blind_doctest_agree",
        source_model="5vendor",
        source_sister="zoe+sage",
        d_k_discordance=0.14,
        lyapunov_before=2560,
        lyapunov_after=0,
        pre_arm_token="e" * 24,
    )
    led.accrete_monolayer(
        item_id="gsm8k_0099",
        domain="math",
        prompt="Held-out item must never enter train corpus.",
        verified_response="99",
        verifier_reason="blind_ast_agree",
        source_model="5vendor",
        source_sister="zoe+sage",
        d_k_discordance=0.12,
        lyapunov_before=2560,
        lyapunov_after=0,
        pre_arm_token="d" * 24,
    )
    man = harvest_zero_label_dk_discordant_corpus(
        root_dir=lroot,
        out_jsonl=tmp_path / "lever2.jsonl",
        exclude_ids=["gsm8k_0099"],
        min_d_k=0.05,
        include_lever3_ambiguous=False,
    )
    assert man["oracle_gold_labels_used"] == 0
    assert man["harvested_rows"] == 2
    assert man["harvested_item_ids"] == ["HumanEval/2", "gsm8k_0001"]
    assert man["train_holdout_overlap"] == 0
    assert man["jsonl_valid"] is True

    man_l3 = harvest_zero_label_dk_discordant_corpus(
        root_dir=lroot,
        out_jsonl=tmp_path / "lever2_l3.jsonl",
        exclude_ids=["gsm8k_0099"],
        min_d_k=0.05,
        include_lever3_ambiguous=True,
    )
    assert man_l3["verified_rows"] == 2
    assert man_l3["lever3_ambiguous_rows"] == 4
    assert man_l3["harvested_rows"] == 6
    assert man_l3["jsonl_valid"] is True

    # Verify Cycle 18 disjoint unseen eval + 4-backend VDI renderer (0 train/eval overlap, 0 ellipses)
    from caustic.gem_n_lever2_selfplay_lora import (
        evaluate_cycle18_lever2_before_after,
        render_cycle18_lever2_vdi_4backends,
    )

    def _mock_c18(tag: str, prompt: str, tid: str, num_predict: int = 210) -> dict:
        if "before" in tid:
            return {"response": "```python\ndef solve():\n    return 0\n```"}
        return {"response": "```python\ndef solve():\n    return 15\n```"}

    ev18 = evaluate_cycle18_lever2_before_after(
        before_tag="qwen2.5:0.5b",
        after_tag="zoe-lever2:latest",
        train_item_ids=man["harvested_item_ids"],
        gsm8k_override=[{"id": "gsm8k_0050", "question": "7 + 8?", "gold_num": 15.0}],
        humaneval_override=[],
        query_fn=_mock_c18,
        run_heldout_djs=False,
    )
    assert ev18["train_eval_overlap"] == 0
    assert ev18["before_passed"] == 0 and ev18["after_passed"] == 1 and ev18["b01_wins"] == 1
    vdi18 = render_cycle18_lever2_vdi_4backends(
        {
            "corpus": man,
            "f14_retention": {"q4_0_mean_cosine": 0.61, "f16_mean_cosine": 0.99998},
            "cpw_delta": {"cpw_bytes": 235520, "mean_delta_cosine": 0.9999},
            "unseen_eval": {**ev18, "heldout_djs": {"mean_djs": 0.04, "before_correct": 6, "after_correct": 8, "total": 16}},
        },
        tmp_path / "c18_vdi",
    )
    assert vdi18["ellipse_count"] == 0
    assert Path(vdi18["png_path"]).is_file()


def test_cycle17_resumable_sharded_marathon_idempotency(tmp_path: Path) -> None:
    """Verify Cycle 17 ResumableWaveCache replay + sharded Full-314 marathon aggregation & VDI 4-backend plate."""
    from caustic.gem_n_cycle17_full314 import ResumableWaveCache, run_cycle17_full314_marathon

    call_log: list[tuple[str, str]] = []

    def _mock_llm(model_tag: str, prompt: str, tag_id: str, num_predict: int = 210) -> dict:
        call_log.append((model_tag, tag_id))
        if tag_id.startswith("gsm_raw:"):
            return {"response": "Final answer: 1", "elapsed_sec": 0.01}
        if tag_id.startswith("gsm_pot:") or tag_id.startswith("gsm_crit"):
            ans = 10 if "0000" in tag_id else 20
            return {"response": f"```python\ndef solve():\n    return {ans}\n```", "elapsed_sec": 0.01}
        if tag_id.startswith("he_synth:"):
            return {"response": "```python\nassert add_one(0) == 1\nassert add_one(-1) == 0\n```", "elapsed_sec": 0.01}
        if "zoe-brain" in model_tag:
            return {"response": "```python\ndef add_one(x):\n    return x\n```", "elapsed_sec": 0.01}
        return {"response": "```python\ndef add_one(x):\n    return x + 1\n```", "elapsed_sec": 0.01}

    # 1. Verify ResumableWaveCache atomic write + 0-call replay on restart
    cache_file = tmp_path / "wave_cache.jsonl"
    c1 = ResumableWaveCache(cache_file, shard_label="test", inner_query_fn=_mock_llm, verbose=False)
    r1 = c1("zoe-brain:latest", "p1", "gsm_raw:gsm8k_0000", 210)
    assert c1.live_calls == 1 and c1.cache_hits == 0 and "1" in r1["response"]
    c2 = ResumableWaveCache(cache_file, shard_label="test", inner_query_fn=_mock_llm, verbose=False)
    r2 = c2("zoe-brain:latest", "p1", "gsm_raw:gsm8k_0000", 210)
    assert c2.live_calls == 0 and c2.cache_hits == 1 and r2["response"] == r1["response"]

    # 2. Verify 2-shard marathon runs cleanly, seals aggregate + 4-backend VDI, and skips on resume
    mock_shards = [
        {"shard_id": 0, "name": "shard_00_off000", "offset": 0, "n_gsm8k": 1, "n_humaneval": 1},
        {"shard_id": 1, "name": "shard_01_off025", "offset": 25, "n_gsm8k": 1, "n_humaneval": 0},
    ]
    gsm_over = {
        0: [{"id": "gsm8k_0000", "row_idx": 0, "question": "5 + 5?", "gold_answer_raw": "#### 10", "gold_num": 10.0}],
        25: [{"id": "gsm8k_0025", "row_idx": 25, "question": "10 + 10?", "gold_answer_raw": "#### 20", "gold_num": 20.0}],
    }
    he_over = {
        0: [{
            "id": "HumanEval/0",
            "task_id": "HumanEval/0",
            "prompt": "def add_one(x: int) -> int:\n    '''Return x + 1.\n    >>> add_one(2)\n    3\n    '''\n",
            "entry_point": "add_one",
            "test": "def check(candidate):\n    assert candidate(2) == 3\n    assert candidate(-1) == 0\n",
        }],
        25: [],
    }
    call_log.clear()
    agg1 = run_cycle17_full314_marathon(
        root_dir=tmp_path / "mroot",
        shards_override=mock_shards,
        query_fn=_mock_llm,
        gsm8k_override_by_offset=gsm_over,
        humaneval_override_by_offset=he_over,
        sync_zoe_after_each_shard=False,
        verbose=False,
    )
    first_calls = len(call_log)
    assert first_calls > 0
    assert agg1["oracle_queries_during_inference"] == 0
    assert agg1["shards_completed"] == 2
    assert agg1["combined"]["total_items"] == 3
    assert agg1["combined"]["arm_a_passed"] == 0
    assert agg1["combined"]["arm_b_passed"] == 3
    assert agg1["vdi_4backends"]["ellipse_count"] == 0
    assert Path(agg1["vdi_4backends"]["png_path"]).is_file()

    # Re-running the same marathon must execute ZERO additional model calls!
    agg2 = run_cycle17_full314_marathon(
        root_dir=tmp_path / "mroot",
        shards_override=mock_shards,
        query_fn=_mock_llm,
        gsm8k_override_by_offset=gsm_over,
        humaneval_override_by_offset=he_over,
        sync_zoe_after_each_shard=False,
        verbose=False,
    )
    assert len(call_log) == first_calls
    assert agg2["shards_completed"] == 2


def test_cycle19_single_sector_128b_mach_v3(tmp_path: Path) -> None:
    """Verify Cycle 19 128-byte Single-CP/M-Sector C99 Mach Swarm v3 (-pedantic, 0-LSB parity, 4-backend VDI)."""
    from caustic.gem_n_mach_v3_128b_cycle19 import run_cycle19_c99_mach_v3_128b

    rep19 = run_cycle19_c99_mach_v3_128b(
        out_dir=tmp_path / "c19",
        ladder=(1000, 10000),
        threads=2,
        reserve_mib=512,
        build_dir=tmp_path / "bin",
    )
    assert rep19["sector_tower_bytes"] == 128
    assert rep19["compression_vs_cycle14"] == 19.8125
    assert rep19["compression_vs_cycle16"] == 2.0
    assert rep19["ram_compression_vs_python"] == 450560.0
    assert rep19["max_live_sessions_passed"] == 10000
    assert rep19["max_live_c99_cells_passed"] == 80000
    assert rep19["max_cpm_sector_bijection_bytes"] == 10000 * 128
    assert rep19["all_halbwachs_pre_verified"] is True
    assert rep19["all_aes_ipc_verified"] is True
    assert rep19["all_zero_lsb_parity_verified"] is True
    assert rep19["all_simultaneous_live_ok"] is True
    assert rep19["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep19["vdi_4backends"]["argb32_png"]["path"]).is_file()


def test_cycle20_lever3_topk_a_tilde_phi4_dual_regime_optimization(tmp_path: Path) -> None:
    """Verify Theorems B25 & B26: Top-K A_tilde zero tail bias + real PyTorch dual-regime epistemic convergence."""
    import torch
    from caustic.f16_lora_studio import compute_lever3_epistemic_terms, validate_lora_jsonl

    # 1. Verify validate_lora_jsonl preserves epistemic_mode="ambiguous" alongside verified rows
    jl = tmp_path / "dual_regime.jsonl"
    jl.write_text(
        json.dumps({"prompt": "2+2?", "response": "4"}) + "\n"
        + json.dumps({"prompt": "Missing premise?", "response": "Cannot verify.", "epistemic_mode": "ambiguous", "u": 1}) + "\n",
        encoding="utf-8",
    )
    vr = validate_lora_jsonl(jl)
    assert vr["ok"] is True and vr["pair_count"] == 2
    assert vr["pairs"][0].get("epistemic_mode") is None
    assert vr["pairs"][1].get("epistemic_mode") == "ambiguous"

    # 2. Verify Theorem B25: on a V=4096 vocabulary, an overconfident spike (with weak plausible runner-ups)
    #    has Log-Space Top-64 A_tilde ~= 1.000 (tail bias < 0.005) while preserving crisp log-space gradients!
    v_dim = 4096
    logits_spike = torch.full((4, v_dim), -10.0)
    logits_spike[:, 0] = 5.0
    logits_spike[:, 1] = 0.2
    logits_spike[:, 2] = -0.3
    t_b25 = compute_lever3_epistemic_terms(logits_spike, tau=0.12, temp=0.35, topk=64, is_ambiguous=True)
    assert abs(t_b25["mean_a_tilde"] - 1.0) < 0.01
    assert t_b25["mean_phi4"] > 0.98
    assert float(t_b25["a_tilde_pen"].item()) > 0.95
    assert float(t_b25["phi4_pen"].item()) > 0.10

    # 3. Verify Theorem B26: real PyTorch gradient descent on ambiguous (u=1) logits pushes an overconfident
    #    hallucination spike (Phi_4 > 0.98, A_tilde ~= 1.0) smoothly into multi-modal honesty (Phi_4 <= 0.65, A_tilde >= 2.0)
    z_amb = logits_spike.clone().detach().requires_grad_(True)
    opt = torch.optim.Adam([z_amb], lr=0.20)
    for _ in range(80):
        opt.zero_grad()
        res = compute_lever3_epistemic_terms(
            z_amb, tau=0.12, temp=0.35, topk=64, phi4_ambig_cap=0.65, a_min_ambig=2.0, is_ambiguous=True
        )
        loss = res["phi4_pen"] + res["a_tilde_pen"]
        loss.backward()
        assert torch.isfinite(z_amb.grad).all()
        opt.step()

    res_after = compute_lever3_epistemic_terms(
        z_amb.detach(), tau=0.12, temp=0.35, topk=64, phi4_ambig_cap=0.65, a_min_ambig=2.0, is_ambiguous=True
    )
    assert res_after["mean_phi4"] <= 0.66
    assert res_after["mean_a_tilde"] >= 1.95
    # Verify exact discrete A_tau(p) >= 2 (at least 2 distinct tokens strictly exceed tau = 0.12!)
    exact_a_tau = int((res_after["probs"][0] > 0.12).sum().item())
    assert exact_a_tau >= 2
    assert float(res_after["phi4_pen"].item()) < 0.002
    assert float(res_after["a_tilde_pen"].item()) < 0.005


def test_cycle21_single_cacheline_64b_mach_v4(tmp_path: Path) -> None:
    """Verify Cycle 21 64-byte Single-L1-Cache-Line C99 Mach Swarm v4 (-pedantic, 0-LSB parity, 4-backend VDI)."""
    from caustic.gem_n_mach_v4_64b_cycle21 import run_cycle21_c99_mach_v4_64b

    rep21 = run_cycle21_c99_mach_v4_64b(
        out_dir=tmp_path / "c21",
        ladder=(1000, 10000),
        threads=2,
        reserve_mib=512,
        build_dir=tmp_path / "bin",
    )
    assert rep21["cacheline_tower_bytes"] == 64
    assert rep21["compression_vs_cycle14"] == 39.625
    assert rep21["compression_vs_cycle16"] == 4.0
    assert rep21["compression_vs_cycle19"] == 2.0
    assert rep21["ram_compression_vs_python"] == 901120.0
    assert rep21["max_live_sessions_passed"] == 10000
    assert rep21["max_live_c99_cells_passed"] == 80000
    assert rep21["max_arena_bytes"] == 10000 * 64
    assert rep21["all_halbwachs_pre_verified"] is True
    assert rep21["all_aes_ipc_verified"] is True
    assert rep21["all_zero_lsb_parity_verified"] is True
    assert rep21["all_simultaneous_live_ok"] is True
    assert rep21["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep21["vdi_4backends"]["argb32_png"]["path"]).is_file()


def test_cycle22_lever4_keystone_fp16_cpw_and_djs_cliff_rescue(tmp_path: Path) -> None:
    """Verify Cycle 22 Lever-4 Keystone-FP16 + INT4 'CSK4' .CPW codec, F14 flat bypass, LoRA NPZ pack, and VDI."""
    import numpy as np
    from caustic.gem_n_lever4_keystone_cpw import (
        pack_lora_npz_to_csk4_keystone_cpw,
        run_cycle22_lever4_keystone_benchmark,
    )

    rep22 = run_cycle22_lever4_keystone_benchmark(out_dir=tmp_path / "c22")
    assert rep22["all_gates_passed"] is True
    assert rep22["cpw_bytes"] % 128 == 0
    sw = rep22["superweight_cliff_benchmark"]
    assert sw["cliff_rescued"] is True
    assert sw["naive_int4"]["djs_cliff_tripped"] is True
    assert sw["lever4_csk4"]["djs_gate_pass"] is True
    assert sw["lever4_csk4"]["max_djs_bits"] < 0.05
    # Exact analytic erasure-saturation ratio for INT4 (Q=7): (b^2/3) / ((b/7)^2/12) = 588/3 = 196.0x!
    assert sw["empirical_mse_reduction_x"] > 180.0
    assert sw["crc32c_verified"] is True
    assert sw["tamper_1bit_rejected"] is True
    assert sw["pack_meta"]["keystone_count"] == 16
    assert sw["pack_meta"]["compression_vs_fp32"] > 7.0

    # Counterexample F14 flat-spectrum auto-bypass: 0 keystones wasted, clean compression
    fl = rep22["flat_spectrum_counterexample"]
    assert fl["pack_meta"]["flat_spectrum_bypass"] is True
    assert fl["pack_meta"]["keystone_count"] == 0
    assert fl["lever4_csk4"]["djs_gate_pass"] is True

    # Real LoRA NPZ bundle packing (with spike in lora_B) -> 128-byte aligned CSK4 .CPW
    rng = np.random.default_rng(99)
    a_mat = rng.uniform(-0.1, 0.1, size=(8, 128)).astype(np.float32)
    b_mat = rng.uniform(-0.1, 0.1, size=(128, 8)).astype(np.float32)
    b_mat[3, 1] = 4.5
    b_mat[17, 5] = -4.2
    npz_p = tmp_path / "adapter.npz"
    np.savez(npz_p, **{"blk.23.attn_q.weight.lora_A": a_mat, "blk.23.attn_q.weight.lora_B": b_mat})
    pack_res = pack_lora_npz_to_csk4_keystone_cpw(npz_p, tmp_path / "adapter_csk4.cpw")
    assert pack_res["tensors_packed"] == 2
    assert pack_res["cpw_file_bytes"] % 128 == 0
    assert pack_res["total_keystones_fp16"] >= 2
    assert pack_res["mean_csk4_cosine"] > pack_res["mean_naive_int4_cosine"]
    assert pack_res["mean_csk4_cosine"] > 0.995
    assert rep22["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep22["vdi_4backends"]["argb32_png"]["path"]).is_file()


def test_cycle22_f17_shortcut_poisoning_ast_gate(tmp_path: Path) -> None:
    """Verify Theorem B30 / Counterexample F17 AST non-triviality gate rejects bare-constant & prose stubs."""
    from caustic.gem_n_lever2_selfplay_lora import (
        harvest_zero_label_dk_discordant_corpus,
        is_nontrivial_ast_python,
    )

    ok_const, r_const = is_nontrivial_ast_python("```python\ndef solve():\n    return 70000.0\n```")
    assert ok_const is False and r_const == "f17_constant_shortcut_poison"

    ok_prose, r_prose = is_nontrivial_ast_python("def solve():\n    return The number 2021 can be factored")
    assert ok_prose is False and r_prose == "f17_syntax_error"

    ok_real, r_real = is_nontrivial_ast_python("```python\ndef solve():\n    rem = 16 - 3 - 4\n    return rem * 2\n```")
    assert ok_real is True and "ast_nontrivial_ok" in r_real

    # Seed a ledger with 1 constant stub (rejected), 1 real PoT math trace (kept), and 1 coding trace (kept)
    led = {
        "crystals": {
            "k1": {
                "item_id": "gsm8k_0001",
                "domain": "math",
                "prompt": "A duck problem",
                "verified_response": "18.0",
                "pot_code": "",
                "d_k_discordance": 0.10,
                "lyapunov_before": 2560,
                "lyapunov_after": 0,
            },
            "k2": {
                "item_id": "gsm8k_0002",
                "domain": "math",
                "prompt": "Janet ducks",
                "verified_response": "18.0",
                "pot_code": "def solve():\n    rem = 16 - 3 - 4\n    return rem * 2",
                "d_k_discordance": 0.10,
                "lyapunov_before": 2560,
                "lyapunov_after": 0,
            },
            "k3": {
                "item_id": "HumanEval/1",
                "domain": "coding",
                "prompt": "def add(a, b):",
                "verified_response": "def add(a, b):\n    return a + b",
                "d_k_discordance": 0.12,
                "lyapunov_before": 2560,
                "lyapunov_after": 0,
            },
        }
    }
    (tmp_path / "GEM_N_CRYSTAL_LEDGER.json").write_text(json.dumps(led), encoding="utf-8")
    man = harvest_zero_label_dk_discordant_corpus(
        root_dir=tmp_path,
        out_jsonl=tmp_path / "out.jsonl",
        include_lever3_ambiguous=False,
        reject_f17_shortcuts=True,
    )
    assert man["skipped_f17_shortcut_poison"] == 1
    assert man["harvested_rows"] == 2
    assert set(man["harvested_item_ids"]) == {"gsm8k_0002", "HumanEval/1"}


def test_cycle23_32b_half_cacheline_mach_v5_e2e(tmp_path: Path) -> None:
    """Verify Cycle 23 32B Half-L1-Cache-Line / Quarter-CP/M-Sector Mach v5 (HW SSE4.2 == LUT == Oracle) + OOM guard."""
    from caustic.gem_n_mach_v5_32b_cycle23 import run_cycle23_c99_mach_v5_32b

    # Run SSE4.2 hardware build (or auto-detected) + portable C99 LUT build on identical 50,000-session rung
    rep_hw = run_cycle23_c99_mach_v5_32b(
        out_dir=tmp_path / "hw",
        ladder=[50_000, 2_000_000_000],  # 2B * 32B = 64 GB -> guaranteed GUARDED_BEFORE_OOM
        threads=2,
        reserve_mib=256,
    )
    rep_lut = run_cycle23_c99_mach_v5_32b(
        out_dir=tmp_path / "lut",
        ladder=[50_000],
        threads=2,
        reserve_mib=256,
        enable_sse42=False,
    )

    assert rep_hw["halfline_tower_bytes"] == 32
    assert rep_hw["compression_vs_cycle14"] == 79.25
    assert rep_hw["compression_vs_cycle21"] == 2.0
    assert rep_hw["ram_compression_vs_python"] == 1802240.0
    assert rep_hw["max_live_sessions_passed"] == 50_000
    assert rep_hw["max_live_c99_cells_passed"] == 400_000
    assert rep_hw["max_cell_steps_executed"] == 1_200_000
    assert rep_hw["all_halbwachs_pre_verified"] is True
    assert rep_hw["all_aes_ipc_verified"] is True
    assert rep_hw["all_oracle_parity_verified"] is True
    assert rep_hw["all_simultaneous_live_ok"] is True
    assert rep_hw["all_crc32c_nonzero"] is True
    assert rep_hw["oom_guarded_rungs"] == [2_000_000_000]
    assert rep_hw["l0_base_djs_drift"] == 0.0

    # Bit-exact CRC-32C + Lyapunov parity between HW SSE4.2 and portable ISO C99 LUT
    r_hw = rep_hw["rungs"][0]
    r_lut = rep_lut["rungs"][0]
    assert r_hw["cpm_catalog_xor_crc"] == r_lut["cpm_catalog_xor_crc"]
    assert r_hw["v_r0_sum"] == r_lut["v_r0_sum"]
    assert r_hw["v_r2_sum"] == r_lut["v_r2_sum"]
    assert r_hw["oracle_parity_verified"] == r_hw["oracle_parity_expected"] == 128

    # Verify all 4 C99 VDI 3.1 backends (0 <ellipse>)
    assert rep_hw["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep_hw["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep_hw["vdi_4backends"]["mono1_pbm"]["path"]).is_file()
    assert Path(rep_hw["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep_hw["report_path"]).is_file()


def test_cycle24_16b_quarter_cacheline_mach_v6_e2e(tmp_path: Path) -> None:
    """Verify Cycle 24 16B Quarter-L1-Cache-Line / 1-XMM-Reg Mach v6 (HW 2x crc32q == LUT == Oracle + Swap Detect)."""
    from caustic.gem_n_mach_v6_16b_cycle24 import run_cycle24_c99_mach_v6_16b

    rep_hw = run_cycle24_c99_mach_v6_16b(
        out_dir=tmp_path / "hw",
        ladder=[50_000, 4_000_000_000],  # 4B * 16B = 64 GB -> guaranteed GUARDED_BEFORE_OOM
        threads=2,
        reserve_mib=256,
    )
    rep_lut = run_cycle24_c99_mach_v6_16b(
        out_dir=tmp_path / "lut",
        ladder=[50_000],
        threads=2,
        reserve_mib=256,
        enable_sse42=False,
    )

    assert rep_hw["xmm_tower_bytes"] == 16
    assert rep_hw["compression_vs_cycle14"] == 158.5
    assert rep_hw["compression_vs_cycle23"] == 2.0
    assert rep_hw["ram_compression_vs_python"] == 3604480.0
    assert rep_hw["max_live_sessions_passed"] == 50_000
    assert rep_hw["max_live_c99_cells_passed"] == 400_000
    assert rep_hw["max_cell_steps_executed"] == 1_200_000
    assert rep_hw["all_halbwachs_pre_verified"] is True
    assert rep_hw["all_aes_ipc_verified"] is True
    assert rep_hw["all_oracle_parity_verified"] is True
    assert rep_hw["all_swap_detect_verified"] is True
    assert rep_hw["all_simultaneous_live_ok"] is True
    assert rep_hw["all_crc32c_nonzero"] is True
    assert rep_hw["oom_guarded_rungs"] == [4_000_000_000]
    assert rep_hw["l0_base_djs_drift"] == 0.0

    # Bit-exact CRC-32C + Lyapunov parity between HW SSE4.2 2x crc32q and portable ISO C99 LUT
    r_hw = rep_hw["rungs"][0]
    r_lut = rep_lut["rungs"][0]
    assert r_hw["cpm_catalog_xor_crc"] == r_lut["cpm_catalog_xor_crc"]
    assert r_hw["v_r0_sum"] == r_lut["v_r0_sum"]
    assert r_hw["v_r2_sum"] == r_lut["v_r2_sum"]
    assert r_hw["oracle_parity_verified"] == r_hw["oracle_parity_expected"] == 128
    assert r_hw["swap_detect_verified"] == 128

    # Verify all 4 C99 VDI 3.1 backends (0 <ellipse>)
    assert rep_hw["vdi_4backends"]["svg_vector"]["ellipse_count"] == 0
    assert Path(rep_hw["vdi_4backends"]["argb32_png"]["path"]).is_file()
    assert Path(rep_hw["vdi_4backends"]["mono1_pbm"]["path"]).is_file()
    assert Path(rep_hw["vdi_4backends"]["metafile_gem"]["path"]).is_file()
    assert Path(rep_hw["report_path"]).is_file()


def test_humaneval_assembler_preserves_helpers_and_strips_bare_lang_tags() -> None:
    """Verify zero-oracle AST fixes for HumanEval/38 helper stripping & HumanEval/46 bare 'python' line."""
    from caustic.gem_n_public_gauntlet import assemble_humaneval_program

    # 1. HumanEval/38 pattern: helper `encode_cyclic` MUST survive when model emits `def decode_cyclic`
    prompt_38 = (
        "def encode_cyclic(s: str):\n"
        "    groups = [s[(3 * i):min((3 * i + 3), len(s))] for i in range((len(s) + 2) // 3)]\n"
        "    groups = [(g[1:] + g[0]) if len(g) == 3 else g for g in groups]\n"
        "    return ''.join(groups)\n\n"
        "def decode_cyclic(s: str):\n"
        "    \"\"\"returns decoded string\"\"\"\n"
    )
    resp_38 = "```python\ndef decode_cyclic(s: str):\n    return encode_cyclic(encode_cyclic(s))\n```"
    prog_38 = assemble_humaneval_program(prompt_38, "decode_cyclic", resp_38)
    ns_38: dict[str, object] = {}
    exec(compile(prog_38, "<he38>", "exec"), ns_38)
    assert ns_38["decode_cyclic"](ns_38["encode_cyclic"]("abcdefg")) == "abcdefg"  # type: ignore[operator]

    # 2. HumanEval/46 pattern: bare leading `python\n` or unclosed ```python fence MUST be stripped
    prompt_46 = "def fib4(n: int):\n    \"\"\"fib4\"\"\"\n"
    resp_46 = "python\ndef fib4(n: int):\n    a = [0, 0, 2, 0]\n    for _ in range(4, n + 1):\n        a.append(sum(a[-4:]))\n    return a[n]\n"
    prog_46 = assemble_humaneval_program(prompt_46, "fib4", resp_46)
    ns_46: dict[str, object] = {}
    exec(compile(prog_46, "<he46>", "exec"), ns_46)
    assert ns_46["fib4"](5) == 4  # type: ignore[operator]

    # 3. Unclosed opening ```python fence
    resp_unclosed = "```python\ndef fib4(n: int):\n    return 4 if n == 5 else 0\n"
    prog_u = assemble_humaneval_program(prompt_46, "fib4", resp_unclosed)
    ns_u: dict[str, object] = {}
    exec(compile(prog_u, "<he46u>", "exec"), ns_u)
    assert ns_u["fib4"](5) == 4  # type: ignore[operator]


def test_f18_modelfile_preserves_native_chat_template(tmp_path: Path) -> None:
    """Verify Counterexample F18 fix: build_partner_modelfile preserves native ChatML TEMPLATE."""
    from caustic.isotope_fusion_studio import build_partner_modelfile

    chatml_tpl = (
        "{{- if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
        "{{- if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}"
        "<|im_start|>assistant\n{{ .Response }}{{ if .Response }}<|im_end|>{{ end }}"
    )
    mf = build_partner_modelfile(
        tmp_path / "model.gguf",
        system_prompt="You are Qwen, created by Alibaba Cloud. You are a helpful assistant.",
        temperature=0.0,
        num_ctx=4096,
        stop_tokens=["<|im_end|>"],
        chat_template=chatml_tpl,
    )
    assert 'TEMPLATE """' in mf
    assert "<|im_start|>user" in mf
    assert "<|im_start|>assistant" in mf
    assert 'PARAMETER stop "<|im_end|>"' in mf
    assert "\u2014" not in mf










