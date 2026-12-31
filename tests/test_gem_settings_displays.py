"""Unit and GTK3 integration tests for Ubuntu-style #4 Displays Settings Panel."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from caustic.gem_displays_settings import (
    DisplayMode,
    DisplayMonitor,
    DisplaysSnapshot,
    NightLightConfig,
    build_mutter_logical_monitors,
    format_aspect_ratio,
    format_hour_float,
    format_refresh_label,
    format_resolution_label,
    format_scale_label,
    logical_dimensions,
    parse_mutter_current_state,
    parse_xrandr_query,
    refresh_modes_for_resolution,
    supported_scale_steps,
    unique_resolutions,
)


def test_displays_module_hygiene() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_displays_settings.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt


def test_mutter_state_parser_and_apply_payload_builder() -> None:
    unpacked = (
        7,
        [
            (
                ("HDMI-1", "PHL", "Studio 27", "SN1"),
                [
                    ("2560x1440@120.000", 2560, 1440, 120.0, 1.0, [1.0, 1.25, 1.5, 2.0], {"is-current": True}),
                    ("2560x1440@60.000", 2560, 1440, 60.0, 1.0, [1.0, 1.25, 1.5, 2.0], {"is-preferred": True}),
                    ("1920x1080@60.000", 1920, 1080, 60.0, 1.0, [1.0, 1.25, 1.5], {}),
                ],
                {"display-name": 'Studio 27"', "is-builtin": False},
            ),
            (
                ("eDP-1", "LGD", "Panel", "SN2"),
                [
                    ("1920x1080@60.020", 1920, 1080, 60.02, 1.25, [1.0, 1.25, 1.5, 2.0], {"is-current": True}),
                ],
                {"display-name": "Built-in display", "is-builtin": True},
            ),
        ],
        [
            (0, 0, 1.0, 0, True, [("HDMI-1", "PHL", "Studio 27", "SN1")], {}),
            (2560, 0, 1.25, 0, False, [("eDP-1", "LGD", "Panel", "SN2")], {}),
        ],
        {},
    )
    serial, mons, mirrored = parse_mutter_current_state(unpacked)
    assert serial == 7
    assert mirrored is False
    assert [m.connector for m in mons] == ["HDMI-1", "eDP-1"]
    assert mons[0].is_primary is True
    assert mons[0].refresh_hz == 120.0
    assert mons[1].scale == 1.25
    assert logical_dimensions(mons[1]) == (1536, 864)

    assert unique_resolutions(mons[0].modes) == [(2560, 1440), (1920, 1080)]
    hz_modes = refresh_modes_for_resolution(mons[0].modes, 2560, 1440)
    assert [m.refresh_hz for m in hz_modes] == [120.0, 60.0]
    assert supported_scale_steps(mons[0], fractional=True) == [1.0, 1.25, 1.5, 2.0]
    assert supported_scale_steps(mons[0], fractional=False) == [1.0, 2.0]

    # Contiguous join payload
    joined = build_mutter_logical_monitors(mons, mirrored=False)
    assert len(joined) == 2
    assert joined[0][0] == 0 and joined[1][0] == 2560

    # Mirror payload collapses into 1 logical monitor containing both connectors
    mir = build_mutter_logical_monitors(mons, mirrored=True)
    assert len(mir) == 1
    assert len(mir[0][5]) == 2


def test_xrandr_fallback_and_formatters() -> None:
    xr = "\n".join(
        [
            "Screen 0: minimum 16 x 16, current 1920 x 1080",
            "eDP-1 connected primary 1920x1080+0+0 (normal left inverted right)",
            "   1920x1080     60.02*+  59.93",
            "   1680x1050     60.00",
        ]
    )
    mons = parse_xrandr_query(xr)
    assert len(mons) == 1
    assert mons[0].is_builtin is True
    assert mons[0].width == 1920 and mons[0].refresh_hz == 60.02

    assert format_aspect_ratio(1920, 1080) == "16:9"
    assert format_aspect_ratio(1680, 1050) == "16:10"
    assert format_resolution_label(1920, 1080) == "1920 x 1080 (16:9)"
    assert format_refresh_label(99.9) == "99.90 Hz"
    assert format_scale_label(1.25) == "125%"
    assert format_hour_float(20.5) == "20:30"


def test_gtk_ubuntu_displays_settings_panel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_disp")
    win = CausticWindow(sess)
    try:
        win.show_all()
        win.activate_shell_app("settings")
        pump(timeout=0.10)

        sv = win.gem_settings_view
        sv.select_category("displays")
        pump(timeout=0.08)
        assert sv.stack.get_visible_child_name() == "displays"

        dp = sv._displays_panel
        assert dp is not None

        snap = DisplaysSnapshot(
            serial=3,
            monitors=[
                DisplayMonitor(
                    connector="HDMI-1",
                    display_name='External 22"',
                    is_primary=True,
                    x=0,
                    y=0,
                    scale=1.0,
                    width=1920,
                    height=1080,
                    refresh_hz=100.0,
                    current_mode_id="1920x1080@100.000",
                    modes=[
                        DisplayMode("1920x1080@100.000", 1920, 1080, 100.0, 1.0, [1.0, 1.25, 1.5, 2.0], True, False),
                        DisplayMode("1920x1080@60.000", 1920, 1080, 60.0, 1.0, [1.0, 1.25, 1.5, 2.0], False, True),
                        DisplayMode("1600x900@60.000", 1600, 900, 60.0, 1.0, [1.0, 1.25], False, False),
                    ],
                ),
                DisplayMonitor(
                    connector="eDP-1",
                    display_name="Built-in display",
                    is_builtin=True,
                    is_primary=False,
                    x=1920,
                    y=0,
                    scale=1.0,
                    width=1920,
                    height=1080,
                    refresh_hz=60.02,
                    current_mode_id="1920x1080@60.020",
                    modes=[
                        DisplayMode("1920x1080@60.020", 1920, 1080, 60.02, 1.25, [1.0, 1.25, 1.5, 2.0], True, True),
                    ],
                ),
            ],
            fractional_scaling=True,
            night_light=NightLightConfig(enabled=False, schedule_automatic=False, schedule_from=20.0, schedule_to=6.0, temperature=3500),
        )
        dp.apply_snapshot_for_test(snap)
        pump(timeout=0.06)

        assert dp._multi_bar.get_visible() is True
        assert dp._apply_bar.get_visible() is False
        assert dp._nl_val_lbl.get_text() == "Off"

        # Editing scale marks pending changes and reveals Apply/Revert bar
        dp._on_scale_clicked(1.25)
        assert dp._dirty is True
        assert dp._apply_bar.get_visible() is True

        # Revert clears pending changes cleanly
        dp._revert_draft()
        assert dp._dirty is False
        assert dp._apply_bar.get_visible() is False

        # Navigate into Night Light sub-page and toggle enabled
        dp._open_night_light_subpage()
        assert dp.widget.get_visible_child_name() == "night_light"
        dp._on_nl_enabled_toggled(True)
        assert dp._nl_val_lbl.get_text() == "On"
        dp._back_to_main()
        assert dp.widget.get_visible_child_name() == "main"
    finally:
        win.destroy()
        pump(timeout=0.05)
