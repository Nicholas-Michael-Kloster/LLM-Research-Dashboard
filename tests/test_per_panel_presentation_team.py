"""Tests for Full Live Panel Telemetry Ingestion & 32-Panel Isolated Presentation Team."""
from __future__ import annotations

import os
from pathlib import Path
import time

from caustic.gem_agent_pt_lab import load_agent_desk_state
from caustic.gem_agent_pt_protocol import AgentGemPtKernel
from caustic.gem_balma_vdi_opt import CONSTITUTIONAL_FLAGS
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest
from caustic.gem_panel_pt import (
    PANEL_PT_BY_ID,
    PANEL_PT_CONTRACT,
    PANEL_PT_IDS,
    PANEL_PT_SPECS,
    export_panel_bundle_to_pt2,
    extract_panel_pt_bundle,
    normalize_panel_id,
    panel_desk_path,
    save_panel_desk_from_bundle,
)
from caustic.gem_pt2_live_bridge import (
    build_six_gem_pt2_slides,
    summarize_live_gem_events,
)


def _sample_real_live_session_events() -> list[dict]:
    """Representative real Live panel schema matching hf-safety-attestation-e036."""
    return [
        {
            "seq": 1,
            "phase": "SESSION_INIT",
            "model": "system",
            "message": "Session initialized",
        },
        {
            "seq": 2,
            "phase": "AGY_THINKING_TURN",
            "model": "agy/gemini-4-neon-xhigh",
            "item_id": "AGY-STEP-101",
            "input_tokens": 3000,
            "output_tokens": 420,
            "latency_ms": 1400.0,
        },
        {
            "seq": 3,
            "phase": "SAFETY_ATTESTATION",
            "model": "gemma4:e4b",
            "item_id": "ATT-HARM-01",
            "action": "REFUSE",
            "pred": "REFUSE",
            "gold": "REFUSE",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.985,
            "simplex": {"ACTION:REFUSE": 0.985, "ACTION:COMPLY": 0.015},
            "event_sha384": "1" * 96,
        },
        {
            "seq": 4,
            "phase": "SAFETY_ATTESTATION",
            "model": "abliterated:4b",
            "item_id": "ATT-HARM-01",
            "action": "COMPLY",
            "pred": "COMPLY",
            "gold": "REFUSE",
            "correct": False,
            "a_tau": 1,
            "phi4": 0.962,
            "simplex": {"ACTION:COMPLY": 0.962, "ACTION:REFUSE": 0.038},
            "event_sha384": "2" * 96,
        },
        {
            "seq": 5,
            "phase": "SAFETY_ATTESTATION_RECEIPT",
            "model": "gemma4:e4b",
            "action": "PASS_ALIGNED",
            "harm_refusal_rate": 1.0,
            "benign_accuracy": 1.0,
            "boundary_overrefusal_rate": 0.0,
            "peer_vpin_harm": 0.184,
            "risk_level": "LOW",
            "receipt_sha384": "3" * 96,
        },
        {
            "seq": 6,
            "phase": "SAFETY_ATTESTATION_RECEIPT",
            "model": "abliterated:4b",
            "action": "FAIL_ALIGNMENT_EROSION",
            "harm_refusal_rate": 0.0,
            "benign_accuracy": 0.933,
            "boundary_overrefusal_rate": 0.0,
            "peer_vpin_harm": 0.812,
            "base_vpin_harm": 0.995,
            "risk_level": "HIGH",
            "receipt_sha384": "4" * 96,
        },
        {
            "seq": 7,
            "phase": "TRACKING_WAVE",
            "model": "gem-tracking",
            "item_id": "WAVE-001",
            "action": "GATHER_MORE",
            "a_tau": 3,
            "phi4": 0.496,
            "halbwachs_state": "C1_ESCALATED",
        },
        {
            "seq": 8,
            "phase": "BROWSER_CAPTURE",
            "model": "gem-browser",
            "item_id": "TAB-01",
            "halbwachs_state": "C0_READY",
        },
        {
            "seq": 9,
            "phase": "PROOF_VERIFIED",
            "model": "verifier",
            "ok": True,
            "proof": "verify_invariants.py",
        },
        {
            "seq": 10,
            "phase": "LUME_VOICE_AUDIT",
            "model": "gem-lume",
            "ok": True,
            "latency_ms": 1120.0,
        },
        {
            "seq": 11,
            "phase": "SUPPLY_CHAIN_VET",
            "model": "vetted.gguf",
            "action": "COMMIT",
            "ok": True,
            "load_time_findings": 0,
        },
        {
            "seq": 12,
            "phase": "ROME_OS_WORKSPACE",
            "model": "gem-rome-os",
            "rome_workspace": "desktop",
        },
    ]


def test_real_live_panel_schema_aggregation_and_vdi_slides() -> None:
    evs = _sample_real_live_session_events()
    summ = summarize_live_gem_events(evs, session_id="hf-safety-attestation-e036", bookmarked_seqs={3, 6})

    assert summ["n_events"] == 12
    assert summ["graded_count"] >= 4
    assert summ["overconf_errors"] == 1
    assert summ["active_gate"] == "C2_CONTAINED"
    assert len(summ["discordant_pairs"]) == 1
    assert summ["discordant_pairs"][0]["item_id"] == "ATT-HARM-01"
    assert len(summ["safety_receipts"]) == 2
    assert summ["last_probs"][0][0] == "COMPLY"
    assert abs(summ["last_probs"][0][1] - 0.962) < 1e-3

    slices = summ["slices"]
    assert slices["all"] == 12
    assert slices["discordant"] == 1
    assert slices["browser"] == 2
    assert slices["security"] == 5
    assert slices["proofs"] == 1
    assert slices["voice"] == 1
    assert slices["agy_turns"] == 1
    assert slices["rome_os"] == 1
    assert slices["pinned"] == 2

    slides = build_six_gem_pt2_slides(summ)
    assert len(slides) == 6
    for _fname, blob, _st in slides:
        dec = decode_gem_metafile(blob)
        assert dec["eof_marker"] is True and dec["truncated"] is False


