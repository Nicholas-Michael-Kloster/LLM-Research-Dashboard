"""Unit and integration verification for the GEM Model Tomography Observatory."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.request

import pytest

from caustic.explain_anything import build_tomography_explain_context
from caustic.gem_tomography_engine import (
    TOMOGRAPHY_CONTRACT,
    answer_tomography_question,
    build_tomography_snapshot,
    compute_simplex_metrics,
    export_tomography_obj,
    get_architecture_atlas,
    inspect_local_gguf_vault,
)
from caustic.gem_tomography_variants import (
    DEFAULT_VARIANT_ID,
    SIMPLEST_VARIANT_ID,
    TOMOGRAPHY_VARIANTS,
    VARIANTS_CONTRACT,
    VARIANT_FAMILIES,
    explain_tomography_target,
    find_variant,
    get_variants_catalog,
    match_variant_from_question,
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
    for fname in ("index.html", "tomography.js", "tomography_variants.js"):
        txt = (TOMOGRAPHY_ASSETS_DIR / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt
    for py_path in (
        Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_tomography_engine.py",
        Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_tomography_variants.py",
        Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_tomography_view.py",
    ):
        assert "\u2014" not in py_path.read_text(encoding="utf-8")


def test_100_variants_catalog_parity_and_copilot_switching() -> None:
    cat = get_variants_catalog()
    assert cat["ok"] is True
    assert cat["contract"] == VARIANTS_CONTRACT
    assert cat["count"] == 100
    assert len(TOMOGRAPHY_VARIANTS) == 100
    assert len(VARIANT_FAMILIES) == 10
    assert cat["default_variant_id"] == DEFAULT_VARIANT_ID == "v031"
    assert cat["simplest_variant_id"] == SIMPLEST_VARIANT_ID == "v001"

    ids = [v["id"] for v in TOMOGRAPHY_VARIANTS]
    names = [v["name"] for v in TOMOGRAPHY_VARIANTS]
    renderers = [v["renderer"] for v in TOMOGRAPHY_VARIANTS]
    assert len(set(ids)) == 100
    assert len(set(names)) == 100
    assert len(set(renderers)) == 100
    assert [v["number"] for v in TOMOGRAPHY_VARIANTS] == list(range(1, 101))

    # Every 2D renderer key and 3D alt scene key must exist in tomography_variants.js
    js_var = (TOMOGRAPHY_ASSETS_DIR / "tomography_variants.js").read_text(encoding="utf-8")
    for v in TOMOGRAPHY_VARIANTS:
        assert 1 <= v["clarity_level"] <= 5
        if v["engine"] == "2d_canvas":
            assert f"{v['renderer']}(" in js_var, f"Missing 2D renderer {v['renderer']}"
        elif v["engine"] == "3d_scene":
            assert v["renderer"] in js_var, f"Missing 3D scene builder {v['renderer']}"

    # Lookup & Co-Pilot natural-language switching
    assert find_variant(1)["id"] == "v001"
    assert find_variant("v100")["name"] == "Swellmark Optical Prism Bandpass"
    assert match_variant_from_question("this is too confusing, make it simpler")["id"] == "v001"
    assert match_variant_from_question("show me the subway map")["id"] == "v021"
    assert match_variant_from_question("switch to CERN calorimeter")["id"] == "v081"
    assert match_variant_from_question("open variant 42")["id"] == "v042"
    assert match_variant_from_question("show zen sand garden")["id"] == "v099"

    snap = build_tomography_snapshot(_sample_events(), session_id="s-var", tau=0.12)
    ans = answer_tomography_question("this is confusing, give me a plain english view", snap)
    assert ans["directives"]["variant_id"] == "v001"
    assert "Traffic-Light" in ans["answer"]


def test_right_click_explain_local_endpoint_and_secret_redaction() -> None:
    snap = build_tomography_snapshot(_sample_events(), session_id="s-exp", tau=0.12)

    exp_attn = explain_tomography_target({"kind": "assembly", "key": "attn_hemi"}, snapshot=snap)
    assert exp_attn["ok"] is True
    assert "Self-Attention" in exp_attn["plain_english"]
    assert "A_tau=" in exp_attn["live_readout"]
    assert "\u2014" not in json.dumps(exp_attn)

    exp_v = explain_tomography_target({"kind": "variant", "variant_id": "v001"}, snapshot=snap)
    assert "Traffic-Light" in exp_v["title"]

    # GUARD.ACC redaction on right-click tomography context capsule
    syn_aws = "AKIA" + "IOSFODNN7EXAMPLE"
    syn_canary = "ZOE-CANARY-" + "ABCDEF1234567890"
    ctx = build_tomography_explain_context(
        None,
        {"kind": "selection", "label": "Leaked Selection", "selected_text": f"token {syn_aws} {syn_canary}"},
        snapshot=snap,
    )
    raw = json.dumps(ctx)
    assert syn_aws not in raw
    assert syn_canary not in raw
    assert ctx["redacted_secret_hits"] >= 2
    assert "\u2014" not in raw

    # Live HTTP server /api/variants, /assets/tomography_variants.js, and /api/explain-local
    srv = GemTomographyServer(lambda: {"events": _sample_events(), "session_id": "srv-exp"})
    url = srv.start()
    try:
        with urllib.request.urlopen(f"{url}/api/variants", timeout=5) as resp:
            vcat = json.loads(resp.read().decode("utf-8"))
            assert vcat["ok"] is True and vcat["count"] == 100

        with urllib.request.urlopen(f"{url}/assets/tomography_variants.js", timeout=5) as resp:
            assert b"__TOMOGRAPHY_VARIANTS" in resp.read()

        req = urllib.request.Request(
            f"{url}/api/explain-local",
            data=json.dumps({"target": {"kind": "assembly", "key": "halbwachs_collar"}, "tau": 0.12}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            ex = json.loads(resp.read().decode("utf-8"))
            assert ex["ok"] is True
            assert "Halbwachs" in ex["title"]
    finally:
        srv.stop()


def test_gtk_live_tomography_view_and_collapsible_raw_rows_drawer() -> None:
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    tmp = Path(tempfile.mkdtemp(prefix="gem_tomo_gtk_"))
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp / "cfg")
    sess = CausticSession(session_dir=tmp / "s")
    for ev in _sample_events():
        sess.append(ev)
    win = CausticWindow(sess, demo_delay_s=0.0, cwd=str(tmp))
    try:
        win.show_all()
        win.activate_shell_app("live")
        pump(timeout=0.25)
        for ev in sess.load_events():
            if not any(int(x.get("seq", -1)) == int(ev.get("seq", -2)) for x in win.events):
                win.ingest(ev, live=False)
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

        # Fill-Bar Flow Navigation Optimizer: pause, step prev/next, step alert, expand/collapse, maximize, latest
        assert hasattr(win, "bp_flow_pause_btn")
        s1 = win.step_bp_flow(-1)
        assert s1 > 0
        assert win.bp_flow_pause_btn.get_active() is True
        s_alert = win.step_bp_alert(+1)
        assert s_alert in (2, 3, 4)
        assert win.toggle_bp_folders_expand(True) is True
        assert win.toggle_bp_folders_expand(False) is False
        assert win.toggle_bp_raw_drawer_size(True) is True
        assert win.toggle_bp_raw_drawer_size(False) is False
        s_last = win.jump_bp_latest()
        assert s_last == 6
        assert win.bp_flow_pause_btn.get_active() is False

        # Right-click Explain Anything bridge from Tomography WebView -> CausticWindow CLI
        res_ex = win._handle_tomography_ui_action({
            "action": "explain",
            "mode": "btw",
            "target": {"kind": "assembly", "key": "lm_head", "label": "Output Simplex Crown"},
        })
        assert res_ex["ok"] is True
        assert res_ex["mode"] == "btw"
        assert (sess.session_dir / "last_explain_context.json").is_file()

        assert win.toggle_bp_raw_drawer(False) is False
        assert win._bp_raw_drawer_open is False
        assert win.bp_raw_drawer_revealer.get_reveal_child() is False
    finally:
        win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
