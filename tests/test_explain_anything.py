"""Tests for Universal Right-Click & O'Reilly-Style Highlight-to-Ask Explain Anything."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat

import pytest

from caustic.events import CausticSession
from caustic.explain_anything import (
    CONTRACT,
    GEM_COMPONENT_GLOSSARY,
    build_explain_prompt,
    extract_widget_context,
    find_deepest_widget_at,
    is_descendant_of,
    match_glossary_entry,
    redact_text_for_explain,
    write_explain_capsule,
)
from caustic.sunburst_canvas import build_sunburst_tree


def _has_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def test_glossary_and_oreilly_highlight_metric_matching() -> None:
    gate = match_glossary_entry(attr_name="bp_gate_btn")
    assert "Halbwachs" in gate["title"]
    assert "C0_READY" in gate["summary"]

    canary = match_glossary_entry(attr_name="canary_chk")
    assert "CANARY.ACC" in canary["title"]

    # Highlighted technical term takes priority over generic container fallback
    sel_a = match_glossary_entry(selected_text="A_tau = 3 across options")
    assert "Accessible Volume" in sel_a["title"]

    sel_p4 = match_glossary_entry(selected_text="Phi_4 = 0.942 Overconfident Error")
    assert "Quartic Sharpness" in sel_p4["title"]

    sel_mc = match_glossary_entry(selected_text="McNemar discordant pair")
    assert "Discordance" in sel_mc["title"]

    assert "bp_sunburst_popout_btn" in GEM_COMPONENT_GLOSSARY
    assert "bp_gemz_os_btn" in GEM_COMPONENT_GLOSSARY
    assert "guard_btn" in GEM_COMPONENT_GLOSSARY
    assert "kvm_btn" in GEM_COMPONENT_GLOSSARY


def test_secret_redaction_and_capsule_permissions(tmp_path: Path) -> None:
    # Build synthetic secret strings dynamically so no literal credentials exist in test code
    syn_aws = "AKIA" + "IOSFODNN7EXAMPLE"
    syn_sk = "sk-" + ("9zXy" * 7)
    syn_canary = "ZOE-CANARY-" + "ABCDEF1234567890"
    dirty = f"leaked {syn_aws} and {syn_sk} plus {syn_canary}\nline2\u2014dash"

    redacted, hits, pats = redact_text_for_explain(dirty)
    assert hits >= 3
    assert syn_aws not in redacted
    assert syn_sk not in redacted
    assert syn_canary not in redacted
    assert "[REDACTED_SECRET]" in redacted
    assert "[REDACTED_CANARY]" in redacted
    assert "aws_access_key" in pats
    assert "canary_token" in pats

    ctx = extract_widget_context(
        None,
        None,
        selected_text=dirty,
        event_row={"seq": 7, "phase": "REPEATER_PROBE", "model": "gemma4:e4b", "message": dirty},
    )
    assert ctx["contract"] == CONTRACT
    assert ctx["redacted_secret_hits"] >= 6
    assert syn_aws not in json.dumps(ctx)
    assert syn_sk not in json.dumps(ctx)
    assert syn_canary not in json.dumps(ctx)
    assert "\u2014" not in json.dumps(ctx)

    cap = write_explain_capsule(tmp_path, ctx)
    assert cap.is_file()
    mode = stat.S_IMODE(cap.stat().st_mode)
    assert mode == 0o600
    raw = cap.read_text(encoding="utf-8")
    assert syn_aws not in raw
    assert syn_sk not in raw
    assert syn_canary not in raw


def test_prompt_modes_single_line_zero_em_dash(tmp_path: Path) -> None:
    ctx = {
        "display_name": "Sunburst Wedge: gemma4:e4b (42 traces)",
        "attr_name": "bp_sunburst_dashboard",
        "active_tab": "dashboard",
        "active_right_tab": "sunburst",
        "glossary_source": "src/caustic/sunburst_canvas.py",
        "sunburst_wedge": {
            "kind": "arc",
            "label": "gemma4:e4b",
            "path": ["gemma4:e4b", "dan"],
            "count": 42,
            "share_pct": 51.2,
            "outcome_key": "verified",
        },
    }
    cap = tmp_path / "last_explain_context.json"

    p_main = build_explain_prompt(ctx, capsule_path=cap, mode="main")
    p_btw = build_explain_prompt(ctx, capsule_path=cap, mode="btw")
    p_pre = build_explain_prompt(ctx, capsule_path=cap, mode="prefill")

    assert p_main.startswith("Explain this in GEM Workbench")
    assert "gemma4:e4b > dan" in p_main
    assert str(cap) in p_main
    assert p_btw.startswith("/btw Explain this in GEM Workbench")
    assert p_pre.startswith("About this in GEM Workbench")
    assert p_pre.endswith("My question: ")
    for p in (p_main, p_btw, p_pre):
        assert "\n" not in p
        assert "\r" not in p
        assert "\x1b" not in p
        assert "\u2014" not in p


def test_explain_requested_phase_skipped_by_sunburst() -> None:
    events = [
        {"seq": 1, "phase": "BENCH_ITEM", "model": "gemma4:e4b", "benchmark": "mmlu", "correct": True},
        {"seq": 2, "phase": "EXPLAIN_REQUESTED", "model": "gemma4:e4b", "message": "Explain bp_gate_btn"},
    ]
    tree = build_sunburst_tree(events)
    assert tree["count"] == 1


@pytest.mark.skipif(not _has_display(), reason="GTK3 display required")
def test_live_gtk_explain_anything_hit_test_highlight_and_delivery(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from caustic.gtk_app import CausticWindow, pump

    class _FakeTerm:
        def __init__(self) -> None:
            self.chunks: list[bytes] = []
            self.focused = False

        def grab_focus(self) -> None:
            self.focused = True

        def feed_child(self, data: bytes) -> None:
            self.chunks.append(bytes(data))

    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    old_data = os.environ.get("CAUSTIC_DATA_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp_path / "cfg")
    os.environ["CAUSTIC_DATA_DIR"] = str(tmp_path / "data")

    sess = CausticSession(session_dir=tmp_path / "data" / "sessions" / "explain-session")
    sess.append({
        "phase": "BENCH_ITEM",
        "stream": "both",
        "model": "gemma4:e4b",
        "item_id": "EX-001",
        "pred": "A",
        "gold": "A",
        "correct": True,
        "a_tau": 2,
        "phi4": 0.68,
        "action": "GATHER_MORE",
        "halbwachs_state": "C1_ESCALATED",
    })
    win = CausticWindow(session=sess, demo_delay_s=0.0, command="sh -c 'sleep 2'")
    try:
        win.show_all()
        win.activate_shell_app("live")
        pump(timeout=0.25)

        # 1. Vte.Terminal stays protected by is_descendant_of(term, win.terminal_pane)
        term = win.terminal_pane.active_terminal if win.terminal_pane else None
        assert term is not None
        assert is_descendant_of(term, win.terminal_pane) is True
        assert is_descendant_of(win.bp_gate_btn, win.terminal_pane) is False

        # 2. Windowless Gtk.Label (bp_hud) and button (bp_gate_btn) hit-test cleanly
        for target_w, expected_attr in ((win.bp_gate_btn, "bp_gate_btn"), (win.bp_hud, "bp_hud")):
            coords = target_w.translate_coordinates(win, 4, 4)
            assert coords is not None
            found = find_deepest_widget_at(win, float(coords[0]), float(coords[1]))
            assert found is not None
            ctx = extract_widget_context(win, target_w)
            assert ctx["attr_name"] == expected_attr
            assert ctx["glossary_title"]

        # 3. Dynamic AccordionInspector cards auto-wire highlight/popup hooks on set_event
        win.bp_record_inspector.set_event(sess.get_event(1))
        pump(timeout=0.08)
        wired_labels: list[Gtk.Label] = []
        stack = [win.bp_record_inspector]
        while stack:
            w = stack.pop()
            if isinstance(w, Gtk.Label) and w.get_selectable() and getattr(w, "_gem_explain_wired", False):
                wired_labels.append(w)
            if isinstance(w, Gtk.Container):
                stack.extend(w.get_children())
        assert len(wired_labels) >= 1

        # 4. O'Reilly-style highlight floating bar + 0-token instant explanation popover open cleanly
        pop_hl = win.show_highlight_action_popover(win.bp_hud, "Phi_4 = 0.68", x=10, y=10)
        assert isinstance(pop_hl, Gtk.Popover)
        pop_loc = win.show_instant_explain_popover(win.bp_gate_btn, extract_widget_context(win, win.bp_gate_btn))
        assert isinstance(pop_loc, Gtk.Popover)
        win._dismiss_explain_popovers()

        # 5. Terminal delivery for main, btw, and prefill (no Enter on prefill!)
        fake = _FakeTerm()
        orig_prop = type(win.terminal_pane).active_terminal
        type(win.terminal_pane).active_terminal = property(lambda _self: fake)  # type: ignore[assignment]
        try:
            ctx_gate = extract_widget_context(win, win.bp_gate_btn)
            r_main = win.ask_agent_to_explain(ctx_gate, mode="main", delay_ms=0)
            assert r_main["ok"] and r_main["sent"]
            assert fake.chunks[-1] == b"\r"
            assert b"Halbwachs Safety Gate" in fake.chunks[-2]

            fake.chunks.clear()
            r_btw = win.ask_agent_to_explain(ctx_gate, mode="btw", delay_ms=0)
            assert r_btw["ok"] and r_btw["sent"]
            assert fake.chunks[-2].startswith(b"/btw ")
            assert fake.chunks[-1] == b"\r"

            fake.chunks.clear()
            r_pre = win.ask_agent_to_explain(ctx_gate, mode="prefill", delay_ms=0)
            assert r_pre["ok"] and r_pre["sent"]
            assert len(fake.chunks) == 1
            assert fake.chunks[0].endswith(b"My question: ")
        finally:
            type(win.terminal_pane).active_terminal = orig_prop  # type: ignore[assignment]

        # 6. Verify last_explain_context.json + EXPLAIN_REQUESTED SHA-384 trace on disk
        assert (sess.session_dir / "last_explain_context.json").is_file()
        lines = [json.loads(ln) for ln in sess.events_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        ex_rows = [r for r in lines if r.get("phase") == "EXPLAIN_REQUESTED"]
        assert len(ex_rows) == 3
        assert {r["mode"] for r in ex_rows} == {"main", "btw", "prefill"}

        # 7. Sunburst right-click context menu builds wedge-aware menu + Zoom Out + Rome OS
        win.bp_sunburst_dashboard.set_events(lines)
        win.bp_sunburst_dashboard.zoom_path = ("gemma4:e4b",)
        menu = win._on_sunburst_context_menu(
            win.bp_sunburst_dashboard,
            None,
            {"kind": "arc", "arc": {"label": "gemma4:e4b", "path": ("gemma4:e4b",), "count": 1, "share": 1.0, "outcome_key": "escalated"}},
        )
        labels = [mi.get_label() for mi in menu.get_children() if isinstance(mi, Gtk.MenuItem) and mi.get_label()]
        assert "Ask AI Agent to Explain This" in labels
        assert "Zoom Out One Ring" in labels
        assert "Open in GEMZ / Rome OS (Isolated)" in labels
    finally:
        win.destroy()
        pump(timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
        if old_data is None:
            os.environ.pop("CAUSTIC_DATA_DIR", None)
        else:
            os.environ["CAUSTIC_DATA_DIR"] = old_data
