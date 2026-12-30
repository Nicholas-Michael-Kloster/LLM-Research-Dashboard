"""Unit tests for GEM O'Reilly Dojo (Zero-CDP Folio, xterm.js PTY bridge, icon, and portal)."""
from __future__ import annotations

from pathlib import Path
import pytest

from caustic.desktop_install import OREILLY_APP_ID, install_desktop_integration, oreilly_desktop_entry_text
from caustic.gem_browser import GEM_OREILLY_URI, normalize_browser_input
from caustic.gem_browser_control import build_js_type
from caustic.gem_oreilly import (
    CERT_PRESETS,
    GemOReillyClient,
    SANDBOX_PRESETS,
    build_gem_oreilly_html,
    build_gem_oreilly_icon_svg,
    extract_chapter_text,
    parse_isbn_from_target,
    parse_ncx_spine,
    parse_opf_spine,
    render_gem_oreilly_icon_png_bytes,
    validate_private_out_dir,
)


def test_gem_oreilly_uri_normalization() -> None:
    assert GEM_OREILLY_URI == "gem://oreilly"
    assert normalize_browser_input("gem://oreilly") == "gem://oreilly"


def test_validate_private_out_dir_blocks_public_repos(tmp_path: Path) -> None:
    ok_dir = validate_private_out_dir(tmp_path / "oreilly_scratch")
    assert ok_dir == (tmp_path / "oreilly_scratch").resolve()
    with pytest.raises(ValueError, match="Refusing to write O'Reilly capture"):
        validate_private_out_dir("/home/cowboy/research/LLM-Research-Dashboard/books")


def test_parse_isbn_from_target() -> None:
    assert parse_isbn_from_target("9781098146955") == "9781098146955"
    assert (
        parse_isbn_from_target("https://learning.oreilly.com/library/view/laws-of-ux/9781098146955/ch01.xhtml")
        == "9781098146955"
    )
    assert (
        parse_isbn_from_target("https://learning.oreilly.com/interactive-lab/kali-linux-sandbox/9781098152192/")
        == "9781098152192"
    )
    assert parse_isbn_from_target("Designing Data-Intensive Applications") is None


