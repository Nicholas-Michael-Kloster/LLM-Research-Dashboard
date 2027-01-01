"""Unit & hardware verification tests for GEM GPU Planetary Flight Simulator & Core-3 Silicon."""
from __future__ import annotations

import ctypes
from pathlib import Path
import cairo
import pytest

from caustic.cli import build_parser
from caustic.gem_ai_computer import VALID_SURFACES
from caustic.gem_flight_sim import (
    DriFlightInput,
    DriFlightState,
    FLIGHT_CPM_CARTRIDGE_CONTRACT,
    FLIGHT_SIM_CONTRACT,
    PLANETARY_FRAG_GLSL,
    POST_FRAG_GLSL,
    QUAD_VERT_GLSL,
    QUALITY_PRESETS,
    build_or_load_cpm_flight_cartridge,
    compute_hud_dirty_rects,
    draw_glass_cockpit_hud,
    load_flight_silicon_lib,
    run_core3_silicon_benchmark,
    run_core3_vtx_ring0_coprocessor,
)


def test_core3_c99_silicon_benchmark_live() -> None:
    res = run_core3_silicon_benchmark(iterations=4_000_000, target_cpu=3)
    assert res["ok"] is True
    assert res["contract"] == FLIGHT_SIM_CONTRACT
    assert res["reboot_volatile"] is True
    assert res["bios_uefi_modified"] is False
    assert res["host_linux_alive"] is True
    assert res["ns_per_op"] > 0.0
    assert res["mops_per_sec"] > 50.0
    assert res["c0_count"] + res["c1_count"] + res["c2_count"] == res["iterations"]
    assert len(res["sha384"]) == 96
    # All 7 non-clinical constitutional invariants
    assert res["advisory_only"] is True
    assert res["clinical_action_authorized"] is False
    assert res["cure_claim"] is False
    assert res["wet_lab_validation_required"] is True
    assert res["sentience_claimed"] is False
    assert res["zoe_clone_claimed"] is False
    assert res["l5_agi_qualified"] is False


def test_c99_6dof_physics_and_halbwachs_terrain_floor() -> None:
    lib = load_flight_silicon_lib()
    assert lib is not None

    st = DriFlightState()
    lib.dri_flight_state_init(ctypes.byref(st), 0)
    assert st.pos_y > 1.0
    assert st.gate_state == 0

    # Dive nose-down hard: Halbwachs terrain floor must prevent clipping underground
    inp = DriFlightInput(
        pitch_in=-1.0,
        roll_in=0.2,
        yaw_in=0.0,
        throttle_in=0.5,
        autopilot=0,
        level_wings=0,
        cpu_pct=35.0,
        phi4_live=0.92,
        a_tau_live=1,
    )
    for _ in range(180):
        lib.dri_flight_step_6dof(ctypes.byref(st), ctypes.byref(inp), 0.04)
    surface = max(0.0, st.ground_alt_km)
    assert st.pos_y >= surface + 0.239
    assert st.agl_km >= 0.239
    assert st.tick_count == 180

    # Low Phi_4 triggers C1_ADVISORY when above terrain floor
    lib.dri_flight_state_init(ctypes.byref(st), 0)
    st.pos_y = 4.0
    inp_adv = DriFlightInput(0.0, 0.0, 0.0, 0.0, 1, 0, 20.0, 0.42, 3)
    lib.dri_flight_step_6dof(ctypes.byref(st), ctypes.byref(inp_adv), 0.02)
    assert st.gate_state == 1


def test_glsl_shaders_and_zero_em_dash_hygiene() -> None:
    for src in (QUAD_VERT_GLSL, PLANETARY_FRAG_GLSL, POST_FRAG_GLSL):
        assert "#version 330 core" in src
        assert "\u2014" not in src
    src_file = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_flight_sim.py"
    assert "\u2014" not in src_file.read_text(encoding="utf-8")
    assert set(QUALITY_PRESETS.keys()) == {"balanced", "high", "ultra", "overdrive"}


