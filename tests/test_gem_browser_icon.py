"""Unit tests for the GEM Browser Z2 icon assets and Ubuntu Wayland desktop integration."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from caustic.browser_icon import BROWSER_APP_ID, ICONS_DIR, render_gem_browser_icon_png_bytes
from caustic.cli import build_parser
from caustic.desktop_install import APP_ID, ICON_SIZES, install_desktop_integration


def test_gem_browser_svg_is_valid_zero_ellipse_and_z2_palette() -> None:
    svg_path = ICONS_DIR / "gem-browser-icon.svg"
    assert svg_path.is_file()
    raw = svg_path.read_text(encoding="utf-8")
    assert "<ellipse" not in raw.lower()
    for token in ("#141418", "#2563EB", "#111827", "#EC4899", "#87BCCA", "#FCFDFF"):
        assert token in raw, f"Missing expected Z2 palette token {token}"
    root = ET.fromstring(raw)
    assert root.tag.endswith("svg")
    assert root.attrib.get("viewBox") == "0 0 180 180"


def test_gem_browser_platform_icons_exist_with_valid_headers() -> None:
    png_p = ICONS_DIR / "gem-browser-icon.png"
    ico_p = ICONS_DIR / "gem-browser-icon.ico"
    icns_p = ICONS_DIR / "gem-browser-icon.icns"
    for p in (png_p, ico_p, icns_p):
        assert p.is_file(), f"Missing generated platform icon: {p}"
    assert png_p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert ico_p.read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert icns_p.read_bytes()[:4] == b"icns"
    rendered = render_gem_browser_icon_png_bytes(64)
    assert rendered[:8] == b"\x89PNG\r\n\x1a\n"


def test_install_desktop_integration_installs_gem_and_gem_browser(tmp_path: Path) -> None:
    res = install_desktop_integration(
        data_home=tmp_path,
        exec_cmd="/usr/bin/gem-dashboard gui",
        browser_exec_cmd="/usr/bin/gem-dashboard browser-window",
    )
    assert res["app_id"] == APP_ID
    assert Path(res["desktop_file"]).is_file()

    br = res["browser"]
    assert br["app_id"] == BROWSER_APP_ID
    br_desktop = Path(br["desktop_file"])
    assert br_desktop.is_file()
    txt = br_desktop.read_text(encoding="utf-8")
    assert "Name=GEM Browser" in txt
    assert f"Icon={BROWSER_APP_ID}" in txt
    assert f"StartupWMClass={BROWSER_APP_ID}" in txt
    assert "Exec=/usr/bin/gem-dashboard browser-window" in txt

    assert Path(br["svg_icon"]).is_file()
    assert len(br["png_icons"]) == len(ICON_SIZES)
    for p in br["png_icons"]:
        raw = Path(p).read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"


def test_cli_parses_browser_window_subcommand() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["browser-window", "--url", "https://www.nuclide-research.com/", "--ephemeral", "--no-handoff"]
    )
    assert args.cmd == "browser-window"
    assert args.url == "https://www.nuclide-research.com/"
    assert args.ephemeral is True
    assert args.no_handoff is True
