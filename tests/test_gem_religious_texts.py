"""Verification suite for All Religious Texts (GEM App Center optional native app).

Verifies:
  1. Complete 24-corpus world sacred scriptures catalog spanning all 6 global
     historical families (Abrahamic, Dharmic, East Asian, Iranian & Ancient Near
     East, Indigenous & Global Oral, Historical/Nordic/Apocrypha), 69 verified
     public-domain passages, 6 comparative themes, and 15 open-access archives.
  2. Strict hygiene: zero U+2014 em dashes across module & CSS, theme-neutral
     GTK3 CSS (zero `background-color`), and all 7 constitutional invariants.
  3. Deterministic 0-token full-text search across bundled scriptures AND
     SHA-384 fingerprinted user-imported local `.txt`/`.md` scripture files.
  4. Persistent atomic mode-0600 storage (`ReligiousTextsStateStore`: read
     progress, passage bookmarks, study notes, local text imports) surviving
     GEM App Center 3-state Offload and Restore without data loss.
  5. Sealed `store_catalog.json` (epoch >= 6, `Books & Texts` category,
     `default_on_canvas = False`), synced `update_channel.json`, C99 AES+VDI
     Presentation Team spec (`RLGTXTPT`), bespoke Cairo icons across all 5 GEM
     icon packs (1x & 2x HiDPI), standalone CLI, and live GTK3 panel rendering.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

import pytest

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    STORE_CATEGORIES,
    GemAppStoreRegistry,
    verify_catalog_document,
)
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.gem_religious_texts import (
    COMPARATIVE_THEMES,
    OPEN_SCRIPTURE_ARCHIVES,
    PASSAGE_INDEX,
    RELIGIOUS_FAMILIES,
    RELIGIOUS_TEXTS_APP_ID,
    RELIGIOUS_TEXTS_CATALOG,
    RELIGIOUS_TEXTS_CSS,
    RELIGIOUS_TEXT_BY_ID,
    ReligiousTextsStateStore,
    get_comparative_theme,
    get_corpus_summary,
    list_comparative_themes,
    main as religious_texts_cli_main,
    search_religious_texts,
)
from caustic.gem_software_updater import BUNDLED_CHANNEL_MANIFEST_PATH, validate_channel_manifest


def _drain_gtk(rounds: int = 8) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def test_corpus_completeness_hygiene_and_comparative_themes() -> None:
    summary = get_corpus_summary()
    assert summary["ok"] is True
    assert summary["family_count"] == 6
    assert summary["text_count"] == 24
    assert summary["passage_count"] == 69
    assert summary["theme_count"] == 6
    assert summary["archive_count"] == 15
    assert summary["constitutional"]["advisory_only"] is True
    assert summary["constitutional"]["clinical_action_authorized"] is False
    assert summary["constitutional"]["sentience_claimed"] is False

    # Every canonical number 1..24 present and unique
    assert [t.number for t in RELIGIOUS_TEXTS_CATALOG] == list(range(1, 25))
    assert len(RELIGIOUS_TEXT_BY_ID) == 24

    # Major world traditions are all represented
    expected_ids = {
        "tanakh",
        "talmud_pirkei_avot",
        "christian_bible",
        "quran",
        "hadith_nawawi",
        "bahai_writings",
        "vedas",
        "upanishads",
        "bhagavad_gita",
        "pali_canon_dhammapada",
        "mahayana_vajrayana",
        "jain_agamas",
        "guru_granth_sahib",
        "tao_te_ching_zhuangzi",
        "confucian_classics",
        "shinto_kojiki_nihongi",
        "avesta_gathas",
        "egyptian_mesopotamian",
        "indigenous_african_oral",
        "norse_greco_apocrypha",
    }
    assert expected_ids.issubset(set(RELIGIOUS_TEXT_BY_ID.keys()))

    # Hygiene: zero U+2014 em dashes across entire module; theme-neutral GTK3 CSS (zero background-color)
    src_path = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_religious_texts.py"
    assert "\u2014" not in src_path.read_text(encoding="utf-8")
    assert "background-color" not in RELIGIOUS_TEXTS_CSS.lower()

    # Every archive URL is HTTPS and every text entry has passages and metadata
    for arch in OPEN_SCRIPTURE_ARCHIVES:
        assert arch.url.startswith("https://")
    for entry in RELIGIOUS_TEXTS_CATALOG:
        assert entry.archive_url.startswith("https://")
        assert len(entry.passages) >= 2
        assert len(entry.canonical_divisions) >= 2
        assert len(entry.original_languages) >= 1

    # Every comparative theme resolves 100% of its passage references across multiple traditions
    assert len(list_comparative_themes()) == 6
    for th in COMPARATIVE_THEMES:
        resolved = get_comparative_theme(th.theme_id)
        assert resolved["ok"] is True
        assert resolved["entry_count"] == len(th.passage_refs) >= 8
        traditions = {row["tradition"] for row in resolved["entries"]}
        assert len(traditions) >= 7
        for ref in th.passage_refs:
            assert ref in PASSAGE_INDEX

    bad_theme = get_comparative_theme("nonexistent_theme")
    assert bad_theme["ok"] is False


def test_offline_search_and_persistent_local_import_store(tmp_path: Path) -> None:
    # 1. Cross-tradition bundled search
    res_water = search_religious_texts("water")
    assert res_water["ok"] is True and res_water["hit_count"] >= 2
    assert any(h["text_id"] == "tao_te_ching_zhuangzi" for h in res_water["hits"])

    res_reciprocity = search_religious_texts("reciprocity")
    assert res_reciprocity["ok"] is True and res_reciprocity["hit_count"] >= 2
    assert any(h["text_id"] == "confucian_classics" for h in res_reciprocity["hits"])

    res_dharmic = search_religious_texts("ahimsa", family="dharmic")
    assert res_dharmic["ok"] is True and res_dharmic["hit_count"] >= 1
    assert all(h["family"] == "dharmic" for h in res_dharmic["hits"])

    # 2. Persistent state store (mode 0600, bookmarks, study notes, read progress, local .txt import)
    store = ReligiousTextsStateStore(data_dir=tmp_path / "rtx_data")
    store.mark_text_read("bhagavad_gita", True)
    bm = store.add_bookmark("quran", "quran_49_13")
    assert bm["ok"] is True
    note = store.save_note(
        title="Reciprocity Parallel",
        content="Compare Analects 15.24, Shabbat 31a, Matthew 7:12, and Mahabharata 5.1517.",
        text_id="confucian_classics",
    )
    assert note["ok"] is True
    assert stat.S_IMODE(os.lstat(store.state_path).st_mode) == 0o600

    # Import a local public-domain .txt scripture file & verify SHA-384 + offline search
    sample_txt = tmp_path / "psalms_excerpt.txt"
    sample_txt.write_text(
        "Psalm 19: The heavens declare the glory of God; and the firmament sheweth his handywork.\n"
        "Day unto day uttereth speech, and night unto night sheweth knowledge.\n",
        encoding="utf-8",
    )
    imp = store.import_local_text(sample_txt, title="Psalms Excerpt (KJV)", tradition="Judaism / Christianity")
    assert imp["ok"] is True
    assert len(imp["imported"]["sha384"]) == 96
    assert Path(imp["imported"]["stored_path"]).is_file()
    assert stat.S_IMODE(os.lstat(imp["imported"]["stored_path"]).st_mode) == 0o600

    # Reject non-text extensions cleanly
    bad_file = tmp_path / "binary.bin"
    bad_file.write_bytes(b"\x00\x01\x02")
    assert store.import_local_text(bad_file)["ok"] is False

    # Local imported file appears in unified offline search
    res_local = search_religious_texts("firmament", local_texts=store.load()["imported_texts"])
    assert res_local["ok"] is True
    assert any(h["kind"] == "local_import" and "Psalms Excerpt" in h["book_title"] for h in res_local["hits"])

    # Remove bookmark, note & imported file cleanly
    assert store.remove_bookmark(bm["bookmark"]["id"]) is True
    assert store.delete_note(note["note"]["id"]) is True
    assert store.remove_imported_text(imp["imported"]["id"]) is True
    assert not Path(imp["imported"]["stored_path"]).exists()


def test_app_store_catalog_updater_sync_icons_pt_and_offload_persistence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert "Books & Texts" in STORE_CATEGORIES

    # 1. Sealed store_catalog.json & synced update_channel.json
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    assert ver["epoch"] >= 6
    by_id = {e.app_id: e for e in ver["entries"]}
    assert RELIGIOUS_TEXTS_APP_ID in by_id
    entry = by_id[RELIGIOUS_TEXTS_APP_ID]
    assert entry.title == "All Religious Texts"
    assert entry.category == "Books & Texts"
    assert entry.default_on_canvas is False
    assert entry.accent == "blue"
    assert "quran" in entry.keywords and "bible" in entry.keywords and "vedas" in entry.keywords

    ch = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    ok_ch, errs_ch, _ = validate_channel_manifest(ch)
    assert ok_ch, errs_ch
    assert ch["store_catalog_epoch"] == raw["epoch"]
    assert ch["store_catalog_sha384"] == raw["catalog_sha384"]

    # 2. C99 AES+VDI Presentation Team spec & aliases
    assert RELIGIOUS_TEXTS_APP_ID in PANEL_PT_BY_ID
    assert PANEL_PT_BY_ID[RELIGIOUS_TEXTS_APP_ID].dos_name == "RLGTXTPT"
    for alias in ("religious_texts", "scriptures", "sacred_texts"):
        assert normalize_panel_id(alias) == RELIGIOUS_TEXTS_APP_ID

    # 3. Bespoke Cairo icons render crisply across all 5 GEM icon packs at 1x & 2x HiDPI
    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon(RELIGIOUS_TEXTS_APP_ID, "blue", size=40, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 40 * sc and surf.get_height() == 40 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))

    # 4. 3-State Lifecycle: Available -> Installed (0 Canvas push) -> Save Data -> Offload -> Restore (Data Preserved!)
    reg = GemAppStoreRegistry(store_root=tmp_path / "store")
    assert reg.app_state(RELIGIOUS_TEXTS_APP_ID) == "available"
    inst = reg.install_store_app(RELIGIOUS_TEXTS_APP_ID)
    assert inst["ok"] is True and inst["added_to_canvas"] is False
    assert reg.app_state(RELIGIOUS_TEXTS_APP_ID) == "installed"

    state_store = ReligiousTextsStateStore(data_dir=Path(inst["data_dir"]))
    state_store.mark_text_read("tao_te_ching_zhuangzi", True)
    bm = state_store.add_bookmark("vedas", "rigveda_1_164_46")
    note = state_store.save_note(title="Vedic Pluralism", content="Ekam sat vipra bahudha vadanti.")
    assert bm["ok"] is True and note["ok"] is True

    off = reg.offload_app(RELIGIOUS_TEXTS_APP_ID)
    assert off["ok"] is True and off["user_data_preserved"] is True
    assert reg.app_state(RELIGIOUS_TEXTS_APP_ID) == "offloaded"

    rest = reg.restore_app(RELIGIOUS_TEXTS_APP_ID)
    assert rest["ok"] is True and reg.app_state(RELIGIOUS_TEXTS_APP_ID) == "installed"
    reloaded = state_store.load()
    assert "tao_te_ching_zhuangzi" in reloaded["read_texts"]
    assert any(b["id"] == bm["bookmark"]["id"] for b in reloaded["bookmarks"])
    assert any(n["id"] == note["note"]["id"] for n in reloaded["notes"])

    # 5. Standalone 0-token CLI smoke across subcommands
    assert religious_texts_cli_main(["catalog", "--json"]) == 0
    cat_out = json.loads(capsys.readouterr().out)
    assert cat_out["ok"] is True and len(cat_out["texts"]) == 24

    assert religious_texts_cli_main(["compare", "golden_rule", "--json"]) == 0
    cmp_out = json.loads(capsys.readouterr().out)
    assert cmp_out["ok"] is True and cmp_out["entry_count"] >= 10

    assert religious_texts_cli_main(["search", "compassion", "--json"]) == 0
    s_out = json.loads(capsys.readouterr().out)
    assert s_out["ok"] is True and s_out["hit_count"] >= 3

    assert religious_texts_cli_main(["stats", "--json"]) == 0
    st_out = json.loads(capsys.readouterr().out)
    assert st_out["ok"] is True and st_out["text_count"] == 24


def test_gtk_app_store_books_category_install_and_native_religious_texts_panel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available for GTK integration test.")

    from caustic import gem_app_store_registry as reg_mod
    from caustic import gem_app_store_view as store_mod
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    monkeypatch.setattr(reg_mod, "DEFAULT_STORE_ROOT", tmp_path / "store")
    monkeypatch.setattr(store_mod, "DEFAULT_STORE_ROOT", tmp_path / "store")
    monkeypatch.setattr(store_mod, "OFFLOADED_STORE_PATH", tmp_path / "offloaded_apps.json")
    monkeypatch.setattr("caustic.gtk_app.load_prefs", lambda: {})
    monkeypatch.setattr("caustic.gtk_app.save_prefs", lambda _p: None)
    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")

    sess = CausticSession(session_dir=tmp_path / "sess_rtx")
    win = CausticWindow(sess)
    try:
        win.show_all()
        _drain_gtk(8)

        # Open App Store and inspect 'Books & Texts' category cleanly
        win.activate_shell_app("app_store")
        _drain_gtk(4)
        win.gem_app_store_view.select_section("Books & Texts")
        _drain_gtk(4)

        # Install from App Store -> zero Canvas clutter
        before_canvas = list(win._get_shell_prefs()["shell_canvas_icons"])
        res = win.install_store_app(RELIGIOUS_TEXTS_APP_ID)
        assert res["ok"] is True, res
        assert list(win._get_shell_prefs()["shell_canvas_icons"]) == before_canvas

        # Open -> mounts native GTK3 GemReligiousTextsView inside bp_stack!
        win.activate_shell_app(RELIGIOUS_TEXTS_APP_ID)
        _drain_gtk(6)
        assert win.bp_stack.get_visible_child_name() == RELIGIOUS_TEXTS_APP_ID
        view = win.gem_religious_texts_view
        for tab in ("library", "search", "compare", "archives", "notes"):
            view.select_tab(tab)
            _drain_gtk(2)
        view.select_family("dharmic")
        view.select_text("bhagavad_gita")
        view.select_theme("golden_rule")
        _drain_gtk(2)
        assert view._selected_text_id == "bhagavad_gita"
        assert view._selected_theme_id == "golden_rule"

        # Offload -> frees live GTK panel & hides from Show Apps, preserving data
        assert win.offload_shell_app(RELIGIOUS_TEXTS_APP_ID) is True
        _drain_gtk(4)
        assert RELIGIOUS_TEXTS_APP_ID not in win._lazy_panels
    finally:
        win.destroy()
        _drain_gtk(5)
