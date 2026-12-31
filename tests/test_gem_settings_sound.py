"""Unit and GTK3 integration tests for Ubuntu-style #5 Sound Settings Panel."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from caustic.gem_sound_settings import (
    AudioEndpoint,
    AudioStream,
    SoundSnapshot,
    mic_icon_name,
    parse_wpctl_status,
    parse_wpctl_volume,
    shorten_device_labels,
    volume_icon_name,
)


def test_sound_module_hygiene() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_sound_settings.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt


def test_wpctl_status_and_volume_parsers() -> None:
    sample = """
Audio
 ├─ Devices:
 │      61. 500 Series Chipset Family On-Package High Definition Audio (HD Audio) [alsa]
 │
 ├─ Sinks:
 │      65. 500 Series Chipset Family On-Package High Definition Audio (HD Audio) HDMI / DisplayPort 1 Output [vol: 1.00]
 │  *   68. 500 Series Chipset Family On-Package High Definition Audio (HD Audio) Speaker [vol: 0.66]
 │
 ├─ Sources:
 │      69. 500 Series Chipset Family On-Package High Definition Audio (HD Audio) Stereo Microphone [vol: 1.00]
 │  *   70. 500 Series Chipset Family On-Package High Definition Audio (HD Audio) Digital Microphone [vol: 0.69 MUTED]
 │
 └─ Streams:
        49. pw-record
             50. input_FL        < Digital Microphone:capture_FL [active]
       107. StudioPlayer
            101. output_FL       > Speaker:playback_FL [active]
            109. output_FR       > Speaker:playback_FR [active]

Video
 ├─ Sinks:
"""
    sinks, sources, streams = parse_wpctl_status(sample)
    assert len(sinks) == 2
    assert sinks[1].node_id == 68 and sinks[1].is_default is True
    assert sinks[1].short_name == "Speaker"
    assert abs(sinks[1].volume - 0.66) < 0.01

    assert len(sources) == 2
    assert sources[1].node_id == 70 and sources[1].is_default is True and sources[1].muted is True
    assert sources[1].short_name == "Digital Microphone"

    # Only playback streams (with `>`) appear in Volume Levels; capture streams (`<`) excluded
    assert len(streams) == 1
    assert streams[0].node_id == 107 and streams[0].app_name == "StudioPlayer"

    assert parse_wpctl_volume("Volume: 0.66") == (0.66, False)
    assert parse_wpctl_volume("Volume: 0.69 [MUTED]") == (0.69, True)
    assert shorten_device_labels(["Built-in Audio Analog Stereo"]) == ["Analog Stereo"]

    assert volume_icon_name(0.8, False) == "audio-volume-high-symbolic"
    assert volume_icon_name(0.5, False) == "audio-volume-medium-symbolic"
    assert volume_icon_name(0.15, False) == "audio-volume-low-symbolic"
    assert volume_icon_name(0.8, True) == "audio-volume-muted-symbolic"
    assert mic_icon_name(0.5, False) == "audio-input-microphone-symbolic"
    assert mic_icon_name(0.5, True) == "microphone-sensitivity-muted-symbolic"


def test_gtk_ubuntu_sound_settings_panel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_snd")
    win = CausticWindow(sess)
    try:
        win.show_all()
        win.activate_shell_app("settings")
        pump(timeout=0.10)

        sv = win.gem_settings_view
        sv.select_category("sound")
        pump(timeout=0.08)
        assert sv.stack.get_visible_child_name() == "sound"

        sp = getattr(sv.stack.get_child_by_name("sound"), "_sound_panel", None)
        assert sp is not None

        sp.apply_snapshot_for_test(
            SoundSnapshot(
                sinks=[
                    AudioEndpoint(node_id=68, name="Built-in Speaker", short_name="Speaker", volume=0.72, is_default=True),
                    AudioEndpoint(node_id=65, name="HDMI Output", short_name="HDMI / DisplayPort 1 Output", volume=1.0, is_default=False),
                ],
                sources=[
                    AudioEndpoint(node_id=70, name="Digital Microphone", short_name="Digital Microphone", volume=0.69, muted=True, is_default=True),
                ],
                streams=[
                    AudioStream(node_id=107, app_name="Browser Audio", volume=0.85, muted=False),
                ],
                output_volume=0.72,
                output_muted=False,
                input_volume=0.69,
                input_muted=True,
                over_amplification=True,
                event_sounds=False,
            )
        )
        pump(timeout=0.05)

        assert sp._out_pct_lbl.get_text() == "72%"
        assert sp._in_pct_lbl.get_text() == "Muted"
        assert sp._streams_val_lbl.get_text() == "1 active"
        assert sp._overamp_switch.get_active() is True
        assert sp._alert_switch.get_active() is False

        # Mute output toggle updates label immediately
        sp._on_output_mute_clicked()
        assert sp._out_pct_lbl.get_text() == "Muted"

        # Navigate into Volume Levels sub-page and back
        sp._open_volume_levels_subpage()
        assert sp.widget.get_visible_child_name() == "levels"
        assert len(sp._streams_group.get_children()) == 1
        sp._back_to_main()
        assert sp.widget.get_visible_child_name() == "main"
    finally:
        win.destroy()
        pump(timeout=0.05)
