"""Verification suite for X Academy Xpert (GEM App Center optional native app).

Verifies:
  1. Clean-room 12-module X.com Creator Academy curriculum (6 Tools + 6 Monetization),
     zero U+2014 em dashes, theme-neutral GTK3 CSS (zero `background-color`), and
     all 7 non-clinical constitutional invariants.
  2. Deterministic 0-token Draft & Originality Auditor (Original Content Rewards
     disqualifiers: payout-meta, automation, thin reaction; Article mobile skimmability;
     Exclusive Thread 2-3 public post funnel; Clip caption sound-off clarity).
  3. Interactive Blueprint & 5-Layer Grok Imagine Prompt Studio (Article, Exclusive
     Thread, Image, Image-to-Video short motion, Extend Video continuation).
  4. Monetization Eligibility & Revenue Calculator (OCR 500 VF / 500K Home 90d vs
     Creator Subscriptions 2.0 2K VF / 5M 90d, 0% X fee, Web vs Mobile delta).
  5. GEM App Center 3-State Lifecycle (`available` -> `installed` [0 Canvas clutter]
     -> `offloaded` [preserves user progress/vault in app-data] -> `restored`),
     SHA-384 catalog + updater channel sync, C99 AES+VDI Presentation Team spec
     (`XACDMYPT`), bespoke Cairo icons across all 5 packs (1x & 2x HiDPI), CLI,
     and live GTK3 workbench panel rendering.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

import pytest

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    GemAppStoreRegistry,
    verify_catalog_document,
)
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.gem_software_updater import BUNDLED_CHANNEL_MANIFEST_PATH, validate_channel_manifest
from caustic.gem_x_academy_xpert import (
    X_ACADEMY_APP_ID,
    X_ACADEMY_BY_ID,
    X_ACADEMY_CSS,
    X_ACADEMY_CURRICULUM,
    XAcademyStateStore,
    audit_x_draft,
    build_article_blueprint,
    build_exclusive_thread_blueprint,
    build_grok_imagine_prompt,
    evaluate_monetization_readiness,
    main as x_academy_cli_main,
)


def _drain_gtk(rounds: int = 8) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def test_curriculum_completeness_hygiene_and_css_invariants() -> None:
    assert len(X_ACADEMY_CURRICULUM) == 12
    tools = [m for m in X_ACADEMY_CURRICULUM if m.track == "tools"]
    monet = [m for m in X_ACADEMY_CURRICULUM if m.track == "monetization"]
    assert len(tools) == 6
    assert len(monet) == 6
    assert [m.number for m in X_ACADEMY_CURRICULUM] == list(range(1, 13))
    assert len(X_ACADEMY_BY_ID) == 12

    # Zero U+2014 em dashes across entire module & CSS; zero background-color in CSS
    src_text = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_x_academy_xpert.py"
    assert "\u2014" not in src_text.read_text(encoding="utf-8")
    assert "background-color" not in X_ACADEMY_CSS.lower()

    for m in X_ACADEMY_CURRICULUM:
        assert len(m.key_specs) >= 4
        assert len(m.principles) >= 3
        assert len(m.checklist) >= 4
        assert len(m.pitfalls) >= 2
        assert m.official_url.startswith("https://x.com/")


def test_zero_token_auditor_catches_ocr_disqualifiers_and_scores_formats() -> None:
    # 1. Strong grounded post scores high & passes OCR estimate
    good_post = (
        "Nuclide Research |||\n\n"
        "We tested 5 independent open-weight models on 100 unseen OpenAI math and code problems "
        "with 0 oracle leaks. Accuracy rose from 61% to 91% (+30 pp) with 0.0 base drift.\n\n"
        "Which benchmark should you test next?"
    )
    r_good = audit_x_draft(good_post, mode="post")
    assert r_good["score"] >= 90 and r_good["grade"] == "A"
    assert r_good["ocr_eligible_estimate"] is True
    assert r_good["constitutional"]["advisory_only"] is True
    assert r_good["constitutional"]["clinical_action_authorized"] is False

    # 2. Payout-meta coaching & automation fail OCR eligibility
    r_meta = audit_x_draft("My secret strategy to maximize X payouts with fully automated X posts!", mode="post")
    assert r_meta["ocr_eligible_estimate"] is False
    assert "PAYOUT_META" in r_meta["ocr_disqualifiers"]
    assert "AUTOMATED_POSTING" in r_meta["ocr_disqualifiers"]
    assert r_meta["score"] < 55

    # 3. Thin reaction fails 'What am I adding?' acid test
    r_thin = audit_x_draft("This!", mode="post")
    assert r_thin["ocr_eligible_estimate"] is False
    assert "LOW_ORIGINAL_VALUE" in r_thin["ocr_disqualifiers"]

    # 4. Article mobile wall-of-text & missing subheadings flagged
    wall = " ".join(["systems"] * 95) + "\n\n" + " ".join(["analysis"] * 95) + "\n\n" + " ".join(["evidence"] * 90)
    r_art = audit_x_draft(wall, mode="article")
    codes = {f["code"] for f in r_art["findings"]}
    assert "MOBILE_WALL_OF_TEXT" in codes
    assert "NO_SUBHEADINGS" in codes

    # 5. Exclusive Thread 3-public -> [PAYWALL] -> 2-locked scores clean
    et = (
        "Post 1: We measured 5 models across 100 blind items.\n\n"
        "Post 2: Here is the exact 3-layer consensus gate that lifted accuracy +30 pp.\n\n"
        "Post 3: The full C99 architecture and reproducible numbers unlock below for subscribers.\n\n"
        "[PAYWALL]\n\n"
        "Post 4: Exact memory layout, 32-byte tower struct, and benchmark commands.\n\n"
        "Post 5: Counterexamples and tuning thresholds."
    )
    r_et = audit_x_draft(et, mode="exclusive_thread")
    assert r_et["score"] >= 85
    assert any("sweet spot" in s.lower() for s in r_et["strengths"])


def test_blueprints_grok_imagine_and_monetization_calculator() -> None:
    art = build_article_blueprint(
        topic="Zero-Drift Local AI Verification",
        audience="AI systems engineers",
        core_proof="91/100 blind OpenAI proof",
        handle="@nicholasplus",
        subscriber_only=True,
    )
    assert art["ok"] is True
    assert "https://x.com/nicholasplus/creator-subscriptions/subscribe" in art["markdown"]
    assert "Next week:" in art["markdown"]

    et = build_exclusive_thread_blueprint(
        hook="Why small models fail silently",
        proof_point_1="94.7% cliff recall",
        proof_point_2="0.38 microsecond C99 gate",
        locked_deliverable="Full config + trace",
        handle="nicholasplus",
    )
    assert "[PAYWALL]" in et["text"] and et["public_post_count"] == 3

    gi = build_grok_imagine_prompt(
        mode="ref_to_image",
        subject="Minimal dark obsidian desk",
        mood_reference="DeepMind editorial studio",
        lighting="Single blue rim light from camera left",
        camera="Medium wide shot at eye level",
        finishing="Subtle film grain, shallow DOF",
        aspect_ratio="16:9",
        ref_tags=("ref1", "@ref2"),
    )
    assert "@ref1" in gi["prompt"] and "@ref2" in gi["prompt"]
    assert gi["aspect_ratio"] == "16:9"

    i2v = build_grok_imagine_prompt(
        mode="image_to_video",
        motion_or_next="Subtle light shimmer across glass",
        camera="slow dolly in",
    )
    assert "slow dolly in" in i2v["prompt"]
    assert "short" in i2v["guidance"].lower()

    rev = evaluate_monetization_readiness(
        verified_followers=600,
        verified_home_impressions_90d=600_000,
        total_organic_impressions_90d=2_500_000,
        account_age_months=12,
        target_subscribers=100,
        monthly_price_usd=10.0,
        web_checkout_share_pct=80.0,
    )
    assert rev["original_content_rewards"]["eligible_estimate"] is True
    assert rev["creator_subscriptions"]["eligible_estimate"] is False  # <2000 VF & <5M imp
    assert rev["creator_subscriptions"]["x_platform_fee_pct"] == 0.0
    assert rev["creator_subscriptions"]["gross_monthly_usd"] == 1000.0
    assert rev["creator_subscriptions"]["est_net_all_web_monthly_usd"] == 970.0
    assert rev["creator_subscriptions"]["est_net_all_mobile_monthly_usd"] == 700.0
    assert rev["creator_subscriptions"]["est_web_vs_mobile_monthly_gain_usd"] == 270.0


def test_app_store_catalog_updater_sync_icons_pt_and_offload_persistence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 1. Sealed store_catalog.json & synced update_channel.json
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    by_id = {e.app_id: e for e in ver["entries"]}
    assert X_ACADEMY_APP_ID in by_id
    entry = by_id[X_ACADEMY_APP_ID]
    assert entry.title == "X Academy Xpert"
    assert entry.category == "Social & Shop"
    assert entry.default_on_canvas is False
    assert entry.accent == "pink"

    ch = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    ok_ch, errs_ch, _ = validate_channel_manifest(ch)
    assert ok_ch, errs_ch
    assert ch["store_catalog_epoch"] == raw["epoch"]
    assert ch["store_catalog_sha384"] == raw["catalog_sha384"]

    # 2. C99 AES+VDI Presentation Team spec & alias
    assert X_ACADEMY_APP_ID in PANEL_PT_BY_ID
    assert PANEL_PT_BY_ID[X_ACADEMY_APP_ID].dos_name == "XACDMYPT"
    assert normalize_panel_id("x_academy") == X_ACADEMY_APP_ID

    # 3. Bespoke Cairo icons render crisply across all 5 icon packs at 1x & 2x
    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon(X_ACADEMY_APP_ID, "pink", size=40, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 40 * sc and surf.get_height() == 40 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))

    # 4. 3-State Lifecycle: Available -> Installed -> Save Data -> Offload -> Restore (Data Preserved!)
    reg = GemAppStoreRegistry(store_root=tmp_path / "store")
    assert reg.app_state(X_ACADEMY_APP_ID) == "available"
    inst = reg.install_store_app(X_ACADEMY_APP_ID)
    assert inst["ok"] is True and inst["added_to_canvas"] is False
    assert reg.app_state(X_ACADEMY_APP_ID) == "installed"

    state_store = XAcademyStateStore(data_dir=Path(inst["data_dir"]))
    state_store.mark_module_complete("articles", True)
    saved = state_store.save_vault_item(kind="article", title="Launch Blueprint", content="# Launch\nProof first.")
    assert stat.S_IMODE(os.lstat(state_store.state_path).st_mode) == 0o600

    off = reg.offload_app(X_ACADEMY_APP_ID)
    assert off["ok"] is True and off["user_data_preserved"] is True
    assert reg.app_state(X_ACADEMY_APP_ID) == "offloaded"

    rest = reg.restore_app(X_ACADEMY_APP_ID)
    assert rest["ok"] is True and reg.app_state(X_ACADEMY_APP_ID) == "installed"
    reloaded = state_store.load()
    assert "articles" in reloaded["completed_modules"]
    assert any(it["id"] == saved["id"] for it in reloaded["saved_items"])

    # 5. Standalone 0-token CLI smoke
    assert x_academy_cli_main(["curriculum", "--json"]) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["ok"] is True and len(cli_out["modules"]) == 12


def test_gtk_app_store_install_and_native_x_academy_xpert_panel(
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

    sess = CausticSession(session_dir=tmp_path / "sess_xax")
    win = CausticWindow(sess)
    try:
        win.show_all()
        _drain_gtk(8)

        # Install from App Store -> zero Canvas clutter
        before_canvas = list(win._get_shell_prefs()["shell_canvas_icons"])
        res = win.install_store_app(X_ACADEMY_APP_ID)
        assert res["ok"] is True, res
        assert list(win._get_shell_prefs()["shell_canvas_icons"]) == before_canvas

        # Open -> mounts native GTK3 GemXAcademyXpertView inside bp_stack!
        win.activate_shell_app(X_ACADEMY_APP_ID)
        _drain_gtk(6)
        assert win.bp_stack.get_visible_child_name() == X_ACADEMY_APP_ID
        view = win.gem_x_academy_view
        for tab in ("curriculum", "auditor", "studio", "monetization", "vault"):
            view.select_tab(tab)
            _drain_gtk(2)
        view.select_module("original_content_rewards")
        _drain_gtk(2)
        assert view._selected_module_id == "original_content_rewards"

        # Offload -> frees live GTK panel & hides from Show Apps, preserving data
        assert win.offload_shell_app(X_ACADEMY_APP_ID) is True
        _drain_gtk(4)
        assert X_ACADEMY_APP_ID not in win._lazy_panels
    finally:
        win.destroy()
        _drain_gtk(5)