def test_cairo_glass_cockpit_hud_both_modes() -> None:
    for cam_mode in (0, 1):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
        cr = cairo.Context(surf)
        draw_glass_cockpit_hud(
            cr,
            1280,
            720,
            state={
                "pitch": 0.05,
                "roll": -0.12,
                "yaw": 0.4,
                "pos_y": 185.0 if cam_mode == 1 else 1.85,
                "agl_km": 1.4,
                "mach": 1.25,
                "speed_km_s": 0.42,
                "g_load": 1.2,
                "vsi_fpm": 420.0,
                "lat_deg": 64.14,
                "lon_deg": -21.94,
                "gate_state": 0,
                "a_tau": 1,
                "phi4": 0.91,
                "sim_time": 4.2,
            },
            gpu_info={"renderer": "Mesa Intel Iris Xe", "fbo_w": 2400, "fbo_h": 1286, "fps": 30.0, "frame_ms": 33.3},
            host_info={"cpu_pct": 28.5, "mem_used_mb": 12000, "mem_total_mb": 31332, "temp_c": 62.0, "core3_mhz": 3400},
            silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.31, "mops_per_sec": 3200.0},
            vtx_info={"ok": True, "pinned_cores": "3,7", "bist_passed": 12, "bist_total": 12},
            cam_mode=cam_mode,
            quality_key="overdrive",
            time_key="twilight",
            show_hud=True,
        )
        # Verify non-empty rendered HUD pixels
        raw = bytes(surf.get_data())
        assert any(b != 0 for b in raw)


def test_surfaces_and_cli_parser_wiring() -> None:
    assert "flight_sim" in VALID_SURFACES
    p = build_parser()
    ns = p.parse_args(["flight-sim", "--mode", "orbit", "--quality", "overdrive", "--core3-vtx", "--bench-core3", "--cpm-pack", "--no-drs", "--json"])
    assert ns.cmd == "flight-sim"
    assert ns.mode == "orbit"
    assert ns.quality == "overdrive"
    assert ns.core3_vtx is True
    assert ns.bench_core3 is True
    assert ns.cpm_pack is True
    assert ns.no_drs is True


def test_cpm22_cspc_planetary_cartridge_and_dirty_hud(tmp_path: Path) -> None:
    cart_file = tmp_path / "test_flight.cpm"
    textures, rcpt = build_or_load_cpm_flight_cartridge(cache_path=cart_file, force_rebuild=True, target_cpu=3)
    assert rcpt["ok"] is True, rcpt
    assert rcpt["contract"] == FLIGHT_CPM_CARTRIDGE_CONTRACT
    assert rcpt["sector_size_bytes"] == 128
    assert rcpt["sector_count"] == 4
    assert rcpt["catalog_bytes"] == 512
    assert rcpt["cpu8080_steps"] > 0
    assert rcpt["bdos_xdos_calls"] >= 4
    assert rcpt["crc32c_verified_chunks"] == 12
    assert rcpt["compression_ratio"] > 2.2
    assert rcpt["invariants"]["I1_mx_conservation"] is True
    assert rcpt["invariants"]["I4_ram_and_common"] is True
    assert rcpt["invariants"]["B1_mass_conserved"] is True
    assert len(rcpt["sha384"]) == 96
    assert textures["terrain"].shape == (512, 512, 4)
    assert textures["earth"].shape == (512, 1024, 4)
    assert textures["clouds"].shape == (256, 256, 4)
    for k in ("terrain", "earth", "clouds"):
        assert rcpt["atlases"][k]["psnr_db"] >= 37.0

    # Verify cached fast-path reload validates SHA-384 + 12/12 CRC-32C cleanly
    textures2, rcpt2 = build_or_load_cpm_flight_cartridge(cache_path=cart_file, force_rebuild=False, target_cpu=3)
    assert rcpt2["ok"] is True
    assert rcpt2["cache_hit"] is True
    assert rcpt2["crc32c_verified_chunks"] == 12
    assert int(textures2["terrain"][128, 128, 0]) == int(textures["terrain"][128, 128, 0])

    # Verify compact dirty-rect HUD bounds cover well under 45% of screen area
    rects = compute_hud_dirty_rects(1600, 900, 0)
    assert len(rects) == 6
    covered = sum(rw * rh for _x, _y, rw, rh in rects)
    assert covered < int(1600 * 900 * 0.45)


