"""End-to-End Verification Suite for Presentation Team Tracks A, B, and C.

Verifies:
  - Track A: 8-slide Flagship Pitch Suite (1920x1080 PNGs, Vector Slides PDF,
    4-Up Handout PDF, Markdown Notes, authentic 1990 .PTP/.PTS binary pack,
    immutable SHA-384 ZIP archive, and zero-lineage / zero-em-dash public copy).
  - Track B: Live 1-Click GEM Projector -> Presentation Team Deck Bridge
    (export_live_studio_slide_to_deck + loopback RPC POST /projector/export_deck).
  - Track C: Auto-Looping Fullscreen Kiosk Lab Showcase queue (.lis.json) +
    headless Kiosk frame rendering + CLI `pt2-suite` smoke check.
"""
from __future__ import annotations

import json
from pathlib import Path
import urllib.request
import zipfile

from caustic.cli import main as cli_main
from caustic.events import CausticSession
from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest
from caustic.gem_pt2_suite import (
    audit_public_pitch_cleanliness,
    build_kiosk_lab_showcase,
    build_nuclide_pitch_slides,
    export_flagship_pitch_suite,
    export_live_studio_slide_to_deck,
    render_kiosk_frame_surface,
)
from caustic.gem_tracking import GemTrackingEngine, TrackingControlServer


def test_track_a_flagship_pitch_suite_all_artifacts_and_lineage_firewall(tmp_path: Path) -> None:
    slides = build_nuclide_pitch_slides()
    assert len(slides) == 8
    chk = audit_public_pitch_cleanliness(slides)
    assert chk["clean"] is True, f"Cleanliness failure: {chk['findings']}"

    res = export_flagship_pitch_suite(tmp_path / "pitch_out", slides=slides)
    assert res["ok"] is True
    assert res["slide_count"] == 8
    assert len(res["slides_png"]) == 8
    for p in res["slides_png"]:
        pp = Path(p)
        assert pp.is_file() and pp.stat().st_size > 15_000

    # Verify Vector PDFs + Speaker Notes
    slides_pdf = Path(res["slides_pdf"])
    handout_pdf = Path(res["handout_4up_pdf"])
    notes_md = Path(res["speaker_notes_md"])
    assert slides_pdf.read_bytes().startswith(b"%PDF-")
    assert handout_pdf.read_bytes().startswith(b"%PDF-")
    notes_txt = notes_md.read_text(encoding="utf-8")
    assert "GEM" in notes_txt
    assert "Nuclide Research" not in notes_txt
    assert "\u2014" not in notes_txt

    # Verify Authentic 1990 PT 2.0 .PTP TLV manifest round-trip
    ptp_path = Path(res["pt2_binary"]["ptp_path"])
    assert ptp_path.is_file()
    parsed_ptp = parse_pt2_ptp_manifest(ptp_path.read_bytes())
    assert parsed_ptp["declared_slide_count"] == 8
    assert parsed_ptp["trailing_bytes"] == 0

    # Verify Immutable SHA-384 ZIP archive & job_manifest.json
    arc = Path(res["archive_zip"])
    assert arc.is_file()
    with zipfile.ZipFile(arc, "r") as zf:
        names = set(zf.namelist())
        assert "job_manifest.json" in names
        assert "Nuclide_GEM_Pitch_Deck.pdf" in names
        assert "Nuclide_GEM_Pitch_4Up_Handout.pdf" in names
        assert "slides_png/VISUAL01.png" in names
        assert "pt2_binary/NUCLDECK/NUCLIDE.PTP" in names
        jm = json.loads(zf.read("job_manifest.json").decode("utf-8"))
        assert jm["constitutional"]["advisory_only"] is True
        assert jm["slide_count"] == 8


def test_track_b_live_projector_to_deck_bridge_and_rpc(tmp_path: Path) -> None:
    sess = CausticSession(session_dir=tmp_path / "sess_b")
    eng = GemTrackingEngine(session=sess, tau=0.12)
    eng.process_wave(
        subject="Bell P-59 Airacomet",
        url="https://en.wikipedia.org/wiki/Bell_P-59_Airacomet",
        raw_body="<html><body><h1>Bell P-59 Airacomet</h1><p>First flight 1 October 1942, top speed 413 mph.</p></body></html>",
        source="antenna-1",
        respect_intercept=False,
    )
    eng.project_wave_three_stream(use_live_llm=False)

    # Direct Python bridge across two different Studio instruments -> appends to live_projector_deck.gemdeck.json
    r1 = export_live_studio_slide_to_deck(engine=eng, active_app="projector", out_dir=tmp_path / "deck_b")
    assert r1["ok"] is True and r1["slide_index"] == 1
    assert Path(r1["png_path"]).is_file()
    assert Path(r1["ptp_path"]).is_file()
    assert Path(r1["pts_path"]).is_file()
    assert len(r1["receipt_sha384"]) == 96

    # Loopback RPC POST /projector/export_deck appends slide #2
    tok = "test-pt2-bridge-tok"
    srv = TrackingControlServer(eng, host="127.0.0.1", port=0, token=tok, write_descriptor=False)
    base = srv.start()
    try:
        req = urllib.request.Request(
            f"{base}/projector/export_deck",
            data=json.dumps({"app": "ocean", "out_dir": str(tmp_path / "deck_b")}).encode("utf-8"),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            r2 = json.loads(resp.read().decode("utf-8"))
        assert r2["ok"] is True
        assert r2["slide_index"] == 2
        deck_doc = json.loads(Path(r2["deck_json"]).read_text(encoding="utf-8"))
        assert len(deck_doc["slides"]) == 2
    finally:
        srv.stop()


def test_track_c_kiosk_lab_showcase_queue_frame_and_cli(tmp_path: Path, capsys) -> None:
    k_res = build_kiosk_lab_showcase(tmp_path / "kiosk_out", pause_sec=5, repeat=True)
    assert k_res["ok"] is True
    assert k_res["slide_count"] == 8
    assert k_res["screen_pause_sec"] == 5
    assert k_res["screen_repeat"] is True
    q_path = Path(k_res["kiosk_queue_path"])
    assert q_path.is_file()
    q_doc = json.loads(q_path.read_text(encoding="utf-8"))
    assert q_doc["screen_advance"] == "time"

    # Headless Kiosk frame surface renders cleanly at 1280x720 with progress bar
    frame = render_kiosk_frame_surface(q_doc["slides"][0]["path"], width=1280, height=720, progress_frac=0.65)
    assert frame.get_width() == 1280 and frame.get_height() == 720

    # CLI `pt2-suite pitch --json` executes cleanly
    rc = cli_main(["pt2-suite", "pitch", "--out", str(tmp_path / "cli_pitch"), "--json"])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["ok"] is True and cli_out["slide_count"] == 8
