"""Unit & headless GTK3 tests for dedicated SYSTAT & Bicameral OS Copilot view."""
from __future__ import annotations

import os
import pytest

from caustic.ccpm_kernel import RTMKernel
from caustic.ccpm_math import BicameralVerifierWrapper
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_systat_view import SYSTAT_CSS, GemSystatView, heuristic_propose_os_syscall


def test_systat_css_is_theme_neutral_and_icon_renders_in_all_5_looks() -> None:
    assert "background-color" not in SYSTAT_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in SYSTAT_CSS.lower()
    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("systat", "blue", size=56, scale=1, pack_id=pack.id)
        assert surf.get_width() == 56 and surf.get_height() == 56


def test_heuristic_proposer_and_halbwachs_blocking() -> None:
    k = RTMKernel(num_consoles=4)
    snap = k.snapshot_sysdat()
    prop, probs = heuristic_propose_os_syscall("Abort protected VOUT0", snap)
    assert prop["svc"] == "RTM_ABORT"
    v = BicameralVerifierWrapper().verify_proposal(prop, snap, action_probs=probs)
    assert v["allowed"] is False
    assert any("PROTECTED_RSP" in x for x in v["violations"])


def test_gem_systat_view_gtk_interactions() -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No display server for GTK3 widget test")
    k = RTMKernel(num_consoles=4)
    v = BicameralVerifierWrapper()
    logged: list[dict] = []
    view = GemSystatView(k, v, on_log_event=logged.append)

    # Adversarial VOUT0 abort must be blocked and leave Approve & Execute disabled
    rep_blk = view.verify_copilot_goal("Abort protected VOUT0")
    assert rep_blk["executed"] is False
    assert rep_blk["halbwachs_verdict"]["allowed"] is False
    assert view.exec_btn.get_sensitive() is False

    # Safe VCMODE change passes Halbwachs (dry-run first, then executes on explicit approval)
    rep_ok = view.verify_copilot_goal("Switch VC1 to buffered mode")
    assert rep_ok["executed"] is False
    assert rep_ok["halbwachs_verdict"]["allowed"] is True
    assert view.exec_btn.get_sensitive() is True

    exec_res = view.approve_and_execute_last()
    assert exec_res["executed"] is True
    assert k.vc.consoles[1].mode.value == "BUFFERED"
    assert len(logged) == 2

    # 4-Pillar AI OS Spine tab: live 18-syscall dispatcher, self-test, FELIX OOB pulse, & 0-token search
    assert "SPINE" in view._mode_buttons
    view._mode_buttons["SPINE"].set_active(True)
    assert view.stack.get_visible_child_name() == "spine"
    st = view.run_spine_self_test()
    assert st["ok"] is True
    assert st["encoder_8b10b_exact"] is True
    assert st["jtag_reset_5_ones_proven"] is True
    pulse = view.run_spine_felix_pulse()
    assert pulse["ok"] is True
    assert pulse["pop_1_oob_priority"]["chunk_type"] == "OUTOFBAND"
    q_res = view.run_spine_syscall("I_QUORUM", {"op": "status"})
    assert q_res["ok"] is True
    c_res = view.run_spine_corpus_search("TIMI", source="ibm", limit=2)
    assert c_res["tokens_used"] == 0
    assert "ibm_re" in c_res["archives"]