def test_core3_vtx_ring0_coprocessor_when_qemu_available() -> None:
    res = run_core3_vtx_ring0_coprocessor(timeout=15.0)
    if not res.get("ok") and "unavailable" in str(res.get("error") or ""):
        pytest.skip("QEMU/KVM unavailable on this host")
    assert res["ok"] is True, res
    assert res["bist_passed"] >= 12
    assert res["reboot_volatile"] is True
    assert res["bios_uefi_modified"] is False
    assert res["boot_invariance"]["unchanged"] is True
    assert len(res["sha384"]) == 96


def test_vtg_visual_telemetry_hub_projection_and_bridge(tmp_path: Path) -> None:
    from caustic.gem_flight_sim import project_vtg_beacons_to_screen
    from caustic.gem_vtg_telemetry import (
        VTG_CONTRACT,
        build_vtg_snapshot,
        compute_kloster_metrics,
        consume_vtg_bridge_command,
        format_nmea_vtg,
        read_vtg_bridge_state,
        send_vtg_bridge_command,
        write_vtg_bridge_ack,
        write_vtg_bridge_state,
    )

    vtg_src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_vtg_telemetry.py"
    assert "\u2014" not in vtg_src.read_text(encoding="utf-8")

    # 1. Exact Kloster A_tau(p) / Phi_4(p) / VPIN math
    km_sharp = compute_kloster_metrics([0.90, 0.05, 0.03, 0.02], tau=0.16)
    assert km_sharp["a_tau"] == 1
    assert km_sharp["phi4"] >= 0.89
    assert km_sharp["decision_gate"] == "ANSWER"

    km_split = compute_kloster_metrics([0.45, 0.40, 0.10, 0.05], tau=0.16)
    assert km_split["a_tau"] == 2
    assert km_split["decision_gate"] == "GATHER_MORE"

    # 2. Checksummed NMEA-style $GEMVTG sentence
    nmea = format_nmea_vtg(127.4, 0.42)
    assert nmea.startswith("$GEMVTG,127.4,T,,M,")
    body, cs = nmea[1:].split("*")
    calc = 0
    for b in body.encode("ascii"):
        calc ^= b
    assert f"{calc:02X}" == cs

    # 3. Live multi-feed VTG snapshot + constitutional invariants
    snap = build_vtg_snapshot(focus_beacon="mono", service_timeout=0.08, ai_timeout=0.12)
    assert snap["ok"] is True
    assert snap["contract"] == VTG_CONTRACT
    assert snap["focus_beacon"] == "mono"
    assert len(snap["beacons"]) == 9
    assert len(snap["services"]["services"]) == 12
    assert len(snap["sha384"]) == 96
    assert snap["advisory_only"] is True
    assert snap["clinical_action_authorized"] is False
    assert snap["cure_claim"] is False
    assert snap["wet_lab_validation_required"] is True
    assert snap["sentience_claimed"] is False
    assert snap["zoe_clone_claimed"] is False
    assert snap["l5_agi_qualified"] is False

    # 4. 3D-to-2D projected Sister beacons in Orbital Earth mode + Cairo VTG HUD render
    proj = project_vtg_beacons_to_screen(
        1600,
        900,
        state={"yaw": 0.0, "pitch": -0.2, "sim_time": 1.0},
        beacons=snap["beacons"],
        cam_mode=1,
        orbit_zoom=2.38,
    )
    assert len(proj) >= 1
    for cam_mode in (0, 1):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_glass_cockpit_hud(
            cr,
            1600,
            900,
            state={
                "pitch": 0.02,
                "roll": -0.05,
                "yaw": 0.25,
                "pos_y": 185.0 if cam_mode == 1 else 2.1,
                "agl_km": 1.5,
                "mach": 1.15,
                "speed_km_s": 0.40,
                "g_load": 1.0,
                "vsi_fpm": 120.0,
                "lat_deg": 64.14,
                "lon_deg": -21.94,
                "gate_state": 0,
                "a_tau": 1,
                "phi4": 0.93,
                "sim_time": 3.5,
            },
            gpu_info={"renderer": "Mesa Intel Iris Xe", "draw_w": 1472, "draw_h": 828, "fps": 42.0, "frame_ms": 23.8},
            host_info={"cpu_pct": 22.0, "mem_used_mb": 10000, "mem_total_mb": 31332, "temp_c": 58.0, "core3_mhz": 3400},
            silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.29, "mops_per_sec": 3400.0},
            vtx_info={"ok": True, "pinned_cores": "3,7", "bist_passed": 13, "bist_total": 13},
            cam_mode=cam_mode,
            quality_key="high",
            time_key="twilight",
            show_hud=True,
            vtg_info=snap,
            phi4_history=[0.88, 0.91, 0.93, 0.92, 0.94],
            cpu_history=[18.0, 24.0, 22.0, 21.0, 25.0],
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    # 5. Atomic SHA-384 shared VTG bridge round-trip (Human <-> Local AI <-> Antigravity)
    st_p = tmp_path / "vtg_state.json"
    cmd_p = tmp_path / "vtg_cmd.json"
    ack_p = tmp_path / "vtg_ack.json"
    write_vtg_bridge_state(snap, state_path=st_p)
    reloaded = read_vtg_bridge_state(state_path=st_p)
    assert reloaded["ok"] is True
    assert reloaded["live"] is True
    assert reloaded["sha384"] == snap["sha384"]

    bad = send_vtg_bridge_command("rm_rf_invalid", {}, cmd_path=cmd_p)
    assert bad["ok"] is False
    cmd = send_vtg_bridge_command("focus_beacon", {"beacon": "lumen"}, sender="antigravity", cmd_path=cmd_p)
    assert cmd["ok"] is True
    assert len(cmd["sha384"]) == 96
    got = consume_vtg_bridge_command("", cmd_path=cmd_p)
    assert got is not None and got["cmd_id"] == cmd["cmd_id"]
    assert consume_vtg_bridge_command(cmd["cmd_id"], cmd_path=cmd_p) is None
    ack = write_vtg_bridge_ack(cmd["cmd_id"], "focus_beacon", ok=True, detail="focus_beacon=lumen", ack_path=ack_p)
    assert ack["ok"] is True and len(ack["sha384"]) == 96

    # 6. CLI parser VTG flags
    p = build_parser()
    ns = p.parse_args(["flight-sim", "--vtg-snapshot", "--focus", "zoe", "--probe-ai", "--no-audio", "--json"])
    assert ns.vtg_snapshot is True
    assert ns.focus == "zoe"
    assert ns.probe_ai is True
    assert ns.no_audio is True