def test_parse_opf_and_ncx_spines() -> None:
    opf_xml = """<?xml version="1.0" encoding="utf-8"?>
    <package xmlns="http://www.idpf.org/2007/opf" version="3.0">
      <manifest>
        <item id="c1" href="ch01.xhtml" media-type="application/xhtml+xml"/>
        <item id="img1" href="fig1.png" media-type="image/png"/>
        <item id="c2" href="text/ch02.html" media-type="text/html"/>
      </manifest>
      <spine>
        <itemref idref="c1"/>
        <itemref idref="img1"/>
        <itemref idref="c2"/>
      </spine>
    </package>"""
    spine = parse_opf_spine(opf_xml, "https://learning.oreilly.com/library/view/-/9780000000001/")
    assert [s["stem"] for s in spine] == ["ch01", "ch02"]
    assert spine[1]["href"] == "text/ch02.html"

    ncx_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
      <navMap>
        <navPoint id="n1"><content src="part1.html#top"/></navPoint>
        <navPoint id="n2"><content src="part1.html#sec2"/></navPoint>
        <navPoint id="n3"><content src="part2.xhtml"/></navPoint>
      </navMap>
    </ncx>"""
    ncx_spine = parse_ncx_spine(ncx_xml)
    assert [s["stem"] for s in ncx_spine] == ["part1", "part2"]


def test_extract_and_read_book(tmp_path: Path) -> None:
    ch0 = tmp_path / "000_cover.html"
    ch1 = tmp_path / "001_kernel_boot.html"
    ch0.write_text("<html><body><h1>Cover</h1></body></html>", encoding="utf-8")
    ch1.write_text(
        "<html><head><style>.x{}</style><script>bad()</script></head>"
        "<body><h1>Chapter 1: UEFI Bare-Metal Boot</h1><p>The kernel initializes DRM/KMS directly.</p></body></html>",
        encoding="utf-8",
    )
    extracted = extract_chapter_text(ch1)
    assert "# Chapter 1: UEFI Bare-Metal Boot" in extracted
    assert "bad()" not in extracted

    listed = GemOReillyClient.read_book(tmp_path, list_only=True)
    assert listed["ok"] is True
    assert listed["chapter_count"] == 2

    grepped = GemOReillyClient.read_book(tmp_path, grep="DRM/KMS")
    assert grepped["match_count"] == 1

    chap = GemOReillyClient.read_book(tmp_path, chapter="1")
    assert "DRM/KMS directly" in chap["text"]


def test_build_js_type_includes_xterm_clipboard_paste_and_password_guard() -> None:
    js = build_js_type("uname -a", selector="textarea.xterm-helper-textarea", clear=False, submit=True)
    assert "xterm-helper-textarea" in js
    assert "ClipboardEvent('paste'" in js
    assert "ABSTAIN_HUMAN_REQUIRED" in js


def test_portal_html_and_icon_hygiene(tmp_path: Path) -> None:
    from caustic.gem_oreilly import OREILLY_SIGNUP_URL

    html = build_gem_oreilly_html("session-test")
    assert "GEM O'Reilly Dojo" in html
    assert OREILLY_SIGNUP_URL in html
    assert "Sign Up for O'Reilly" in html
    assert "Nuclide Research" not in html
    assert "\u2014" not in html
    for slug in ("kali", "kubernetes", "pytorch"):
        assert SANDBOX_PRESETS[slug]["url"] in html
    for cslug in ("security+", "cissp", "agentic-coding"):
        assert CERT_PRESETS[cslug]["practice_url"] in html

    svg = build_gem_oreilly_icon_svg()
    assert "#2563EB" in svg and "#EC4899" in svg
    png = render_gem_oreilly_icon_png_bytes(64)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"

    entry = oreilly_desktop_entry_text("/usr/local/bin/gem-dashboard oreilly-window")
    assert f"Icon={OREILLY_APP_ID}" in entry
    assert "Name=GEM O'Reilly" in entry

    installed = install_desktop_integration(data_home=tmp_path)
    assert Path(installed["oreilly"]["desktop_file"]).is_file()
    assert len(installed["oreilly"]["png_icons"]) == 6


def test_gem_oreilly_app_compartment_helpers_and_icon_registration(tmp_path: Path) -> None:
    from caustic.gem_icon_packs import BUILTIN_APP_ICON_FILES, GEM_ICON_PACKS, render_packed_app_icon
    from caustic.gem_oreilly_app_view import (
        GEM_OREILLY_APP_CONTRACT,
        OREILLY_APP_CSS,
        is_oreilly_allowed_url,
        launch_standalone_oreilly,
        list_local_folio_books,
        oreilly_compartment_status,
        slugify_folio_dir_name,
        unique_sandbox_presets,
    )
    from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
    from caustic.spatial_layout import AI_AND_WEB_APP_IDS, ALL_GEM_PAGE_IDS, APP_ROLE_CUES

    # 1. Theme-neutral CSS & zero em-dash contract
    assert "background-color" not in OREILLY_APP_CSS.lower()
    assert "\u2014" not in OREILLY_APP_CSS

    # 2. Shell catalog, search, role cue, and page registration
    spec = GEM_APP_BY_ID["oreilly_learn"]
    assert spec.label == "GEM O'Reilly"
    assert spec.supports_popout is True
    assert "oreilly_learn" in AI_AND_WEB_APP_IDS
    assert "oreilly_learn" in ALL_GEM_PAGE_IDS
    assert APP_ROLE_CUES["oreilly_learn"] == "AI Courses & Verify"

    hits = filter_app_catalog("GEM O'Reilly")
    assert hits and hits[0].id == "oreilly_learn"
    hits2 = filter_app_catalog("dojo")
    assert any(h.id == "oreilly_learn" for h in hits2)

    # 3. Official exact icon registered in BUILTIN_APP_ICON_FILES and renders cleanly across all packs
    icon_file = BUILTIN_APP_ICON_FILES["oreilly_learn"]
    assert icon_file.is_file()
    assert icon_file.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon("oreilly_learn", "pink", size=48, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 48 * sc and surf.get_height() == 48 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))

    # 4. URL allowlist & private scratch Folio discovery
    assert is_oreilly_allowed_url("gem://oreilly") is True
    assert is_oreilly_allowed_url("https://www.oreilly.com/online-learning/") is True
    assert is_oreilly_allowed_url("https://learning.oreilly.com/home2/") is True
    assert is_oreilly_allowed_url("https://www.pearsontestprep.com/exam") is True
    assert is_oreilly_allowed_url("https://evil.example.com/phish") is False
    assert is_oreilly_allowed_url("javascript:alert(1)") is False
    assert is_oreilly_allowed_url("file:///etc/passwd") is False

    assert slugify_folio_dir_name("Designing Data-Intensive Applications!") == "designing_data_intensive_applications"
    assert len(unique_sandbox_presets()) == 5

    # Local Folio book scanner discovers valid scratch books and skips public repos
    lib_root = tmp_path / "folio_lib"
    bdir = lib_root / "ddia"
    bdir.mkdir(parents=True)
    (bdir / "manifest.json").write_text(
        '{"title": "Designing Data-Intensive Applications", "isbn": "9781491903063", "authors": ["Martin Kleppmann"]}',
        encoding="utf-8",
    )
    (bdir / "001_ch1.html").write_text(
        "<html><body><h1>Chapter 1: Reliable Systems</h1><p>Replication and consensus fundamentals.</p></body></html>",
        encoding="utf-8",
    )
    books = list_local_folio_books(library_dir=lib_root)
    assert len(books) == 1
    assert books[0]["title"] == "Designing Data-Intensive Applications"
    assert books[0]["chapter_count"] == 1
    assert list_local_folio_books(library_dir=Path("/home/cowboy/research")) == []

    # 5. Status metadata & strict pytest subprocess guard
    st = oreilly_compartment_status(library_dir=lib_root)
    assert st["contract"] == GEM_OREILLY_APP_CONTRACT
    assert st["local_folio_books"] == 1
    assert st["constitutional"]["advisory_only"] is True
    assert st["constitutional"]["clinical_action_authorized"] is False

    ok, msg = launch_standalone_oreilly()
    assert ok is False
    assert "test runner" in msg.lower()


def test_oreilly_ai_verification_ledger_sealing_and_tamper_detection(tmp_path: Path) -> None:
    import json
    import stat

    from caustic.gem_oreilly_app_view import AI_VERIFICATION_MISSIONS, OReillyVerificationLedger

    assert len(AI_VERIFICATION_MISSIONS) >= 4
    for m in AI_VERIFICATION_MISSIONS:
        assert m["id"] and m["title"] and m["command"]
        assert "\u2014" not in m["summary"]

    # Refuses public repo paths
    with pytest.raises(ValueError, match="Refusing to write O'Reilly capture"):
        OReillyVerificationLedger("/home/cowboy/research/LLM-Research-Dashboard/ledger.json")

    lpath = tmp_path / "folio_verify" / "verification_ledger.json"
    ledger = OReillyVerificationLedger(lpath)
    assert ledger.summary()["verification_level"] == "Ready to Onboard"
    assert ledger.verify_integrity()["ok"] is True

    ledger.record_book_study(title="Designing Data-Intensive Applications", isbn="9781491903063", chapters=12, out_dir=str(tmp_path / "ddia"))
    assert ledger.summary()["verification_level"] == "Course & Lab Active"
    assert stat.S_IMODE(lpath.stat().st_mode) == 0o600

    ledger.record_sandbox_run(sandbox="kali", command="uname -a && id", output_preview="Linux kali 6.8")
    ledger.record_exam_result(cert_slug="security+", question_id="SY0-701-01", selected_index=2, verified_correct=True, a_tau=1, phi_4=0.94)
    assert ledger.summary()["verification_level"] == "Practice Exam Verified"

    ledger.record_exam_result(cert_slug="security+", question_id="SY0-701-02", selected_index=1, verified_correct=True, a_tau=1, phi_4=0.91)
    ledger.record_exam_result(cert_slug="security+", question_id="SY0-701-03", selected_index=3, verified_correct=True, a_tau=1, phi_4=0.89)
    ledger.record_exam_result(cert_slug="security+", question_id="SY0-701-04", selected_index=4, verified_correct=False, a_tau=2, phi_4=0.61)

    s = ledger.summary()
    assert s["books_studied"] == 1
    assert s["sandbox_runs"] == 1
    assert s["exam_questions_answered"] == 4
    assert s["exam_questions_verified_correct"] == 3
    assert s["exam_accuracy"] == 0.75
    assert s["verification_level"] == "Course, Lab & Exam Verified"
    assert s["integrity_ok"] is True
    assert ledger.verify_integrity()["ok"] is True

    # Tamper with stored receipt -> SHA-384 verification fails closed
    raw = json.loads(lpath.read_text(encoding="utf-8"))
    raw["entries"][-1]["verified_correct"] = True
    lpath.write_text(json.dumps(raw), encoding="utf-8")
    tampered = OReillyVerificationLedger(lpath)
    assert tampered.verify_integrity()["ok"] is False


def test_gem_oreilly_native_gtk_compartment_in_caustic_window(tmp_path: Path) -> None:
    import os

    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No GUI display available for GTK3 CausticWindow test")

    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from caustic.events import CausticSession
    from caustic.gem_oreilly_app_view import GemOReillyAppView
    from caustic.gtk_app import CausticWindow

    # 1. Direct compartment test: 4 modes + local Folio book reading + keyword grep
    lib_root = tmp_path / "folio_gui"
    bdir = lib_root / "linux_kernel"
    bdir.mkdir(parents=True)
    (bdir / "000_ch1.html").write_text(
        "<html><body><h1>Chapter 1: Scheduler</h1><p>Completely Fair Scheduler and eBPF hooks.</p></body></html>",
        encoding="utf-8",
    )
    view = GemOReillyAppView(session_id="test-sess", library_dir=lib_root)
    for mode in ("dojo", "verify", "folio", "sandboxes", "exams"):
        assert view.set_mode(mode) == mode
    assert view.verify_transcript_seal()["ok"] is True
    mres = view.dispatch_ai_mission("security_plus_kali")
    assert mres["ok"] is True
    opened = view.open_local_book(bdir)
    assert opened["ok"] is True
    grepped = view.grep_selected_book("eBPF")
    assert grepped["ok"] is True and grepped["match_count"] == 1
    view.stop()

    # 2. Full CausticWindow shell integration: activate_shell_app("oreilly_learn"), popout, offload & restore
    from caustic.gtk_app import pump

    sess = CausticSession(session_dir=tmp_path / "sess")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(timeout=0.10)
        win.activate_shell_app("oreilly_learn")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "oreilly_learn"
        assert win.bp_page_title_lbl.get_text() == "GEM O'Reilly"
        assert win._is_panel_loaded("oreilly_learn") is True
        assert win.gem_oreilly_view is not None

        # Popout safely test-guarded
        win.popout_shell_app("oreilly_learn")

        # Offload & restore round-trip works cleanly
        store_file = tmp_path / "offloaded.json"
        assert win.offload_shell_app("oreilly_learn", store_path=store_file) is True
        assert win._is_panel_loaded("oreilly_learn") is False
        assert win.restore_shell_app("oreilly_learn", store_path=store_file) is True
    finally:
        win.destroy()
        pump(timeout=0.05)
