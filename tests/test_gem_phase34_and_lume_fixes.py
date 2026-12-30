"""Tests for Vault #21 (5 Lume Voice Fixes), Phase 3 (4-OS Ed25519 Fleet Enrollment),
and Phase 4 (Nested Wayland/Xephyr GEM Session, D-Bus, Watchdog, & eBPF-LSM Lease).
"""
from __future__ import annotations

import array
import json
import math
import os
from pathlib import Path
from unittest import mock

import pytest

from caustic.gem_fleet_control import (
    FLEET_CONTROL_CONTRACT,
    enroll_four_os_fleet,
    load_fleet_enrollment_ledger,
    probe_pixel7_adb_attestation,
    verify_sister_mono_loopback_firewall,
)
from caustic.gem_linux_symbiote import (
    LINUX_SYMBIOTE_CONTRACT,
    discover_linux_desktop_apps,
    generate_wayland_session_kit,
    launch_linux_desktop_app,
    launch_nested_gem_session,
    list_open_toplevel_windows,
    run_symbiotic_watchdog,
    sample_linux_hardware_dials,
    verify_ebpf_lsm_policy_lease,
)
from caustic.gem_unified_spine import GemUnifiedSpine
from caustic.lume_accessibility import (
    LUME_SAMPLE_RATE,
    LumeDspBridge,
    classify_voice_family,
    split_spoken_chunks,
    synthesize_chunk_wav,
)


def test_vault21_c99_auto_leveler_and_fast_chunking() -> None:
    # Defect #5: first_max_chars lowered to 60 for ~2x faster TTFA
    chunks = split_spoken_chunks(
        "Nuclide Research GEM accessibility check complete. Second sentence streams seamlessly."
    )
    assert len(chunks) >= 2
    assert len(chunks[0]) <= 65

    # Defect #4: C99 auto-leveler lifts quiet Pocket Marius (-31 dBFS) near -20 dBFS without clipping
    dsp = LumeDspBridge(sample_rate=LUME_SAMPLE_RATE)
    dsp.configure(eq_bands=(0.0, 0.0, 0.0, 0.0, 0.0), effect="flat", spatial_3d=False, limiter=True)
    for _ in range(6):
        buf = array.array(
            "f",
            (
                v
                for i in range(4096)
                for v in (
                    0.04 * math.sin(2.0 * math.pi * 440.0 * i / LUME_SAMPLE_RATE),
                    0.04 * math.sin(2.0 * math.pi * 440.0 * i / LUME_SAMPLE_RATE),
                )
            ),
        )
        dsp.process_stereo_f32(buf)
    tel = dsp.get_telemetry()
    assert tel["native_c99"] is True
    assert -23.0 < tel["rms_db"] < -16.0
    assert tel["peak_db"] <= -0.95

    # Defect #3: heavy CPU voices tagged explicitly as heavy latency tier
    for heavy_vid in ("chatterbox:clara", "qwen3:serena", "orpheus:tara"):
        _fam, is_loc, tier = classify_voice_family(heavy_vid)
        assert is_loc is True
        assert tier == "heavy"


def test_vault21_kokoro_8766_audio_b64_fast_path() -> None:
    import base64

    fake_wav = b"RIFF" + b"\x00" * 100
    payload = json.dumps({"voice": "zoe", "audio_b64": base64.b64encode(fake_wav).decode("ascii")}).encode("utf-8")

    class _FakeResp:
        headers = {"Content-Type": "application/json"}

        def read(self) -> bytes:
            return payload

        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    with mock.patch("urllib.request.urlopen", return_value=_FakeResp()):
        wav_b, backend, err = synthesize_chunk_wav("Fast path test.", "KokoroLocal-3D", warm_autostart=False)
    assert err == ""
    assert backend == "zoe_voice_8766"
    assert wav_b == fake_wav


def test_phase3_four_os_ed25519_fleet_enrollment_and_mono_firewall(tmp_path: Path) -> None:
    fw = verify_sister_mono_loopback_firewall()
    assert fw["gate"] == "sister_mono_loopback_firewall"
    assert fw["ok"] is True

    adb_info = probe_pixel7_adb_attestation(timeout=2.0)
    assert adb_info["auto_flash_allowed"] is False

    spine = GemUnifiedSpine(spine_dir=tmp_path / "fleet_spine")
    ledger_p = tmp_path / "fleet_enrollment.json"
    rec = enroll_four_os_fleet(
        spine,
        run_rtl_lint=False,
        run_ed25519_proof=True,
        probe_adb=True,
        emit_to_session=False,
        ledger_path=ledger_p,
    )
    assert rec["contract"] == FLEET_CONTROL_CONTRACT
    assert rec["targets_total"] == 4
    assert rec["enrolled_count"] == 4
    assert rec["all_enrolled"] is True
    assert rec["mono_firewall"]["ok"] is True
    assert len(rec["enrollment_sha384"]) == 96
    assert ledger_p.is_file()

    loaded = load_fleet_enrollment_ledger(ledger_p)
    assert loaded["enrollment_sha384"] == rec["enrollment_sha384"]
    assert spine.verify_wal_chain()["ok"] is True


def test_phase4_symbiote_watchdog_ebpf_lease_and_nested_session(tmp_path: Path) -> None:
    dials = sample_linux_hardware_dials()
    assert dials["contract"] == LINUX_SYMBIOTE_CONTRACT
    assert "dbus_tools" in dials
    assert "Xephyr" in dials["compositors"]

    kit = generate_wayland_session_kit(tmp_path / "wayland_kit")
    wd_txt = (tmp_path / "wayland_kit" / "systemd-user" / "gem-symbiote-watchdog.service").read_text(encoding="utf-8")
    assert "Type=notify" in wd_txt
    assert "WatchdogSec=15" in wd_txt
    assert "unify watchdog" in wd_txt
    assert kit["ubuntu_fallback_preserved"] is True

    spine = GemUnifiedSpine(spine_dir=tmp_path / "sym_spine")
    lease = verify_ebpf_lsm_policy_lease(spine=spine, lease_path=tmp_path / "ebpf_lease.json")
    assert lease["ebpf_source_present"] is True
    assert lease["gcc_host_shim_syntax_ok"] is True
    assert len(lease["lease_sha384"]) == 96

    wd = run_symbiotic_watchdog(spine=spine, interval_s=0.2, max_ticks=1, emit_to_session=False)
    assert wd["ok"] is True
    assert wd["ticks"] == 1

    nested = launch_nested_gem_session(kit_dir=tmp_path / "nested_kit", dry_run=True)
    assert nested["ok"] is True
    assert nested["dry_run"] is True
    assert nested["backend"] in ("labwc", "Xephyr")
    assert nested["ubuntu_fallback_preserved"] is True

    apps = discover_linux_desktop_apps(limit=10)
    if apps:
        dry_launch = launch_linux_desktop_app(apps[0].desktop_id, dry_run=True)
        assert dry_launch["ok"] is True
        assert dry_launch["argv"]

    wins = list_open_toplevel_windows()
    assert "windows" in wins


def test_phase3_gtk_rome_os_enroll_button() -> None:
    if not os.environ.get("DISPLAY"):
        pytest.skip("No DISPLAY available for GTK3 test")
    from caustic.gem_rome_os_view import GemRomeOsView

    view = GemRomeOsView(get_session_id=lambda: "phase3-test", enable_webkit=False)
    assert view._enroll_fleet_btn is not None
    assert view._enroll_fleet_btn.get_label() == "Enroll 4-OS (Ed25519)"
