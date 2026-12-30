"""Phase 1 + Phase 2 Balma & Fitler (1986) Unification & 4K VDI Suite Tests."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.gem_fleet_control import probe_four_os_fleet
from caustic.gem_presentation_deck import (
    VALID_SLIDE_KINDS,
    build_deck_from_live_session_and_fleet,
    export_deck_pdf,
    save_deck_archive,
)
from caustic.gem_unified_spine import (
    AesVdiC99Bridge,
    CHAN_PRESENTATION_TEAM,
    GemUnifiedSpine,
    OP_VDI_IMPORT,
)
from caustic.gem_vdi_metafile import (
    build_synthetic_test_gem_metafile,
    export_gem_metafile_4k_png,
    export_gem_metafile_pdf,
    parse_gem_metafile,
    parse_gem_metafile_bytes,
    parse_ptp_manifest,
    validate_gem_metafile_appendix_f,
)


def test_c99_balma_fitler_aes_vdi_bridge() -> None:
    c99 = AesVdiC99Bridge()
    assert c99.native_active is True

    # Dirty-rectangle subtraction (WF_FIRSTXYWH / WF_NEXTXYWH)
    rects = c99.compute_visible_rects((0, 0, 1000, 800), [(200, 150, 400, 300)])
    assert len(rects) == 4
    area = sum(w * h for _x, _y, w, h in rects)
    assert area == (1000 * 800) - (400 * 300)

    # 16-op vro_cpyfm ALU (verifying erratum-corrected mode 8 vs mode 14)
    s, d = 0xF0F00F0F, 0xCCCCCCCC
    assert c99.raster_op(8, s, d) == (~(s | d) & 0xFFFFFFFF)
    assert c99.raster_op(14, s, d) == (~(s & d) & 0xFFFFFFFF)
    assert c99.raster_op(8, s, d) != c99.raster_op(14, s, d)

    # Appendix F allowlist & Ch. 6 extent check
    assert c99.is_metafile_opcode_valid(6, 0) is True
    assert c99.is_metafile_opcode_valid(11, 10) is True
    assert c99.is_metafile_opcode_valid(138, 0) is True
    assert c99.is_metafile_opcode_valid(109, 0) is False
    assert c99.validate_extents(0, 0, 32767, 24575, 2540, 1905) == 1


def test_phase1_unified_spine_silicon_proofs_and_ai_spine_link(tmp_path: Path) -> None:
    spine = GemUnifiedSpine(spine_dir=tmp_path / "spine")
    snap = spine.snapshot(run_silicon_proofs=True)
    assert snap["aes_vdi_c99"]["native_c99"] is True
    if snap["ed25519"]["available"]:
        assert snap["ed25519"].get("rfc8032_pass") is True
    if snap["bnn_vpopcnt"]["available"]:
        m = snap["bnn_vpopcnt"].get("metrics") or {}
        assert m.get("ok") is True and m.get("bnn_exact") is True

    # Verify GemAiOsSpine exposes unified_spine cleanly
    from caustic.ai_os_spine import GemAiOsSpine

    ai_snap = GemAiOsSpine().snapshot()
    assert "unified_spine" in ai_snap
    assert ai_snap["unified_spine"]["aes_vdi_c99"]["native_c99"] is True


def test_phase2_vdi_4k_pdf_vsetrgb_bezier_and_real_1990_samples(tmp_path: Path) -> None:
    # Synthetic metafile extended with op 138 (v_setrgb) + op 11/13 (cubic Bezier)
    base = bytearray(build_synthetic_test_gem_metafile()[:-2])  # strip 0xFFFF EOF
    base += struct.pack("<4H3h", 138, 0, 3, 0, 925, 282, 600)   # Pink RGB
    base += struct.pack("<4H8h", 11, 4, 0, 13, 100, 600, 300, 450, 700, 700, 900, 580)
    base += struct.pack("<H", 0xFFFF)

    gem_p = tmp_path / "bezier_rgb.gem"
    gem_p.write_bytes(bytes(base))
    doc = parse_gem_metafile(gem_p)
    val = validate_gem_metafile_appendix_f(doc)
    assert val["appendix_f_clean"] is True

    png_4k = tmp_path / "plate_4k.png"
    r4k = export_gem_metafile_4k_png(gem_p, png_4k, dark_bg=True)
    assert r4k["width"] == 3840 and r4k["height"] == 2160
    raw_png = png_4k.read_bytes()
    assert raw_png[:8] == b"\x89PNG\r\n\x1a\n"
    w_ihdr, h_ihdr = struct.unpack(">II", raw_png[16:24])
    assert (w_ihdr, h_ihdr) == (3840, 2160)

    pdf_out = tmp_path / "plate_output4.pdf"
    export_gem_metafile_pdf(gem_p, pdf_out, dark_bg=False)
    assert pdf_out.read_bytes()[:5] == b"%PDF-"

    # Real 1990 disk artifacts (if present on host)
    real_gem = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/floppy_vault/CLIPART/clipart/maps/usa1.gem")
    if real_gem.is_file():
        d_real = parse_gem_metafile(real_gem)
        assert len(d_real.records) > 10
        assert validate_gem_metafile_appendix_f(d_real)["appendix_f_clean"] is True

    real_ptp = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/floppy_vault/pt2_dos_drive/PT/SAMPLES/sample01.ptp/sample01.ptp")
    if real_ptp.is_file():
        ptp_info = parse_ptp_manifest(real_ptp)
        assert ptp_info["visual_count"] >= 5


def test_phase2_unified_deck_from_live_session_and_fleet_with_vdi_slide(tmp_path: Path) -> None:
    assert "vdi_metafile" in VALID_SLIDE_KINDS
    spine = GemUnifiedSpine(spine_dir=tmp_path / "deck_spine")
    fleet = probe_four_os_fleet(probe_network=False)
    gem_p = tmp_path / "vector_plate.gem"
    gem_p.write_bytes(build_synthetic_test_gem_metafile())

    deck = build_deck_from_live_session_and_fleet(
        [], None, spine=spine, fleet=fleet, gem_paths=[gem_p], session_id="unify-test",
    )
    assert any(s.kind == "vdi_metafile" for s in deck.slides)
    assert any(s.name == "FLEET01" for s in deck.slides)

    pdf_out = tmp_path / "unified_brief.pdf"
    zip_out = tmp_path / "unified_brief.zip"
    res = export_deck_pdf(pdf_out, deck, [], None)
    assert res["pages"] == len(deck.slides)
    assert pdf_out.read_bytes()[:5] == b"%PDF-"
    arc = save_deck_archive(zip_out, deck, [], None)
    assert Path(arc["archive_path"]).is_file()
    assert len(str(arc["archive_sha384"])) == 96
    spine.publish(CHAN_PRESENTATION_TEAM, OP_VDI_IMPORT, "Verified unified VDI deck", data={"pages": res["pages"]})
    assert spine.verify_wal_chain()["ok"] is True


def test_gtk_presentation_team_vdi_suite_view() -> None:
    if not os.environ.get("DISPLAY"):
        pytest.skip("No DISPLAY available for GTK3 test")
    from caustic.gem_live_telemetry_view import GemPresentationTeamView

    opened: list[str] = []
    view = GemPresentationTeamView(on_open_studio=opened.append)
    assert view.widget is not None
