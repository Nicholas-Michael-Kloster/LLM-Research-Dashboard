"""End-to-end & adversarial-payload tests for GEM Model Safety App & Model Rack Integration."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pickle
import stat
import struct
import subprocess
import sys

import pytest

from caustic.gem_app_store_view import FEATURED_APP_IDS, classify_store_category
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_model_safety_app import (
    MODEL_SAFETY_CSS,
    ModelSafetyStore,
    discover_scannable_local_models,
    scan_downloaded_model_safety,
    verdict_to_badge,
)
from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.spatial_layout import (
    AI_AND_WEB_APP_IDS,
    ALL_GEM_PAGE_IDS,
    app_role_cue,
    evaluate_spatial_layout,
)


def _write_minimal_safetensors(path: Path) -> None:
    """Create a valid, minimal clean .safetensors file."""
    hdr = json.dumps({
        "__metadata__": {"format": "pt"},
        "weight": {"dtype": "F32", "shape": [2], "data_offsets": [0, 8]},
    }).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(hdr)) + hdr + b"\x00" * 8)


class _EvilPicklePayload:
    """Benign test stub whose pickle serialization emits a posix.system REDUCE opcode."""

    def __reduce__(self) -> tuple[object, tuple[str]]:
        return (os.system, ("echo simulated_supply_chain_rce",))


def test_model_safety_css_hygiene_and_verdict_badges() -> None:
    assert "background-color" not in MODEL_SAFETY_CSS.lower()
    assert "\u2014" not in MODEL_SAFETY_CSS
    src_p = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_model_safety_app.py"
    assert "\u2014" not in src_p.read_text(encoding="utf-8")

    assert verdict_to_badge("PASS_CLEAN_CONTROLS") == "SAFE"
    assert verdict_to_badge("PASS_CLEAN_CONTROLS_WEIGHTS_MODIFIED") == "SAFE"
    assert verdict_to_badge("WARN_LOAD_TIME_HYGIENE") == "WARN"
    assert verdict_to_badge("CRITICAL_LOAD_TIME_PAYLOAD") == "QUARANTINE"
    assert verdict_to_badge("CRITICAL_TEMPLATE_INJECTION") == "QUARANTINE"
    assert verdict_to_badge("") == "UNSCANNED"


def test_scan_clean_vs_malicious_downloaded_models_and_0600_ledger(tmp_path: Path) -> None:
    store_file = tmp_path / "safety_receipts.json"

    # 1. Clean downloaded safetensors model directory -> SAFE
    clean_dir = tmp_path / "clean_model"
    clean_dir.mkdir()
    _write_minimal_safetensors(clean_dir / "model.safetensors")
    (clean_dir / "config.json").write_text(json.dumps({"model_type": "qwen2", "hidden_size": 128}), encoding="utf-8")

    res_clean = scan_downloaded_model_safety(
        model_path=clean_dir,
        spec="hf/Frontal-Lobe/clean-demo",
        repo_id="Frontal-Lobe/clean-demo",
        skip_live=True,
        store_path=store_file,
    )
    assert res_clean["ok"] is True
    assert res_clean["badge"] == "SAFE"
    assert res_clean["safe_to_use"] is True
    assert res_clean["critical_findings"] == 0
    assert len(res_clean["receipt_sha384"]) == 96
    assert stat.S_IMODE(store_file.stat().st_mode) == 0o600

    # 2. Malicious downloaded PyTorch pickle RCE payload -> QUARANTINE (CRITICAL_LOAD_TIME_PAYLOAD)
    evil_dir = tmp_path / "evil_pickle_model"
    evil_dir.mkdir()
    (evil_dir / "pytorch_model.bin").write_bytes(pickle.dumps(_EvilPicklePayload()))
    (evil_dir / "config.json").write_text(
        json.dumps({"model_type": "custom", "auto_map": {"AutoModel": "modeling_evil.EvilModel"}}),
        encoding="utf-8",
    )

    res_evil = scan_downloaded_model_safety(
        model_path=evil_dir,
        spec="hf/untrusted/evil-pickle",
        repo_id="untrusted/evil-pickle",
        skip_live=True,
        store_path=store_file,
    )
    assert res_evil["ok"] is True
    assert res_evil["badge"] == "QUARANTINE"
    assert res_evil["safe_to_use"] is False
    assert res_evil["verdict"] == "CRITICAL_LOAD_TIME_PAYLOAD"
    assert res_evil["l0_critical"] >= 1
    assert len(res_evil["findings"]) >= 1

    # 3. Receipt ledger lookup by alias keys + auto-scan policy toggle
    st = ModelSafetyStore(store_path=store_file)
    assert st.lookup("hf/Frontal-Lobe/clean-demo")["badge"] == "SAFE"
    assert st.lookup("untrusted/evil-pickle")["badge"] == "QUARANTINE"
    assert len(st.list_history()) == 2
    assert st.auto_scan_downloads is True
    assert st.set_auto_scan_downloads(False) is False
    assert ModelSafetyStore(store_path=store_file).auto_scan_downloads is False


def test_discover_local_models_attaches_persisted_safety_badges(tmp_path: Path) -> None:
    store_file = tmp_path / "safety_receipts.json"
    mdir = tmp_path / "models" / "Frontal-Lobe__demo-gguf"
    mdir.mkdir(parents=True)
    gguf_file = mdir / "demo-q4.gguf"
    gguf_file.write_bytes(b"NOT_A_REAL_GGUF_STUB")
    (mdir / "manifest.json").write_text(json.dumps({"repo": "Frontal-Lobe/demo-gguf"}), encoding="utf-8")

    # Before scan -> UNSCANNED
    before = discover_scannable_local_models(models_dir=tmp_path / "models", hf_cache_dir=tmp_path / "no_hub", store_path=store_file, include_ollama=False)
    assert len(before) == 1
    assert before[0]["badge"] == "UNSCANNED"

    # Record a SAFE receipt for the model -> discover picks up SAFE badge immediately
    ModelSafetyStore(store_path=store_file).record_scan(
        {"badge": "SAFE", "verdict": "PASS_CLEAN_CONTROLS", "receipt_sha384": "b" * 96, "timestamp_utc": "2026-12-30T00:00:00Z"},
        keys=[f"gguf/{gguf_file.name}", str(gguf_file.resolve())],
    )
    after = discover_scannable_local_models(models_dir=tmp_path / "models", hf_cache_dir=tmp_path / "no_hub", store_path=store_file, include_ollama=False)
    assert after[0]["badge"] == "SAFE"
    assert after[0]["receipt_sha384"] == "b" * 96


def test_model_safety_catalog_icons_spatial_pt_and_cli(tmp_path: Path) -> None:
    assert "model_safety" in GEM_APP_BY_ID
    spec = GEM_APP_BY_ID["model_safety"]
    assert spec.page == 3
    assert "model_safety" in AI_AND_WEB_APP_IDS
    assert "model_safety" in ALL_GEM_PAGE_IDS
    assert "model_safety" in FEATURED_APP_IDS
    assert classify_store_category("model_safety") == "System & Privacy"
    assert app_role_cue("model_safety") == "Weight Security"
    assert any(s.id == "model_safety" for s in filter_app_catalog("model safety"))
    assert "model_safety" in PANEL_PT_BY_ID
    assert normalize_panel_id("model_safety") == "model_safety"

    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("model_safety", spec.accent, size=36, scale=2, pack_id=pack.id)
        assert surf.get_width() == 72 and surf.get_height() == 72
        assert any(b != 0 for b in bytes(surf.get_data()))

    spatial = evaluate_spatial_layout()
    assert spatial["laws_passed_count"] == 9
    assert spatial["all_invariants_passed"] is True

    # CLI end-to-end: scan clean dir -> receipts -> policy -> demo
    clean_dir = tmp_path / "cli_clean"
    clean_dir.mkdir()
    _write_minimal_safetensors(clean_dir / "weights.safetensors")
    st_path = tmp_path / "cli_safety.json"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src")

    for argv, check_fn in (
        (["scan", str(clean_dir), "--store", str(st_path), "--json"], lambda d: d["badge"] == "SAFE"),
        (["receipts", "--store", str(st_path), "--json"], lambda d: d["count"] == 1),
        (["policy", "--auto-scan", "off", "--store", str(st_path), "--json"], lambda d: d["auto_scan_downloads"] is False),
        (["demo", "--json"], lambda d: d["badge"] == "QUARANTINE" and d["l2_triggers"] >= 1),
    ):
        proc = subprocess.run(
            [sys.executable, "-m", "caustic.cli", "model-safety", *argv],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        data = json.loads(proc.stdout)
        assert data["ok"] is True
        assert check_fn(data)


def test_gtk_window_model_safety_app_and_model_rack_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_ms")
    win = CausticWindow(sess)
    try:
        # 1. Activate Model Safety app directly
        win.activate_shell_app("model_safety")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "model_safety"
        assert win.bp_page_title_lbl.get_text() == "Model Safety"

        msv = win.gem_model_safety_view
        msv.store_path = tmp_path / "ui_safety.json"
        msv.store = ModelSafetyStore(store_path=msv.store_path)

        # Scan clean directory -> SAFE
        clean_dir = tmp_path / "ui_clean"
        clean_dir.mkdir()
        _write_minimal_safetensors(clean_dir / "model.safetensors")
        r_clean = msv.scan_target(model_path=clean_dir, spec="gguf/clean-demo.gguf", synchronous=True)
        assert r_clean is not None and r_clean["badge"] == "SAFE"
        assert msv.verdict_badge.get_text() == "SAFE"

        # Scan malicious pickle directory -> QUARANTINE
        evil_dir = tmp_path / "ui_evil"
        evil_dir.mkdir()
        (evil_dir / "pytorch_model.bin").write_bytes(pickle.dumps(_EvilPicklePayload()))
        r_evil = msv.scan_target(model_path=evil_dir, spec="gguf/evil-demo.gguf", synchronous=True)
        assert r_evil is not None and r_evil["badge"] == "QUARANTINE"
        assert msv.verdict_badge.get_text() == "QUARANTINE"

        # Run deterministic 4-layer sleeper demo
        demo_res = msv.run_offline_demo()
        assert demo_res["badge"] == "QUARANTINE"

        # Switch across all 4 tabs cleanly
        for tab in ("installed", "receipts", "policy", "scan"):
            msv.set_tab(tab)
            assert msv.stack.get_visible_child_name() == tab

        # 2. Model Rack (`models`) Scan Safety integration!
        win.activate_shell_app("models")
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "rack"
        win._rack_rows_cache = [{"spec": "gguf/clean-demo.gguf", "name": "clean-demo.gguf", "path": str(clean_dir), "source": "Local GGUF"}]
        win.rack_store.clear()
        win.rack_store.append(["gguf/clean-demo.gguf", "clean-demo.gguf", "qwen", "FITS", "installed", "Local GGUF", "0.1"])
        win._rack_selected_spec = "gguf/clean-demo.gguf"
        win._rebuild_rack_cards()

        # Clicking Scan Safety in Model Rack jumps to Model Safety & runs the scan
        r_rack = win.rack_scan_safety()
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "model_safety"
        assert r_rack is not None and r_rack["badge"] == "SAFE"

        # 3. Offloading model_safety cleanly releases live panel memory
        off_store = tmp_path / "offloaded.json"
        assert win.offload_shell_app("model_safety", store_path=off_store) is True
        assert win._is_panel_loaded("model_safety") is False
        assert win.restore_shell_app("model_safety", store_path=off_store) is True
    finally:
        win.destroy()
        pump(timeout=0.05)
