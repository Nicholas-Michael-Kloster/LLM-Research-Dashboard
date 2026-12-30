"""End-to-End Tests for All 3 Pillars of 'GEM Inside Presentation Team':
  Pillar 1: Flipped Native GTK3 GEM-in-Presentation-Team Live Shell (VISUAL01..06 + Desk Accessory)
  Pillar 2: Live GEM -> 1990 PT 2.0 Bridge (GEMLIVE.PTP + 6 Appendix-F .PTS + GEMALERT.TXT + Daemon)
  Pillar 3: Clean-Room 16-Bit x86 MZ GEM Desk Accessory Builder (GEMOBS.ACC, INT 0xEF, 0 relocs)
"""
from __future__ import annotations

from pathlib import Path
import struct

import cairo

from caustic.gem_balma_vdi_opt import load_ptp_deck_native, render_vdi_metafile_full
from caustic.gem_formats.metafile import decode_gem_metafile
from caustic.gem_in_pt_shell import (
    GEM_IN_PT_CONTRACT,
    GemInsidePresentationTeamShell,
    default_demo_gem_events,
)
from caustic.gem_pt2_live_bridge import (
    GEM_ACC_ABI_CONTRACT,
    GEM_PT2_BRIDGE_CONTRACT,
    GemPt2LiveSyncDaemon,
    build_gem_observer_acc,
    format_balma_form_alert,
    install_gem_observer_acc,
    project_gem_session_to_pt2,
    summarize_live_gem_events,
)


def test_pillar3_16bit_x86_gem_observer_acc_binary_abi(tmp_path: Path) -> None:
    acc_bytes, meta = build_gem_observer_acc()
    assert meta["contract"] == GEM_ACC_ABI_CONTRACT
    assert meta["has_mz_magic"] is True
    assert meta["relocations"] == 0
    assert meta["has_int_ef_aes_trap"] is True
    assert meta["has_int_21_dos_io"] is True
    assert meta["aes_opcodes"] == [10, 35, 23, 52]
    assert len(meta["sha384"]) == 96

    # Verify raw DOS MZ header fields
    magic, cblp, cp, crlc, cparhdr, minalloc, _maxalloc, ss, sp, _chk, ip, cs = struct.unpack_from("<2s11H", acc_bytes, 0)
    assert magic == b"MZ"
    assert crlc == 0
    assert cparhdr == 32
    assert ip == 0 and cs == 0 and ss == 0
    assert sp > len(acc_bytes) - 512
    assert (cp - 1) * 512 + (cblp if cblp else 512) == len(acc_bytes)
    assert b"  GEM Observer\x00" in acc_bytes
    assert b"C:\\PT\\GEMLIVE\\GEMALERT.TXT\x00" in acc_bytes

    # Verify installation helper
    inst = install_gem_observer_acc(tmp_path / "GEMLIVE")
    p = Path(inst["path"])
    assert p.is_file() and p.read_bytes() == acc_bytes