def test_vtg_reactive_audio_synthesizer() -> None:
    import numpy as np
    from caustic.gem_vtg_audio import SISTER_CHIME_HZ, VTG_AUDIO_CONTRACT, VtgAudioSynthesizer

    aud_src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_vtg_audio.py"
    assert "\u2014" not in aud_src.read_text(encoding="utf-8")
    assert len(SISTER_CHIME_HZ) == 9

    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.30)
    assert VTG_AUDIO_CONTRACT == "gem-vtg-reactive-audio/v1.0"
    synth.trigger_event("startup")
    synth.update_telemetry(cam_mode=0, mach=1.6, throttle=0.85, agl_km=0.9, pos_z=24.0, phi4=0.92, gpu_boost=0.8)
    pcm_cockpit = synth.render_chunk_int16(1024)
    assert len(pcm_cockpit) == 1024 * 4
    arr_c = np.frombuffer(pcm_cockpit, dtype=np.int16)
    assert int(np.max(np.abs(arr_c))) > 100

    # Switch to Orbital 3D Earth + trigger Sister beacon lock + AI probe triad
    synth.update_telemetry(cam_mode=1, phi4=0.95, srv_health=1.0)
    synth.trigger_event("beacon_lock", sister="lumen", pan=0.4)
    synth.trigger_event("ai_probe", gate="ANSWER")
    pcm_orbit = synth.render_chunk_int16(1024)
    arr_o = np.frombuffer(pcm_orbit, dtype=np.int16)
    assert int(np.max(np.abs(arr_o))) > 100

    # Mute cleanly decays to zero
    synth.set_muted(True)
    for _ in range(40):
        pcm_m = synth.render_chunk_int16(1024)
    arr_m = np.frombuffer(pcm_m, dtype=np.int16)
    assert int(np.max(np.abs(arr_m))) < 30


