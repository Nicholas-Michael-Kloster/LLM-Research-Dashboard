"""Comprehensive tests for GEM Desktop Guide (`com.nuclide.gem.help`).

Verifies:
  1. Living corpus integrity: 4 featured cards, 10 categories, 0 broken links, 100% F1 coverage
     across all GEM_APP_CATALOG apps, 0 em dashes, 0 informal slang, and all 7 constitutional invariants.
  2. Embedded SQLite FTS5 search: weighted BM25 relevance across golden queries (including synonym
     bridging from informal slang to Frontier-Lab topics), Best-Bet pinning, < 50 ms latency,
     topic-type filtering, and constructive zero-results recovery (`did_you_mean`, widen filter).
  3. URI routing, persistent user state (bookmarks/font scale/sidebar), and Markdown export.
  4. Vector icon rendering (`help_icon.py`, all 10 category emblems, all 5 `gem_icon_packs.py` packs).
  5. Ubuntu desktop integration (`com.nuclide.gem.help.desktop`, SVG, and 6 PNG sizes).
  6. Native GTK3 `GemHelpView` navigation, history, search, CSS theme-neutrality, and CLI roundtrip.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from caustic.desktop_install import (
    HELP_APP_ID,
    help_desktop_entry_text,
    install_desktop_integration,
)
from caustic.gem_help import (
    CONSTITUTIONAL_INVARIANTS,
    F1_CONTEXT_MAP,
    HELP_CATEGORIES,
    HELP_CONTRACT,
    HelpKnowledgeBase,
    audit_help_corpus,
    format_help_uri,
    load_help_state,
    parse_help_uri,
    resolve_context_topic,
    save_help_state,
)
from caustic.gem_help_ui import GEM_HELP_CSS
from caustic.gem_icon_packs import GEM_ICON_PACKS
from caustic.gem_os_shell import GEM_APP_BY_ID, GEM_APP_CATALOG, render_app_icon_surface
from caustic.help_icon import (
    CATEGORY_ICON_IDS,
    render_category_icon_surface,
    render_gem_help_icon_png_bytes,
    render_gem_help_icon_surface,
)


def test_corpus_audit_zero_drift_and_constitutional_invariants() -> None:
    kb = HelpKnowledgeBase(include_dynamic=True)
    try:
        rep = audit_help_corpus(kb)
        assert rep["ok"] is True, f"Corpus audit failed: {rep}"
        assert rep["contract"] == HELP_CONTRACT
        assert rep["app_id"] == HELP_APP_ID
        assert rep["categories_count"] == 10
        assert rep["featured_count"] == 4
        assert rep["topics_count"] >= 20
        assert rep["broken_links"] == []
        assert rep["broken_f1"] == []
        assert rep["missing_app_f1"] == []
        assert rep["em_dash_hits"] == []
        assert rep["forbidden_term_hits"] == []
        assert rep["invalid_categories"] == []
        assert rep["invalid_types"] == []
        assert len(rep["corpus_sha384"]) == 96
        assert rep["constitutional"] == CONSTITUTIONAL_INVARIANTS
        assert rep["constitutional"]["advisory_only"] is True
        assert rep["constitutional"]["clinical_action_authorized"] is False
        assert rep["constitutional"]["sentience_claimed"] is False

        # Every GEM OS Shell app has a valid F1 context topic
        for spec in GEM_APP_CATALOG:
            tid = resolve_context_topic(spec.id)
            assert tid in kb.topic_by_id, f"Unmapped F1 topic for {spec.id}"
            assert spec.id in F1_CONTEXT_MAP

        # Every HelpSection sequence field is a true tuple of multi-char strings (zero 1-char vertical wrap bug)
        for topic in kb.topics:
            for sec in topic.sections:
                for field_name in ("paragraphs", "steps", "bullets"):
                    seq = getattr(sec, field_name)
                    assert isinstance(seq, tuple), f"{topic.id}.{sec.heading}.{field_name} is not a tuple"
                    assert all(isinstance(x, str) and len(x) > 1 for x in seq), (
                        f"Single-char split detected in {topic.id}.{sec.heading}.{field_name}"
                    )

        # Living dynamic tables are populated from real GEM registries
        apps_topic = kb.get_topic("apps-directory-reference")
        assert apps_topic is not None
        assert any(s.table is not None and len(s.table.rows) == len(GEM_APP_CATALOG) for s in apps_topic.sections)

        kits_topic = kb.get_topic("starter-model-kits")
        assert kits_topic is not None
        assert any(s.table is not None and len(s.table.rows) == 3 for s in kits_topic.sections)

        faq_topic = kb.get_topic("ai-agent-faq-prompts")
        assert faq_topic is not None
        assert any(len(s.commands) >= 5 for s in faq_topic.sections)
    finally:
        kb.close()


def test_cli_subcommand_parity_with_documented_commands() -> None:
    """Every `gem-dashboard <subcmd>` documented in Help exists in the real CLI parser."""
    from caustic.cli import build_parser

    parser = build_parser()
    subparsers_action = next(a for a in parser._actions if getattr(a, "choices", None) and isinstance(a.choices, dict))
    real_cmds = set(subparsers_action.choices.keys())

    kb = HelpKnowledgeBase(include_dynamic=False)
    try:
        missing: list[str] = []
        for topic in kb.topics:
            for tok in topic.cli_tokens:
                parts = tok.split()
                if len(parts) >= 2 and parts[0] == "gem-dashboard":
                    subcmd = parts[1]
                    if subcmd not in real_cmds:
                        missing.append(f"{topic.id}:{subcmd}")
        assert missing == [], f"Documented CLI subcommands missing from parser: {missing}"
    finally:
        kb.close()


def test_fts5_golden_queries_best_bets_and_zero_results_recovery() -> None:
    kb = HelpKnowledgeBase(include_dynamic=True)
    try:
        golden = [
            ("F1", "keyboard-shortcuts-reference"),
            ("bluff", "distributional-geometry-overview"),
            ("safety stop", "sessions-and-sha384-ledger"),
            ("port 8790", "configure-inference-gateway"),
            ("pipewire", "record-with-gem-capture"),
            ("quantization", "audit-ptq-quantization-cliffs"),
            ("mcnemar", "cross-family-discordance-matrix"),
            ("lume", "configure-lume-accessibility"),
            ("pickle", "vet-open-weight-models"),
            ("bundle", "export-and-audit-referee-bundle"),
            ("military", "defense-security-4-pillars"),
            ("scif", "defense-security-4-pillars"),
            ("stig", "defense-security-4-pillars"),
            ("sbom", "defense-security-4-pillars"),
            ("cac", "cac-piv-smartcard-lockdown"),
            ("smartcard", "cac-piv-smartcard-lockdown"),
            ("isotope fusion", "isotope-fusion-and-lab-partners"),
            ("bandpass", "isotope-fusion-and-lab-partners"),
            ("mcp", "mcp-server-and-cross-platform"),
        ]
        for query, expected_tid in golden:
            res = kb.search(query)
            assert res.total_matches >= 1, f"No matches for golden query {query!r}"
            assert res.elapsed_ms < 50.0, f"FTS5 query {query!r} exceeded 50ms: {res.elapsed_ms}"
            top3 = [h.topic_id for h in res.hits[:3]]
            assert expected_tid in top3, f"Expected {expected_tid} in top 3 for {query!r}, got {top3}"

        # Exact shortcut / topic Best-Bet pinning
        f1_res = kb.search("F1")
        assert f1_res.hits[0].best_bet is True
        assert f1_res.hits[0].topic_id == "keyboard-shortcuts-reference"

        # Topic-type filtering + unfiltered widen count
        filtered = kb.search("pipewire", topic_type="concept")
        assert filtered.unfiltered_matches >= 1
        assert filtered.total_matches == 0

        # Misspelling triggers edit-distance "Did you mean" + quick recovery cards
        typo = kb.search("quantizaton")
        assert typo.total_matches == 0
        assert "quantization" in typo.did_you_mean
        assert len(typo.quick_recovery_ids) >= 3

        # Nonsense query still returns structured quick-start recovery
        empty = kb.search("zxqvbnm999")
        assert empty.total_matches == 0
        assert len(empty.quick_recovery_ids) >= 3
    finally:
        kb.close()


def test_uri_routing_state_persistence_and_markdown_export(tmp_path: Path) -> None:
    assert parse_help_uri("") == {"kind": "home", "target": ""}
    assert parse_help_uri("gem-help://home") == {"kind": "home", "target": ""}
    assert parse_help_uri("gem-help://about") == {"kind": "topic", "target": "about-gem"}
    assert parse_help_uri("gem-help://category/safety") == {"kind": "category", "target": "safety"}
    assert parse_help_uri("gem-help://search?q=a_tau") == {"kind": "search", "target": "a_tau"}
    assert parse_help_uri("gem-help://visual-overview") == {"kind": "topic", "target": "visual-overview"}
    assert format_help_uri("topic", "visual-overview") == "gem-help://visual-overview"
    assert format_help_uri("category", "evals") == "gem-help://category/evals"

    st_path = tmp_path / "help_state.json"
    st = load_help_state(st_path)
    assert st["font_scale"] == 1.0
    st["bookmarks"].append("distributional-geometry-overview")
    st["font_scale"] = 1.25
    st["sidebar_open"] = False
    save_help_state(st, st_path)
    reloaded = load_help_state(st_path)
    assert "distributional-geometry-overview" in reloaded["bookmarks"]
    assert reloaded["font_scale"] == 1.25
    assert reloaded["sidebar_open"] is False

    kb = HelpKnowledgeBase(include_dynamic=True)
    try:
        md = kb.export_topic_markdown("distributional-geometry-overview")
        assert "# Output Distribution Simplex, A_tau(p), and Phi_4(p)" in md
        assert "\u2014" not in md
        assert "gem-help://distributional-geometry-overview" in md
    finally:
        kb.close()


def test_help_css_hygiene_icons_and_desktop_integration(tmp_path: Path) -> None:
    # Strict GEM theme-neutral GTK3 CSS contract + zero em dashes
    assert "background-color" not in GEM_HELP_CSS.lower()
    assert "\u2014" not in GEM_HELP_CSS
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#323232"):
        assert forbidden not in GEM_HELP_CSS.lower()

    # Main circular `?` icon at 1x and 2x
    for scale in (1, 2):
        surf = render_gem_help_icon_surface(64, scale=scale)
        assert surf.get_width() == 64 * scale
        assert surf.get_height() == 64 * scale
        assert any(b != 0 for b in bytes(surf.get_data()))

    png = render_gem_help_icon_png_bytes(128)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 500

    # All 10 category emblems render crisply
    assert len(CATEGORY_ICON_IDS) == 10
    for cat in HELP_CATEGORIES:
        csurf = render_category_icon_surface(cat.icon_id, accent=cat.accent, size=44, scale=2)
        assert csurf.get_width() == 88
        assert any(b != 0 for b in bytes(csurf.get_data()))

    # All 5 GEM OS Shell icon packs render the "help" app tile cleanly
    assert "help" in GEM_APP_BY_ID
    for pack in GEM_ICON_PACKS:
        psurf = render_app_icon_surface("help", "blue", size=48, scale=2, pack_id=pack.id)
        assert psurf.get_width() == 96
        assert any(b != 0 for b in bytes(psurf.get_data()))

    # Ubuntu desktop entry & install_desktop_integration
    entry = help_desktop_entry_text("/home/cowboy/bin/gem-help")
    assert "Name=GEM Help" in entry
    assert f"Icon={HELP_APP_ID}" in entry
    assert f"StartupWMClass={HELP_APP_ID}" in entry
    assert "\u2014" not in entry

    res = install_desktop_integration(data_home=tmp_path)
    hinfo = res["help"]
    assert hinfo["app_id"] == HELP_APP_ID
    assert Path(hinfo["desktop_file"]).exists()
    assert Path(hinfo["svg_icon"]).exists()
    assert len(hinfo["png_icons"]) == 6
    assert all(Path(p).exists() for p in hinfo["png_icons"])


def test_cli_help_subcommands_json_roundtrip() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")

    audit_run = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "help", "--audit", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert audit_run.returncode == 0, audit_run.stderr
    audit_data = json.loads(audit_run.stdout)
    assert audit_data["ok"] is True
    assert audit_data["categories_count"] == 10

    search_run = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "help", "--search", "calibration", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert search_run.returncode == 0, search_run.stderr
    search_data = json.loads(search_run.stdout)
    assert search_data["total_matches"] >= 1
    assert len(search_data["hits"]) >= 1

    list_run = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "help", "--list", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert list_run.returncode == 0, list_run.stderr
    list_data = json.loads(list_run.stdout)
    assert len(list_data["categories"]) == 10
    assert len(list_data["featured"]) == 4


def test_gtk3_help_view_navigation_search_and_bookmarks(tmp_path: Path) -> None:
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        pytest.skip("No display available for GTK3 widget test")

    from caustic.gem_help_ui import GemHelpView

    statuses: list[str] = []
    launched: list[str] = []
    view = GemHelpView(
        state_path=tmp_path / "state.json",
        on_status=statuses.append,
        on_open_app=launched.append,
    )
    try:
        assert view.stack.get_visible_child_name() == "home"
        assert view.back_btn.get_sensitive() is False

        # Navigate Home -> Category -> Topic -> Back -> Forward
        assert view.navigate("category", "diagnostics") is True
        assert view.stack.get_visible_child_name() == "category"
        assert view.back_btn.get_sensitive() is True

        assert view.navigate("topic", "distributional-geometry-overview") is True
        assert view.stack.get_visible_child_name() == "topic"
        assert view.sidebar_revealer.get_reveal_child() is True

        assert view.go_back() is True
        assert view.stack.get_visible_child_name() == "category"
        assert view.go_forward() is True
        assert view.stack.get_visible_child_name() == "topic"

        # Toggle bookmark & live FTS5 search
        assert view.toggle_bookmark("distributional-geometry-overview") is True
        view.set_search_open(True, initial_query="port 8790")
        assert view.stack.get_visible_child_name() == "search"

        # Corpus audit toast
        rep = view.run_corpus_audit_toast()
        assert rep["ok"] is True
        assert any("GEM Help audit OK" in s for s in statuses)

        # Verify narrow split-pane responsive layout (prevents 1-char wrapping & right-edge clipping)
        win = Gtk.Window()
        win.set_default_size(760, 760)
        win.add(view.widget)
        win.show_all()
        view.navigate("topic", "about-gem-desktop")
        while Gtk.events_pending():
            Gtk.main_iteration()
        min_w, _nat_w = view.widget.get_preferred_width()
        assert min_w <= 620, f"GemHelpView min_w too wide for split pane: {min_w}px"
        # Check no body paragraph label collapsed to narrow 1-char column
        body_widths: list[int] = []
        def _walk(w):
            if isinstance(w, Gtk.Label) and w.get_style_context().has_class("gem-help-body-text"):
                body_widths.append(w.get_allocated_width())
            if hasattr(w, "get_children"):
                for ch in w.get_children():
                    _walk(ch)
        _walk(view._topic_box)
        assert body_widths and min(body_widths) >= 260, f"Collapsed body label detected: {body_widths}"
        win.destroy()
    finally:
        view.kb.close()