def test_pillar2_live_gem_to_1990_pt2_bridge_and_sync_daemon(tmp_path: Path) -> None:
    events = default_demo_gem_events()
    summary = summarize_live_gem_events(events, session_id="live_alpha")
    assert summary["n_events"] == 4
    assert summary["overconf_errors"] == 1
    assert len(summary["discordant_pairs"]) == 1
    assert summary["active_gate"] == "C2_CONTAINED"

    # Balma Ch. 2 p. 101 form_alert compliance: <=5 lines x 40 chars
    alert = format_balma_form_alert(summary)
    assert alert.startswith("[1][") and alert.endswith("][ OK ]")
    body = alert[4:-7]
    lines = body.split("|")
    assert 1 <= len(lines) <= 5
    assert all(len(line) <= 40 for line in lines)

    # Project full 6-slide GEMLIVE.PTP + 6 .PTS + GEMALERT.TXT + CSV
    rec = project_gem_session_to_pt2(events, session_id="live_alpha", pt2_root=tmp_path)
    assert rec["contract"] == GEM_PT2_BRIDGE_CONTRACT
    assert rec["ptp_verified"] is True
    assert rec["slide_count"] == 6
    assert rec["dedup_pct"] > 0.0
    assert Path(rec["ptp_path"]).is_file()
    assert Path(rec["alert_path"]).is_file()

    # Load back natively and render all 6 VDI slides cleanly via PyCairo
    loaded = load_ptp_deck_native(Path(rec["inner_ptp_path"]))
    assert loaded["resolved_slide_count"] == 6
    for sl in loaded["slides"]:
        dec = decode_gem_metafile(sl["bytes"])
        assert dec["eof_marker"] is True and dec["truncated"] is False
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 426)
        rinfo = render_vdi_metafile_full(cairo.Context(surf), sl["bytes"], 640, 426)
        assert rinfo["primitives_drawn"] >= 6

    # Sync daemon idempotency
    state = {"evs": list(events)}
    daemon = GemPt2LiveSyncDaemon(lambda: ("live_alpha", state["evs"]), pt2_root=tmp_path)
    first = daemon.sync_once()
    second = daemon.sync_once()
    assert first is not None and second is None
    state["evs"].append(dict(events[-1], seq=5))
    third = daemon.sync_once()
    assert third is not None


def test_pillar1_flipped_gem_inside_presentation_team_gtk3_shell(tmp_path: Path) -> None:
    shell = GemInsidePresentationTeamShell(pt2_root=tmp_path)
    assert shell.widget is not None
    assert GEM_IN_PT_CONTRACT == "gem-inside-presentation-team/v1.0"
    assert len(shell._vdi_slides_bytes) == 6

    # Exercise all 6 live slides
    for sid, _lbl, _tip in shell.SLIDE_SPECS:
        shell.select_slide(sid)
        assert shell._active_slide == sid

    # Verify Slide 01 50/50 Merge works directly inside Presentation Team!
    shell.select_slide("live_merge")
    added = shell.merge_workspace.add_seqs([1, 2])
    assert added == 2
    assert len(shell.merge_workspace._staged_seqs) == 2

    # Exercise Balma Desk Accessory Probe Injector (updates all 6 slides live)
    shell.toggle_desk_accessory()
    assert shell.da_drawer.get_visible() is True
    shell.inject_probe(kind="pass")
    shell.inject_probe(kind="overconf")
    shell.inject_probe(kind="discordant")
    assert shell._summary["n_events"] == 8

    # Project live session -> 1990 GEMLIVE.PTP + install GEMOBS.ACC + load into Slide 05 Studio!
    rec = shell.sync_to_1990_pt2(pt2_root=tmp_path)
    assert rec["ptp_verified"] is True and rec["slide_count"] == 6
    acc = shell.build_and_install_acc(target_dir=tmp_path / "GEMLIVE")
    assert Path(acc["path"]).is_file()
    shell._open_live_ptp_in_studio()
    assert shell._active_slide == "vdi_studio"
    assert shell.embedded_studio._source_mode == "ptp"


