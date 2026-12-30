"""Comprehensive clean-room verification for GEM Archive digestion, CERN Boutique catalog,
15-family GEM binary codecs, LCB/STAR & HELIOS engines, and 1990 PT 2.0 (.PTP/.PTS) compiler.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct

from caustic.cern_knowledge_pack import (
    DEFAULT_CERN_CATALOG_PATH,
    DEFAULT_GEM_CATALOG_PATH,
    build_cern_gem_pt2_slides,
    decode_lcb_frame,
    decode_lcb_stream,
    decode_pt2_slide_for_rome,
    decode_star_stream,
    encode_lcb,
    encode_star_l0id,
    evaluate_accessible_volume_metacognition,
    evaluate_helios_metacognition,
    evaluate_lcb_stream_metacognition,
    export_cern_gem_merged_decks,
    get_unified_digest_status,
    helios_event_digest,
    helios_generate_event,
    list_pt2_decks,
    load_cern_boutique_catalog,
    load_gem_archive_catalog,
    protocol_demonstrations,
    query_cern_docs,
    query_cern_findings,
    query_gem_archive,
)
from caustic.gem_formats import (
    AES_OPCODES,
    PTK_11_VS_31_ABI,
    SUPPORTED_GEM_FORMAT_FAMILIES,
    TABLET_PROFILES,
    VDI_OPCODES,
    Rect,
    SummaFirmware,
    SummaPacketDecoder,
    compile_pt2_deck,
    decode_gem_artifact,
    decode_gem_metafile,
    decompress_7e63,
    encode_pt2_ptp_manifest,
    encode_pt2_pts_slide,
    is_stage2_memory_packed,
    map_point,
    parse_codeview_overlay,
    parse_pt2_ptp_manifest,
    postscript,
    read_gem,
    read_gem_document,
    write_gem,
)


def test_digested_gem_and_cern_catalogs_sealed_and_constitutional() -> None:
    assert DEFAULT_GEM_CATALOG_PATH.is_file()
    assert DEFAULT_CERN_CATALOG_PATH.is_file()
    gem = load_gem_archive_catalog()
    cern = load_cern_boutique_catalog()

    assert gem["loaded"] is True
    assert gem["summary"]["total_files"] >= 9000
    assert gem["summary"]["subdirectory_count"] == 9
    assert gem["copyright_hygiene"]["third_party_pdfs_copied"] == 0
    assert gem["copyright_hygiene"]["acquired_dri_binaries_copied"] == 0
    assert len(gem["receipt_sha384"]) == 96
    assert gem["constitutional"]["advisory_only"] is True
    assert gem["constitutional"]["sentience_claimed"] is False

    assert cern["loaded"] is True
    assert cern["summary"]["inventoried_records"] == 9968
    assert cern["summary"]["regular_files"] == 9965
    assert cern["summary"]["hash_mismatches"] == 0
    assert cern["summary"]["manifest_coverage_pct"] == 100.0
    assert cern["summary"]["classified_doc_previews"] == 226
    assert cern["summary"]["verified_findings_count"] >= 15
    assert cern["disk_protection"]["raw_firmware_binaries_copied"] == 0
    assert len(cern["receipt_sha384"]) == 96
    assert cern["constitutional"]["clinical_action_authorized"] is False

    # Zero U+2014 em dashes in both generated JSON catalogs
    assert "\u2014" not in DEFAULT_GEM_CATALOG_PATH.read_text(encoding="utf-8")
    assert "\u2014" not in DEFAULT_CERN_CATALOG_PATH.read_text(encoding="utf-8")


def test_gem_formats_vdi_roundtrip_and_postscript() -> None:
    doc = {
        "title": "CERN VDI Roundtrip Test",
        "canvas": {"width": 960, "height": 640},
        "layers": {"1": True},
        "objects": [
            {"id": "R1", "layer": 1, "kind": "rectangle", "x": 40, "y": 40, "w": 200, "h": 120, "stroke": "#0000ff", "fill": "#000000", "hollow": False, "width": 2},
            {"id": "L1", "layer": 1, "kind": "line", "x1": 240, "y1": 100, "x2": 420, "y2": 100, "stroke": "#ff00ff", "fill": "#ffffff", "width": 2},
            {"id": "T1", "layer": 1, "kind": "text", "x": 60, "y": 110, "text": "NUCLIDE GEM VDI", "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 18},
        ],
    }
    gem_bytes = write_gem(doc)
    assert gem_bytes[:2] == b"\xff\xff"
    parsed = read_gem(gem_bytes)
    assert parsed["version"] == 400
    assert parsed["coords"] == 2
    assert parsed["trailing_bytes"] == 0

    meta = decode_gem_metafile(gem_bytes)
    assert meta["eof_marker"] is True
    assert meta["truncated"] is False
    assert "NUCLIDE GEM VDI" in meta["text_samples"]

    reimported = read_gem_document(gem_bytes)
    assert any(o["kind"] == "text" and o["text"] == "NUCLIDE GEM VDI" for o in reimported["objects"])

    eps = postscript(doc, encapsulated=True)
    coo = postscript(doc, encapsulated=False)
    assert eps.startswith("%!PS-Adobe-3.0 EPSF-3.0")
    assert "<< /PageSize [960 640] >> setpagedevice" in coo


def test_gem_formats_decoders_synthetic_fixtures() -> None:
    assert len(SUPPORTED_GEM_FORMAT_FAMILIES) == 15
    assert PTK_11_VS_31_ABI["ptk_1_1_1985"]["aes_functions"] == 66
    assert PTK_11_VS_31_ABI["ptk_3_1_1989"]["vdi_functions"] == 139
    assert AES_OPCODES[131] == "xgrf_2box"
    assert VDI_OPCODES[138] == "v_setrgb"

    # Synthetic Bitstream 0x7e63 LZW12 ("ABAB")
    # Codes: 65 ('A'), 66 ('B'), 257 ('AB') packed as 12-bit LE pairs
    c0, c1, c2 = 65, 66, 257
    packed = bytes([
        c0 & 0xFF, ((c0 >> 8) & 0x0F) | ((c1 & 0x0F) << 4), (c1 >> 4) & 0xFF,
        c2 & 0xFF, (c2 >> 8) & 0x0F, 0,
    ])
    lzw_stream = b"\x7e\x63" + struct.pack("<I", 4) + packed
    plain, lzw_meta = decompress_7e63(lzw_stream)
    assert plain == b"ABAB"
    assert lzw_meta["decoded_size"] == 4
    auto_lzw = decode_gem_artifact(lzw_stream, "fontware.exe")
    assert auto_lzw["format"] == "BITSTREAM_LZW_7E63"

    # Synthetic Bitstream .BEZ XOR 0x5A
    bez_plain = b"0648 Bitstream Transitional C2.3" + b" " * 60
    bez_bytes = struct.pack("<H", 24) + bytes(b ^ 0x5A for b in bez_plain)
    bez = decode_gem_artifact(bez_bytes, "cq0648.bez")
    assert bez["format"] == "BITSTREAM_BEZ"
    assert bez["xor_key_hex"] == "0x5a"
    assert "Bitstream" in bez["decoded_header_preview"]

    # Synthetic Artline CCP .SYF
    syf = decode_gem_artifact(b"CCPA002\x00SymbolPackTest\x00" + b"\x00" * 32, "test.syf")
    assert syf["format"] == "ARTLINE_SYF"

    # Synthetic 1st Word Plus .DOC
    doc1w = decode_gem_artifact(b"\x1f10...20...30\r\nHello GEM World\r\n", "note.doc")
    assert doc1w["format"] == "GEM_1STWORD_DOC"
    assert doc1w["ruler_count"] == 1

    # Synthetic GEM .IMG (1-plane 8x2 solid white)
    img_bytes = struct.pack(">8H", 1, 8, 1, 2, 85, 85, 8, 2) + bytes([0x01, 0x01])
    img = decode_gem_artifact(img_bytes, "icon.img")
    assert img["format"] == "GEM_IMG"
    assert img["rle"]["complete"] is True

    # Synthetic CodeView NB00 overlay on MZ
    mz_hdr = bytearray(0x40)
    mz_hdr[0:2] = b"MZ"
    struct.pack_into("<4H", mz_hdr, 2, 64, 1, 0, 2)
    cv_bytes = bytes(mz_hdr) + b"NB00\x00\x00\x00\x00INSTLIB.OBJ\x00"
    cv = parse_codeview_overlay(cv_bytes)
    assert cv is not None and cv["signature"] == "NB00"
    assert "INSTLIB.OBJ" in cv["modules_referenced"]

    # Synthetic DRI MEMORY$ stub detection
    packed_flag, packed_kind = is_stage2_memory_packed(b"\x9c\x55\x56\x8c\xcd\x83\xc5\x10" + b"\x00" * 16)
    assert packed_flag is True and packed_kind == "raw_memory_stub"

    # Atelier SummaSketch tablet firmware <-> packet decoder round-trip
    fw = SummaFirmware(TABLET_PROFILES["mm1201"])
    fw.feed(0x40)  # enable streaming
    pkt = fw.move(0.5, 0.25, buttons=1)
    dec = SummaPacketDecoder().feed(pkt)
    assert len(dec) == 1 and dec[0]["buttons"] == 1
    mapped = map_point(0.5, 0.5, Rect(), Rect())
    assert mapped["x"] == 480.0 and mapped["y"] == 320.0


def test_pt2_compiler_12_slides_and_rome_decode(tmp_path: Path) -> None:
    slides = build_cern_gem_pt2_slides()
    assert len(slides) == 12
    pt_out = tmp_path / "PT"
    native_deck = tmp_path / "cern_gem_master.gemdeck.json"
    res = export_cern_gem_merged_decks(pt2_root_dir=pt_out, native_deck_path=native_deck)

    assert res["ok"] is True
    assert res["slide_count"] == 12
    assert res["plate_count"] == 6
    assert res["pt2_manifest"]["ptp_verified"] is True
    assert (pt_out / "CERNGEM.PTP").is_file()
    assert (pt_out / "CERNDECK" / "CERNGEM.PTP").is_file()
    assert native_deck.is_file()

    # Verify manifest round-trip
    ptp_parsed = parse_pt2_ptp_manifest((pt_out / "CERNGEM.PTP").read_bytes())
    assert ptp_parsed["declared_slide_count"] == 12
    assert ptp_parsed["actual_slide_count"] == 12
    assert ptp_parsed["trailing_bytes"] == 0

    # Verify Rome OS deck enumeration and slide decoding
    decks = list_pt2_decks(pt2_root_dir=pt_out)
    assert decks["pt2_present"] is True
    assert len(decks["decks"]) == 1
    assert decks["decks"][0]["deck_id"] == "cerngem"
    assert len(decks["cern_plates"]) == 6

    rome_s1 = decode_pt2_slide_for_rome("cerngem", "VISUAL01.PTS", pt2_root_dir=pt_out)
    assert rome_s1["coords_code"] == 2
    assert rome_s1["bbox"] == [-4000, -2668, 4000, 2668]
    assert any("GEM + CERN + ROME OS + PT 2.0" in r["text"] for r in rome_s1["records"])

    rome_plate = decode_pt2_slide_for_rome("cern_plates", "CERN_5TK.GEM", pt2_root_dir=pt_out)
    assert rome_plate["summary"]["record_count"] > 20


def test_lcb_star_decoders_helios_twin_and_queries() -> None:
    demos = protocol_demonstrations()
    lcb_nom = decode_lcb_stream([tuple(p) for p in demos["lcb-nominal"]["pairs"]])
    assert [f["status"] for f in lcb_nom] == ["idle", "timing", "timing", "command-start", "fast-command", "timing"]
    assert encode_lcb(0, True) == 0x47

    star_rec = decode_star_stream([0x1, *encode_star_l0id(0xA5, "PR"), *encode_star_l0id(0x5A, "LP")])
    valid_ids = [(r["mode"], r["l0id"]) for r in star_rec if r["valid"]]
    assert valid_ids == [("PR", 0xA5), ("LP", 0x5A)]

    ev1 = helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=0)
    ev2 = helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=0)
    assert helios_event_digest(ev1) == helios_event_digest(ev2)
    assert ev1["detector"]["particle_count"] >= 4
    assert ev1["detector"]["hit_count"] > 0

    st = get_unified_digest_status()
    assert st["gem_archive"]["loaded"] is True
    assert st["cern_boutique"]["loaded"] is True
    assert query_cern_findings("Wupper")["count"] >= 1
    assert query_cern_docs(complexity="C4")["count"] == 12
    assert len(query_gem_archive("PTK")["highlights"]) >= 1


def test_lcb_dual_revision_strict_k0k1_and_frame_error_fixes() -> None:
    demos = protocol_demonstrations()

    # 1. Production 2017-2022 FELIX/FELIG revision: K0=0x78, K2=0x47, K2=[abc|soc|hcc(3:0)]
    assert encode_lcb(0, True, "2016") == 0x47
    assert encode_lcb(2, True, "2016") == 0x78
    assert encode_lcb(0, True, "felix") == 0x78
    assert encode_lcb(2, True, "felix") == 0x47
    assert encode_lcb(1, True, "felix") == 0x55
    assert encode_lcb(3, True, "felix") == 0x6A

    felix_nom = decode_lcb_stream([tuple(p) for p in demos["lcb-felix-nominal"]["pairs"]], asic="ABC", revision="felix")
    assert [f["status"] for f in felix_nom] == [
        "idle",
        "timing",
        "timing",
        "command-start",
        "fast-command",
        "command-stop",
        "timing",
    ]
    assert felix_nom[3]["command"]["target_asic"] == "ABC"
    assert felix_nom[3]["command"]["start"] is True
    assert felix_nom[3]["command"]["destination"] == 5
    assert felix_nom[3]["command"]["accepted"] is True
    assert felix_nom[4]["fast_command"]["command_done"] is False
    assert felix_nom[5]["command"]["stop"] is True
    assert felix_nom[5]["command"]["accepted"] is True

    # 2016 nominal IDLE ("47 55") and K2+D05 ("78 C5") must fail as frame-error under FELIX
    assert decode_lcb_frame("47", "55", revision="felix")["status"] == "frame-error"
    assert decode_lcb_frame("78", "C5", revision="felix")["status"] == "frame-error"

    # Under FELIX HCC mode: K2 + D21 (abc=0, soc=1, hcc=5 -> 0x15 -> 0x95) accepted; 0xF broadcast accepted; 0xE NOP ignored
    hcc_start = decode_lcb_frame("47", f"{encode_lcb(0x15):02X}", hcc_id=5, asic="HCC", revision="felix")
    assert hcc_start["status"] == "command-start" and hcc_start["command"]["accepted"] is True
    hcc_bcast = decode_lcb_frame("47", f"{encode_lcb(0x1F):02X}", hcc_id=5, asic="HCC", revision="felix")
    assert hcc_bcast["status"] == "command-start" and hcc_bcast["command"]["broadcast"] is True
    abc_nop = decode_lcb_frame("47", f"{encode_lcb(0x3E):02X}", hcc_id=5, asic="ABC", revision="felix")
    assert abc_nop["status"] == "command-ignored" and abc_nop["command"]["ignore_field"] is True

    # 2. Strict K0 then K1 ordering in BOTH revisions (swapped K1 K0 must be frame-error, never idle)
    for rev in ("2016", "felix"):
        k0 = f"{encode_lcb(0, True, rev):02X}"
        k1 = f"{encode_lcb(1, True, rev):02X}"
        assert decode_lcb_frame(k0, k1, revision=rev)["status"] == "idle"
        swapped = decode_lcb_frame(k1, k0, revision=rev)
        assert swapped["status"] == "frame-error" and swapped["errors"]
        bad_k0 = decode_lcb_frame(k0, "C5", revision=rev)
        assert bad_k0["status"] == "frame-error" and bad_k0["errors"]

        # 3. Data symbol D00/D01 + control symbol Kx must return frame-error (not register-command)
        d00_k = decode_lcb_frame(f"{encode_lcb(0):02X}", k0, revision=rev)
        assert d00_k["status"] == "frame-error" and d00_k["errors"]
        d01_k = decode_lcb_frame(f"{encode_lcb(1):02X}", k1, revision=rev)
        assert d01_k["status"] == "frame-error" and d01_k["errors"]


def test_helios_neutral_photon_and_flint_24link_no_mod8_aliasing() -> None:
    # Verify crossing 177 neutral photon leaves 0 silicon tracker hits (EM calorimeter only)
    ev177 = helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=177)
    assert ev177["detector"]["unconverted_photon_tracker_hits"] == 0
    assert ev177["detector"]["charged_track_count"] == 3
    photons_177 = [p for p in ev177["particles"] if p["type"] == "photon"]
    assert len(photons_177) == 1
    assert [h["subsystem"] for h in photons_177[0]["hits"]] == ["EM"]

    # Verify FLINT 24-link mapping covers all 24 links across crossings (no mod-8 dead bands at 4..7, 12..15, 20..23)
    seen_links: set[int] = set()
    for bx in range(48):
        ev = helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=bx)
        assert ev["detector"]["unconverted_photon_tracker_hits"] == 0
        seen_links.update(ev["readout"]["active_links"])
    assert seen_links == set(range(24))


def test_operational_metacognition_and_accessible_volume_parity() -> None:
    # 1. Exact parity against zoe-metacognition MCP on HEL-013528F2-000177 kinematics
    ev177 = helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=177)
    hm = evaluate_helios_metacognition(ev177, tau_pt=0.12, tau_link=0.04)
    kin = hm["kinematics_pt"]
    assert kin["a_tau"] == 2
    assert abs(kin["phi4"] - 0.53501295) < 1e-6
    assert abs(kin["m2_root"] - 0.60806286) < 1e-6
    assert abs(kin["shannon_nats"] - 1.158662) < 1e-5
    assert abs(kin["k_phi"]["bandpass"] - 0.743933832364) < 1e-6
    assert kin["k_phi"]["fubini_exact"] is True
    assert kin["markov_envelope_holds"] is True
    assert kin["decision_gate"] == "GATHER_MORE"
    assert kin["fepia_nearest_flip_option"] == "P01_pion"
    assert abs(kin["fepia_nearest_flip_tv"] - 0.00659982) < 1e-5
    assert hm["flint_links"]["k_phi"]["fubini_exact"] is True
    assert hm["flint_links"]["a_tau"] >= 8

    # 2. LCB 8b/6b revision disambiguation via A_tau(p) & Phi_4(p)
    demos = protocol_demonstrations()
    m2016 = evaluate_lcb_stream_metacognition([tuple(p) for p in demos["lcb-nominal"]["pairs"]])
    assert m2016["detected_revision"] == "2016"
    assert m2016["revision_disambiguation"]["a_tau"] == 1
    assert m2016["revision_disambiguation"]["phi4"] == 1.0
    assert m2016["revision_disambiguation"]["decision_gate"] == "ANSWER"
    assert m2016["frame_status_breadth"]["a_tau"] == 4
    assert abs(m2016["frame_status_breadth"]["phi4"] - 0.50456668) < 1e-6

    mfelix = evaluate_lcb_stream_metacognition([tuple(p) for p in demos["lcb-felix-nominal"]["pairs"]])
    assert mfelix["detected_revision"] == "felix"
    assert mfelix["revision_disambiguation"]["a_tau"] == 1
    assert mfelix["revision_disambiguation"]["decision_gate"] == "ANSWER"

    # Timing-only stream valid in BOTH revisions -> A_tau = 2 -> GATHER_MORE
    mamb = evaluate_lcb_stream_metacognition([("72", "AA"), ("E1", "95"), ("65", "2B")])
    assert mamb["detected_revision"] == "ambiguous"
    assert mamb["revision_disambiguation"]["a_tau"] == 2
    assert mamb["revision_disambiguation"]["decision_gate"] == "GATHER_MORE"

    # Swapped K1 K0 fails BOTH revisions -> A_tau = 0 -> ABSTAIN
    mfault = evaluate_lcb_stream_metacognition([("55", "47")])
    assert mfault["detected_revision"] is None
    assert mfault["revision_disambiguation"]["a_tau"] == 0
    assert mfault["revision_disambiguation"]["decision_gate"] == "ABSTAIN"

    # Empty distribution check
    empty = evaluate_accessible_volume_metacognition({"a": 0.0, "b": 0.0}, tau=0.12)
    assert empty["a_tau"] == 0 and empty["decision_gate"] == "ABSTAIN" and empty["empty_distribution"] is True


def test_unified_merger_manifest_bridges_vdi_plates_and_16_slide_deck(tmp_path: Path) -> None:
    from caustic.gem_cern_merger import (
        DEFAULT_MERGED_MANIFEST_PATH,
        build_expanded_merged_pt2_slides,
        canonical_cross_domain_bridges,
        compile_gem_cern_bridge_plate,
        compile_helios_event_to_atelier,
        compile_zoe_felix_scene_to_atelier,
        export_fully_merged_pt2_pack,
        load_merged_manifest,
    )

    assert DEFAULT_MERGED_MANIFEST_PATH.is_file()
    manifest = load_merged_manifest()
    assert manifest["loaded"] is True
    assert manifest["summary"]["inventory_rows"] == 19610
    assert manifest["summary"]["fts_documents"] >= 500
    assert manifest["summary"]["hdl_files"] == 22
    assert manifest["summary"]["bridges_count"] == 8
    assert len(manifest["receipt_sha384"]) == 96
    assert "\u2014" not in DEFAULT_MERGED_MANIFEST_PATH.read_text(encoding="utf-8")

    bridges = canonical_cross_domain_bridges()
    assert len(bridges) == 8
    assert all(b["id"].startswith("BRIDGE-") for b in bridges)

    # Synthetic zoe-felix scene -> real 0xFFFF v400 VDI metafile round-trip
    synth_scene = {
        "canvas": {"width": 1400, "height": 900},
        "objects": [
            {"id": "bg", "type": "rectangle", "bounds": [0, 0, 1400, 900], "fill": "#080d18", "stroke": "#080d18", "width": 1},
            {"id": "ch0", "type": "ellipse", "center": [263, 354], "radii": [4, 4], "fill": "#86efac", "stroke": "#86efac", "width": 1},
            {"id": "ln0", "type": "line", "points": [[225, 294], [265, 294]], "fill": "none", "stroke": "#67e8f9", "width": 2},
            {"id": "orb", "type": "polygon", "points": [[560, 700], [640, 670], [760, 700], [640, 780]], "fill": "none", "stroke": "#67e8f9", "width": 1.2},
            {"id": "ttl", "type": "text", "position": [38, 50], "size": 24, "stroke": "#67e8f9", "text": "ZOE x FELIX LIVING READOUT"},
        ],
    }
    zf_doc = compile_zoe_felix_scene_to_atelier(synth_scene)
    zf_gem = write_gem(zf_doc)
    zf_meta = decode_gem_metafile(zf_gem)
    assert zf_meta["eof_marker"] is True and zf_meta["truncated"] is False
    assert "ZOE x FELIX LIVING READOUT" in zf_meta["text_samples"]

    hel_gem = write_gem(compile_helios_event_to_atelier())
    assert decode_gem_metafile(hel_gem)["eof_marker"] is True

    br_gem = write_gem(compile_gem_cern_bridge_plate())
    assert decode_gem_metafile(br_gem)["eof_marker"] is True

    slides16 = build_expanded_merged_pt2_slides(manifest["summary"])
    assert len(slides16) == 16
    assert slides16[-1].slide_id == "16/16"

    scene_file = tmp_path / "scene.json"
    scene_file.write_text(json.dumps(synth_scene), encoding="utf-8")
    out_pt = tmp_path / "PT"
    res = export_fully_merged_pt2_pack(pt2_root_dir=out_pt, zoe_felix_scene_path=scene_file, merged_stats=manifest["summary"])
    assert res["ok"] is True
    assert res["slide_count"] == 16
    assert res["plate_count"] == 9
    assert (out_pt / "CERN" / "ZOE_FLX.GEM").is_file()
    assert (out_pt / "CERN" / "HELIOS_E.GEM").is_file()
    assert (out_pt / "CERN" / "GEM_CERN.GEM").is_file()

