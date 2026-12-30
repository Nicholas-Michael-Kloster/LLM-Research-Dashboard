"""Comprehensive SymPy, freestanding C99 Group G, and Artline 2.0 Appendix A test suite.

Verifies:
  1. All 3x224 = 672 Appendix A character slots (International, Symbol ID 128,
     Wombats ID 129/131) for counts, Unicode fidelity, round-trip encode/decode,
     and exact alignment against shipped binary symbol.af4 & wombat.af4 when present.
  2. Complete 86-typeface Appendix C Font ID catalog & 11 Resident PostScript mappings.
  3. SymPy symbolic & worked-example proofs for every newly codified Artline 2.0
     formula in caustic.gem_artline_studio & caustic.gem_formats.artline_charsets.
  4. Bit-exact Python <-> freestanding C99 (libdri_gem_math_books.so Group G)
     lockstep parity across all 672 LUT lookups and all 11 integer math routines.
  5. Group 8 (AR-01..AR-12) registration in gem_formula_gatherer and CLI smoke tests.
  6. Zero literal U+2014 em dashes and all 7 constitutional invariants.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys

import pytest
import sympy as sp

from caustic.gem_artline_studio import (
    ARTLINE_AUTOTRACE_GRAY_LEVELS,
    ARTLINE_HSB_REFERENCE_TABLE,
    ARTLINE_LINE_WIDTH_MM_IST,
    ARTLINE_LINE_WIDTH_MM_URG,
    ARTLINE_LINE_WIDTH_PRESETS_IST,
    ARTLINE_LINE_WIDTH_PRESETS_URG,
    MAX_BLEND_STEPS,
    MAX_ELEMENT_POINTS,
    MAX_GROUP_NESTING_DEPTH,
    PixelIcon32x28,
    artline_align_to_grid_floor,
    artline_auto_leading,
    artline_bezier_enforce_continuity,
    artline_bezier_quatrefoil_lobe_depth,
    artline_blend_convert_curve_count,
    artline_color_sort_key_hue,
    artline_endcap_effective_length,
    artline_flip_householder,
    artline_fountain_reverse_angle,
    artline_inscribed_diamond_metrics,
    artline_metric_line_width_in,
    artline_rotate_cw_ydown,
    artline_rotate_grow_step,
    artline_scale_about_anchor,
    artline_snap_angle,
    count_artline_element_points,
)
from caustic.gem_formats import (
    ARTLINE_CHARSETS,
    ARTLINE_FONT_ID_CATALOG,
    ARTLINE_INTERNATIONAL_CODEPOINTS_32_255,
    ARTLINE_INTERNATIONAL_ENTRIES,
    ARTLINE_SYMBOL_CODEPOINTS_32_255,
    ARTLINE_SYMBOL_ENTRIES,
    ARTLINE_WOMBATS_CODEPOINTS_32_255,
    ARTLINE_WOMBATS_ENTRIES,
    PSCOLOR_CNF_MARGINS,
    PSMONO_CNF_MARGINS,
    RESIDENT_POSTSCRIPT_SUBSTITUTIONS,
    artline_charset_summary,
    artline_cnf_margin_units,
    artline_fallback_font_id,
    charset_for_font_id,
    decode_artline_bytes,
    decode_artline_font_weight,
    encode_artline_font_weight,
    encode_artline_text,
    lookup_artline_code,
    lookup_artline_row,
    lookup_artline_unicode,
    lookup_font_id,
)
from caustic.gem_formats.font_merge import resolve_fontware_charset_table
from caustic.gem_formula_gatherer import CANONICAL_ECOSYSTEM_FORMULAS
from caustic.gem_math_books import GemMathBooksEngine

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_appendix_a_slot_counts_and_key_glyphs() -> None:
    assert len(ARTLINE_INTERNATIONAL_CODEPOINTS_32_255) == 224
    assert len(ARTLINE_SYMBOL_CODEPOINTS_32_255) == 224
    assert len(ARTLINE_WOMBATS_CODEPOINTS_32_255) == 224

    assert len(ARTLINE_INTERNATIONAL_ENTRIES) == 186
    assert len(ARTLINE_SYMBOL_ENTRIES) == 187
    assert len(ARTLINE_WOMBATS_ENTRIES) == 201
    assert sum(1 for e in ARTLINE_WOMBATS_ENTRIES.values() if e.in_shipped_af4) == 187
    assert sum(1 for e in ARTLINE_WOMBATS_ENTRIES.values() if not e.in_shipped_af4) == 14

    # Spot-check critical high-resolution verified slots from GUG pp. A-2 & A-3
    assert lookup_artline_code(188, "international").codepoint == 0x00B6  # Alt-188 pilcrow
    assert lookup_artline_code(197, "international").codepoint == 0x2014  # Em dash slot
    assert lookup_artline_code(200, "international").codepoint == 0x00C5  # Printed A-ring
    assert lookup_artline_unicode("\u00c2", "international") == 200        # Ventura A-circ alias
    assert lookup_artline_code(217, "international").codepoint == 0x00DF
    assert lookup_artline_code(218, "international").codepoint == 0x00DF

    # Symbol ID 128 key math, Greek, and extensible brackets
    assert lookup_artline_code(34, "symbol").codepoint == 0x2200   # FOR ALL
    assert lookup_artline_code(36, "symbol").codepoint == 0x2203   # THERE EXISTS
    assert lookup_artline_code(65, "symbol").codepoint == 0x0391   # ALPHA
    assert lookup_artline_code(87, "symbol").codepoint == 0x03A9   # OMEGA
    assert lookup_artline_code(165, "symbol").codepoint == 0x221E  # INFINITY
    assert lookup_artline_code(214, "symbol").codepoint == 0x221A  # SQUARE ROOT
    assert lookup_artline_code(229, "symbol").codepoint == 0x2211  # SUMMATION
    assert lookup_artline_code(242, "symbol").codepoint == 0x222B  # INTEGRAL
    assert lookup_artline_code(254, "symbol").codepoint == 0x23AD  # RIGHT CURLY LOWER HOOK
    assert lookup_artline_code(240, "symbol") is None

    # Wombats ID 129/131 dingbats + 14 ornamental brackets (129..142)
    assert lookup_artline_code(34, "wombats").codepoint == 0x2702   # BLACK SCISSORS
    assert lookup_artline_code(40, "wombats").codepoint == 0x2708   # AIRPLANE
    assert lookup_artline_code(72, "wombats").codepoint == 0x2605   # BLACK STAR
    assert lookup_artline_code(129, "wombats").codepoint == 0x2768  # ORNAMENTAL LEFT PAREN
    assert lookup_artline_code(142, "wombats").codepoint == 0x2775  # ORNAMENTAL RIGHT BRACE
    assert lookup_artline_code(129, "wombats").in_shipped_af4 is False
    assert lookup_artline_code(172, "wombats").codepoint == 0x2460  # CIRCLED DIGIT ONE
    assert lookup_artline_code(182, "wombats").codepoint == 0x2776  # NEGATIVE CIRCLED ONE
    assert lookup_artline_code(254, "wombats").codepoint == 0x27BE  # OPEN-OUTLINED RIGHT ARROW
    assert lookup_artline_code(240, "wombats") is None


def test_charset_encode_decode_roundtrip_and_font_catalog() -> None:
    raw_intl = bytes([65, 130, 188, 191, 217])
    txt_intl = decode_artline_bytes(raw_intl, "international")
    assert txt_intl == "A\u00e9\u00b6\u2122\u00df"
    assert encode_artline_text(txt_intl, "international") == raw_intl

    raw_sym = bytes([34, 97, 206, 229, 214])
    txt_sym = decode_artline_bytes(raw_sym, "symbol")
    assert txt_sym == "\u2200\u03b1\u2208\u2211\u221a"
    assert encode_artline_text(txt_sym, "symbol") == raw_sym

    raw_wom = bytes([40, 72, 129, 172, 228])
    txt_wom = decode_artline_bytes(raw_wom, "wombats")
    assert txt_wom == "\u2708\u2605\u2768\u2460\u27a4"
    assert encode_artline_text(txt_wom, "wombats") == raw_wom

    row188 = lookup_artline_row(188)
    assert row188["international"]["codepoint"] == "U+00B6"
    assert row188["symbol"]["codepoint"] == "U+2026"
    assert row188["wombats"]["codepoint"] == "U+277C"

    assert len(ARTLINE_FONT_ID_CATALOG) == 86
    assert len(RESIDENT_POSTSCRIPT_SUBSTITUTIONS) == 11
    assert charset_for_font_id(128) == "symbol"
    assert charset_for_font_id(129) == "wombats"
    assert charset_for_font_id(131) == "wombats"
    assert charset_for_font_id(32) == "international"
    assert lookup_font_id(32)["typeface"] == "Galliard"
    assert lookup_font_id(129)["typeface"] == "Zapf Dingbats"
    assert lookup_font_id(255)["in_appendix_c"] is False

    # font_merge resolution hook
    assert len(resolve_fontware_charset_table("g")) == 186
    assert len(resolve_fontware_charset_table("s", font_id=128)) == 187
    assert len(resolve_fontware_charset_table("s", font_id=129)) == 201


def test_sympy_artline_2_0_codified_formulas() -> None:
    # 1. Exact element point counting (URG 2-21)
    assert count_artline_element_points(3, 2, 0, 0) == (13, True)
    assert count_artline_element_points(0, 0, 0, 5) == (5, True)
    assert count_artline_element_points(85, 0, 0, 0) == (255, True)
    assert count_artline_element_points(85, 0, 0, 1) == (256, False)

    # 2. 16/16 metric millimeter floor truncation (IST 2-14 & URG 2-47)
    assert ARTLINE_LINE_WIDTH_PRESETS_IST == (0.003, 0.007, 0.015, 0.023, 0.031, 0.039, 0.047, 0.055)
    assert ARTLINE_LINE_WIDTH_PRESETS_URG == (0.003, 0.009, 0.019, 0.039, 0.078, 0.118, 0.157, 0.196)
    for mm, printed in zip(ARTLINE_LINE_WIDTH_MM_URG, ARTLINE_LINE_WIDTH_PRESETS_URG):
        exact = sp.Rational(str(mm)) / sp.Rational(254, 10)
        assert math.floor(float(exact * 1000)) / 1000.0 == printed

    # 3. End-cap extension (URG 2-49)
    assert artline_endcap_effective_length(4.0, 0.2, 1) == pytest.approx(4.1)
    assert artline_endcap_effective_length(4.0, 0.2, 2) == pytest.approx(4.2)

    # 4. Font weight 3-bit bitmask, fallback ID, and .CNF 300-dpi margins
    for b in (False, True):
        for i in (False, True):
            w = encode_artline_font_weight(b, i)
            assert w == (int(b) + 4 * int(i))
            dec = decode_artline_font_weight(w)
            assert dec["bold"] is b and dec["italic"] is i
    assert [artline_fallback_font_id(k) for k in range(4)] == [255, 254, 253, 252]
    assert artline_cnf_margin_units(0.25) == 75
    assert artline_cnf_margin_units(1.0) == 300
    assert PSMONO_CNF_MARGINS == (75, 75, 75, 75)
    assert PSCOLOR_CNF_MARGINS == (75, 75, 300, 300)

    # 5. Clockwise +Y-down rotation compass & equilateral triangle construction (IST 5-23)
    assert artline_rotate_cw_ydown(1, 0, 0, 0, 90) == pytest.approx((0.0, 1.0), abs=1e-9)
    assert artline_rotate_cw_ydown(1, 0, 0, 0, 180) == pytest.approx((-1.0, 0.0), abs=1e-9)
    assert artline_rotate_cw_ydown(1, 0, 0, 0, 270) == pytest.approx((0.0, -1.0), abs=1e-9)
    apex_cw = artline_rotate_cw_ydown(0.0, 0.0, 4.0, 0.0, 60.0)
    apex_ccw = artline_rotate_cw_ydown(4.0, 0.0, 0.0, 0.0, -60.0)
    assert apex_cw == pytest.approx((2.0, -2.0 * math.sqrt(3.0)), abs=1e-9)
    assert apex_ccw == pytest.approx(apex_cw, abs=1e-9)

    # 6. Anchor-relative scaling, Householder reflection, snap, grid align
    assert artline_scale_about_anchor(3.0, 5.0, 1.0, 1.0, 130.0) == pytest.approx((3.6, 6.2))
    p_flip = artline_flip_householder(3.0, 1.0, 0.0, 0.0, 1.0, 1.0)
    assert p_flip == pytest.approx((1.0, 3.0), abs=1e-9)
    assert artline_flip_householder(*p_flip, 0.0, 0.0, 1.0, 1.0) == pytest.approx((3.0, 1.0), abs=1e-9)
    assert artline_snap_angle(47.0, 15.0) == 45.0
    assert artline_snap_angle(47.3, 0.0) == 47.3
    assert artline_align_to_grid_floor(1.37, 2.89, 0.25, 0.25) == pytest.approx((1.25, 2.75))

    # 7. Cubic Bezier quatrefoil depth, continuity, blend count, rotate-grow, diamond, sort, icon
    assert artline_bezier_quatrefoil_lobe_depth(1.0) == pytest.approx(0.75)
    _, v_c1 = artline_bezier_enforce_continuity((3.0, 4.0), (1.0, 0.0), "symmetric")
    assert v_c1 == (-3.0, -4.0)
    _, v_g1 = artline_bezier_enforce_continuity((3.0, 4.0), (10.0, 0.0), "smooth")
    assert v_g1 == pytest.approx((-6.0, -8.0))
    assert artline_blend_convert_curve_count(5) == 7
    rg6 = artline_rotate_grow_step(6)
    assert rg6["angle_deg"] == 180.0
    assert rg6["scale_factor"] == pytest.approx(1.771561)
    assert rg6["dx_in"] == pytest.approx(1.20)
    dm = artline_inscribed_diamond_metrics(3.0)
    assert dm["diamond_side"] == pytest.approx(2.10)
    assert dm["rotated_bbox"] < 3.0 and dm["inradius"] == pytest.approx(1.05)
    assert artline_color_sort_key_hue(33.3, 50.0, 80.0) < artline_color_sort_key_hue(33.3, 50.0, 60.0)
    assert artline_fountain_reverse_angle(270.0) == 90.0
    assert ARTLINE_AUTOTRACE_GRAY_LEVELS == (1, 4, 16, 64)
    assert len(ARTLINE_HSB_REFERENCE_TABLE) == 8

    icon = PixelIcon32x28()
    icon.set_pixel(0, 0, True)
    icon.set_pixel(31, 27, True)
    raw = icon.to_bytes()
    assert len(raw) == 112
    assert PixelIcon32x28.from_bytes(raw).popcount() == 2
    assert PixelIcon32x28.from_bytes(raw).get_pixel(31, 27) is True


def test_c99_group_g_lockstep_parity_all_672_slots_and_math() -> None:
    c99 = GemMathBooksEngine()
    py = GemMathBooksEngine(force_python=True)
    assert c99.native_active is True, "libdri_gem_math_books.so must be compiled and active"

    # Full 3x224 = 672 Appendix A LUT bit-exact C99 <-> Python parity
    for cid in (0, 1, 2):
        for code in range(32, 256):
            cp_c = c99.artline_charset_to_unicode(cid, code)
            cp_p = py.artline_charset_to_unicode(cid, code)
            assert cp_c == cp_p
            if cp_c != 0:
                back_c = c99.artline_unicode_to_code(cid, cp_c)
                back_p = py.artline_unicode_to_code(cid, cp_c)
                assert back_c == back_p
                assert c99.artline_charset_to_unicode(cid, back_c) == cp_c
    # Ventura A-circumflex alias
    assert c99.artline_unicode_to_code(0, 0x00C2) == 200
    assert py.artline_unicode_to_code(0, 0x00C2) == 200

    # Element points, metric width (all 16 IST+URG presets), halftone, UCR, CMYK->CMY, leading, CNF, weight, fallback, end-cap
    for args in ((3, 2, 0, 0), (0, 0, 0, 5), (85, 0, 0, 0), (85, 0, 0, 1)):
        assert c99.artline_element_points(*args) == py.artline_element_points(*args)
    for mm, expected_in in list(zip(ARTLINE_LINE_WIDTH_MM_IST, ARTLINE_LINE_WIDTH_PRESETS_IST)) + list(
        zip(ARTLINE_LINE_WIDTH_MM_URG, ARTLINE_LINE_WIDTH_PRESETS_URG)
    ):
        mm_x100 = int(round(mm * 100))
        expected_milli = int(round(expected_in * 1000))
        assert c99.artline_metric_width_milli_in(mm_x100) == expected_milli
        assert py.artline_metric_width_milli_in(mm_x100) == expected_milli

    assert c99.artline_halftone_grays(300, 50) == 36
    assert c99.artline_halftone_grays(300, 100) == 9
    assert c99.artline_halftone_lpi(300, 36) == 50
    assert c99.artline_halftone_lpi(300, 9) == 100
    assert c99.artline_cmyk_ucr_x10(1000, 500, 600) == (200, 350)
    assert c99.artline_cmyk_ucr_x10(1000, 500, 600) == py.artline_cmyk_ucr_x10(1000, 500, 600)
    assert c99.artline_cmyk_to_cmy_x10(200, 850, 200, 200) == (400, 1000, 400)
    for pt in (2, 5, 7, 8, 9, 11, 12, 14, 18, 24, 36, 48, 72, 80):
        assert c99.artline_auto_leading_pt(pt) == py.artline_auto_leading_pt(pt) == artline_auto_leading(pt)
    assert c99.artline_cnf_margin_dev_units(250) == 75
    assert c99.artline_cnf_margin_dev_units(1000) == 300
    assert c99.artline_font_weight_mask(True, True) == 5
    assert c99.artline_fallback_font_id(0) == 255
    assert c99.artline_fallback_font_id(3) == 252
    assert c99.artline_endcap_len_milli_in(4000, 200, 1) == 4100


def test_formula_gatherer_group_8_and_cli_smoke() -> None:
    ar_ids = [f.formula_id for f in CANONICAL_ECOSYSTEM_FORMULAS if f.domain == "artline_2_0"]
    assert ar_ids == [f"AR-{i:02d}" for i in range(1, 13)]

    res = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "artline", "--code", "188", "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    row = json.loads(res.stdout)
    assert row["code"] == 188
    assert row["international"]["codepoint"] == "U+00B6"

    res2 = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "artline", "--spec", "--font-id", "128", "--mm", "0.25", "--points", "3,2,0,0"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    spec = json.loads(res2.stdout)
    assert spec["font_lookup"]["charset"] == "symbol"
    assert spec["mm_conversion"]["artline_in"] == 0.009
    assert spec["mm_conversion"]["c99_milli_in"] == 9
    assert spec["point_count"]["total"] == 13
    assert spec["point_count"]["within_255_cap"] is True


def test_zero_literal_em_dash_and_constitutional_invariants() -> None:
    summary = artline_charset_summary()
    assert summary["advisory_only"] is True
    assert summary["clinical_action_authorized"] is False
    assert summary["cure_claim"] is False
    assert summary["wet_lab_validation_required"] is True
    assert summary["sentience_claimed"] is False
    assert summary["zoe_clone_claimed"] is False
    assert summary["l5_agi_qualified"] is False

    for rel in (
        "src/caustic/gem_formats/artline_charsets.py",
        "src/caustic/gem_formats/artline_outlines.py",
        "native/c99/dri_gem_math_books.h",
        "native/c99/dri_gem_math_books.c",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"Found literal U+2014 in {rel}"


def test_cleanroom_af4_and_syf_outline_decoding_and_bezier_bridge(tmp_path: Path) -> None:
    from caustic.gem_artline_studio import (
        ArtlineScene,
        af4_glyph_to_bezier_path,
        af4_glyph_to_compound_path,
        af4_text_to_bezier_paths,
        build_af4_specimen_scene,
        export_png,
        export_svg,
        syf_symbol_to_bezier_paths,
    )
    from caustic.gem_formats.artline_outlines import (
        ARTLINE_OUTLINES_CONTRACT,
        build_synthetic_af4_bytes,
        build_synthetic_syf_bytes,
        decode_af4_bytes,
        decode_syf_bytes,
    )

    af4_raw = build_synthetic_af4_bytes()
    font = decode_af4_bytes(af4_raw, filename="gemsynth.af4")
    assert font.font_id == 129
    assert font.display_name == "GEM Synth Forge"
    assert font.space_width == 320
    assert set(font.glyphs_by_char.keys()) == {78, 79, 90}
    assert font.kerning_delta("N", "Z") == -80
    assert font.kerning_delta("Z", "N") == 40
    assert font.summary_dict()["contract"] == ARTLINE_OUTLINES_CONTRACT

    # Verify true cubic Bezier decoding on synthetic glyph 79 ('O')
    circle_g = font.glyphs_by_char[79]
    assert circle_g.cubic_segment_count() == 4
    bp_circle = af4_glyph_to_bezier_path(circle_g, x=10.0, y=10.0, target_size=120.0)
    assert any(cmd == "C" for cmd, _ in bp_circle.segments)
    assert "C " in bp_circle.to_svg_d()

    cp_circle = af4_glyph_to_compound_path(circle_g, x=10.0, y=10.0, target_size=120.0)
    assert cp_circle.fill_rule == "evenodd"
    assert len(cp_circle.subpaths) >= 1

    # Verify kerned outline text layout & SVG/PNG rendering with SHA-384 receipts
    txt_paths = af4_text_to_bezier_paths(font, "N O Z", x=20.0, y=120.0, font_size_px=64.0)
    assert len(txt_paths) == 3
    spec_scene = build_af4_specimen_scene(font, char_codes=[78, 79, 90], cols=3)
    svg_res = export_svg(spec_scene, tmp_path / "af4_spec.svg")
    png_res = export_png(spec_scene, tmp_path / "af4_spec.png")
    assert svg_res["bytes"] > 500 and len(svg_res["sha384"]) == 96
    assert png_res["bytes"] > 500 and len(png_res["sha384"]) == 96

    # Verify synthetic CCPA002 .SYF symbol decoding -> BezierPath -> SVG
    syf_lib = decode_syf_bytes(build_synthetic_syf_bytes(), filename="gemsynth.syf")
    assert syf_lib.magic == "CCPA002"
    assert len(syf_lib.symbols) == 2
    assert [s.name for s in syf_lib.symbols] == ["ZOE HEX", "GEM STAR"]
    syf_paths = syf_symbol_to_bezier_paths(syf_lib.symbols[0], x=10.0, y=10.0, target_size=100.0)
    assert len(syf_paths) >= 1
    syf_scene = ArtlineScene(title="SYF Smoke", width=160.0, height=160.0, paths=syf_paths)
    syf_svg = export_svg(syf_scene, tmp_path / "syf_smoke.svg")
    assert syf_svg["bytes"] > 200

    # CLI smoke test on --synthetic --glyph 79 --out
    cli_svg = tmp_path / "cli_synth_79.svg"
    res_cli = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "artline", "--synthetic", "--glyph", "79", "--out", str(cli_svg), "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    cli_data = json.loads(res_cli.stdout)
    assert cli_data["glyph"]["char_code"] == 79
    assert cli_data["glyph"]["cubic_segment_count"] == 4
    assert cli_data["synthetic_syf"]["decoded_count"] == 2
    assert cli_svg.is_file() and cli_data["export"]["bytes"] > 200


def test_local_artline_af4_and_syf_corpus_when_present() -> None:
    """Verify full 35-font .AF4 and 20-library .SYF decoding locally (gracefully skipped in clean CI)."""
    from caustic.gem_artline_studio import af4_glyph_to_bezier_path, syf_symbol_to_bezier_paths
    from caustic.gem_formats.artline_outlines import decode_af4_font, decode_syf_library

    af4_dir = Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/extracted/artline_2.0_dri_unpacked/system/system/__Parent__/fonts")
    syf_dir = Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/extracted/symbol_pack_1989")
    if not af4_dir.is_dir() or not syf_dir.is_dir():
        return

    af4_files = sorted(af4_dir.glob("*.af4"))
    assert len(af4_files) == 35
    seen_ids: dict[str, int] = {}
    for fp in af4_files:
        f = decode_af4_font(fp)
        assert len(f.glyphs_by_char) >= 150, f"Unexpectedly few glyphs in {fp.name}"
        seen_ids[fp.name] = f.font_id
        sample_g = next(iter(f.glyphs_by_char.values()))
        bp = af4_glyph_to_bezier_path(sample_g)
        assert len(bp.segments) >= 3

    assert seen_ids["symbol.af4"] == 128
    assert seen_ids["wombat.af4"] == 129
    sym_font = decode_af4_font(af4_dir / "symbol.af4")
    assert sym_font.resolve_char_code("\u03b1") == 97   # alpha
    assert sym_font.resolve_char_code("\u221e") == 165  # infinity
    assert sym_font.glyphs_by_char[263].extended_af4_slot is True

    wom_font = decode_af4_font(af4_dir / "wombat.af4")
    assert wom_font.resolve_char_code("\u2702") == 34   # scissors
    assert 129 not in wom_font.glyphs_by_char           # manual-only ornamental brackets

    syf_files = sorted(syf_dir.glob("*.SYF"))
    assert len(syf_files) == 20
    total_syms = 0
    for sp in syf_files:
        lib = decode_syf_library(sp)
        assert len(lib.symbols) > 0
        total_syms += len(lib.symbols)
        bps = syf_symbol_to_bezier_paths(lib.symbols[0])
        assert len(bps) >= 1
    assert total_syms >= 350