def test_rome_os_embedded_inside_presentation_team_and_vdi_slide(tmp_path: Path) -> None:
    """Verify Rome OS lives natively inside Presentation Team Slide 07 with lazy mount and ROMEOS.PTS bridge."""
    from caustic.gem_pt2_live_bridge import build_rome_os_pt2_slide, project_rome_os_slide_to_pt2

    shell = GemInsidePresentationTeamShell(pt2_root=tmp_path)
    # Zero WebView created at Presentation Team startup (lazy O(0)-boot invariant)
    assert shell._rome_mounted_once is False
    assert shell.rome_os_view._webview is None

    # Open Rome OS inside Slide 07 in pure-GTK 4-OS Deck mode (hermetic under headless Xvfb)
    snap = shell.open_rome_os("sunburst", show_live=False)
    assert shell._active_slide == "rome_os"
    assert shell._rome_mounted_once is True
    assert snap["active_workspace"] == "sunburst"
    assert snap["loopback_only"] is True

    # Project live/offline Rome OS snapshot -> authentic 1990 ROMEOS.PTS + load straight into Slide 05 Studio
    mock_rome = {
        "contract": "rome-os-pt2-snapshot/v1.0",
        "base_url": "http://127.0.0.1:8774",
        "rome_online": True,
        "active_workspace": "sunburst",
        "session_id": "gem_in_pt",
        "loopback_only": True,
        "os_builds_ready": 4,
        "os_builds_total": 4,
        "gem_files": 4200,
        "cern_records": 9800,
        "sha384": "a" * 96,
    }
    fname, blob, _stats = build_rome_os_pt2_slide(mock_rome)
    assert fname == "ROMEOS.PTS"
    dec = decode_gem_metafile(blob)
    assert dec["eof_marker"] is True and dec["truncated"] is False
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 426)
    rinfo = render_vdi_metafile_full(cairo.Context(surf), blob, 640, 426)
    assert rinfo["primitives_drawn"] >= 8

    rec = shell.project_rome_os_slide(pt2_root=tmp_path, open_in_studio=True, rome_snapshot=mock_rome)
    assert rec["ok"] is True and rec["ptp_verified"] is True
    assert Path(rec["pts_path"]).is_file() and Path(rec["ptp_path"]).is_file()
    assert shell._active_slide == "vdi_studio"
    assert shell.embedded_studio._source_mode == "ptp"


def test_rome_os_pt2_slide_left_column_wrap_and_zero_clipping() -> None:
    """Verify ROMEOS.PTS wraps left-column bullets cleanly with zero truncation or right-box overlap."""
    from caustic.gem_balma_vdi_opt import _get_cached_vdi_metafile
    from caustic.gem_pt2_live_bridge import build_rome_os_pt2_slide

    mock_rome = {
        "contract": "rome-os-pt2-snapshot/v1.0",
        "base_url": "http://127.0.0.1:8774",
        "rome_online": True,
        "active_workspace": "desktop",
        "session_id": "live_rome_pt",
        "loopback_only": True,
        "os_builds_ready": 1,
        "os_builds_total": 4,
        "gem_files": 9642,
        "cern_records": 9968,
        "sha384": "1d7a628cf61c" + "0" * 84,
    }
    fname, blob, _stats = build_rome_os_pt2_slide(mock_rome)
    assert fname == "ROMEOS.PTS"

    parsed, (xmin, ymin, xmax, ymax), _ = _get_cached_vdi_metafile(blob)
    left_lines: list[tuple[int, int, int, str]] = []
    for r in parsed["records"]:
        if r["command"] == 11 and r["subcommand"] == 10 and len(r["points"]) >= 2:
            x0, y0 = r["points"][0]
            w_world = abs(int(r["points"][1][0]))
            txt = "".join(chr(c & 0x7F) for c in r["integers"][2:] if 32 <= (c & 0x7F) <= 126).strip()
            if x0 == -3460:
                left_lines.append((x0, y0, w_world, txt))

    joined = " ".join(txt for _, _, _, txt in left_lines)
    # Zero truncated words across all 5 wrapped bullets
    assert "GemRomeOsView." in joined
    assert "Pixel 7." in joined
    assert "0 external leaks)." in joined
    assert "9,642 GEM / 9,968 CERN recs." in joined
    assert "(advisory_only=True)." in joined
    # Every left-column wrapped line ends cleanly left of right bar panel (bx0=380) and above footer (2240)
    assert len(left_lines) >= 8
    for x0, y0, w_world, _txt in left_lines:
        assert x0 + w_world <= 200, f"Left bullet box {x0}+{w_world} encroaches on right chart panel bx0=380"
        assert y0 < 2180, f"Left bullet y={y0} encroaches on footer divider y=2240"

    # Verify full 1280x720 Cairo render succeeds cleanly
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
    rinfo = render_vdi_metafile_full(cairo.Context(surf), blob, 1280, 720, dark_bg=True)
    assert rinfo["primitives_drawn"] >= 50