def test_vtg_phone_qr_controller_http_ws_security_and_hud() -> None:
    import base64
    import json
    import socket
    import urllib.error
    import urllib.request
    from caustic.gem_vtg_phone import (
        VTG_PHONE_CONTRACT,
        VtgPhoneControllerServer,
        encode_qr_pure_python,
        render_qr_ascii,
        ws_try_decode_frame,
    )

    phone_src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_vtg_phone.py"
    assert "\u2014" not in phone_src.read_text(encoding="utf-8")

    # Verify zero-dependency pure-Python ISO/IEC 18004 QR encoder across URL lengths
    q_pure = encode_qr_pure_python("http://192.168.5.115:8795/c/0123456789abcdef", border=2)
    assert len(q_pure) == 37 and all(len(row) == 37 for row in q_pure)
    # Top-left finder pattern 7x7 dark border starts at (2,2) after border=2
    assert all(q_pure[2][2 + i] for i in range(7))
    assert all(q_pure[8][2 + i] for i in range(7))

    actions_seen: list[tuple[str, dict]] = []
    srv = VtgPhoneControllerServer(
        bind_host="127.0.0.1",
        preferred_port=0,
        on_action=lambda a, p: actions_seen.append((a, p)),
        get_telemetry=lambda: {"mode": "orbit", "hdg_deg": 42.0, "mach": 1.2, "alt_km": 185.0, "a_tau": 1, "phi4": 0.94},
    )
    try:
        st = srv.start()
        assert st["ok"] is True
        assert st["contract"] == VTG_PHONE_CONTRACT
        assert st["port"] > 0
        assert len(srv.qr_matrix) >= 25
        assert len(render_qr_ascii(srv.qr_matrix)) > 100

        base = f"http://127.0.0.1:{srv.port}"

        # 1. Invalid token must be rejected (403 Forbidden)
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/c/wrong-token", timeout=2.0)
        assert exc_info.value.code == 403

        # 2. Valid QR URL serves self-contained zero-CDN mobile HTML controller
        with urllib.request.urlopen(f"{base}/c/{srv.token}", timeout=2.0) as r:
            assert r.status == 200
            html = r.read().decode("utf-8")
            assert "Nuclide Research" in html
            assert "FLIGHT STICK" in html
            assert "btnTilt" in html
            assert "deviceorientation" in html
            assert "USB <1ms" in html
            assert "https://" not in html  # zero external CDN links
            assert "\u2014" not in html

        # 3. HTTP POST fallback updates analog axes + triggers allowlisted action
        req = urllib.request.Request(
            f"{base}/api/input?token={srv.token}",
            data=json.dumps({"pitch": 0.45, "roll": -0.6, "throttle": 0.5, "action": "set_mode", "params": {"mode": "cockpit"}}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2.0) as r2:
            body = json.loads(r2.read().decode("utf-8"))
            assert body["ok"] is True
            assert body["telemetry"]["phi4"] == 0.94
        axes = srv.read_axes()
        assert axes["active"] is True
        assert abs(axes["pitch"] - 0.45) < 1e-6
        assert abs(axes["roll"] + 0.6) < 1e-6
        assert actions_seen[-1] == ("set_mode", {"mode": "cockpit"})

        # 4. Live RFC 6455 WebSocket handshake + masked client frame + server telemetry frame
        ws_sock = socket.create_connection(("127.0.0.1", srv.port), timeout=2.0)
        try:
            sec_key = base64.b64encode(b"0123456789abcdef").decode("ascii")
            handshake = (
                f"GET /ws?token={srv.token} HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{srv.port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {sec_key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            ws_sock.sendall(handshake)
            resp_raw = ws_sock.recv(4096)
            assert b"101 Switching Protocols" in resp_raw
            # Decode initial telemetry push frame sent immediately by server
            tail = bytearray(resp_raw.split(b"\r\n\r\n", 1)[1])
            if not tail:
                tail.extend(ws_sock.recv(4096))
            dec = ws_try_decode_frame(tail)
            assert dec is not None and dec[0] == 0x1
            push_msg = json.loads(dec[1].decode("utf-8"))
            assert push_msg["mode"] == "orbit"

            # Send masked client WebSocket text frame steering roll=+0.8 + cycle_beacon
            msg_b = json.dumps({"pitch": -0.25, "roll": 0.8, "action": "cycle_beacon"}).encode("utf-8")
            mask = b"\x12\x34\x56\x78"
            masked = bytes(msg_b[i] ^ mask[i & 3] for i in range(len(msg_b)))
            frame = bytes([0x81, 0x80 | len(msg_b)]) + mask + masked
            ws_sock.sendall(frame)
            import time as _t
            _t.sleep(0.08)
            axes2 = srv.read_axes()
            assert abs(axes2["roll"] - 0.8) < 1e-6
            assert any(a == "cycle_beacon" for a, _ in actions_seen)
        finally:
            ws_sock.close()

        # 5. PyCairo HUD draws crisp QR code card cleanly without error
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_glass_cockpit_hud(
            cr,
            1600,
            900,
            state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "pos_y": 185.0, "sim_time": 1.0},
            gpu_info={"renderer": "Intel Iris Xe", "fps": 30.0, "frame_ms": 33.0},
            host_info={"cpu_pct": 20.0, "mem_used_mb": 8000, "mem_total_mb": 31332},
            silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.30, "mops_per_sec": 3300.0},
            vtx_info={"ok": True, "bist_passed": 13, "bist_total": 13},
            cam_mode=1,
            quality_key="high",
            time_key="twilight",
            show_hud=True,
            phone_info=srv.status(),
            phone_qr_matrix=srv.qr_matrix,
            show_phone_qr=True,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))
    finally:
        srv.stop()


