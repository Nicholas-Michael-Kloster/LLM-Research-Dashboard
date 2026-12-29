"""Tests for GEM Idea Vault backend, SHA-384 seal, OMR sync, CLI, icons, and GTK3 view."""
from __future__ import annotations

import json
import os
import pathlib
import pytest

from caustic.cli import main as cli_main
from caustic.gem_icon_packs import GEM_ICON_PACKS
from caustic.gem_idea_vault import (
    CONSTITUTIONAL_INVARIANTS,
    IDEA_VAULT_CONTRACT,
    IDEA_VAULT_CSS,
    GemIdeaVaultView,
    IdeaVaultStore,
    discover_omr_entries,
)
from caustic.gem_os_shell import GEM_APP_BY_ID, add_app_to_canvas, render_app_icon_surface


def test_idea_vault_css_is_theme_neutral_and_zero_em_dash() -> None:
    assert "background-color" not in IDEA_VAULT_CSS.lower()
    for hex_pat in ("#1e1e1e", "#0b0b0d", "#ffffff", "#000000"):
        assert hex_pat not in IDEA_VAULT_CSS.lower()
    assert "\u2014" not in IDEA_VAULT_CSS


def test_idea_vault_seed_persistence_and_sha384_integrity(tmp_path: pathlib.Path) -> None:
    omr = tmp_path / "omr"
    (omr / "experiments" / "entry037_ptq_calibration_audit").mkdir(parents=True)
    (omr / "experiments" / "entry038_f40_mitigation_and_l2cat").mkdir(parents=True)
    vault_file = tmp_path / "vault.json"

    store = IdeaVaultStore(path=vault_file, omr_root=omr)
    assert vault_file.exists()
    assert len(store.ideas) == 19
    assert store.omr_sync["latest_entry"] == "Entry 038"
    assert store.omr_sync["next_entry"] == "Entry 039"

    # Zero em dashes across all seeded ideas
    raw_txt = vault_file.read_text(encoding="utf-8")
    assert "\u2014" not in raw_txt
    payload = json.loads(raw_txt)
    assert payload["contract"] == IDEA_VAULT_CONTRACT
    assert payload["constitutional"] == CONSTITUTIONAL_INVARIANTS

    # Verify SHA-384 seal passes and catches tampering
    check = store.verify_integrity()
    assert check["ok"] is True
    assert check["count"] == 19

    tampered = dict(payload)
    tampered["ideas"][0]["title"] = "TAMPERED"
    vault_file.write_text(json.dumps(tampered), encoding="utf-8")
    assert store.verify_integrity()["ok"] is False


def test_idea_vault_crud_sync_and_brief(tmp_path: pathlib.Path) -> None:
    omr = tmp_path / "omr"
    (omr / "experiments" / "entry038_f40_mitigation_and_l2cat").mkdir(parents=True)
    (omr / "experiments" / "entry039_chimera_splicing").mkdir(parents=True)
    vault_file = tmp_path / "vault.json"

    store = IdeaVaultStore(path=vault_file, omr_root=omr)
    added = store.add_idea(
        "Cross-Family Logit Calibration Bridge",
        category="security",
        status="OPEN",
        priority=1,
        sister="mono",
        hypothesis="Test cross-family D_JS bridge under quantization.",
        tags="bridge, d_js",
    )
    assert added.id == 19
    assert store.get(19) is not None

    store.append_note(19, "Pre-registration drafted.")
    assert "Pre-registration drafted." in store.get(19).notes

    store.link_entry(0, "39", mark_status="IN_PROGRESS")
    c0 = store.get(0)
    assert c0 is not None
    assert "Entry 039" in c0.linked_entries
    assert c0.status == "IN_PROGRESS"

    sync_info = store.sync_with_omr(omr)
    assert sync_info["latest_entry"] == "Entry 039"
    assert sync_info["next_entry"] == "Entry 040"
    assert sync_info["verified_links"] >= 2

    brief = store.format_lab_brief(0)
    assert "[GEM IDEA VAULT BRIEF | #0 | IN_PROGRESS | P1 | Next OMR Slot: Entry 040]" in brief
    assert "advisory_only=True" in brief
    assert "\u2014" not in brief

    # Reload from disk into a second store instance (multi-room sync)
    store2 = IdeaVaultStore(path=vault_file, omr_root=omr)
    assert store2.get(19).title == "Cross-Family Logit Calibration Bridge"
    assert store2.verify_integrity()["ok"] is True

    assert store2.delete_idea(19) is True
    assert store2.get(19) is None


def test_idea_vault_cli_roundtrip(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    vault_file = tmp_path / "cli_vault.json"
    omr = tmp_path / "omr"
    (omr / "experiments" / "entry038_test").mkdir(parents=True)

    rc = cli_main(["vault", "list", "--vault-path", str(vault_file), "--omr-root", str(omr), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["counts"]["ALL"] == 19
    assert out["next_omr_entry"] == "Entry 039"

    rc = cli_main([
        "vault", "add", "Test CLI Idea",
        "--category", "applied",
        "--priority", "1",
        "--hypothesis", "Verify CLI writes atomically.",
        "--vault-path", str(vault_file),
        "--omr-root", str(omr),
        "--json",
    ])
    assert rc == 0
    created = json.loads(capsys.readouterr().out)
    assert created["id"] == 19

    rc = cli_main(["vault", "status", "19", "DONE", "--vault-path", str(vault_file), "--json"])
    assert rc == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["status"] == "DONE"

    rc = cli_main(["vault", "brief", "0", "--vault-path", str(vault_file), "--omr-root", str(omr)])
    assert rc == 0
    assert "GEM IDEA VAULT BRIEF | #0" in capsys.readouterr().out

    rc = cli_main(["vault", "verify", "--vault-path", str(vault_file), "--json"])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_idea_vault_shell_catalog_and_cairo_icons() -> None:
    assert "idea_vault" in GEM_APP_BY_ID
    spec = GEM_APP_BY_ID["idea_vault"]
    assert spec.label == "Idea Vault"
    prefs: dict = {}
    icons = add_app_to_canvas(prefs, "idea_vault")
    assert "idea_vault" in icons

    for pack in GEM_ICON_PACKS:
        surf = render_app_icon_surface("idea_vault", accent="blue", size=48, pack_id=pack.id)
        assert surf.get_width() == 48
        assert surf.get_height() == 48


def test_idea_vault_gtk3_view_interactions(tmp_path: pathlib.Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available for GTK3 widget test.")

    vault_file = tmp_path / "gtk_vault.json"
    omr = tmp_path / "omr"
    (omr / "experiments" / "entry038_test").mkdir(parents=True)
    sent: list[str] = []
    events: list[dict] = []

    store = IdeaVaultStore(path=vault_file, omr_root=omr)
    view = GemIdeaVaultView(
        store,
        on_send_to_terminal=lambda txt: sent.append(txt),
        on_log_event=lambda ev: events.append(ev),
    )
    assert view.widget is not None
    assert len(view._row_widgets) == 19

    # Create a new idea via the GTK form
    view.begin_new_idea()
    view._title_entry.set_text("GTK Live Test Idea")
    view._set_tv_text(view._hyp_tv, "Verify GTK form writes to vault.json.")
    card = view.save_current_form()
    assert card is not None
    assert card.id == 19
    assert len(view._row_widgets) == 20

    # Send brief to terminal callback
    prompt = view.send_active_brief_to_terminal()
    assert "Idea #19" in prompt
    assert len(sent) == 1
    assert any(ev["action"] == "add" for ev in events)
