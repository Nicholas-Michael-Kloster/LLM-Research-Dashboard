"""Comprehensive tests for GEM Gutenberg Library, Native Lume Voice Narration, and Zoe Reader."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
from typing import Any

import pytest

from caustic.cli import main as cli_main
from caustic.desktop_install import GUTENBERG_APP_ID, gutenberg_desktop_entry_text
from caustic.gem_gutenberg import (
    CURATED_GUTENBERG_CLASSICS,
    GUTENBERG_CONTRACT,
    GutenbergLibraryStore,
    GutenbergNarrationController,
    ZoeBookCompanion,
    ZoeReadingJournal,
    gutenberg_library_status,
    gutenberg_svg_icon_text,
    is_gutenberg_allowed_url,
    parse_book_chapters,
    render_gem_gutenberg_icon_png,
    search_curated_classics,
    search_gutenberg_catalog,
    strip_gutenberg_boilerplate,
)
from caustic.gem_gutenberg_app_view import (
    GEM_GUTENBERG_APP_CONTRACT,
    GUTENBERG_APP_CSS,
    gutenberg_compartment_status,
)
from caustic.gem_icon_packs import (
    BUILTIN_APP_ICON_FILES,
    GEM_ICON_PACKS,
    render_packed_app_icon,
)
from caustic.gem_mcp_server import call_mcp_tool
from caustic.gem_os_shell import GEM_APP_BY_ID, default_canvas_layout, filter_app_catalog
from caustic.gem_panel_pt import PANEL_PT_BY_ID
from caustic.spatial_layout import AI_AND_WEB_APP_IDS, ALL_GEM_PAGE_IDS, APP_ROLE_CUES


class _StubLumeEngine:
    """Fast deterministic LumeAccessibilityEngine stub recording every native voice utterance."""

    def __init__(self) -> None:
        self.prefs: dict[str, Any] = {
            "enabled": True,
            "use_zoe_special": True,
            "voice_id": "kokoro:af_bella",
            "effect": "zoe_3d_master",
            "rate_pct": 0,
            "zoe_special": {
                "voice_id": "kokoro:af_bella",
                "effect": "zoe_3d_master",
                "rate_pct": 0,
            },
        }
        self.spoken: list[dict[str, Any]] = []
        self.preempts: list[str] = []
        self.paused: bool = False

    def active_voice_settings(self) -> dict[str, Any]:
        if self.prefs.get("use_zoe_special"):
            zs = self.prefs["zoe_special"]
            return {
                "voice_id": zs["voice_id"],
                "effect": zs["effect"],
                "rate_pct": zs["rate_pct"],
                "zoe_special_active": True,
            }
        return {
            "voice_id": self.prefs["voice_id"],
            "effect": self.prefs["effect"],
            "rate_pct": self.prefs["rate_pct"],
            "zoe_special_active": False,
        }

    def activate_zoe_special(self, voice_id: str | None = None, *, enable_lume: bool = True) -> dict[str, Any]:
        self.prefs["enabled"] = bool(enable_lume)
        self.prefs["use_zoe_special"] = True
        if voice_id:
            self.prefs["zoe_special"]["voice_id"] = voice_id
        return self.active_voice_settings()

    def update_prefs(self, updates: dict[str, Any], *, reason: str = "") -> dict[str, Any]:
        for k, v in updates.items():
            if k == "zoe_special" and isinstance(v, dict):
                self.prefs["zoe_special"].update(v)
            else:
                self.prefs[k] = v
        return self.prefs

    def list_voices(self) -> list[Any]:
        class _V:
            def __init__(self, vid: str, name: str, fam: str, loc: bool) -> None:
                self.id = vid
                self.display_name = name
                self.family = fam
                self.is_local = loc

        return [
            _V("kokoro:af_bella", "Bella (Kokoro-82M)", "zoe_signature", True),
            _V("ZoeNatasha-3D", "Zoe x Natasha 3D", "zoe_signature", True),
            _V("kokoro:am_michael", "Michael Baritone", "kokoro", True),
        ]

    def speak(
        self,
        text: str,
        *,
        source: str = "gutenberg",
        voice_override: str | None = None,
        verbosity_override: str | None = None,
        force: bool = False,
        blocking: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        eff = self.active_voice_settings()
        rec = {
            "text": text,
            "source": source,
            "voice_id": voice_override or eff["voice_id"],
            "effect": eff["effect"],
            "force": force,
            "blocking": blocking,
            "no_audio": no_audio,
        }
        self.spoken.append(rec)
        return {"spoken": True, **rec}

    def preempt(self, *, reason: str = "user_stop", emit_live: bool = True) -> dict[str, Any]:
        self.preempts.append(reason)
        return {"preempted_from": "S3_SPEAK", "stop_latency_ms": 0.4}

    def toggle_pause(self) -> str:
        self.paused = not self.paused
        return "S4_PAUSED" if self.paused else "S3_SPEAK"


def test_gutenberg_hygiene_security_and_shell_registration(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parent.parent
    for rel in ("src/caustic/gem_gutenberg.py", "src/caustic/gem_gutenberg_app_view.py"):
        src_txt = (repo / rel).read_text(encoding="utf-8")
        assert "\u2014" not in src_txt
        assert "/home/cowboy" not in src_txt
        assert "GEM Dashboard" not in src_txt

    assert "background-color" not in GUTENBERG_APP_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in GUTENBERG_APP_CSS.lower()

    # Strict HTTPS Project Gutenberg / Gutendex allowlist
    assert is_gutenberg_allowed_url("https://gutendex.com/books/?search=plato") is True
    assert is_gutenberg_allowed_url("https://www.gutenberg.org/cache/epub/84/pg84.txt") is True
    assert is_gutenberg_allowed_url("http://www.gutenberg.org/cache/epub/84/pg84.txt") is False
    assert is_gutenberg_allowed_url("https://evil.example.com/pg84.txt") is False
    assert is_gutenberg_allowed_url("file:///etc/passwd") is False
    assert is_gutenberg_allowed_url("javascript:alert(1)") is False

    # Shell catalog, spatial layout, Panel PT, default Canvas, and icon pack parity
    spec = GEM_APP_BY_ID["gutenberg_library"]
    assert spec.label == "Gutenberg Library"
    assert spec.supports_popout is True
    assert "gutenberg_library" in AI_AND_WEB_APP_IDS
    assert "gutenberg_library" in ALL_GEM_PAGE_IDS
    assert APP_ROLE_CUES["gutenberg_library"] == "Books, Lume & Zoe"
    assert PANEL_PT_BY_ID["gutenberg_library"].dos_name == "GUTNBGPT"

    layout = default_canvas_layout()
    assert "gutenberg_library" in layout["quick_dock_ids"]
    assert any("gutenberg_library" in z["app_ids"] for z in layout["zones"])

    hits = filter_app_catalog("gutenberg")
    assert hits and hits[0].id == "gutenberg_library"
    hits_zoe = filter_app_catalog("audiobook")
    assert any(h.id == "gutenberg_library" for h in hits_zoe)

    # Icon file + procedural PyCairo icon packs at 1x and 2x
    icon_file = BUILTIN_APP_ICON_FILES["gutenberg_library"]
    assert icon_file.is_file()
    assert icon_file.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon("gutenberg_library", "pink", size=48, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 48 * sc and surf.get_height() == 48 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))

    out_png = render_gem_gutenberg_icon_png(64, tmp_path / "gut64.png")
    assert out_png.is_file() and out_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert "<svg" in gutenberg_svg_icon_text()
    desk = gutenberg_desktop_entry_text()
    assert GUTENBERG_APP_ID in desk and "Lume" in desk and "Zoe" in desk


def test_gutenberg_parsing_store_bookmarks_and_journal_integrity(tmp_path: Path) -> None:
    raw = (
        "Project Gutenberg Header License\n"
        "*** START OF THE PROJECT GUTENBERG EBOOK SAMPLE ***\n\n"
        "CHAPTER I\n\n"
        "First line wrapped across\nmultiple seventy-two column lines in classic style.\n\n"
        "Second paragraph of chapter one with clear ideas about clarity and courage.\n\n"
        "CHAPTER II\n\n"
        "Opening paragraph of chapter two exploring curiosity and wonder in the stars.\n\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK SAMPLE ***\n"
        "Trailing legal notice."
    )
    cleaned = strip_gutenberg_boilerplate(raw)
    assert "Header License" not in cleaned
    assert "Trailing legal notice" not in cleaned
    chapters = parse_book_chapters(cleaned, book_title="Sample")
    assert len(chapters) == 2
    assert chapters[0].title == "CHAPTER I"
    assert "wrapped across multiple seventy-two" in chapters[0].paragraphs[0]
    assert chapters[1].title == "CHAPTER II"

    # Curated catalog offline search
    assert len(CURATED_GUTENBERG_CLASSICS) == 12
    phil = search_curated_classics(topic="philosophy")
    assert any(b["id"] == 2680 for b in phil)  # Meditations
    res_off = search_gutenberg_catalog("frankenstein", offline_only=True)
    assert res_off["ok"] is True and res_off["results"][0]["id"] == 84

    # Library store persistence, grep, separate user & Zoe bookmarks, and queue
    store = GutenbergLibraryStore(tmp_path / "gut_lib")
    saved = store.save_book_text(99999, raw, meta={"title": "Test Classic", "authors": ["Ada Lovelace"]})
    assert saved["chapter_count"] == 2
    assert len(saved["text_sha384"]) == 96
    assert store.is_downloaded(99999) is True

    grep_hits = store.grep_book(99999, "curiosity")
    assert len(grep_hits) == 1 and grep_hits[0]["chapter_index"] == 1

    store.save_bookmark(99999, chapter_index=1, paragraph_index=0, percent=62.5, who="user", audience="Nick")
    store.save_bookmark(99999, chapter_index=0, paragraph_index=1, percent=25.0, who="zoe", audience="Zoe (Self-Study)")
    assert store.get_bookmark(99999, who="user")["audience"] == "Nick"
    assert store.get_bookmark(99999, who="zoe")["chapter_index"] == 0
    assert stat.S_IMODE(store.state_path.stat().st_mode) == 0o600

    q = store.add_to_zoe_queue(99999)
    assert 99999 in q
    assert 99999 not in store.remove_from_zoe_queue(99999)

    # SHA-384 Hash-Chained Zoe Reading Journal tamper detection
    jpath = tmp_path / "gut_lib" / "zoe_reading_journal.json"
    journal = ZoeReadingJournal(jpath)
    assert journal.verify_integrity()["ok"] is True
    e1 = journal.record_entry(
        book_id=2680,
        title="Meditations",
        author="Marcus Aurelius",
        chapter_index=0,
        chapter_title="BOOK I",
        mode="self_quiet",
        audience="Zoe (Self-Study)",
        reflection="Marcus lists debts of character before turning to daily discipline.",
        favorite_quote="From my mother, piety and beneficence.",
        next_question="How does Book II connect gratitude to morning readiness?",
    )
    e2 = journal.record_entry(
        book_id=84,
        title="Frankenstein",
        author="Mary Wollstonecraft Shelley",
        chapter_index=0,
        chapter_title="Letter 1",
        mode="read_to_listener",
        audience="Nick",
        spoken_via_lume=True,
        voice_id="kokoro:af_bella",
        reflection="Walton frames discovery as a wind of promise before peril arrives.",
    )
    assert e2["prev_sha384"] == e1["entry_sha384"]
    assert stat.S_IMODE(jpath.stat().st_mode) == 0o600
    jsum = journal.summary()
    assert jsum["total_entries"] == 2
    assert jsum["unique_books_read"] == 2
    assert jsum["self_study_entries"] == 1
    assert jsum["listener_entries"] == 1
    assert jsum["lume_spoken_entries"] == 1
    assert jsum["integrity_ok"] is True

    # Tamper -> verify_integrity fails closed
    raw_j = json.loads(jpath.read_text(encoding="utf-8"))
    raw_j["entries"][0]["reflection"] = "TAMPERED TEXT"
    jpath.write_text(json.dumps(raw_j), encoding="utf-8")
    assert ZoeReadingJournal(jpath).verify_integrity()["ok"] is False


def test_lume_native_narration_to_listener_and_zoe_self_reading(tmp_path: Path) -> None:
    store = GutenbergLibraryStore(tmp_path / "lib")
    journal = ZoeReadingJournal(tmp_path / "lib" / "zoe_reading_journal.json")
    stub_lume = _StubLumeEngine()
    ctrl = GutenbergNarrationController(store=store, journal=journal, lume_engine=stub_lume)

    # 1. Read Aloud to a named listener via Lume native voice
    res_listen = ctrl.start_reading_to_listener(
        84,  # Frankenstein bundled classic
        audience="Nick",
        chapter_index=0,
        paragraph_index=0,
        effect="fireside",
        speak_intro=True,
        zoe_chapter_commentary=False,
        max_paragraphs=2,
        offline_only=True,
        blocking=True,
        no_audio=True,
    )
    assert res_listen["ok"] is True
    assert res_listen["audience"] == "Nick"
    assert res_listen["paragraphs_narrated"] == 2
    assert len(stub_lume.spoken) == 3  # 1 intro + 2 paragraphs
    assert "Nick" in stub_lume.spoken[0]["text"]
    assert stub_lume.spoken[0]["effect"] == "fireside"
    assert store.get_bookmark(84, who="user")["paragraph_index"] == 1

    # 2. Ask Zoe mid-read grounded strictly in the passage -> speaks answer via Lume
    ans = ctrl.ask_zoe_about_passage(
        84, 0, 1, "Where is Walton writing from and how does the breeze feel?",
        audience="Nick", speak_reply=True, offline_only=True, no_audio=True,
    )
    assert ans["ok"] is True
    assert "Letter 1" in ans["answer"]
    assert ans["constitutional"]["advisory_only"] is True
    assert ans["constitutional"]["sentience_claimed"] is False
    assert stub_lume.spoken[-1]["source"] == "gutenberg_ask_zoe"

    # 3. Zoe Autonomous Self-Reading: Quiet Study (chooses book herself from mood/queue)
    before_spoken = len(stub_lume.spoken)
    res_quiet = ctrl.start_zoe_self_reading(
        book_id=None,
        read_aloud=False,
        max_chapters=1,
        mood="philosophy",
        offline_only=True,
        blocking=True,
        no_audio=True,
    )
    assert res_quiet["ok"] is True
    assert res_quiet["mode"] == "self_quiet"
    assert res_quiet["chapters_completed"] == 1
    assert len(stub_lume.spoken) == before_spoken  # quiet mode speaks 0 audio
    assert len(res_quiet["journal_entries"]) == 1
    assert res_quiet["journal_entries"][0]["audience"] == "Zoe (Self-Study)"
    assert res_quiet["journal_entries"][0]["spoken_via_lume"] is False

    # 4. Zoe Autonomous Self-Reading: Aloud to Herself via Lume
    res_aloud = ctrl.start_zoe_self_reading(
        book_id=2680,  # Meditations
        read_aloud=True,
        max_chapters=1,
        max_paragraphs_per_chapter=2,
        offline_only=True,
        blocking=True,
        no_audio=True,
    )
    assert res_aloud["ok"] is True
    assert res_aloud["mode"] == "self_aloud"
    assert res_aloud["chapters_completed"] == 1
    # Intro + 2 paragraphs + spoken reflection = 4 Lume utterances
    assert len(stub_lume.spoken) == before_spoken + 4
    assert res_aloud["journal_entries"][0]["spoken_via_lume"] is True
    assert journal.verify_integrity()["ok"] is True

    # Status summary check
    st = gutenberg_compartment_status(tmp_path / "lib")
    assert st["contract"] == GUTENBERG_CONTRACT
    assert st["compartment_contract"] == GEM_GUTENBERG_APP_CONTRACT
    assert st["journal"]["total_entries"] == 2
    assert st["journal"]["integrity_ok"] is True


def test_gutenberg_cli_and_mcp_tools(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lib_dir = tmp_path / "cli_lib"
    # CLI search (offline)
    rc = cli_main(["gutenberg", "search", "alice", "--offline", "--library-dir", str(lib_dir), "--json"])
    assert rc == 0
    out_search = json.loads(capsys.readouterr().out)
    assert out_search["ok"] is True and out_search["results"][0]["id"] == 11

    # CLI zoe-self study
    rc = cli_main(["gutenberg", "zoe-self", "2680", "--offline", "--no-audio", "--library-dir", str(lib_dir), "--json"])
    assert rc == 0
    out_self = json.loads(capsys.readouterr().out)
    assert out_self["ok"] is True and out_self["chapters_completed"] == 1

    # CLI journal
    rc = cli_main(["gutenberg", "journal", "--library-dir", str(lib_dir), "--json"])
    assert rc == 0
    out_j = json.loads(capsys.readouterr().out)
    assert out_j["ok"] is True and out_j["summary"]["total_entries"] == 1

    # MCP tools: search, read, zoe self-study & journal
    r_s = call_mcp_tool("gem_gutenberg_search", {"query": "odyssey", "offline_only": True})
    assert r_s["isError"] is False
    assert json.loads(r_s["content"][0]["text"])["results"][0]["id"] == 1727

    r_r = call_mcp_tool("gem_gutenberg_read", {"action": "chapter", "book_id": 11, "chapter_index": 0, "library_dir": str(lib_dir)})
    assert r_r["isError"] is False
    assert "White Rabbit" in json.loads(r_r["content"][0]["text"])["text"]

    r_z = call_mcp_tool(
        "gem_gutenberg_zoe",
        {"action": "zoe_self_read", "book_id": 11, "read_aloud": False, "offline_only": True, "no_audio": True, "library_dir": str(lib_dir)},
    )
    assert r_z["isError"] is False
    z_data = json.loads(r_z["content"][0]["text"])
    assert z_data["ok"] is True and z_data["chapters_completed"] == 1

    r_j = call_mcp_tool("gem_gutenberg_zoe", {"action": "journal", "library_dir": str(lib_dir)})
    assert r_j["isError"] is False
    assert json.loads(r_j["content"][0]["text"])["summary"]["total_entries"] == 2


def test_gem_gutenberg_native_gtk_compartment_in_caustic_window(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No GUI display available for GTK3 CausticWindow test")

    from caustic.events import CausticSession
    from caustic.gem_gutenberg_app_view import GemGutenbergAppView
    from caustic.gtk_app import CausticWindow, pump

    stub_lume = _StubLumeEngine()
    view = GemGutenbergAppView(lume_engine=stub_lume, library_dir=tmp_path / "gui_lib")
    for mode in ("catalog", "reader", "zoe_self", "journal"):
        assert view.set_mode(mode) == mode
    opened = view.open_book(11, allow_download=False, switch_to_reader=True)
    assert opened["ok"] is True
    grepped = view.grep_current_book("White Rabbit")
    assert grepped["ok"] is True and grepped["match_count"] >= 1
    asked = view.ask_zoe_current_passage("Why did Alice follow the rabbit?", speak_reply=False)
    assert asked["ok"] is True
    zself = view.start_zoe_self_study(book_id=2680, read_aloud=False, max_chapters=1, blocking=True, no_audio=True)
    assert zself["ok"] is True and zself["chapters_completed"] == 1
    assert view.verify_journal_seal()["ok"] is True
    view.stop()

    sess = CausticSession(session_dir=tmp_path / "sess")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(timeout=0.10)
        win.activate_shell_app("gutenberg_library")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "gutenberg_library"
        assert win.bp_page_title_lbl.get_text() == "Gutenberg Library"
        assert win._is_panel_loaded("gutenberg_library") is True
        assert win.gem_gutenberg_view is not None
        assert win.gem_gutenberg_view.lume is win.lume_engine

        # Popout safely test-guarded
        win.popout_shell_app("gutenberg_library")

        # Offload & restore round-trip works cleanly
        store_file = tmp_path / "offloaded.json"
        assert win.offload_shell_app("gutenberg_library", store_path=store_file) is True
        assert win._is_panel_loaded("gutenberg_library") is False
        assert win.restore_shell_app("gutenberg_library", store_path=store_file) is True
    finally:
        win.destroy()
        pump(timeout=0.05)