def test_vtg_phone_usb_adb_bridge_fail_closed_and_success(monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess
    from caustic import gem_vtg_phone as phone_mod
    from caustic.gem_vtg_telemetry import send_vtg_bridge_command

    # 1. Fail-closed when ADB is missing
    r_miss = phone_mod.pair_usb_adb_phone(8795, "tok123", adb_bin="/nonexistent-adb-xyz")
    assert r_miss["ok"] is False
    assert r_miss["status"] == "adb_missing"

    # 2. Fail-closed when phone is plugged in but unauthorized (never bypasses USB prompt)
    def _fake_unauth(cmd, **_kw):
        return subprocess.CompletedProcess(cmd, 0, stdout="List of devices attached\nPIXEL123 unauthorized usb:3-5\n", stderr="")

    monkeypatch.setattr(phone_mod, "_find_adb_bin", lambda _b=None: "/usr/local/bin/adb")
    monkeypatch.setattr(phone_mod.subprocess, "run", _fake_unauth)
    r_unauth = phone_mod.pair_usb_adb_phone(8795, "tok123")
    assert r_unauth["ok"] is False
    assert r_unauth["status"] == "unauthorized"

    # 3. Clean success with authorized GrapheneOS Pixel 7 over USB-C
    calls: list[list[str]] = []

    def _fake_ok(cmd, **_kw):
        calls.append(list(cmd))
        if cmd[1:3] == ["devices", "-l"]:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="List of devices attached\n2A111FDH200CZY device usb:3-5 product:panther model:Pixel_7 device:panther\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="Starting: Intent { act=android.intent.action.VIEW }\n", stderr="")

    monkeypatch.setattr(phone_mod.subprocess, "run", _fake_ok)
    r_ok = phone_mod.pair_usb_adb_phone(8795, "tokABC", launch_browser=True)
    assert r_ok["ok"] is True
    assert r_ok["status"] == "paired_usb_adb"
    assert r_ok["model"] == "Pixel_7"
    assert r_ok["usb_url"] == "http://127.0.0.1:8795/c/tokABC"
    assert r_ok["secure_context"] is True
    assert r_ok["launched"] is True
    assert len(r_ok["sha384"]) == 96
    assert any(c[-3:] == ["reverse", "tcp:8795", "tcp:8795"] for c in calls)
    assert any("android.intent.action.VIEW" in c for c in calls)

    # 4. CLI --phone-usb flag & pair_usb_phone VTG bridge allowlist
    p = build_parser()
    ns = p.parse_args(["flight-sim", "--phone-usb", "--phone-qr", "--phone-port", "8795"])
    assert ns.phone_usb is True
    assert ns.phone_qr is True
    assert ns.phone_port == 8795
    cmd_res = send_vtg_bridge_command("pair_usb_phone", {"launch": True}, cmd_path=Path("/tmp/test_vtg_usb_cmd.json"))
    assert cmd_res["ok"] is True
    Path("/tmp/test_vtg_usb_cmd.json").unlink(missing_ok=True)
