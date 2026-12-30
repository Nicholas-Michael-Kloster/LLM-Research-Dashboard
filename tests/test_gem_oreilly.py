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
    html = build_gem_oreilly_html("session-test")
    assert "GEM O'Reilly Dojo" in html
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
