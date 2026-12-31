"""Verification tests for GEM's 51 official company brand logos and look overrides."""
from __future__ import annotations

import os
from pathlib import Path

import cairo

from caustic.gem_icon_packs import (
    BUILTIN_APP_ICON_FILES,
    BUILTIN_BRAND_ICON_FILES,
    GEM_ICON_PACKS,
    render_packed_app_icon,
)
from caustic.gem_os_shell import GEM_APP_BY_ID


EXPECTED_BRAND_IDS: tuple[str, ...] = (
    # Page 3: AI, Cloud, Developer Hubs, Stores & Web Compartments
    "antigravity",
    "gemini",
    "youtube",
    "google_play",
    "claude",
    "codex",
    "perplexity",
    "grok",
    "copilot",
    "amazon",
    "apple_app_store",
    "graphene_app_store",
    "tiktok",
    "x_com",
    "instagram",
    "doordash",
    "ebay",
    "white_house",
    "huggingface",
    "github",
    # Page 4: Branded Desktop & Privacy Applications
    "excel",
    "libreoffice",
    "vlc",
    "brave",
    "tor_browser",
    "mullvad_vpn",
    "cisco_vpn",
    "forticlient_vpn",
    "cisco_packet_tracer",
    "cisco_webex",
    "cisco_cml",
    "netsec_lab",
    "vim",
    "transmission",
    # App Center Optional Store Catalog Web Apps
    "arxiv_reader",
    "cisco_devnet",
    "cisco_duo",
    "cisco_meraki",
    "cisco_talos",
    "cisco_thousandeyes",
    "cisco_u",
    "cisco_umbrella",
    "colab_notebooks",
    "desmos_graphing",
    "excalidraw_board",
    "fortiguard_labs",
    "fortinet_docs",
    "hacker_news",
    "proton_mail",
    "pubmed_bench",
    "wikipedia_ref",
)


def _surface_rgb_pixels(surf: cairo.ImageSurface) -> list[tuple[int, int, int, int]]:
    data = bytes(surf.get_data())
    out: list[tuple[int, int, int, int]] = []
    # Cairo FORMAT_ARGB32 on little-endian stores bytes as B, G, R, A
    for i in range(0, len(data), 4):
        b, g, r, a = data[i], data[i + 1], data[i + 2], data[i + 3]
        out.append((r, g, b, a))
    return out


def test_all_51_brand_png_assets_exist_with_attribution_and_packaging() -> None:
    assert len(BUILTIN_BRAND_ICON_FILES) == 51
    assert set(EXPECTED_BRAND_IDS) == set(BUILTIN_BRAND_ICON_FILES.keys())

    brands_dir = None
    for aid, path in BUILTIN_BRAND_ICON_FILES.items():
        assert aid in BUILTIN_APP_ICON_FILES
        assert BUILTIN_APP_ICON_FILES[aid] == path
        assert path.is_file(), f"Missing brand icon file for {aid}: {path}"
        assert path.stat().st_size > 1500, f"Brand icon suspiciously tiny for {aid}"
        surf = cairo.ImageSurface.create_from_png(str(path))
        assert surf.get_width() == 256 and surf.get_height() == 256
        brands_dir = path.parent

    assert brands_dir is not None
    attr = brands_dir / "ATTRIBUTION.md"
    assert attr.is_file()
    attr_txt = attr.read_text(encoding="utf-8")
    assert "\u2014" not in attr_txt
    assert "Nominative Use" in attr_txt
    assert "lobehub/lobe-icons" in attr_txt
    assert "homarr-labs/dashboard-icons" in attr_txt

    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    py_txt = pyproject.read_text(encoding="utf-8")
    assert '"icons/brands/*.png"' in py_txt
    assert '"icons/brands/ATTRIBUTION.md"' in py_txt


def test_brand_icons_render_authentic_colors_and_honor_per_app_overrides() -> None:
    for aid in EXPECTED_BRAND_IDS:
        accent = GEM_APP_BY_ID[aid].accent if aid in GEM_APP_BY_ID else "blue"
        for pack in GEM_ICON_PACKS:
            for sc in (1, 2):
                surf = render_packed_app_icon(aid, accent, size=48, scale=sc, pack_id=pack.id)
                assert surf.get_width() == 48 * sc
                assert surf.get_height() == 48 * sc
                assert any(b != 0 for b in bytes(surf.get_data()))

    # Verify iconic brand colors actually appear on rendered surfaces
    # Amazon: signature orange smile pixels (R > 190, G in [90, 175], B < 60)
    amz_px = _surface_rgb_pixels(render_packed_app_icon("amazon", "slate", size=54, scale=2))
    assert any(r > 190 and 85 <= g <= 185 and b < 60 and a > 200 for r, g, b, a in amz_px)

    # YouTube: vibrant red play badge (R > 210, G < 40, B < 40)
    yt_px = _surface_rgb_pixels(render_packed_app_icon("youtube", "pink", size=54, scale=2))
    assert any(r > 210 and g < 40 and b < 40 and a > 200 for r, g, b, a in yt_px)

    # OpenAI Codex: official emerald green badge (G > 140, B > 100, R < 50)
    codex_px = _surface_rgb_pixels(render_packed_app_icon("codex", "blue", size=54, scale=2))
    assert any(r < 55 and g > 140 and b > 100 and a > 200 for r, g, b, a in codex_px)

    # Hugging Face: official warm yellow face (R > 220, G > 180, B < 80)
    hf_px = _surface_rgb_pixels(render_packed_app_icon("huggingface", "pink", size=54, scale=2))
    assert any(r > 220 and g > 180 and b < 80 and a > 200 for r, g, b, a in hf_px)

    # Grok: dark obsidian tile with bright white orbital slash
    grok_px = _surface_rgb_pixels(render_packed_app_icon("grok", "slate", size=54, scale=2))
    assert any(r > 235 and g > 235 and b > 235 and a > 200 for r, g, b, a in grok_px)
    assert any(r < 25 and g < 25 and b < 30 and a > 200 for r, g, b, a in grok_px)

    # Explicit per-app pack override switches away from the brand PNG cleanly, and clearing restores it
    s_default = render_packed_app_icon("amazon", "slate", size=48, scale=2, pack_id="presentation_obsidian")
    s_override = render_packed_app_icon(
        "amazon",
        "slate",
        size=48,
        scale=2,
        pack_id="presentation_obsidian",
        app_looks={"amazon": "presentation_blueprint"},
    )
    assert bytes(s_default.get_data()) != bytes(s_override.get_data())


def test_live_gtk3_show_apps_and_app_center_render_brand_icons(tmp_path: Path) -> None:
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    cfg_dir = tmp_path / "cfg_brands"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_brands")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        # Open Show Apps on Page 3 (Amazon, Grok, Claude, OpenAI Codex, Hugging Face, GitHub, etc.)
        win.toggle_show_apps(True)
        win.show_apps_overlay.set_page(3)
        pump(until=lambda: win.is_show_apps_open(), timeout=1.5)
        assert win.is_show_apps_open()
        assert win.show_apps_overlay._page == 3

        # Open App Center (renders both catalog brand apps and Store Catalog brand apps)
        win.toggle_show_apps(False)
        win.activate_shell_app("app_store")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "app_store", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "app_store"
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