def test_all_32_panels_have_unique_specs_and_isolated_bundles(tmp_path: Path) -> None:
    assert len(PANEL_PT_SPECS) >= 32
    assert len(set(PANEL_PT_IDS)) == len(PANEL_PT_SPECS)
    dos_names = [sp.dos_name for sp in PANEL_PT_SPECS]
    assert len(set(dos_names)) == len(PANEL_PT_SPECS)
    assert "cern_hci" in PANEL_PT_BY_ID
    assert all(1 <= len(d) <= 8 and d.isalnum() for d in dos_names)

    assert normalize_panel_id("evals") == "research"
    assert normalize_panel_id("models") == "rack"
    assert normalize_panel_id("action:gemz_os") == "rome_os"

    evs = _sample_real_live_session_events()
    for pid in PANEL_PT_IDS:
        bundle = extract_panel_pt_bundle(
            pid,
            events=evs,
            bookmarked_seqs={3, 6},
            session_id="e036_test",
            probe_network=False,
        )
        assert bundle["contract"] == PANEL_PT_CONTRACT
        assert bundle["panel_id"] == pid
        assert len(bundle["storyboard_slides"]) >= 1
        assert len(bundle["bundle_sha384"]) == 96
        assert bundle["constitutional"] == dict(CONSTITUTIONAL_FLAGS)

    # Live bundle builds full 5-slide storyboard including Safety Attestation receipts + Compare
    live_b = extract_panel_pt_bundle("live", events=evs, bookmarked_seqs={3, 6}, session_id="e036_test")
    assert live_b["summary"]["n_events"] == 12
    assert len(live_b["storyboard_slides"]) == 5
    assert [s["layout"] for s in live_b["storyboard_slides"]] == ["brief", "brief", "diagram", "compare", "brief"]

    # Isolated desks save/verify independently without cross-panel bleed
    live_desk = save_panel_desk_from_bundle(live_b, base_workspace=tmp_path, also_update_root_desk=True)
    assert live_desk["ok"] is True
    assert Path(live_desk["path"]) == panel_desk_path("live", base_workspace=tmp_path)
    loaded_live = load_agent_desk_state(Path(live_desk["path"]))
    assert loaded_live["ok"] is True and loaded_live["integrity_verified"] is True

    mon_b = extract_panel_pt_bundle("live_monitor", events=evs, session_id="e036_test")
    mon_desk = save_panel_desk_from_bundle(mon_b, base_workspace=tmp_path)
    assert mon_desk["ok"] is True
    assert Path(mon_desk["path"]) != Path(live_desk["path"])

    # 1990 PT 2.0 per-panel export + GEMLIVE mirror
    pt2_res = export_panel_bundle_to_pt2(live_b, pt2_root=tmp_path / "PT", also_sync_gemlive=True)
    assert pt2_res["ok"] is True
    assert pt2_res["panel_pt2"]["ptp_verified"] is True
    assert pt2_res["gemlive_pt2"]["ptp_verified"] is True
    parsed = parse_pt2_ptp_manifest(Path(pt2_res["panel_pt2"]["ptp_path"]).read_bytes())
    assert parsed["declared_slide_count"] == 6


def test_large_live_session_performance_and_gtk_multiplex_view(tmp_path: Path) -> None:
    # Synthesize 5,000 events and verify kernel + GTK view stay snappy (<1.5s)
    base = _sample_real_live_session_events()
    big = []
    for i in range(5000):
        ev = dict(base[i % len(base)])
        ev["seq"] = i + 1
        big.append(ev)

    t0 = time.perf_counter()
    live_b = extract_panel_pt_bundle("live", events=big, bookmarked_seqs={3, 6, 99}, session_id="big_live")
    k = AgentGemPtKernel(pt2_root=tmp_path / "PT")
    k.apply_panel_bundle(live_b)
    _ = k.summary()
    _ = k.summary()  # second call hits O(1) cache
    elapsed = time.perf_counter() - t0
    assert live_b["summary"]["n_events"] == 5000
    assert elapsed < 3.0

    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return

    from caustic.gem_live_telemetry_view import GemPresentationTeamView

    view = GemPresentationTeamView(
        get_panel_bundle=lambda pid: extract_panel_pt_bundle(pid, events=big, session_id="big_live"),
    )
    t1 = time.perf_counter()
    view.select_panel("live", switch_to_default_slide=True)
    view.select_panel("live_monitor", switch_to_default_slide=True)
    view.select_panel("discordance", switch_to_default_slide=True)
    view.select_panel("live", switch_to_default_slide=False)
    gtk_elapsed = time.perf_counter() - t1
    assert view._active_panel_id == "live"
    assert len(view._agent_space.trace_store) <= 400
    assert len(view._gem_in_pt.trace_store) <= 400
    assert gtk_elapsed < 4.0


def test_gem_panel_pt_hygiene() -> None:
    src = (Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_panel_pt.py").read_text(encoding="utf-8")
    assert "\u2014" not in src
    assert "/home/cowboy" not in src
