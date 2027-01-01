"""Unified clean-room Digital Research GEM 14-family binary codecs, PTK ABI, Atelier tablet, and PT 2.0 compiler.

Digested read-only from the GEM research archive (`workbench/`, `cern-console/`, `analysis/`) into GEM.
Zero copyrighted binaries or manual prose are included; all implementations are clean-room Python stdlib.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .app_and_fontware import (
    AES_OPCODES,
    PTK_11_VS_31_ABI,
    VDI_OPCODES,
    decode_1stword,
    decode_artline_ccp,
    decode_atm,
    decode_bco,
    decode_bez,
    decode_csd,
    decode_desktop_inf,
    decode_grf,
    decode_gwd_or_stl,
    decode_kv_descriptor,
    decode_map,
    decode_postscript_pre,
    decode_publishr_msg,
    decode_wch,
    decode_wid,
    decode_wks,
    decompress_7e63,
    is_stage2_memory_packed,
    match_desktop_inf_action,
    parse_codeview_overlay,
    parse_plink86,
)
from .atari_formats import (
    ASSIGN_SYS_DEVICE_DPI,
    ATARI_1987_FONT_CREATORS,
    ATARI_1987_FONT_DEVICES,
    ATARI_1987_FONT_TYPESTYLES,
    ATARI_ST_CHARSET,
    CONSTITUTIONAL_INVARIANTS as ATARI_CONSTITUTIONAL_INVARIANTS,
    DEGAS_RES_SPECS,
    DRI_MEMPROT_MODES,
    DRI_PRG_MAGIC,
    PF_FASTLOAD,
    PF_TTRAMLOAD,
    PF_TTRAMMEM,
    AssignSysConfig,
    AtariWorksDoc,
    DegasImage,
    DriExecutable,
    DriPrgHeader,
    DriSymbol,
    classify_gdos_device_band,
    decode_atari_st_bytes,
    decode_atari_works_stw,
    decode_degas,
    decode_dri_prg,
    degas_to_png,
    degas_to_rgba,
    encode_degas,
    parse_assign_sys,
    parse_atari_font_filename,
    relocate_dri_prg,
)
from .artline_charsets import (
    ARTLINE_CHARSETS,
    ARTLINE_CHARSET_CONTRACT,
    ARTLINE_CHARSET_INTERNATIONAL,
    ARTLINE_CHARSET_SYMBOL,
    ARTLINE_CHARSET_WOMBATS,
    ARTLINE_FALLBACK_FONT_ID_START,
    ARTLINE_FONT_ID_CATALOG,
    ARTLINE_FONT_WEIGHT_NAMES,
    ARTLINE_INTERNATIONAL_CODEPOINTS_32_255,
    ARTLINE_INTERNATIONAL_ENTRIES,
    ARTLINE_SONATA_FONT_ID,
    ARTLINE_SYMBOL_CODEPOINTS_32_255,
    ARTLINE_SYMBOL_ENTRIES,
    ARTLINE_SYMBOL_FONT_ID,
    ARTLINE_WOMBATS_BINARY_FONT_ID,
    ARTLINE_WOMBATS_CODEPOINTS_32_255,
    ARTLINE_WOMBATS_ENTRIES,
    ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID,
    ArtlineGlyphEntry,
    CNF_MARGIN_UNITS_PER_INCH,
    CNF_PS_ATTR_TO_MASK,
    CONSTITUTIONAL_INVARIANTS as ARTLINE_CHARSET_CONSTITUTIONAL_INVARIANTS,
    FWARE_JOB_WEIGHT_TO_MASK,
    PSCOLOR_CNF_MARGINS,
    PSMONO_CNF_MARGINS,
    RESIDENT_POSTSCRIPT_SUBSTITUTIONS,
    VALID_ARTLINE_CHARSETS,
    artline_charset_summary,
    artline_cnf_margin_units,
    artline_fallback_font_id,
    charset_for_font_id,
    decode_artline_bytes,
    decode_artline_font_weight,
    decode_vdi_text_runs,
    encode_artline_font_weight,
    encode_artline_text,
    lookup_artline_code,
    lookup_artline_row,
    lookup_artline_unicode,
    lookup_font_id,
    sanitize_gem_prose,
    split_unicode_to_vdi_runs,
    ARTLINE_DIALECT_ARTLINE,
    ARTLINE_DIALECT_VENTURA_PT2,
    ARTLINE_PT2_SHARP_S_ALT_CODE,
    VALID_ARTLINE_DIALECTS,
    VdiTextRun,
)
from .artline_outlines import (
    AF4Font,
    AF4Glyph,
    ARTLINE_OUTLINES_CONTRACT,
    CONSTITUTIONAL_INVARIANTS as ARTLINE_OUTLINES_CONSTITUTIONAL_INVARIANTS,
    SYFLibrary,
    SYFSymbol,
    build_synthetic_af4_bytes,
    build_synthetic_syf_bytes,
    contours_to_svg_path,
    decode_af4_bytes,
    decode_af4_font,
    decode_ccp_contours,
    decode_ccp_segments,
    decode_syf_bytes,
    decode_syf_library,
)
from .interchange import (
    decode_gem_img_pixels,
    decode_gem_img_rgba,
)
from .atelier_tablet import (
    PROFILES as TABLET_PROFILES,
    Rect,
    SummaFirmware,
    SummaPacketDecoder,
    TabletProfile,
    axis_lines,
    clamp_resolution,
    map_point,
    shape_bounds,
    snap_line,
    snap_point,
)
from .metafile import (
    APPENDIX_F_METAFILE_FUNCTIONS,
    ESCAPE_SUBOPCODES,
    GDP_SUBOPCODES,
    PALETTE,
    VDI_META_OPCODES,
    decode_gem_metafile,
    import_gem,
    meta_record,
    postscript,
    read_gem,
    read_gem_document,
    spatial_scene_to_gem_metafile,
    vm_coords_record,
    vm_pagesize_record,
    write_gem,
)
from .pt2_compiler import (
    Pt2BarChartItem,
    Pt2SlideSpec,
    build_cern_architecture_vector_plates,
    compile_cern_img_charts,
    compile_pt2_deck,
    encode_pt2_ptp_manifest,
    encode_pt2_pts_slide,
    parse_pt2_ptp_manifest,
)
from .rasters_and_fonts import (
    GemRsc,
    compile_gem_rsc,
    decode_gem_font,
    decode_gem_icn,
    decode_gem_img,
    decode_gem_pat,
    decode_gem_rsc,
    decode_rsrc_obfix,
    encode_gem_font,
    encode_gem_img_rle,
    export_cleanroom_charset_vga_pack,
    render_bar_chart_img,
)
from .studio_bridge import (
    export_artline_gem_formats,
    export_firstword_1stdoc,
    export_graph_gem_and_img,
    export_publisher_gem_formats,
    export_wordchart_pts_and_gem,
    import_1stdoc_to_text,
    import_gem_into_draw_shapes,
)

SUPPORTED_GEM_FORMAT_FAMILIES: tuple[str, ...] = (
    "GEM_METAFILE (.GEM/.PTS/.SYM/.COL)",
    "PT2_PTP_MANIFEST (.PTP)",
    "GEM_GDOS_FONT (.FNT/.VGA/.EGA/.CGA)",
    "GEM_IMG / GEM_XIMG (.IMG)",
    "GEM_PAT (.PAT)",
    "GEM_ICN (.ICN)",
    "GEM_RSC (.RSC)",
    "BITSTREAM_BCO / BEZ / CSD / TDF / DDF / FDF",
    "BITSTREAM_LZW_7E63 (~c)",
    "ARTLINE_CCP (.SYF/.AFF/.AF4/.NRF/.TLS)",
    "GEM_GRAPH (.GRF/.MAP/.WKS)",
    "GEM_WORDCHART (.WCH)",
    "GEM_DTP (.WID/.GWD/.STL/publishr.msg)",
    "GEM_1STWORD (.DOC 0x1F) & CONFIG (.INF/.ATM/.PRE)",
    "PLINK86 / CODEVIEW_NB00 / MEMORY$ (16-bit MZ)",
    "ATARI_ST_DEGAS (.PI1-.PI3/.PC1-.PC3)",
    "ATARI_ST_DRI_PRG (0x601A .PRG/.TOS/.TTP/.ACC)",
    "ATARI_WORKS (.STW v1.0) & GDOS (ASSIGN.SYS)",
)


def decode_gem_artifact(data: bytes, filename_hint: str = "") -> dict[str, Any]:
    """Auto-detect and decode any supported historical Digital Research GEM binary or config format."""
    name = Path(filename_hint).name.lower() if filename_hint else ""
    ext = Path(name).suffix

    # Signature-first detection
    if len(data) >= 24 and data[:2] == b"\xff\xff":
        return decode_gem_metafile(data)
    if data[:3] and len(data) >= 35 and b"PRESENTATION TEAM VERSION 2.0\x00" in data[:40]:
        return parse_pt2_ptp_manifest(data)
    if data[:2] == b"\x7e\x63":
        decompressed, meta = decompress_7e63(data)
        s2_packed, s2_kind = is_stage2_memory_packed(decompressed)
        return {"format": "BITSTREAM_LZW_7E63", **meta, "stage2_packed": s2_packed, "stage2_kind": s2_kind}
    if data[:2] == b"F1" and len(data) >= 256:
        return decode_bco(data)
    if data[:4] == b"$CSD":
        return decode_csd(data)
    if data[:8] in (b"CCPA002\x00", b"CCPTK001", b"CCPICN00") or data[:10] == b"CCPRSC001\x00":
        return decode_artline_ccp(data)
    if data[:2] == b"\x60\x1a" and len(data) >= 28:
        return decode_dri_prg(data).to_dict()
    if data[:2] == b"MZ":
        plink = parse_plink86(data)
        if plink is not None:
            return {"format": "PLINK86_OVERLAY_MZ", **plink}
        cv = parse_codeview_overlay(data)
        if cv is not None:
            return {"format": "CODEVIEW_OVERLAY_MZ", **cv}
        s2, kind = is_stage2_memory_packed(data)
        return {"format": "DOS_MZ_EXECUTABLE", "size": len(data), "memory_packed": s2, "packing_kind": kind}

    # Extension-guided detection
    if ext in (".gem", ".pts", ".sym", ".col"):
        return decode_gem_metafile(data)
    if ext == ".ptp":
        return parse_pt2_ptp_manifest(data)
    if ext in (".fnt", ".vga", ".ega", ".cga", ".elq"):
        return decode_gem_font(data)
    if ext == ".img":
        return decode_gem_img(data)
    if ext == ".pat":
        return decode_gem_pat(data)
    if ext == ".icn":
        return decode_gem_icn(data)
    if ext == ".rsc":
        return decode_gem_rsc(data)
    if ext == ".bez":
        return decode_bez(data)
    if ext in (".tdf", ".ddf", ".fdf"):
        return decode_kv_descriptor(data, f"BITSTREAM_{ext[1:].upper()}")
    if ext in (".syf", ".aff", ".af4", ".nrf", ".tls"):
        return decode_artline_ccp(data)
    if ext == ".grf":
        return decode_grf(data)
    if ext == ".map":
        return decode_map(data)
    if ext == ".wks":
        return decode_wks(data)
    if ext == ".wch":
        return decode_wch(data)
    if ext == ".wid":
        return decode_wid(data)
    if ext in (".gwd", ".stl"):
        return decode_gwd_or_stl(data, f"GEM_DTP_{ext[1:].upper()}")
    if ext in (".doc", ".fax", ".let", ".mem") and data[:1] == b"\x1f":
        return decode_1stword(data)
    if ext in (".pi1", ".pi2", ".pi3", ".pc1", ".pc2", ".pc3"):
        return decode_degas(data).to_dict()
    if ext == ".stw" and data[:2] == b"10":
        return decode_atari_works_stw(data).to_dict()
    if name == "assign.sys":
        return parse_assign_sys(data).to_dict()
    if ext == ".inf":
        return decode_desktop_inf(data)
    if ext == ".atm":
        return decode_atm(data)
    if ext == ".pre":
        return decode_postscript_pre(data)
    if name == "publishr.msg":
        return decode_publishr_msg(data)
    raise ValueError(f"Unsupported or unrecognized GEM format (name={filename_hint!r}, size={len(data)} B)")


__all__ = [
    "AES_OPCODES",
    "ASSIGN_SYS_DEVICE_DPI",
    "ATARI_1987_FONT_CREATORS",
    "ATARI_1987_FONT_DEVICES",
    "ATARI_1987_FONT_TYPESTYLES",
    "ATARI_CONSTITUTIONAL_INVARIANTS",
    "ATARI_ST_CHARSET",
    "DEGAS_RES_SPECS",
    "DRI_MEMPROT_MODES",
    "DRI_PRG_MAGIC",
    "ESCAPE_SUBOPCODES",
    "GDP_SUBOPCODES",
    "PALETTE",
    "PF_FASTLOAD",
    "PF_TTRAMLOAD",
    "PF_TTRAMMEM",
    "PTK_11_VS_31_ABI",
    "SUPPORTED_GEM_FORMAT_FAMILIES",
    "TABLET_PROFILES",
    "VDI_META_OPCODES",
    "VDI_OPCODES",
    "AssignSysConfig",
    "AtariWorksDoc",
    "DegasImage",
    "DriExecutable",
    "DriPrgHeader",
    "DriSymbol",
    "GemRsc",
    "Pt2BarChartItem",
    "Pt2SlideSpec",
    "Rect",
    "SummaFirmware",
    "SummaPacketDecoder",
    "TabletProfile",
    "axis_lines",
    "build_cern_architecture_vector_plates",
    "clamp_resolution",
    "classify_gdos_device_band",
    "compile_cern_img_charts",
    "compile_gem_rsc",
    "compile_pt2_deck",
    "decode_1stword",
    "decode_artline_ccp",
    "decode_atari_st_bytes",
    "decode_atari_works_stw",
    "decode_atm",
    "decode_bco",
    "decode_bez",
    "decode_csd",
    "decode_degas",
    "decode_desktop_inf",
    "decode_dri_prg",
    "decode_gem_artifact",
    "decode_gem_font",
    "decode_gem_icn",
    "decode_gem_img",
    "decode_gem_img_pixels",
    "decode_gem_img_rgba",
    "decode_gem_metafile",
    "decode_gem_pat",
    "decode_gem_rsc",
    "decode_grf",
    "decode_gwd_or_stl",
    "decode_kv_descriptor",
    "decode_map",
    "decode_postscript_pre",
    "decode_publishr_msg",
    "decode_rsrc_obfix",
    "decode_wch",
    "decode_wid",
    "decode_wks",
    "decompress_7e63",
    "degas_to_png",
    "degas_to_rgba",
    "encode_degas",
    "encode_gem_font",
    "encode_gem_img_rle",
    "encode_pt2_ptp_manifest",
    "encode_pt2_pts_slide",
    "export_artline_gem_formats",
    "export_cleanroom_charset_vga_pack",
    "export_firstword_1stdoc",
    "export_graph_gem_and_img",
    "export_publisher_gem_formats",
    "export_wordchart_pts_and_gem",
    "import_1stdoc_to_text",
    "import_gem",
    "import_gem_into_draw_shapes",
    "is_stage2_memory_packed",
    "map_point",
    "match_desktop_inf_action",
    "meta_record",
    "parse_assign_sys",
    "parse_atari_font_filename",
    "parse_codeview_overlay",
    "parse_plink86",
    "parse_pt2_ptp_manifest",
    "postscript",
    "read_gem",
    "read_gem_document",
    "relocate_dri_prg",
    "render_bar_chart_img",
    "shape_bounds",
    "snap_line",
    "snap_point",
    "write_gem",
    "ARTLINE_CHARSETS",
    "ARTLINE_CHARSET_CONSTITUTIONAL_INVARIANTS",
    "ARTLINE_CHARSET_CONTRACT",
    "ARTLINE_CHARSET_INTERNATIONAL",
    "ARTLINE_CHARSET_SYMBOL",
    "ARTLINE_CHARSET_WOMBATS",
    "ARTLINE_DIALECT_ARTLINE",
    "ARTLINE_DIALECT_VENTURA_PT2",
    "ARTLINE_FALLBACK_FONT_ID_START",
    "ARTLINE_FONT_ID_CATALOG",
    "ARTLINE_FONT_WEIGHT_NAMES",
    "ARTLINE_INTERNATIONAL_CODEPOINTS_32_255",
    "ARTLINE_INTERNATIONAL_ENTRIES",
    "ARTLINE_PT2_SHARP_S_ALT_CODE",
    "ARTLINE_SONATA_FONT_ID",
    "ARTLINE_SYMBOL_CODEPOINTS_32_255",
    "ARTLINE_SYMBOL_ENTRIES",
    "ARTLINE_SYMBOL_FONT_ID",
    "ARTLINE_WOMBATS_BINARY_FONT_ID",
    "ARTLINE_WOMBATS_CODEPOINTS_32_255",
    "ARTLINE_WOMBATS_ENTRIES",
    "ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID",
    "ArtlineGlyphEntry",
    "CNF_MARGIN_UNITS_PER_INCH",
    "CNF_PS_ATTR_TO_MASK",
    "FWARE_JOB_WEIGHT_TO_MASK",
    "PSCOLOR_CNF_MARGINS",
    "PSMONO_CNF_MARGINS",
    "RESIDENT_POSTSCRIPT_SUBSTITUTIONS",
    "VALID_ARTLINE_CHARSETS",
    "VALID_ARTLINE_DIALECTS",
    "VdiTextRun",
    "artline_charset_summary",
    "artline_cnf_margin_units",
    "artline_fallback_font_id",
    "charset_for_font_id",
    "decode_artline_bytes",
    "decode_artline_font_weight",
    "decode_vdi_text_runs",
    "encode_artline_font_weight",
    "encode_artline_text",
    "sanitize_gem_prose",
    "split_unicode_to_vdi_runs",
    "lookup_artline_code",
    "lookup_artline_row",
    "lookup_artline_unicode",
    "lookup_font_id",
    "AF4Font",
    "AF4Glyph",
    "ARTLINE_OUTLINES_CONSTITUTIONAL_INVARIANTS",
    "ARTLINE_OUTLINES_CONTRACT",
    "SYFLibrary",
    "SYFSymbol",
    "build_synthetic_af4_bytes",
    "build_synthetic_syf_bytes",
    "contours_to_svg_path",
    "decode_af4_bytes",
    "decode_af4_font",
    "decode_ccp_contours",
    "decode_ccp_segments",
    "decode_syf_bytes",
    "decode_syf_library",
]
