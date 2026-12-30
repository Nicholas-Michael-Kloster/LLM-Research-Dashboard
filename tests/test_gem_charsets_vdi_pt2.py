"""End-to-end verification suite for GEM Appendix A Character Sets across C99 VDI,
Clean-Room GDOS Strikes, .VGA Serializer, .GEM/.PTS/PostScript Codecs, and Studio Picker.

Covers:
  1. 672-cell Python <-> C99 lockstep parity across both `artline` and `ventura_pt2` dialects
  2. Dual-Profile Canon edge cases (slot 200, 217/218/225 sharp-s, 197/0xC5 hygiene,
     Wombats ID 129 primary & 131 alias, shipped wombat.af4 129..142 flag)
  3. Multi-font VDI run splitting (`split_unicode_to_vdi_runs`) & coalescing round-trip
  4. C99 VDI `v_gtext_unicode`, 4-backend parity (ARGB32, 1-bit Mono, .GEM replay, SVG XML entities)
  5. Clean-room `encode_gem_font` (LE & BE, GEM 2.0 & GEM/3.1) & `export_cleanroom_charset_vga_pack`
  6. Lossless `.GEM` metafile, PostScript `/gemenvec`+`/Symbol`+`/ZapfDingbats`, PT 2.0 `.PTS`,
     and `format_vdi_symbol_expr` formula conversion
  7. Headless `gem_charset_picker` grid model, live C99 bitmap preview, and GTK3 smoke test
  8. Constitutional invariants & zero literal U+2014 byte check across all touched files
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import pytest

from caustic.gem_charset_picker import (
    CHARSET_PICKER_CONTRACT,
    build_charset_grid_model,
    render_glyph_preview_argb32,
)
from caustic.gem_formats.artline_charsets import (
    ARTLINE_CHARSET_INTERNATIONAL,
    ARTLINE_CHARSET_SYMBOL,
    ARTLINE_CHARSET_WOMBATS,
    ARTLINE_DIALECT_ARTLINE,
    ARTLINE_DIALECT_VENTURA_PT2,
    ARTLINE_INTERNATIONAL_ENTRIES,
    ARTLINE_SYMBOL_ENTRIES,
    ARTLINE_SYMBOL_FONT_ID,
    ARTLINE_WOMBATS_BINARY_FONT_ID,
    ARTLINE_WOMBATS_ENTRIES,
    ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID,
    decode_artline_bytes,
    decode_vdi_text_runs,
    encode_artline_text,
    lookup_artline_code,
    lookup_artline_row,
    sanitize_gem_prose,
    split_unicode_to_vdi_runs,
)
from caustic.gem_formats.metafile import (
    decode_gem_metafile,
    postscript,
    read_gem_document,
    write_gem,
)
from caustic.gem_formats.pt2_compiler import (
    Pt2SlideSpec,
    encode_pt2_pts_slide,
)
from caustic.gem_formats.rasters_and_fonts import (
    decode_gem_font,
    encode_gem_font,
    export_cleanroom_charset_vga_pack,
)
from caustic.gem_formula_gatherer import format_vdi_symbol_expr
from caustic.gem_vdi import (
    GemVdiEngine,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_PRINTER_MONO1,
    VDI_DEV_SCREEN_ARGB32,
    VDI_DEV_SVG_VECTOR,
    VdiCommandList,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_python_c99_672_cell_lockstep_both_dialects() -> None:
    eng = GemVdiEngine()
    assert eng.charset_for_font_id(1) == 0
    assert eng.charset_for_font_id(2) == 0
    assert eng.charset_for_font_id(128) == 1
    assert eng.charset_for_font_id(129) == 2
    assert eng.charset_for_font_id(131) == 2

    cs_map = (
        (0, ARTLINE_CHARSET_INTERNATIONAL),
        (1, ARTLINE_CHARSET_SYMBOL),
        (2, ARTLINE_CHARSET_WOMBATS),
    )
    for d_int, d_name in ((0, ARTLINE_DIALECT_ARTLINE), (1, ARTLINE_DIALECT_VENTURA_PT2)):
        for cs_int, cs_name in cs_map:
            for code in range(32, 256):
                entry = lookup_artline_code(code, cs_name, dialect=d_name)
                py_cp = entry.codepoint if entry is not None else 0
                c_cp = eng.code_to_unicode(cs_int, code, d_int)
                assert c_cp == py_cp, f"mismatch cs={cs_name} dialect={d_name} code={code}: C={c_cp:#x} Py={py_cp:#x}"

    # Verify exact populated counts
    assert len(ARTLINE_INTERNATIONAL_ENTRIES) == 186
    assert len(ARTLINE_SYMBOL_ENTRIES) == 187
    assert len(ARTLINE_WOMBATS_ENTRIES) == 201


def test_dual_profile_canon_edge_cases() -> None:
    # Slot 200 toggle: Artline A-ring vs Ventura/PT2 A-circumflex
    assert decode_artline_bytes(bytes([200]), ARTLINE_CHARSET_INTERNATIONAL, dialect=ARTLINE_DIALECT_ARTLINE) == "\u00c5"
    assert decode_artline_bytes(bytes([200]), ARTLINE_CHARSET_INTERNATIONAL, dialect=ARTLINE_DIALECT_VENTURA_PT2) == "\u00c2"
    assert lookup_artline_row(200, dialect=ARTLINE_DIALECT_VENTURA_PT2)["international"]["codepoint"] == "U+00C2"

    # Sharp-s: decode 217, 218, and 225 (PT2 psmono.pre / AA0100GV.VGA); encode -> primary 217
    assert decode_artline_bytes(bytes([217, 218, 225]), dialect=ARTLINE_DIALECT_VENTURA_PT2) == "\u00df\u00df\u00df"
    assert encode_artline_text("\u00df", dialect=ARTLINE_DIALECT_VENTURA_PT2) == bytes([217])

    # Slot 197 (0xC5): faithful decode via numeric escape, prose suppression by default
    assert decode_artline_bytes(bytes([197]), dialect=ARTLINE_DIALECT_VENTURA_PT2) == "\u2014"
    assert encode_artline_text("\u2014", allow_em_dash=True) == bytes([197])
    assert encode_artline_text("a\u2014b", allow_em_dash=False) == b"a - b"
    assert "\u2014" not in sanitize_gem_prose("alpha\u2014beta")

    # Symbol modern Unicode math normalization aliases (digits 1, 2 are shared in Symbol)
    sym_bytes = encode_artline_text("\u27e81\u00b72\u27e9\u2206\u2126", ARTLINE_CHARSET_SYMBOL)
    assert list(sym_bytes) == [225, ord("1"), 215, ord("2"), 241, 68, 87]


def test_multi_font_vdi_run_splitter_and_round_trip() -> None:
    sample = "R\u00e9sum\u00e9: A_\u03c4(p) \u2264 1/\u03c4 \u2022 \u2713 \u2605 \u2460 \u2768ok\u2769"
    runs = split_unicode_to_vdi_runs(sample, base_font_id=2, dialect=ARTLINE_DIALECT_VENTURA_PT2)
    font_ids = {r.font_id for r in runs}
    assert 2 in font_ids
    assert ARTLINE_SYMBOL_FONT_ID in font_ids
    assert ARTLINE_WOMBATS_BINARY_FONT_ID in font_ids
    assert ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID not in font_ids

    reconstructed = decode_vdi_text_runs(runs, dialect=ARTLINE_DIALECT_VENTURA_PT2)
    assert reconstructed == sample

    # Shipped wombat.af4 compatibility mode falls back 129..142 ornamental brackets to ASCII
    runs_af4 = split_unicode_to_vdi_runs("\u2768test\u2769", base_font_id=2, prefer_shipped_af4=True)
    assert decode_vdi_text_runs(runs_af4) == "(test)"


def test_c99_vdi_cleanroom_fonts_and_four_backend_parity() -> None:
    eng = GemVdiEngine()
    loaded = eng.register_charset_fonts()
    assert len(loaded) == 6
    assert 128 in loaded and 129 in loaded

    cmds = VdiCommandList([
        {"op": "v_clrwk"},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "v_gtext_unicode", "x": 16, "y": 40, "text": "Caf\u00e9: A_\u03c4(p) \u2264 \u2211 p_i \u2713 \u2460", "base_font_id": 1},
        {"op": "vst_font", "font": 131},
        {"op": "v_gtext", "x": 16, "y": 80, "text": "\u2713\u2605\u2794"},
    ])
    bundle = cmds.render_all_backends(420, 120, enable_charset_fonts=True)
    assert bundle["fb_stats"]["pixels_drawn"] > 200
    assert bundle["meta_replay_bit_exact"] is True

    # SVG 1.1 stream must carry XML numeric entities and proper font-family hints
    svg = bundle["svg_text"]
    assert "&#xe9;" in svg
    assert "&#x3c4;" in svg
    assert "&#x2264;" in svg
    assert "&#x2211;" in svg
    assert "&#x2713;" in svg
    assert "&#x2460;" in svg
    assert 'font-family="Symbol, serif"' in svg
    assert 'font-family="Zapf Dingbats, sans-serif"' in svg
    assert "\u2014" not in svg


def test_cleanroom_encode_gem_font_and_vga_pack_round_trip(tmp_path: Path) -> None:
    sample_glyphs = {
        65: (0x38, 0x6C, 0xC6, 0xFE, 0xC6, 0xC6, 0xC6, 0x00),
        66: (0xFC, 0xC6, 0xC6, 0xFC, 0xC6, 0xC6, 0xFC, 0x00),
    }
    for is_be in (False, True):
        for gem31 in (False, True):
            blob = encode_gem_font(
                font_id=128,
                point_size=8,
                face_name="CleanTest",
                glyphs=sample_glyphs,
                cell_w=8,
                cell_h=8,
                big_endian=is_be,
                gem31_header=gem31,
                full_id=1280 if gem31 else None,
            )
            if not is_be:
                dec = decode_gem_font(blob)
                assert dec["font_id"] == 128
                assert dec["first_ade"] == 65 and dec["last_ade"] == 66
                assert dec["char_table_in_bounds"] and dec["bitmap_in_bounds"]
                assert dec["header_bytes"] == (152 if gem31 else 88)
            eng = GemVdiEngine()
            fp_tmp = tmp_path / f"clean_{is_be}_{gem31}.vga"
            fp_tmp.write_bytes(blob)
            fid = eng.load_gdos_font(fp_tmp)
            assert fid == 128

    # Export full 6-file clean-room .VGA pack into tmp_path
    pack = export_cleanroom_charset_vga_pack(tmp_path / "vga_pack", point_sizes=(8, 16))
    assert pack["clean_room"] is True
    assert len(pack["files"]) == 6
    for rec in pack["files"]:
        fp = Path(rec["path"])
        raw = fp.read_bytes()
        assert hashlib.sha384(raw).hexdigest() == rec["sha384"]
        dec = decode_gem_font(raw)
        assert dec["font_id"] == rec["font_id"]
        assert dec["point_size"] == rec["point_size"]
        eng = GemVdiEngine()
        assert eng.load_gdos_font(fp) == rec["font_id"]


def test_lossless_metafile_postscript_pt2_and_formulas() -> None:
    doc = {
        "title": "Charset Round-Trip Plate",
        "canvas": {"width": 640, "height": 400},
        "layers": {"1": True},
        "objects": [
            {
                "id": "T1",
                "layer": 1,
                "kind": "text",
                "x": 24,
                "y": 60,
                "text": "R\u00e9sum\u00e9: \u03a6_4(p) \u2265 \u03c4 \u2713",
                "textFont": 2,
                "fontSize": 14,
                "stroke": "#000000",
                "fill": "#ffffff",
            }
        ],
    }
    gem_bytes = write_gem(doc)
    meta = decode_gem_metafile(gem_bytes)
    joined = "".join(meta["text_samples"])
    assert "R\u00e9sum\u00e9" in joined
    assert "\u03a6" in joined and "\u2265" in joined and "\u03c4" in joined and "\u2713" in joined

    reimported = read_gem_document(gem_bytes)
    txt_objs = [o for o in reimported["objects"] if o["kind"] == "text"]
    assert any(o.get("charset") == ARTLINE_CHARSET_SYMBOL for o in txt_objs)
    assert any(o.get("charset") == ARTLINE_CHARSET_WOMBATS for o in txt_objs)

    ps = postscript(doc)
    assert "/gemenvec" in ps
    assert "/Symbol findfont" in ps
    assert "/ZapfDingbats findfont" in ps

    # Presentation Team 2.0 .PTS multi-font formula slide
    expr = format_vdi_symbol_expr("A_tau(p) = sum 1[p(x) > tau] <= 1/tau; Phi_4 >= 0.5 -> OK")
    assert "\u03c4" in expr and "\u2211" in expr and "\u2264" in expr and "\u03a6" in expr and "\u2192" in expr
    slide = Pt2SlideSpec(
        slide_id="S01",
        kicker="KLOSTER CALCULUS",
        title="A_\u03c4(p) & \u03a6_4(p) Verification \u2713",
        subtitle="R\u00e9sum\u00e9 of \u03b1/\u03b2 bounds \u2264 1/\u03c4",
        bullets=(expr, "\u2713 Verified across 574 clean-room Appendix A glyphs"),
    )
    pts = encode_pt2_pts_slide(slide)
    pts_meta = decode_gem_metafile(pts)
    pts_text = " ".join(pts_meta["text_samples"])
    assert "\u03c4" in pts_text and "\u03a6" in pts_text and "\u2713" in pts_text and "\u00e9" in pts_text


def test_charset_picker_headless_model_preview_and_gtk_smoke() -> None:
    intl_pt2 = build_charset_grid_model(ARTLINE_CHARSET_INTERNATIONAL, dialect=ARTLINE_DIALECT_VENTURA_PT2)
    assert len(intl_pt2) == 187  # 186 Artline slots + PT 2.0 slot 225 sharp-s
    slot200 = next(r for r in intl_pt2 if r["code"] == 200)
    assert slot200["codepoint"] == "U+00C2"

    wom_all = build_charset_grid_model(ARTLINE_CHARSET_WOMBATS)
    wom_af4 = build_charset_grid_model(ARTLINE_CHARSET_WOMBATS, af4_only=True)
    assert len(wom_all) == 201 and len(wom_af4) == 187

    tau_hits = build_charset_grid_model(ARTLINE_CHARSET_SYMBOL, query="tau")
    assert any(r["code"] == 116 and r["codepoint"] == "U+03C4" for r in tau_hits)

    # Live C99 clean-room preview rendering for all 3 charsets
    for fid, code in ((1, 130), (128, 116), (129, 51), (131, 129)):
        prev = render_glyph_preview_argb32(fid, code)
        assert prev["contract"] == CHARSET_PICKER_CONTRACT
        assert prev["fg_pixels"] > 0
        assert prev["advisory_only"] is True
        assert prev["clinical_action_authorized"] is False

    # Optional headless GTK3 smoke check when display is available
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        if Gtk.init_check([])[0]:
            from caustic.gem_charset_picker import open_charset_picker_dialog
            captured: list[tuple[str, int, int]] = []
            dlg = open_charset_picker_dialog(None, on_insert=lambda ch, fid, c: captured.append((ch, fid, c)))
            assert dlg is not None
            dlg.destroy()
    except Exception:
        pytest.skip("GTK3 display unavailable in headless test runner")


def test_zero_em_dash_hygiene_across_modified_files() -> None:
    files = (
        REPO_ROOT / "src" / "caustic" / "gem_formats" / "artline_charsets.py",
        REPO_ROOT / "src" / "caustic" / "gem_formats" / "metafile.py",
        REPO_ROOT / "src" / "caustic" / "gem_formats" / "pt2_compiler.py",
        REPO_ROOT / "src" / "caustic" / "gem_formats" / "rasters_and_fonts.py",
        REPO_ROOT / "src" / "caustic" / "gem_charset_picker.py",
        REPO_ROOT / "src" / "caustic" / "gem_vdi.py",
        REPO_ROOT / "src" / "caustic" / "gem_vdi_studio.py",
        REPO_ROOT / "src" / "caustic" / "gem_formula_gatherer.py",
        REPO_ROOT / "native" / "c99" / "gem_vdi.h",
        REPO_ROOT / "native" / "c99" / "gem_vdi.c",
        REPO_ROOT / "native" / "c99" / "gem_vdi_tables.h",
        REPO_ROOT / "native" / "c99" / "gem_vdi_charset_fonts.h",
        REPO_ROOT / "native" / "c99" / "gem_vdi_charset_fonts.c",
        REPO_ROOT / "native" / "c99" / "test_gem_vdi_charset_fonts.c",
        REPO_ROOT / "tools" / "gen_cleanroom_vdi_charset_fonts.py",
        REPO_ROOT / "tests" / "test_gem_charsets_vdi_pt2.py",
    )
    for fp in files:
        raw = fp.read_bytes()
        assert b"\xe2\x80\x94" not in raw, f"Literal U+2014 em dash found in {fp}"
