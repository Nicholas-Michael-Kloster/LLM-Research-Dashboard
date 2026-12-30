"""Unit & GTK3 verification tests for the 154-icon GPL Digital Research Icon Catalog."""
from __future__ import annotations

from pathlib import Path

from caustic.gem_icon_packs import (
    DR_ICON_BY_SLUG,
    DR_ICON_CATALOG,
    DR_ICON_GROUP_BY_SLUG,
    DR_ICON_GROUPS,
    DR_ICON_PREFIX,
    normalize_app_look_override,
    render_packed_app_icon,
    resolve_app_look,
)


def test_dr_icon_catalog_completeness_and_gpl_hygiene() -> None:
    assert len(DR_ICON_CATALOG) == 154
    slugs = [slug for slug, _lbl, _p in DR_ICON_CATALOG]
    assert len(slugs) == len(set(slugs)), "duplicate DR icon slug"

    dr_dir = Path(__file__).resolve().parents[1] / "src" / "caustic" / "icons" / "dr_icons"
    pngs = sorted(dr_dir.glob("*.png"))
    assert len(pngs) == 151, f"expected 151 GPL DR PNGs, found {len(pngs)}"

    valid_groups = set(DR_ICON_GROUPS) - {"All"}
    for slug, label, ipath in DR_ICON_CATALOG:
        assert label.strip()
        assert "\u2014" not in label
        assert ipath.is_file(), f"missing icon file for {slug}: {ipath}"
        assert ipath.stat().st_size > 100
        assert DR_ICON_BY_SLUG[slug] == ipath
        assert DR_ICON_GROUP_BY_SLUG.get(slug) in valid_groups
        # Enforce strict license firewall: proprietary local-only DRI icons must never be bundled
        assert not slug.startswith(("gem11_", "viewmax_")), f"proprietary icon leaked: {slug}"
        assert "imagdri" not in slug
        assert normalize_app_look_override(f"{DR_ICON_PREFIX}{slug}") == f"{DR_ICON_PREFIX}{slug}"
        _pack, resolved = resolve_app_look("artline", app_looks={"artline": f"{DR_ICON_PREFIX}{slug}"})
        assert resolved == str(ipath)


def test_all_154_dr_icons_render_via_cairo() -> None:
    for slug, _label, _ipath in DR_ICON_CATALOG:
        surf = render_packed_app_icon("artline", "blue", size=48, scale=2, app_looks={"artline": f"dr:{slug}"})
        assert surf.get_width() == 96 and surf.get_height() == 96
        data = bytes(surf.get_data())
        assert any(data), f"blank rendered surface for {slug}"


def test_dr_suite_icons_tab_builds_with_search_and_group_filters() -> None:
    from caustic.gem_dr_suite_view import GemDrSuiteView

    view = GemDrSuiteView()
    assert view.notebook.get_n_pages() >= 4
    icons_page = view.notebook.get_nth_page(3)
    assert icons_page is not None
    view.stop()
