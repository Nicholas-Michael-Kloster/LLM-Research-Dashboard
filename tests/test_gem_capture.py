"""Unit, UI, desktop-integration, and live PipeWire A/V tests for GEM Capture."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from caustic.capture_icon import (
    CAPTURE_APP_ID,
    render_gem_capture_icon_png_bytes,
    render_gem_capture_icon_surface,
)
from caustic.desktop_install import capture_desktop_entry_text, install_desktop_integration
from caustic.gem_capture import (
    CONSTITUTIONAL_INVARIANTS,
    CaptureLedger,
    GemCaptureConfig,
    GemCaptureEngine,
    build_audio_meter_pipeline,
    build_pipeline_description,
    db_to_meter_fraction,
    discover_pipewire_audio,
    parse_pw_dump_inventory,
    verify_recording,
)
from caustic.gem_capture_ui import GEM_CAPTURE_CSS


def test_parse_pw_dump_inventory_and_self_filter() -> None:
    sample = [
        {
            "id": 119,
            "info": {
                "props": {
                    "media.class": "Audio/Sink",
                    "node.name": "alsa_output.usb-EarPods.analog-stereo",
                    "node.description": "EarPods Analog Stereo",
                    "object.serial": 550,
                }
            },
        },
        {
            "id": 68,
            "info": {
                "props": {
                    "media.class": "Audio/Sink",
                    "node.name": "alsa_output.pci.speaker",
                    "node.description": "Laptop Speaker",
                    "object.serial": 68,
                }
            },
        },
        {
            "id": 70,
            "info": {
                "props": {
                    "media.class": "Audio/Source",
                    "node.name": "alsa_input.pci.mic1",
                    "node.description": "Digital Microphone",
                    "object.serial": 70,
                }
            },
        },
        {
            "id": 201,
            "info": {
                "props": {
                    "media.class": "Stream/Output/Audio",
                    "node.name": "brave-audio",
                    "application.name": "Brave Browser",
                    "object.serial": 201,
                }
            },
        },
        {
            "id": 202,
            "info": {
                "props": {
                    "media.class": "Stream/Output/Audio",
                    "node.name": "gem_capture_desktop",
                    "application.name": "GEM Capture",
                }
            },
        },
    ]
    inv = parse_pw_dump_inventory(
        sample,
        default_sink_name="alsa_output.usb-EarPods.analog-stereo",
        default_source_name="alsa_input.pci.mic1",
    )
    assert inv.pipewire_active is True
    assert len(inv.sinks) == 2
    assert inv.sinks[0].is_default is True
    assert inv.sinks[0].description == "EarPods Analog Stereo"
    assert len(inv.sources) == 1
    assert inv.sources[0].is_default is True
    assert len(inv.apps) == 1
    assert inv.apps[0].selector_id == "app:brave-audio"
    assert inv.apps[0].display_label == "App: Brave Browser"


def test_pipeline_builder_variants_and_audio_routing() -> None:
    # 1. Wayland portal + default auto-follow desktop audio + mic mix (MP4)
    cfg = GemCaptureConfig(
        output_path="/tmp/test_cap.mp4",
        fmt="mp4",
        fps=60,
        quality="high",
        desktop_audio=True,
        desktop_device="default",
        mic_audio=True,
        mic_device="default",
    )
    pipe = build_pipeline_description(cfg, pw_fd=9, pw_node_id=42)
    assert "pipewiresrc name=vid_src fd=9 path=42" in pipe
    assert "stream.capture.sink=true" in pipe
    assert "node.name=gem_capture_desktop" in pipe
    assert "node.name=gem_capture_mic" in pipe
    assert "audiomixer name=audio_mix latency=100000000 force-live=true" in pipe
    assert "audiotestsrc name=audio_clock is-live=true wave=silence" in pipe
    assert "mp4mux name=mux fragment-duration=500 fragment-mode=first-moov-then-finalise" in pipe
    assert "x264enc" in pipe and "avenc_aac" in pipe

    # 2. Explicit sink monitor pinning + WebM
    cfg_sink = GemCaptureConfig(
        output_path="/tmp/test_cap.webm",
        fmt="webm",
        desktop_audio=True,
        desktop_device="alsa_output.usb-EarPods.analog-stereo",
        test_pattern=True,
    )
    pipe_webm = build_pipeline_description(cfg_sink)
    assert 'pulsesrc name=desk_src device="alsa_output.usb-EarPods.analog-stereo.monitor"' in pipe_webm
    assert "vp8enc" in pipe_webm and "opusenc" in pipe_webm and "webmmux" in pipe_webm

    # 3. Per-app audio isolation + audio-only M4A
    cfg_app = GemCaptureConfig(
        output_path="/tmp/test_audio.m4a",
        fmt="m4a",
        audio_only=True,
        desktop_audio=True,
        desktop_device="app:brave-audio",
    )
    pipe_m4a = build_pipeline_description(cfg_app)
    assert "vid_src" not in pipe_m4a
    assert 'target-object="brave-audio"' in pipe_m4a
    assert "avenc_aac" in pipe_m4a

    # 4. Meter-only pipeline
    meter_pipe = build_audio_meter_pipeline(desktop_audio=True, mic_audio=True)
    assert "level name=desk_lvl" in meter_pipe
    assert "level name=mic_lvl" in meter_pipe
    assert "fakesink" in meter_pipe


def test_db_meter_and_css_hygiene() -> None:
    assert db_to_meter_fraction(-90.0) == 0.0
    assert db_to_meter_fraction(-60.0) == 0.0
    assert db_to_meter_fraction(-30.0) == pytest.approx(0.5)
    assert db_to_meter_fraction(0.0) == 1.0
    assert db_to_meter_fraction(float("-inf")) == 0.0

    # Strict GEM theme-neutral GTK3 CSS contract + zero U+2014 em dashes
    assert "background-color" not in GEM_CAPTURE_CSS.lower()
    assert "\u2014" not in GEM_CAPTURE_CSS
    for forbidden in ("#1e1e1e", "#252525", "#050508"):
        assert forbidden not in GEM_CAPTURE_CSS.lower()


def test_capture_icon_and_desktop_integration(tmp_path: Path) -> None:
    surf = render_gem_capture_icon_surface(128)
    assert surf.get_width() == 128
    assert surf.get_height() == 128
    png = render_gem_capture_icon_png_bytes(64)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 400

    entry = capture_desktop_entry_text("/usr/local/bin/gem-capture")
    assert "Name=GEM Capture" in entry
    assert f"Icon={CAPTURE_APP_ID}" in entry
    assert f"StartupWMClass={CAPTURE_APP_ID}" in entry
    assert "\u2014" not in entry

    res = install_desktop_integration(data_home=tmp_path)
    cap_info = res["capture"]
    assert cap_info["app_id"] == CAPTURE_APP_ID
    assert Path(cap_info["desktop_file"]).exists()
    assert Path(cap_info["svg_icon"]).exists()
    assert len(cap_info["png_icons"]) == 6
    assert all(Path(p).exists() for p in cap_info["png_icons"])


def test_ledger_roundtrip_and_constitutional_invariants(tmp_path: Path) -> None:
    ledger = CaptureLedger(tmp_path / "recordings.jsonl")
    row = ledger.append(
        {
            "ok": True,
            "path": str(tmp_path / "demo.mp4"),
            "filename": "demo.mp4",
            "duration_s": 3.5,
            "has_audio": True,
            "audio_active": True,
            "audio_mean_db": -14.2,
            "sha384": "a" * 96,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
    )
    assert row["contract"] == "gem-capture/v1.0"
    recent = ledger.list_recent(limit=5)
    assert len(recent) == 1
    assert recent[0]["filename"] == "demo.mp4"
    assert recent[0]["constitutional"]["advisory_only"] is True
    assert recent[0]["constitutional"]["clinical_action_authorized"] is False


@pytest.mark.skipif(not shutil.which("pw-dump") or not shutil.which("ffprobe"), reason="PipeWire/ffprobe unavailable")
def test_live_pipewire_end_to_end_null_sink_audio_capture(tmp_path: Path) -> None:
    """Prove non-silent on-device PipeWire audio is captured into MP4 with zero audible room noise."""
    inv = discover_pipewire_audio()
    assert inv.pipewire_active is True

    sink_name = f"gem_cap_pytest_sink_{os.getpid()}"
    subprocess.run(
        [
            "pw-cli",
            "create-node",
            "adapter",
            f"{{ factory.name=support.null-audio-sink node.name={sink_name} media.class=Audio/Sink object.linger=true audio.position=[FL,FR] }}",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=5,
        check=False,
    )
    dump = json.loads(subprocess.check_output(["pw-dump"], text=True))
    sink_obj = next(
        (o for o in dump if o.get("info", {}).get("props", {}).get("node.name") == sink_name),
        None,
    )
    assert sink_obj is not None, "Failed to create isolated PipeWire null sink"
    sink_id = str(sink_obj["id"])
    tone_proc = None
    out_mp4 = tmp_path / "live_audio_proof.mp4"
    try:
        # Play 440Hz sine tone strictly into isolated null sink (never touches physical speakers/headphones)
        tone_proc = subprocess.Popen(
            [
                "gst-launch-1.0",
                "-q",
                "audiotestsrc",
                "is-live=true",
                "freq=440",
                "volume=0.5",
                "!",
                "audio/x-raw,rate=48000,channels=2",
                "!",
                "pulsesink",
                f"device={sink_name}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.35)

        # Invoke GEM Capture CLI in a clean subprocess to avoid Gst/fork interaction in pytest
        env = dict(os.environ)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        cmd = [
            sys.executable,
            "-m",
            "caustic.cli",
            "capture",
            "record",
            "--test-pattern",
            "--desktop-device",
            sink_name,
            "--duration",
            "1.8",
            "-o",
            str(out_mp4),
            "--json",
        ]
        res = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        assert res.returncode == 0, f"CLI failed: stdout={res.stdout} stderr={res.stderr}"
        receipt = json.loads(res.stdout)
        assert receipt["ok"] is True
        assert out_mp4.exists() and out_mp4.stat().st_size > 50_000
        assert receipt["has_video"] is True
        assert receipt["video_codec"] == "h264"
        assert receipt["has_audio"] is True
        assert receipt["audio_codec"] == "aac"
        assert receipt["audio_active"] is True
        assert receipt["audio_mean_db"] is not None and receipt["audio_mean_db"] > -25.0
        assert len(receipt["sha384"]) == 96

        # Independently re-verify via verify_recording()
        recheck = verify_recording(out_mp4, run_volumedetect=True)
        assert recheck["ok"] is True
        assert recheck["audio_active"] is True
        assert recheck["sha384"] == receipt["sha384"]
    finally:
        if tone_proc is not None:
            tone_proc.terminate()
            try:
                tone_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                tone_proc.kill()
        subprocess.run(["pw-cli", "destroy", sink_id], stdin=subprocess.DEVNULL, capture_output=True, timeout=4)


    from caustic.gem_capture import send_desktop_notification

    assert send_desktop_notification("Test", "Suppressed during pytest") is False


def test_gtk_gem_capture_view_instantiation(tmp_path: Path) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No active display for GTK3 widget test")
    from caustic.gem_capture_ui import GemCaptureView

    view = GemCaptureView(ledger=CaptureLedger(tmp_path / "rec.jsonl"))
    try:
        cfg = view.build_config()
        assert cfg.desktop_audio is True
        assert cfg.fmt == "mp4"
        assert view.desktop_device_combo.get_active_id() == "default"
    finally:
        view.shutdown()
