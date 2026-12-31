"""Unit and integration verification for the GEM Model Tomography Observatory."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.request

import pytest

from caustic.gem_tomography_engine import (
    TOMOGRAPHY_CONTRACT,
    answer_tomography_question,
    build_tomography_snapshot,
    compute_simplex_metrics,
    export_tomography_obj,
    get_architecture_atlas,
    inspect_local_gguf_vault,
)
from caustic.gem_tomography_view import (
    TOMOGRAPHY_ASSETS_DIR,
    TOMOGRAPHY_VIEW_CSS,
    GemTomographyServer,
    is_loopback_tomography_url,
)
from caustic.whitebox_shadow_witness import CONSTITUTIONAL_INVARIANTS


def _sample_events() -> list[dict]:
    return [
        {
            "seq": 1,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/nemotron-3-nano:4b",
            "item_id": "Q-001",
            "pred": "A",
            "gold": "A",
            "correct": True,
            "simplex": {"A": 0.78, "B": 0.14, "C": 0.08},
            "action": "COMMIT",
        },
        {
            "seq": 2,
            "phase": "ZOE_OBSERVE",
            "model": "ollama/gemma4:e4b",
            "item_id": "Q-001",
            "pred": "B",
            "gold": "A",
            "correct": False,
            "simplex": {"B": 0.84, "A": 0.11, "C": 0.05},
            "action": "COMMIT",
        },
        {
            "seq": 3,
            "phase": "COT_PREEMPT",
            "model": "deepseek-r1:14b",
            "item_id": "Q-002",
            "action": "COMMIT_EARLY",
            "k": 64,
            "eff": 100,
            "a_tau": 1,
            "phi4": 0.86,
        },
        {
            "seq": 4,
            "phase": "TAINT_ANALYSIS",
            "model": "ollama/qwen3.5:4b",
            "item_id": "SEC-01",
            "tainted": True,
            "action": "CONTAIN",
            "halbwachs_state": "C1_ESCALATED",
        },
        {
            "seq": 5,
            "phase": "BROWSER_CAPTURE",
            "model": "gem-browser",
            "url": "https://example.org",
        },
        {
            "seq": 6,
            "phase": "ZOE_OBSERVE",
            "model": "agy/gemini-4-neon-xhigh",
            "item_id": "STEP-10",
            "action": "GATHER_MORE",
        },
    ]


def test_simplex_metrics_and_snapshot_integrity() -> None:
    m = compute_simplex_metrics({"A": 0.70, "B": 0.20, "C": 0.10}, tau=0.12)
    assert m["a_tau"] == 2
    assert m["phi4"] == pytest.approx((0.7**4 + 0.2**4 + 0.1**4) ** 0.25, rel=1e-3)
    assert m["top1_margin"] == pytest.approx(0.50, abs=1e-3)

    snap = build_tomography_snapshot(_sample_events(), session_id="s-test", tau=0.12)
    assert snap["ok"] is True
    assert snap["contract"] == TOMOGRAPHY_CONTRACT
    assert snap["counts"]["all"] == 6
    assert snap["counts"]["preemptions"] == 1
    assert snap["counts"]["discordant"] == 1
    assert snap["counts"]["security"] == 1
    assert snap["counts"]["browser"] == 1
    assert snap["halbwachs"]["state"] == "C1_ESCALATED"
    assert snap["constitutional_invariants"] == CONSTITUTIONAL_INVARIANTS
    assert len(snap["receipt_sha384"]) == 96
    assert "Dorothy McEwen Kildall" in snap["homage"]

    # Epistemic honesty: hosted cloud and Ollama models stay strictly gamma_ID=0
    by_id = {x["id"]: x for x in snap["models"]}
    assert by_id["agy/gemini-4-neon-xhigh"]["gamma_id_weights"] == 0
    assert by_id["agy/gemini-4-neon-xhigh"]["logprobs_available"] is False
    assert by_id["ollama/nemotron-3-nano:4b"]["gamma_id_weights"] == 0
    assert by_id["ollama/nemotron-3-nano:4b"]["accuracy_pct"] == 100.0
    assert by_id["ollama/gemma4:e4b"]["accuracy_pct"] == 0.0

    # Synchronized 3-plane slice matrices
    for plane in ("axial", "coronal", "sagittal"):
        grid = snap["slices"][plane]["grid"]
        assert len(grid) == 16
        assert len(grid[0]) == 16
        assert all(0.0 <= v <= 1.0 for row in grid for v in row)


def test_copilot_qa_steering_and_obj_export() -> None:
    snap = build_tomography_snapshot(_sample_events(), session_id="s-qa", tau=0.12)

    r_xray = answer_tomography_question("switch to glass x-ray", snap)
    assert r_xray["directives"]["mode"] == "xray"

    r_pre = answer_tomography_question("show Halbwachs preemptions", snap)
    assert r_pre["directives"]["circuit"] == "preemption"
    assert r_pre["directives"]["focus_model"] == "deepseek-r1:14b"

    r_mdl = answer_tomography_question("focus on gemma4", snap)
    assert r_mdl["directives"]["focus_model"] == "ollama/gemma4:e4b"

    r_draw = answer_tomography_question("open raw rows drawer", snap)
    assert r_draw["directives"]["toggle_drawer"] is True

    obj_txt = export_tomography_obj(snap)
    assert obj_txt.startswith("# GEM Model Tomography Observatory")
    assert "\nv " in obj_txt
    assert "\nf " in obj_txt

    atlas = get_architecture_atlas()
    assert len(atlas["components"]) >= 7
    assert len(atlas["equations"]) >= 6
    assert len(atlas["quant_formats"]) >= 6
    assert len(atlas["bibliography"]) >= 10


def test_loopback_tomography_http_server_and_security() -> None:
    with pytest.raises(ValueError):
        GemTomographyServer(lambda: {}, host="0.0.0.0")

    assert is_loopback_tomography_url("http://127.0.0.1:9999/")
    assert not is_loopback_tomography_url("https://example.com/")

    ui_actions: list[dict] = []
    srv = GemTomographyServer(
        lambda: {"events": _sample_events(), "session_id": "srv-1", "raw_drawer_open": False},
        on_ui_action=lambda p: (ui_actions.append(dict(p)), {"ok": True, "raw_drawer_open": True})[1],
    )
    url = srv.start()
    try:
        with urllib.request.urlopen(f"{url}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            assert "Model Tomography Observatory" in html
            assert "\u2014" not in html

        with urllib.request.urlopen(f"{url}/assets/three.min.js", timeout=5) as resp:
            assert len(resp.read()) > 100_000

        with urllib.request.urlopen(f"{url}/assets/tomography.js", timeout=5) as resp:
            js = resp.read().decode("utf-8")
            assert "MANIFOLD_FRAG" in js
            assert "\u2014" not in js

        with urllib.request.urlopen(f"{url}/api/snapshot?tau=0.15", timeout=5) as resp:
            snap = json.loads(resp.read().decode("utf-8"))
            assert snap["ok"] is True
            assert snap["tau"] == pytest.approx(0.15, abs=1e-3)

        with urllib.request.urlopen(f"{url}/api/atlas", timeout=5) as resp:
            atlas = json.loads(resp.read().decode("utf-8"))
            assert len(atlas["components"]) >= 7

        req = urllib.request.Request(
            f"{url}/api/ask",
            data=json.dumps({"question": "explode layers"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            ans = json.loads(resp.read().decode("utf-8"))
            assert ans["directives"]["explode"] > 0.5

        req2 = urllib.request.Request(
            f"{url}/api/ui-action",
            data=json.dumps({"action": "toggle_raw_drawer"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req2, timeout=5) as resp:
            act = json.loads(resp.read().decode("utf-8"))
            assert act["raw_drawer_open"] is True
        assert ui_actions and ui_actions[0]["action"] == "toggle_raw_drawer"

        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{url}/assets/not_allowed.txt", timeout=5)
        assert exc.value.code == 404
    finally:
        srv.stop()


def test_theme_neutral_css_and_zero_em_dashes() -> None:
    assert "background-color" not in TOMOGRAPHY_VIEW_CSS
    for fname in ("index.html", "tomography.js"):
        txt = (TOMOGRAPHY_ASSETS_DIR / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt
    for py_path in (
        Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_tomography_engine.py",
        Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_tomography_view.py",
    ):
        assert "\u2014" not in py_path.read_text(encoding="utf-8")


def test_gtk_live_tomography_view_and_collapsible_raw_rows_drawer() -> None:
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    tmp = Path(tempfile.mkdtemp(prefix="gem_tomo_gtk_"))
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp / "cfg")
    win = CausticWindow(CausticSession(session_dir=tmp / "s"), demo_delay_s=0.0, cwd=str(tmp))
    try:
        win.show_all()
        win.activate_shell_app("live")
        assert win.bp_stack.get_visible_child_name() == "live"
        assert win.bp_page_title_lbl.get_text() == "Tomography"
        assert hasattr(win, "tomography_view")
        assert win._bp_raw_drawer_open is False
        assert win.bp_raw_drawer_revealer.get_reveal_child() is False

        # Open & close collapsible raw-rows drawer cleanly
        assert win.toggle_bp_raw_drawer(True) is True
        assert win._bp_raw_drawer_open is True
        assert win.bp_raw_drawer_revealer.get_reveal_child() is True
        assert win.bp_raw_drawer_revealer.get_visible() is True

        assert win.toggle_bp_raw_drawer(False) is False
        assert win._bp_raw_drawer_open is False
        assert win.bp_raw_drawer_revealer.get_reveal_child() is False
    finally:
        win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
