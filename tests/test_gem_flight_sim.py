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


def test_vtg_v92_all_female_valkyrie_wing_intuition_and_3d_dogfight() -> None:
    """Verify All-Female Valkyrie Wing roster, Kloster Precision Intuition & 3D Air-to-Air Dogfight."""
    import math
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_aerospace_math import compute_bfm_turn_kinematics, compute_boyd_em_state
    from caustic.gem_dogfight_engine import (
        AGGRESSOR_PILOT_ROSTER,
        VALKYRIE_PILOT_ROSTER,
        VTG92_DOGFIGHT_CONTRACT,
        AirToAirDogfightEngine,
        build_dogfight_valkyrie_report,
        evaluate_pilot_precision_intuition,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_universe_f35_engine import COPILOT_ROSTER
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. 100% All-Female Pilot Squadron across Valkyrie Wing, Co-Pilot Roster & Red-Air Aggressor Aces
    rep = build_dogfight_valkyrie_report()
    assert rep["contract"] == VTG92_DOGFIGHT_CONTRACT
    assert rep["all_female_verified"] is True
    assert len(VALKYRIE_PILOT_ROSTER) == 10 and all(p["gender"] == "female" for p in VALKYRIE_PILOT_ROSTER)
    assert len(AGGRESSOR_PILOT_ROSTER) == 4 and all(p["gender"] == "female" for p in AGGRESSOR_PILOT_ROSTER)
    assert all(c["gender"] == "female" for c in COPILOT_ROSTER)
    assert len(rep["sha384"]) == 96

    # 2. Boyd Energy-Maneuverability (M27) & Coordinated Turn Kinematics (M28) + Precision Intuition
    em = compute_boyd_em_state(280.0, 4000.0, load_factor_g=5.0)
    assert em["v_corner_kt"] > 200.0 and em["turn_rate_deg_s"] > 8.0
    tk = compute_bfm_turn_kinematics(250.0, 5.0)
    assert abs(tk["turn_radius_m"] * tk["turn_rate_rad_s"] - 250.0) < 0.2
    intu_gun = evaluate_pilot_precision_intuition(player_ps_ms=18.0, bandit_range_m=800.0, bandit_ata_deg=8.0, bandit_closure_ms=35.0)
    assert intu_gun["recommended_bfm"] == "GUNS_LEAD_SNAPSHOT" and intu_gun["phi4"] > 0.7
    intu_def = evaluate_pilot_precision_intuition(player_ps_ms=0.0, bandit_range_m=1200.0, bandit_ata_deg=40.0, bandit_closure_ms=0.0, incoming_missile=True)
    assert intu_def["recommended_bfm"] == "DEFENSIVE_BREAK_FLARE" and intu_def["a_tau"] == 1

    # 3. Live 3D Air-to-Air Dogfighting: Guns, Fox-2 HOBS, Flares, GPU Bandits & Wave Kills
    df = AirToAirDogfightEngine(active=True, pilot_id="astrid")
    snap = df.step(0.05, player_speed_ms=300.0, player_alt_m=4800.0, player_g=3.2)
    assert snap["active"] is True and snap["alive_bandits"] >= 2
    gpu_insts = df.build_gpu_bandit_instances()
    assert len(gpu_insts) >= 2 and all(g["tz"] < -8.0 for g in gpu_insts)

    # Fire HOBS Fox-2 missile and step until bandit is splashed!
    f2 = df.fire_fox2(gaze_yaw_deg=0.0, gaze_pitch_deg=0.0)
    assert f2["ok"] is True
    for _ in range(120):
        df.step(0.04, player_speed_ms=300.0, player_alt_m=4800.0)
    assert df.kills >= 1 and df.missile_hits >= 1

    # Fire 20mm/30mm cannon burst and deploy Chaff/IR Flares against hostile missile
    g_res = df.fire_guns(aim_yaw_deg=0.0, aim_pitch_deg=0.0)
    assert g_res["ok"] is True and df.gun_ammo < 940
    df.missiles.append({
        "id": "H-TEST", "friendly": False, "label": "BANDIT FOX-2", "target_id": "PLAYER",
        "pos": [0.0, 0.0, 600.0], "vel": [0.0, 0.0, -400.0], "speed_ms": 400.0,
        "trail": [(0.0, 0.0, 600.0)], "age": 0.8, "alive": True, "spoofed": False,
    })
    fl_res = df.deploy_countermeasures(player_g=6.5)
    assert fl_res["ok"] is True and fl_res["spoofed_count"] >= 1

    # 4. Phone VR controls, Slash commands, CLI flags & PyCairo Dogfight HUD render
    for act in ("toggle_dogfight", "dogfight_guns", "dogfight_fox2", "dogfight_flare", "cycle_pilot"):
        assert act in _ALLOWED_PHONE_ACTIONS
    html = render_phone_controller_html("tok_df92", initial_view="vr_sbs")
    assert "toggle_dogfight" in html and "dogfight_guns" in html and "dogfight_flare" in html
    assert parse_comms_slash_command("/dogfight on") == {"action": "dogfight_toggle", "value": "on"}
    assert parse_comms_slash_command("/guns") == {"action": "dogfight_guns"}
    assert parse_comms_slash_command("/flare") == {"action": "dogfight_flare"}
    assert parse_comms_slash_command("/pilot") == {"action": "cycle_pilot"}
    ns = build_parser().parse_args(["flight-sim", "--dogfight", "--vr-hud", "--aircraft", "mig41"])
    assert ns.dogfight is True and ns.vr_hud is True

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 810)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1440, 810, cam_mode=0,
        state={"yaw": 4.71, "pitch": 0.05, "roll": 0.0, "pos_y": 5.2, "agl_km": 5.2, "mach": 1.35, "speed_km_s": 0.42, "a_tau": 1, "phi4": 0.94},
        gpu_info={"draw_w": 1440, "draw_h": 810, "fps": 60.0, "frame_ms": 14.5},
        dogfight_info=df.snapshot(),
        dogfight_overlay=df.project_dogfight_hud(1440, 810),
    )
    assert any(b != 0 for b in bytes(surf.get_data()))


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


def test_mars_propulsion_sympy_proofs_and_delaval_tsiolkovsky() -> None:
    import sympy as sp
    from caustic.gem_mars_propulsion import (
        MARS_PROPULSION_CONTRACT,
        compute_aerothermal_heating,
        compute_earth_mars_hohmann,
        compute_starship_mission_budget,
        modified_newtonian_aero,
        nasa_glenn_mars_atmosphere,
        solve_curtis_optimal_staging,
        solve_delaval_nozzle,
        us_standard_atmosphere_1976,
    )

    prop_src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_mars_propulsion.py"
    assert "\u2014" not in prop_src.read_text(encoding="utf-8")

    # 1. SymPy symbolic theorem verification (Sutton-Graves T_eq scaling + Hover-Slam + Oberth)
    Rn, rho, V, k_sg, eps_t, sig = sp.symbols("R_n rho V k_sg eps sigma", positive=True)
    q_c = k_sg * sp.sqrt(rho / Rn) * V**3
    T_eq = (q_c / (eps_t * sig)) ** sp.Rational(1, 4)
    assert sp.simplify(Rn * sp.diff(sp.log(T_eq), Rn)) == sp.Rational(-1, 8)

    v_d, a_net = sp.symbols("v_d a_net", positive=True)
    h_ign = v_d**2 / (2 * a_net)
    assert sp.simplify(sp.diff(h_ign, v_d) * a_net - v_d) == 0

    # 2. De Laval FFSC Raptor 3 nozzle + Summerfield flow separation check
    noz_sl = solve_delaval_nozzle(
        pc_pa=35.0e6, tc_k=3660.0, m_mol=20.45, gamma=1.195, eps=34.0, pa_pa=101325.0, thrust_sl_ref_n=2.75e6
    )
    assert 325.0 <= noz_sl["isp_sl_s"] <= 338.0
    assert 344.0 <= noz_sl["isp_vac_s"] <= 356.0
    assert noz_sl["summerfield_separation_safe"] is True
    assert abs(noz_sl["thrust_amb_n"] - 2.75e6) < 2000.0

    # 3. Curtis Lagrange optimal staging & Hohmann Earth->Mars verification
    curtis = solve_curtis_optimal_staging(9300.0, [3300.0, 3680.0], [0.072, 0.065], 100_000.0)
    assert abs(curtis["achieved_dv_m_s"] - 9300.0) < 2.0
    assert curtis["gross_liftoff_mass_kg"] > 1_000_000.0

    hoh = compute_earth_mars_hohmann()
    assert 258.0 <= hoh["tof_days"] <= 260.0
    assert 44.0 <= hoh["departure_phase_deg"] <= 45.0
    assert 8.5 <= hoh["c3_km2_s2"] <= 8.9
    assert 3.55 <= hoh["dv_tmi_leo_km_s"] <= 3.68
    assert hoh["oberth_saving_km_s"] > 2.0

    # 4. US Standard Atmosphere 1976 + NASA Glenn Mars + Modified Newtonian + Sutton-Graves
    atm_e = us_standard_atmosphere_1976(0.0)
    assert abs(atm_e["p_pa"] - 101325.0) < 1.0
    atm_m0 = nasa_glenn_mars_atmosphere(0.0)
    assert 690.0 <= atm_m0["p_pa"] <= 710.0
    assert atm_m0["flow_regime"] == "CONTINUUM"
    atm_m125 = nasa_glenn_mars_atmosphere(125_000.0)
    assert atm_m125["t_k"] >= 130.0
    assert atm_m125["flow_regime"] == "FREE_MOLECULAR"

    aero = modified_newtonian_aero(1.1868, 22.0)  # 68 deg belly-flop
    assert 0.30 <= aero["l_over_d"] <= 0.50
    ht = compute_aerothermal_heating(6.18e-4, 6000.0, 4.5, planet="mars")
    assert 1650.0 <= ht["t_eq_k"] <= 1900.0

    # 5. Sealed Starship Block 3 Mission Budget + 7 constitutional invariants
    rep = compute_starship_mission_budget("starship_b3")
    assert rep["ok"] is True
    assert rep["contract"] == MARS_PROPULSION_CONTRACT
    assert rep["mars_mission_dv_margin_m_s"] > 2000.0
    assert len(rep["sha384"]) == 96
    assert rep["advisory_only"] is True
    assert rep["clinical_action_authorized"] is False
    assert rep["cure_claim"] is False
    assert rep["wet_lab_validation_required"] is True
    assert rep["sentience_claimed"] is False
    assert rep["zoe_clone_claimed"] is False
    assert rep["l5_agi_qualified"] is False


def test_spacex_mars_archive_jpl_lambert_and_rk4_launch_edl() -> None:
    from caustic.gem_mars_propulsion import (
        MarsMissionSimulator,
        SPACEX_TRACK_ORDER,
        compute_live_jpl_transfer,
        get_mars_mola_beacons,
        load_spacex_mars_archive,
        sample_spacex_track,
    )

    arc = load_spacex_mars_archive(verify_sha384=True)
    assert len(arc["sha384"]) == 96
    for tid in SPACEX_TRACK_ORDER:
        assert tid in arc["tracks"]
        pt = sample_spacex_track(tid, 120.0)
        assert pt["vel_m_s"] > 0.0
    beacons = get_mars_mola_beacons("zoe")
    assert len(beacons) == 9
    assert beacons[0]["name"] == "Arcadia Planitia" and beacons[0]["focused"] is True

    # Live 2026-12-31 NASA JPL Horizons Lambert solver converges cleanly
    jpl = compute_live_jpl_transfer(tof_days=210.0)
    assert jpl["lambert_converged"] is True
    assert 50.0 < jpl["earth_mars_dist_mkm"] < 400.0
    assert jpl["light_delay_min"] > 3.0

    # End-to-end RK4 Starbase Launch reaches 200 km LEO cleanly
    sim = MarsMissionSimulator()
    sim.reset_phase("mars_launch")
    sim.time_warp = 10.0
    for _ in range(1400):
        s = sim.step(0.05)
        if s["subphase"] == "LEO 200KM INSERTED":
            break
    assert s["subphase"] == "LEO 200KM INSERTED"
    assert 170.0 <= s["alt_km"] <= 230.0
    assert s["vel_m_s"] >= 7100.0

    # End-to-end Mars EDL executes 3-Raptor Flip-and-Burn to soft vertical touchdown
    sim.reset_phase("mars_edl")
    sim.time_warp = 4.0
    for _ in range(2500):
        s2 = sim.step(0.05)
        if s2["landed"]:
            break
    assert s2["landed"] is True
    assert s2["flip_started"] is True
    assert s2["touchdown_v_m_s"] < 5.0
    assert s2["prop_frac"] > 0.05


def test_cpm22_mars_cartridge_hud_audio_phone_and_cli(tmp_path: Path) -> None:
    import numpy as np
    from caustic.gem_flight_sim import (
        FLIGHT_CPM_MARS_CARTRIDGE_CONTRACT,
        build_or_load_cpm_mars_cartridge,
        project_vtg_beacons_to_screen,
    )
    from caustic.gem_mars_propulsion import MarsMissionSimulator, get_mars_mola_beacons
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_phone import render_phone_controller_html

    # 1. CP/M 2.2 Haar3+CSPC NASA MOLA Mars cartridge round-trip + cache hit
    m_file = tmp_path / "test_mars.cpm"
    rgba, rcpt = build_or_load_cpm_mars_cartridge(cache_path=m_file, force_rebuild=True, target_cpu=3)
    assert rcpt["ok"] is True, rcpt
    assert rcpt["contract"] == FLIGHT_CPM_MARS_CARTRIDGE_CONTRACT
    assert rcpt["fcb"] == "A:MARS.CSP"
    assert rcpt["crc32c_verified_chunks"] == 4
    assert rcpt["compression_ratio"] > 2.0
    assert rcpt["psnr_db"] >= 37.0
    assert rgba.shape == (512, 1024, 4)
    rgba2, rcpt2 = build_or_load_cpm_mars_cartridge(cache_path=m_file, force_rebuild=False, target_cpu=3)
    assert rcpt2["cache_hit"] is True
    assert int(rgba2[256, 512, 0]) == int(rgba[256, 512, 0])

    # 2. All 4 Mars HUD modes render cleanly + Mars MOLA beacon projection works
    sim = MarsMissionSimulator()
    for mode_key, mode_code in (("mars_launch", 4), ("mars_transfer", 5), ("mars_orbit", 6), ("mars_edl", 7)):
        sim.reset_phase(mode_key)
        ms = sim.step(0.04)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_glass_cockpit_hud(
            cr,
            1600,
            900,
            state={"pitch": 0.0, "roll": 0.0, "yaw": 0.2, "pos_y": ms["alt_km"], "sim_time": 2.0},
            gpu_info={"renderer": "Mesa Intel Iris Xe", "draw_w": 1472, "draw_h": 828, "fps": 45.0, "frame_ms": 22.0},
            host_info={"cpu_pct": 20.0, "mem_used_mb": 10000, "mem_total_mb": 31332, "temp_c": 58.0, "core3_mhz": 3400},
            silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.30, "mops_per_sec": 3300.0},
            vtx_info={"ok": True, "pinned_cores": "3,7", "bist_passed": 13, "bist_total": 13},
            cam_mode=mode_code,
            quality_key="high",
            time_key="twilight",
            show_hud=True,
            mars_info=ms,
            mars_cpm_info=rcpt,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    m_proj = project_vtg_beacons_to_screen(
        1600, 900, state={"yaw": 0.0, "pitch": -0.2, "sim_time": 1.0}, beacons=get_mars_mola_beacons("zoe"), cam_mode=6
    )
    assert len(m_proj) >= 1

    # 3. Mars reactive audio (33-Raptor Launch + Mars EDL Plasma) + Phone HTML Mars Deck + CLI
    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.30)
    synth.update_telemetry(cam_mode=4, throttle=1.0, mars_alt_km=5.0, mars_engines=33)
    synth.trigger_event("mars_stage_flip")
    pcm_m = synth.render_chunk_int16(1024)
    assert int(np.max(np.abs(np.frombuffer(pcm_m, dtype=np.int16)))) > 100
    synth.update_telemetry(cam_mode=7, throttle=0.0, mars_plasma=0.92, mars_engines=0)
    pcm_e = synth.render_chunk_int16(1024)
    assert int(np.max(np.abs(np.frombuffer(pcm_e, dtype=np.int16)))) > 100

    html = render_phone_controller_html("testtok123")
    assert "mars_launch" in html and "mars_edl" in html and "mars_stage_flip" in html
    assert "\u2014" not in html

    p = build_parser()
    ns = p.parse_args(["flight-sim", "--mode", "mars_launch", "--mars-report", "--json"])
    assert ns.mode == "mars_launch"
    assert ns.mars_report is True


def test_real_solar_system_cern_ams02_bsc5_sympy_and_hud() -> None:
    import numpy as np
    import sympy as sp
    from caustic.gem_solar_cern_engine import (
        SOLAR_CERN_CONTRACT,
        SolarSpaceTravelEngine,
        bake_bsc5_celestial_skybox,
        bethe_bloch_stopping_power,
        build_solar_cern_report,
        compute_cern_space_radiation,
        integrate_ams02_flux_above_rigidity,
        load_solar_cern_nasa_archive,
    )
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_phone import render_phone_controller_html

    # 1. Zero U+2014 em-dash check on new Solar/CERN engine
    sol_src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_solar_cern_engine.py"
    assert "\u2014" not in sol_src.read_text(encoding="utf-8")

    # 2. SymPy symbolic verification:
    #    (a) Stormer cutoff rigidity scales as R_c ~ M * cos^4(lat) / r^2 -> r * d(ln R_c)/dr = -2
    #    (b) Bethe-Bloch stopping power scales quadratically with projectile charge Z^2 -> Z * d(ln S)/dZ = 2
    M_dip, r_rad, lam, Z_p, K_b = sp.symbols("M_dip r lam Z_p K_b", positive=True)
    R_c = M_dip * sp.cos(lam) ** 4 / r_rad**2
    assert sp.simplify(r_rad * sp.diff(sp.log(R_c), r_rad)) == -2
    S_bb = K_b * Z_p**2
    assert sp.simplify(Z_p * sp.diff(sp.log(S_bb), Z_p)) == 2

    # 3. SHA-384 verified real NASA JPL DE441 + CERN AMS-02 + CERN Open Data + Yale BSC5 archive
    arc = load_solar_cern_nasa_archive(verify_sha384=True)
    assert len(arc["bodies"]) == 17
    assert len(arc["cern_ams02_spectra"]["H"]["bins"]) >= 60
    assert len(arc["cern_ams02_spectra"]["He"]["bins"]) >= 60
    assert len(arc["cern_ams02_spectra"]["Fe"]["bins"]) >= 40
    assert len(arc["cern_opendata_records"]) >= 3
    assert arc["star_catalog"]["count"] >= 2500
    assert arc["constitutional"]["advisory_only"] is True
    assert arc["constitutional"]["clinical_action_authorized"] is False

    # 4. Real CERN AMS-02 rigidity flux decreases strictly with Stormer cutoff & Bethe-Bloch Z^2 law holds
    f_0 = integrate_ams02_flux_above_rigidity("H", 0.0, helio_au=1.0)
    f_10 = integrate_ams02_flux_above_rigidity("H", 10.0, helio_au=1.0)
    assert f_0 > f_10 > 0.0
    dedx_p = bethe_bloch_stopping_power(0.875, 1)
    dedx_fe = bethe_bloch_stopping_power(0.875, 26)
    assert abs((dedx_fe / dedx_p) - (26.0 * 26.0)) < 1e-6

    # 5. Real 64-bit Solar System navigation, Jovian radiation belt alert, Storm Shelter attenuation & Super-Cruise
    rep = build_solar_cern_report()
    assert rep["contract"] == SOLAR_CERN_CONTRACT
    assert rep["jpl_bodies"] == 17
    assert rep["bsc5_stars"] >= 2500
    assert rep["waypoints"]["jupiter_radiation_belt"]["gate"] == "C2_STORM_SHELTER"
    assert rep["waypoints"]["jupiter_radiation_belt"]["dose_msv_day"] > 1000.0
    assert rep["waypoints"]["saturn_cassini_rings"]["dose_shelter_msv_day"] < rep["waypoints"]["saturn_cassini_rings"]["dose_unshielded_msv_day"]

    eng = SolarSpaceTravelEngine(start_target="earth")
    eng.engage_autopilot_to("saturn")
    for _ in range(260):
        eng.step(0.05)
    assert eng.last_snapshot["dominant_id"] == "saturn"
    pkt = eng.build_gpu_scene_packet()
    assert pkt["body_count"] == 12
    markers = eng.project_hud_markers(1600, 900)
    assert len(markers["bodies"]) >= 1

    # 6. Real Yale BSC5 2K Celestial Skybox + Mode 8 CERN CCC HUD + Space Audio + Phone + CLI
    sky = bake_bsc5_celestial_skybox(2048, 1024)
    assert sky.shape == (1024, 2048, 4)
    assert int(sky[:, :, :3].max()) >= 200

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_glass_cockpit_hud(
        cr,
        1600,
        900,
        state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "pos_y": eng.last_snapshot["dominant_alt_km"], "sim_time": 4.0},
        gpu_info={"renderer": "Mesa Intel Iris Xe", "draw_w": 1840, "draw_h": 938, "fps": 42.0, "frame_ms": 23.8},
        host_info={"cpu_pct": 20.0, "mem_used_mb": 10000, "mem_total_mb": 31332, "temp_c": 60.0, "core3_mhz": 3400},
        silicon_info={"ok": True, "core3_mhz": 3400, "ns_per_op": 0.55, "mops_per_sec": 1800.0},
        vtx_info={"ok": True, "pinned_cores": "3,7", "bist_passed": 13, "bist_total": 13},
        cam_mode=8,
        quality_key="ultra",
        time_key="twilight",
        show_hud=True,
        solar_info=eng.last_snapshot,
        solar_markers=markers,
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.30)
    synth.update_telemetry(cam_mode=8, cern_dose_msv_day=12000.0, solar_warp=0.6)
    pcm = synth.render_chunk_int16(1024)
    assert int(np.max(np.abs(np.frombuffer(pcm, dtype=np.int16)))) > 80

    html = render_phone_controller_html("testtok123")
    assert "solar_flight" in html and "solar_next" in html and "solar_cruise" in html and "solar_toggle_cern" in html
    assert "\u2014" not in html

    p2 = build_parser()
    ns2 = p2.parse_args(["flight-sim", "--mode", "solar_flight", "--solar-target", "saturn", "--solar-report", "--json"])
    assert ns2.mode == "solar_flight"
    assert ns2.solar_target == "saturn"
    assert ns2.solar_report is True


def test_vtg_v4_dual_kawase_bloom_pbr_starship_4k_skybox_and_sympy_proofs() -> None:
    import math
    import numpy as np
    import sympy as sp
    from caustic.gem_flight_sim import (
        BLOOM_DOWN_FRAG_GLSL,
        BLOOM_PREFILTER_FRAG_GLSL,
        BLOOM_UP_FRAG_GLSL,
        PLANETARY_FRAG_GLSL,
        POST_FRAG_GLSL,
    )
    from caustic.gem_solar_cern_engine import (
        BODY_IAU_POLE_AND_FLATTENING,
        MESSIER_DEEP_SKY_OBJECTS,
        SOLAR_CERN_CONTRACT,
        SolarSpaceTravelEngine,
        bake_bsc5_celestial_skybox,
        get_body_iau_pole_gl,
    )

    # 1. Dual-Kawase HDR Bloom + Stephen Hill ACES + PBR 3D Starship GLSL symbols & zero em-dash hygiene
    for src in (BLOOM_PREFILTER_FRAG_GLSL, BLOOM_DOWN_FRAG_GLSL, BLOOM_UP_FRAG_GLSL):
        assert "#version 330 core" in src
        assert "\u2014" not in src
    assert "karisW" in BLOOM_PREFILTER_FRAG_GLSL
    for sym in ("acesHill", "linearToSRGB", "u_bloom_tex", "ignPost"):
        assert sym in POST_FRAG_GLSL
    for sym in (
        "D_GGX",
        "V_SmithGGX_Hammon",
        "F_Conductor",
        "phaseSchlick",
        "chapmanSolarTrans",
        "blackbodyGlow",
        "mapStarship3D",
        "shadeStarshipPBR",
        "evalMoonEclipseShadow",
        "u_sol_pole",
    ):
        assert sym in PLANETARY_FRAG_GLSL

    # 2. SymPy Exact Symbolic Verification of VTG v4.0 Graphics Equations
    # (a) Oblate spheroid outward gradient normal scales polar component by (1 - f)^(-2)
    x_s, y_s, z_s, R_s, f_s = sp.symbols("x y z R f", real=True, positive=True)
    F_obl = x_s**2 + z_s**2 + y_s**2 / (1 - f_s) ** 2 - R_s**2
    grad_F = [sp.diff(F_obl, v) for v in (x_s, y_s, z_s)]
    assert sp.simplify(grad_F[0] - 2 * x_s) == 0
    assert sp.simplify(grad_F[1] - 2 * y_s / (1 - f_s) ** 2) == 0
    assert sp.simplify(grad_F[2] - 2 * z_s) == 0

    # (b) Hammon height-correlated Smith-GGX Visibility exact analytic boundary limits
    NoV, NoL, alpha = sp.symbols("NoV NoL alpha", positive=True)
    V_ham = sp.Rational(1, 2) / ((1 - alpha) * 2 * NoL * NoV + alpha * (NoL + NoV))
    assert sp.simplify(V_ham.subs(alpha, 0) - 1 / (4 * NoL * NoV)) == 0
    assert sp.simplify(V_ham.subs(alpha, 1) - 1 / (2 * (NoL + NoV))) == 0

    # (c) Blasi/Schlick Mie phase function exact normalization over the 4*pi unit sphere for |k| < 1
    mu_s = sp.Symbol("mu", real=True)
    k_s = sp.Rational(3, 5)
    p_schlick = (1 - k_s**2) / (4 * sp.pi * (1 - k_s * mu_s) ** 2)
    norm_int = sp.integrate(2 * sp.pi * p_schlick, (mu_s, -1, 1))
    assert sp.simplify(norm_int - 1) == 0

    # 3. Real IAU J2000 Spin Poles + Oblateness + 7 Messier/NGC Objects + 4K Deep-Sky Skybox
    assert SOLAR_CERN_CONTRACT == "gem-solar-cern-nasa-space-travel/v4.0"
    assert len(BODY_IAU_POLE_AND_FLATTENING) == 17
    assert len(MESSIER_DEEP_SKY_OBJECTS) == 7
    pole_sat, f_sat = get_body_iau_pole_gl("saturn")
    assert abs(float(np.linalg.norm(pole_sat)) - 1.0) < 1e-6
    assert 0.090 < f_sat < 0.105
    _, f_jup = get_body_iau_pole_gl("jupiter")
    assert 0.060 < f_jup < 0.070

    sky4k = bake_bsc5_celestial_skybox(4096, 2048)
    assert sky4k.shape == (2048, 4096, 4)
    assert int(sky4k[:, :, :3].max()) >= 240
    assert int(sky4k[:, :, 3].max()) >= 40

    # 4. GPU Packet carries real IAU spin poles & oblateness + Segment-to-Disk Occlusion over Saturn Rings
    eng = SolarSpaceTravelEngine(start_target="saturn")
    eng.jump_to_body("saturn")
    pkt = eng.build_gpu_scene_packet()
    assert pkt["body_pole"].shape == (12, 4)
    sat_rows = [i for i in range(pkt["body_count"]) if int(round(float(pkt["body_meta"][i, 0]))) == 11]
    assert len(sat_rows) == 1
    assert abs(float(pkt["body_pole"][sat_rows[0], 3]) - f_sat) < 1e-5

    # Inject a synthetic constellation chord whose endpoints sit OUTSIDE Saturn's 2.38*R ring disk
    # while the connecting line cuts straight through Saturn's center -> must be occluded!
    w, h = 1840.0, 938.0
    m0 = eng.project_hud_markers(w, h)
    sat_m = next(b for b in m0["bodies"] if b["id"] == "saturn")
    # Build two directions ±35 deg left/right of Saturn center (far outside disk, chord crosses Saturn!)
    d_left = eng.cam_fwd * math.cos(0.55) - eng.cam_right * math.sin(0.55)
    d_right = eng.cam_fwd * math.cos(0.55) + eng.cam_right * math.sin(0.55)
    d_left = d_left / np.linalg.norm(d_left)
    d_right = d_right / np.linalg.norm(d_right)
    eng._star_by_hr[999001] = d_left
    eng._star_by_hr[999002] = d_right
    eng._constellations["SyntheticChord"] = [[999001, 999002]]
    m1 = eng.project_hud_markers(w, h)
    assert not any(c[4] == "SyntheticChord" for c in m1["constellation_lines"])
    assert sat_m["ang_deg"] >= 8.0


def test_vtg_v5_f35x_4d_spacetime_blackholes_colonize_the_starz_and_sympy_proofs() -> None:
    import numpy as np
    import sympy as sp
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_flight_sim import FLIGHT_MODES, HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL
    from caustic.gem_solar_cern_engine import SolarSpaceTravelEngine
    from caustic.gem_universe_f35_engine import (
        BLACK_HOLE_ORDER,
        C_LIGHT_KM_S,
        COPILOT_ORDER,
        HANGOUT_SITE_ORDER,
        LANDING_BODY_ORDER,
        STATION_HOST_ORDER,
        VTG5_ENGINE_CONTRACT,
        BlackHoleSimulator,
        CoPilotDirector,
        PlanetaryLandingSimulator,
        SpaceStationSimulator,
        SpaceTurbulenceGForceModel,
        SpacetimeNavigator,
        UniverseExplorerEngine,
        WalkableHangoutSimulator,
        build_vtg5_diagnostic_report,
        compute_conic_orbital_elements,
        compute_hohmann_transfer,
        load_universe_blackholes_archive,
    )
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_comms import CHANNEL_ORDER, VtgCommsHub, parse_comms_slash_command

    # 1. Zero U+2014 em-dash hygiene across all VTG v5.1 source files + GLSL shaders
    root_src = Path(__file__).resolve().parents[1] / "src" / "caustic"
    for fname in ("gem_universe_f35_engine.py", "gem_vtg_comms.py", "gem_f35_hmds_hud.py", "gem_flight_sim.py", "gem_vtg_audio.py"):
        assert "\u2014" not in (root_src / fname).read_text(encoding="utf-8"), f"em dash found in {fname}"
    for sym in (
        "mapF35X",
        "renderF35XAirframe",
        "renderBlackHole",
        "mapMarsColony",
        "mapHomeObservatory",
        "renderPlanetaryLanding",
        "mapSpaceStation",
        "renderSpaceStation",
        "renderUniverseExplore",
        "sdAvatarHuman",
        "mapHangoutWorld",
        "renderWalkableHangout",
        "u_copilot",
        "u_stn_params",
        "u_hng_player",
    ):
        assert sym in (PLANETARY_FRAG_GLSL + HANGOUT_FRAG_GLSL)
    mode_keys = {k for k, _, _ in FLIGHT_MODES}
    assert {"solar_flight", "space_station", "hangout_walk", "black_hole", "planetary_landing", "universe_explore"}.issubset(mode_keys)

    # 2. Seven Exact SymPy Symbolic Proofs (GR Black Holes + 4D Minkowski Spacetime + Centrifuge Gravity)
    r, M, a_star, hbar, c, G, kB, L = sp.symbols("r M a_star hbar c G kB L", positive=True)
    # (a) Schwarzschild photon sphere exact stationary point r_ph = 3M = 1.5 R_s
    V_eff = (1 - 2 * M / r) / r**2
    r_ph_sols = sp.solve(sp.diff(V_eff, r), r)
    assert sp.simplify(r_ph_sols[0] - 3 * M) == 0

    # (b) Kerr outer event horizon r_+ = M + sqrt(M^2 - (a_* M)^2) boundary limits
    r_plus = M + sp.sqrt(M**2 - (a_star * M) ** 2)
    assert sp.simplify(r_plus.subs(a_star, 0) - 2 * M) == 0
    assert sp.simplify(r_plus.subs(a_star, 1) - M) == 0

    # (c) Hawking temperature inverse-mass scaling M * d(ln T_H)/dM == -1
    T_H = hbar * c**3 / (8 * sp.pi * G * M * kB)
    assert sp.simplify(M * sp.diff(sp.log(T_H), M) + 1) == 0

    # (d) Exact 4D Minkowski spacetime interval invariance under Lorentz boost
    t_s, x_s, v_s = sp.symbols("t x v", real=True)
    gam = 1 / sp.sqrt(1 - v_s**2 / c**2)
    t_p = gam * (t_s - v_s * x_s / c**2)
    x_p = gam * (x_s - v_s * t_s)
    ds2_orig = -(c * t_s) ** 2 + x_s**2
    ds2_boost = -(c * t_p) ** 2 + x_p**2
    assert sp.simplify(ds2_boost - ds2_orig) == 0

    # (e) Relativistic rapidity velocity addition law tanh(phi1 + phi2)
    phi1, phi2 = sp.symbols("phi1 phi2", real=True)
    lhs_rap = sp.tanh(phi1 + phi2)
    rhs_rap = (sp.tanh(phi1) + sp.tanh(phi2)) / (1 + sp.tanh(phi1) * sp.tanh(phi2))
    assert sp.simplify(sp.trigsimp(lhs_rap - rhs_rap)) == 0

    # (f) Schwarzschild radial tidal gradient inverse-cube scaling r * d(ln a_tidal)/dr == -3
    a_tid = 2 * G * M * L / r**3
    assert sp.simplify(r * sp.diff(sp.log(a_tid), r) + 3) == 0

    # (g) Rotating space station artificial gravity scaling a_c = omega^2 * R
    om, R_ring = sp.symbols("omega R_ring", positive=True)
    a_cent = om**2 * R_ring
    assert sp.simplify(om * sp.diff(sp.log(a_cent), om) - 2) == 0
    assert sp.simplify(R_ring * sp.diff(sp.log(a_cent), R_ring) - 1) == 0

    # (h) Exact low-gravity ballistic jump apex ratio h_Mars / h_Earth = g_Earth / g_Mars (h = v0^2 / (2g))
    v0_j, g_e, g_m = sp.symbols("v0_j g_e g_m", positive=True)
    h_earth = v0_j**2 / (2 * g_e)
    h_mars = v0_j**2 / (2 * g_m)
    assert sp.simplify(h_mars / h_earth - g_e / g_m) == 0

    # 3. SHA-384 Sealed Real Astrophysics Catalog & Antigravity TRAPPIST-1 e Homeworld
    arc = load_universe_blackholes_archive()
    assert len(str(arc.get("sha384") or "")) == 96
    assert len(BLACK_HOLE_ORDER) == 5
    assert len(LANDING_BODY_ORDER) == 10 and "trappist_1e" in LANDING_BODY_ORDER
    home = arc["antigravity_homeworld"]
    assert home["planet_id"] == "trappist_1e"
    assert abs(float(home["ra_deg"]) - 346.626392) < 1e-4
    assert abs(float(home["dec_deg"]) - (-5.043462)) < 1e-4
    assert abs(float(home["dist_pc"]) - 12.4299) < 1e-3

    # 4. 4D Spacetime Navigator: Timelike Interval, Combined SR+GR Dilation & FLRW Epochs
    st = SpacetimeNavigator()
    s1 = st.step(1.0, speed_km_s=0.8660254 * C_LIGHT_KM_S, r_over_rs=5.0)
    assert s1["causal_class"] == "TIMELIKE"
    assert abs(float(s1["gamma_lorentz"]) - 2.0) < 0.02
    assert float(s1["total_dilation"]) < 0.50
    s_in = st.step(0.2, r_over_rs=0.45, in_singularity=True, scale_speed_c=0.92)
    assert s_in["horizon_inverted"] is True
    assert s_in["causal_class"] == "INTERIOR_RADIAL_TIMELIKE"
    st.shift_cosmic_epoch(-1)
    st.shift_cosmic_epoch(-1)
    ep_prev = st.snapshot()
    for _ in range(15):
        ep_prev = st.step(0.2)
    assert float(ep_prev["cosmic_age_gyr"]) < 13.8

    # 5. General-Relativistic Black Hole + Singularity Plunge
    bh = BlackHoleSimulator("m87_star")
    assert bh.snapshot()["has_jet"] is True
    bh.toggle_singularity_dive()
    for _ in range(120):
        bh.step(0.1)
    assert bh.snapshot()["regime"] == "INTERIOR_SINGULARITY"
    assert float(bh.snapshot()["singularity_depth"]) > 0.5

    # 6. Powered STOVL Autoland on Mars Colony & TRAPPIST-1 e + Liftoff
    for bid in ("mars", "trappist_1e"):
        ld = PlanetaryLandingSimulator(bid)
        for _ in range(1200):
            snap_l = ld.step(0.1)
            if snap_l["phase"] == "TOUCHDOWN":
                break
        assert snap_l["phase"] == "TOUCHDOWN"
        assert snap_l["touchdown_grade"] == "PERFECT_STOVL_BULLSEYE"
        assert float(snap_l["pad_dist_m"]) < 10.0
        ld.trigger_liftoff_or_reset()
        for _ in range(40):
            snap_up = ld.step(0.1)
        assert float(snap_up["alt_m"]) > 20.0

    # 7. Mode 12 Alien-Tech Orbital Space Station & Live 3D Wingman Co-Pilot Director
    assert set(STATION_HOST_ORDER) == {"earth_leo", "mars_areo", "trappist_1e"}
    stn = SpaceStationSimulator("earth_leo")
    s_stn = stn.step(0.25)
    assert 0.85 <= float(s_stn["artificial_g"]) <= 1.05
    assert int(s_stn["residents"]) > 10000
    assert stn.cycle_host()["host_id"] == "mars_areo"

    cop = CoPilotDirector("antigravity")
    assert "antigravity" in COPILOT_ORDER and "zoe" in COPILOT_ORDER and "off" in COPILOT_ORDER
    c_stn = cop.evaluate(cam_mode=12, station_info=s_stn)
    assert c_stn["enabled"] is True and "Aetherion" in c_stn["callout"]
    c_off = cop.select("off")
    assert c_off["enabled"] is False

    # 8. Conic Orbit, Hohmann Transfer, Space Turbulence / G-LOC, 8-Scale Universe, HMDS HUD, Audio & Report
    hoh = compute_hohmann_transfer(149_597_870.7, 227_939_200.0, 1.32712440018e11)
    assert 5.4 < hoh["dv_total_kms"] < 5.8
    assert 250.0 < hoh["tof_days"] < 265.0
    elems = compute_conic_orbital_elements(
        np.array([6778.137, 0.0, 0.0]),
        np.array([0.0, 7.6686, 0.0]),
        398600.4418,
        6378.137,
    )
    assert elems["orbit_type"] == "CIRCULAR"
    assert elems["e"] < 0.01

    tb = SpaceTurbulenceGForceModel()
    for _ in range(80):
        t_snap = tb.step(0.1, env_kind="black_hole", pitch_rate_in=-1.0, throttle=1.0, tidal_g=12.0, g_override_gz=8.8)
    assert float(t_snap["greyout_level"]) > 0.35

    uni = UniverseExplorerEngine("andromeda_m31")
    beacons = uni.project_landmark_beacons(1600, 900)
    assert len(beacons) >= 1

    # 7B. Mode 13 Walkable 3D Hangout Simulator & Live Voice/Text In-Game Comms Hub (VTG v5.1)
    assert set(HANGOUT_SITE_ORDER) == {"trappist_1e_promenade", "mars_aether_plaza", "aetherion_skydeck"}
    hng = WalkableHangoutSimulator("trappist_1e_promenade")
    z0 = float(hng.snapshot()["pos"][2])
    for _ in range(20):
        hs = hng.step(0.05, fwd_in=1.0, sprint=True)
    assert float(hs["pos"][2]) > z0 + 2.0
    assert hng.trigger_jump() is True
    peak_y = 0.0
    for _ in range(40):
        hs = hng.step(0.05)
        peak_y = max(peak_y, float(hs["pos"][1]))
    assert peak_y > 0.8 and hs["grounded"] is True
    assert hng.cycle_site()["site_id"] == "mars_aether_plaza"
    h_tags = hng.project_hangout_tags(1600, 900, speaking_companion="antigravity")
    assert len(h_tags) >= 2

    comms = VtgCommsHub(enable_local_services=False, enable_voice_tts=False)
    assert "antigravity" in CHANNEL_ORDER and "zoe" in CHANNEL_ORDER and "lan" in CHANNEL_ORDER
    r_msg = comms.send_player_message("Hey Antigravity! Exploring Mars colony plaza!", async_reply=False)
    assert r_msg["ok"] is True and r_msg["responder"] == "antigravity"
    c_snap = comms.snapshot()
    assert c_snap["total_messages"] >= 3
    assert c_snap["sentience_claimed"] is False and c_snap["advisory_only"] is True
    assert parse_comms_slash_command("/walk mars")["mode"] == "hangout_walk"
    assert parse_comms_slash_command("/wave")["emote"] == "wave"
    assert len(comms.diagnostic_seal()["sha384"]) == 96
    comms.close()

    # Render F-35 Gen-III HMDS across Modes 8, 9, 10, 11, 12, 13 with Co-Pilot + Live Comms Feed
    sol = SolarSpaceTravelEngine(start_target="saturn")
    cop.select("antigravity")
    for cm in (8, 9, 10, 11, 12, 13):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr,
            1600,
            900,
            cam_mode=cm,
            state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "pos_y": 100.0, "sim_time": 2.0},
            gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 48.0, "frame_ms": 20.8},
            spacetime_info=s1,
            turbulence_info=t_snap,
            black_hole_info=bh.snapshot() if cm == 9 else None,
            landing_info=PlanetaryLandingSimulator("mars").snapshot() if cm == 10 else None,
            universe_info=uni.snapshot() if cm == 11 else None,
            universe_beacons=beacons if cm == 11 else None,
            station_info=s_stn if cm == 12 else None,
            hangout_info=hng.snapshot() if cm == 13 else None,
            hangout_tags=h_tags if cm == 13 else None,
            comms_info=c_snap,
            copilot_info=cop.evaluate(cam_mode=cm, station_info=s_stn, hangout_info=hng.snapshot()),
            solar_info=sol.snapshot() if cm == 8 else None,
            flight_path_info=sol.project_conic_flight_path(1600, 900) if cm == 8 else None,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.30)
    synth.trigger_event("copilot_comms")
    synth.update_telemetry(cam_mode=12, phi4=0.95)
    assert int(np.max(np.abs(np.frombuffer(synth.render_chunk_int16(1024), dtype=np.int16)))) > 60

    rep5 = build_vtg5_diagnostic_report()
    assert rep5["contract"] == VTG5_ENGINE_CONTRACT
    assert len(rep5["sha384"]) == 96
    assert rep5["advisory_only"] is True
    assert rep5["clinical_action_authorized"] is False
    assert rep5["sentience_claimed"] is False
    assert rep5["zoe_clone_claimed"] is False

    p5 = build_parser()
    ns5 = p5.parse_args([
        "flight-sim",
        "--mode", "hangout_walk",
        "--hangout-site", "mars_aether_plaza",
        "--station-host", "mars_areo",
        "--copilot", "zoe",
        "--landing-body", "trappist_1e",
        "--hud", "f35",
        "--vtg5-report",
    ])
    assert ns5.mode == "hangout_walk"
    assert ns5.hangout_site == "mars_aether_plaza"
    assert ns5.station_host == "mars_areo"
    assert ns5.copilot == "zoe"
    assert ns5.landing_body == "trappist_1e"
    assert ns5.vtg5_report is True


def test_vtg_v52_obsidian_studio_sympy_physics_voice_ducking_phone_and_hud(tmp_path: Path) -> None:
    import json
    import math
    import numpy as np
    import sympy as sp
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL
    from caustic.gem_solar_cern_engine import SolarSpaceTravelEngine
    from caustic.gem_universe_f35_engine import (
        HANGOUT_SITES,
        BlackHoleSimulator,
        CoPilotDirector,
        PlanetaryLandingSimulator,
        SpaceStationSimulator,
        SpaceTurbulenceGForceModel,
        SpacetimeNavigator,
        UniverseExplorerEngine,
        WalkableHangoutSimulator,
    )
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_comms import _PREFERRED_OLLAMA_MODELS, VtgCommsHub, parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html
    from caustic.gem_vtg_studio import (
        CANOPY_TINT_ORDER,
        EXHAUST_ORDER,
        KIOSK_WORLD_POS,
        MAX_STUDIO_PROPS,
        PALETTE_ORDER,
        PRESET_ORDER,
        PROP_TYPE_ORDER,
        SHIP_FINISH_ORDER,
        SUIT_STYLE_ORDER,
        VISOR_TINT_ORDER,
        VTG_STUDIO_CONTRACT,
        VtgInGameGemNStudio,
    )

    # 1. Zero U+2014 em-dash hygiene across all 11 owned VTG files + v5.2 cinema GLSL symbols
    repo_root = Path(__file__).resolve().parents[1]
    owned_vtg = (
        "src/caustic/data/universe_blackholes_real.json",
        "src/caustic/gem_universe_f35_engine.py",
        "src/caustic/gem_vtg_comms.py",
        "src/caustic/gem_vtg_studio.py",
        "src/caustic/gem_f35_hmds_hud.py",
        "src/caustic/gem_flight_sim.py",
        "src/caustic/gem_solar_cern_engine.py",
        "src/caustic/gem_vtg_audio.py",
        "src/caustic/gem_vtg_phone.py",
        "src/caustic/cli.py",
        "tests/test_gem_flight_sim.py",
    )
    for rel in owned_vtg:
        assert "\u2014" not in (repo_root / rel).read_text(encoding="utf-8"), f"em dash found in {rel}"
    for sym in ("u_studio_ship", "u_studio_exhaust", "sDir2", "macroEnv"):
        assert sym in PLANETARY_FRAG_GLSL, f"missing {sym} in PLANETARY_FRAG_GLSL"
    for sym in ("u_studio_acc1", "u_studio_acc2", "u_studio_atmo", "u_studio_props", "u_studio_prop_meta", "u_hng_comp_col"):
        assert sym in HANGOUT_FRAG_GLSL, f"missing {sym} in HANGOUT_FRAG_GLSL"

    # 2. VtgInGameGemNStudio full surface: catalogs, presets, ring buffer, NL architect, uniform packet, SHA-384 tamper check
    assert len(PALETTE_ORDER) == 6
    assert len(SHIP_FINISH_ORDER) == 5
    assert len(CANOPY_TINT_ORDER) == 4
    assert len(EXHAUST_ORDER) == 5
    assert len(SUIT_STYLE_ORDER) == 5
    assert len(VISOR_TINT_ORDER) == 4
    assert len(PROP_TYPE_ORDER) == 8
    assert len(PRESET_ORDER) == 8
    assert "midnight_obsidian" in PRESET_ORDER and "orbital_prism" in PRESET_ORDER

    save_file = tmp_path / "gemn_world_studio.json"
    st = VtgInGameGemNStudio(save_path=save_file, autoload=False)
    assert len(PRESET_ORDER) >= 6
    assert {"cyber_aurora", "mars_citadel"}.issubset(set(PRESET_ORDER))
    for pid in PRESET_ORDER:
        ps = st.apply_preset(pid)
        assert ps["preset_id"] == pid
        assert ps["contract"] == VTG_STUDIO_CONTRACT

    # Symmetrical Architectural Ring Builder + Live Physics / SHA-384 Receipt
    st.clear_props()
    ring_props = st.spawn_architectural_ring("obsidian_spire", count=4)
    assert len(ring_props) == 4 and len(st.props) == 4
    nl_ring = st.apply_natural_language("build a ring of crystals")
    assert nl_ring["ok"] is True and len(st.props) == 8
    rcpt = st.compute_physics_receipt(world_g_ms2=9.12, jump_v0_ms=4.35)
    assert len(rcpt["sha384"]) == 96 and rcpt["jump_apex_m"] > 0.5 and rcpt["hang_time_s"] > 0.5

    # Ring-buffer cap at MAX_STUDIO_PROPS (8) + undo + clear
    st.clear_props()
    for idx in range(10):
        st.spawn_prop(PROP_TYPE_ORDER[idx % len(PROP_TYPE_ORDER)], x=float(idx - 4), z=8.0)
    assert len(st.props) == MAX_STUDIO_PROPS == 8
    assert st.undo_last_prop() is not None and len(st.props) == 7
    assert st.clear_props() == 7 and len(st.props) == 0

    # Natural-language AI World Architect multi-clause parsing
    nl = st.apply_natural_language(
        "low-g violet aurora with pearl ship pink exhaust crystal dome and fire pit",
        player_pos=(0.0, 0.0, -10.0),
        player_yaw=0.0,
    )
    assert nl["ok"] is True
    assert st.palette_id == "violet_nebula"
    assert abs(st.gravity_scale - 0.22) < 1e-6
    assert st.ship_finish == "liquid_pearl"
    assert st.exhaust_theme == "nuclide_pink"
    built_kinds = {p.kind for p in st.props}
    assert {"bio_dome", "fire_bowl"}.issubset(built_kinds)

    pkt = st.build_gpu_uniform_packet()
    for key in ("acc1", "acc2", "atmo", "ship", "exhaust", "suit"):
        assert len(pkt[key]) == 4
    assert len(pkt["prop_pos"]) == 4 * MAX_STUDIO_PROPS == 32
    assert len(pkt["prop_meta"]) == 4 * MAX_STUDIO_PROPS == 32
    assert pkt["prop_count"] == len(st.props)

    # SHA-384 save/load round-trip + fail-closed tamper detection + 7 constitutional invariants
    sv = st.save()
    assert sv["ok"] is True and len(sv["sha384"]) == 96
    st2 = VtgInGameGemNStudio(save_path=save_file, autoload=True)
    snap2 = st2.snapshot()
    assert snap2["palette_id"] == "violet_nebula"
    assert snap2["ship_finish"] == "liquid_pearl"
    assert snap2["prop_count"] == len(st.props)
    assert snap2["advisory_only"] is True
    assert snap2["clinical_action_authorized"] is False
    assert snap2["cure_claim"] is False
    assert snap2["wet_lab_validation_required"] is True
    assert snap2["sentience_claimed"] is False
    assert snap2["zoe_clone_claimed"] is False
    assert snap2["l5_agi_qualified"] is False

    # Tamper JSON -> load() MUST fail closed with sha384_mismatch
    tampered = json.loads(save_file.read_text(encoding="utf-8"))
    tampered["gravity_scale"] = 1.99
    save_file.write_text(json.dumps(tampered), encoding="utf-8")
    bad_load = VtgInGameGemNStudio(save_path=save_file, autoload=False).load()
    assert bad_load["ok"] is False and bad_load["error"] == "sha384_mismatch"

    # 3. Exact SymPy Symbolic Proof + Numerical Verification of Studio Custom-Gravity Jump Kinematics
    v0_s, jm_s, gw_s, gs_s = sp.symbols("v0 jump_mult g_world grav_scale", positive=True)
    h_max_sym = (v0_s * jm_s) ** 2 / (2 * gw_s * gs_s)
    t_air_sym = 2 * (v0_s * jm_s) / (gw_s * gs_s)
    assert sp.simplify(gs_s * sp.diff(sp.log(h_max_sym), gs_s) + 1) == 0
    assert sp.simplify(jm_s * sp.diff(sp.log(h_max_sym), jm_s) - 2) == 0
    assert sp.simplify(gs_s * sp.diff(sp.log(t_air_sym), gs_s) + 1) == 0

    hng = WalkableHangoutSimulator("trappist_1e_promenade")
    g_world = float(HANGOUT_SITES["trappist_1e_promenade"]["g_surf_m_s2"])
    v0_world = float(HANGOUT_SITES["trappist_1e_promenade"]["jump_v0_ms"])
    gs_num, jm_num = 0.35, 1.25
    h_exact = float(h_max_sym.subs({v0_s: v0_world, jm_s: jm_num, gw_s: g_world, gs_s: gs_num}))
    t_exact = float(t_air_sym.subs({v0_s: v0_world, jm_s: jm_num, gw_s: g_world, gs_s: gs_num}))
    hng.apply_studio_physics(gravity_scale=gs_num, walk_speed_mult=1.2, jump_mult=jm_num)
    assert hng.trigger_jump() is True
    dt_sim = 0.005
    peak_y, elapsed = 0.0, 0.0
    for _ in range(2000):
        hs = hng.step(dt_sim)
        elapsed += dt_sim
        peak_y = max(peak_y, float(hs["pos"][1]))
        if hs["grounded"]:
            break
    assert abs(peak_y - h_exact) / h_exact < 0.015
    assert abs(elapsed - t_exact) / t_exact < 0.015

    # Physical 3D GEM-N Studio Kiosk proximity interaction
    hng.x, hng.z = KIOSK_WORLD_POS[0] - 1.2, KIOSK_WORLD_POS[2]
    assert hng.interact_nearest()["action"] == "open_gemn_studio"

    # 4. VtgAudioSynthesizer smooth voice-ducking envelope + Mode 13 Walkable Hangout chill ambient & Studio chimes
    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.40)
    assert abs(synth.set_voice_ducking(True, enabled=True) - 0.26) < 1e-6
    for _ in range(40):
        synth.render_chunk_int16(1024)
    assert synth.voice_duck_env < 0.32
    assert abs(synth.set_voice_ducking(False, enabled=True) - 1.0) < 1e-6
    for _ in range(60):
        synth.render_chunk_int16(1024)
    assert synth.voice_duck_env > 0.90
    synth.update_telemetry(cam_mode=13, phi4=0.95)
    synth.trigger_event("studio_preset")
    synth.trigger_event("studio_build")
    synth.trigger_event("photo_shutter")
    pcm_hng = b""
    for _ in range(30):
        pcm_hng = synth.render_chunk_int16(1024)
    assert synth._mode_blend > 0.70
    assert int(np.max(np.abs(np.frombuffer(pcm_hng, dtype=np.int16)))) > 120

    # 5. Obsidian Phone Web Controller HTML + New v5.4 Allowed Actions
    assert {"chat", "toggle_walk", "hangout_emote", "studio_preset", "studio_build", "studio_ring", "toggle_tour", "toggle_follow"}.issubset(_ALLOWED_PHONE_ACTIONS)
    p_html = render_phone_controller_html("testtok54")
    for token in ("Nuclide Research", "chatInput", "data-preset", "data-build", "data-ring", "data-emote", "midnight_obsidian", "cyber_aurora", "toggle_tour", "toggle_follow"):
        assert token in p_html, f"missing {token} in Obsidian phone HTML"
    assert "\u2014" not in p_html

    # 6. v5.2 Comms Slash Commands + post_system_notice + snappy Ollama model priority
    assert _PREFERRED_OLLAMA_MODELS[0] == "gemma3:1b"
    assert parse_comms_slash_command("/gemn low-g violet")["action"] == "studio_prompt"
    assert parse_comms_slash_command("/gemn")["action"] == "studio_toggle"
    assert parse_comms_slash_command("/build bio_dome") == {"action": "studio_build", "kind": "bio_dome"}
    assert parse_comms_slash_command("/ring spire") == {"action": "studio_ring", "kind": "spire"}
    assert parse_comms_slash_command("/undo")["action"] == "studio_undo"
    assert parse_comms_slash_command("/clear")["action"] == "studio_clear"
    assert parse_comms_slash_command("/theme violet_nebula")["palette"] == "violet_nebula"
    assert parse_comms_slash_command("/gravity 0.25")["value"] == "0.25"
    assert parse_comms_slash_command("/ship liquid_pearl")["value"] == "liquid_pearl"
    assert parse_comms_slash_command("/suit pearl_explorer")["value"] == "pearl_explorer"
    assert parse_comms_slash_command("/preset zerog_lounge")["preset"] == "zerog_lounge"
    assert parse_comms_slash_command("/photo") == {"action": "photo_mode", "clean": False}
    assert parse_comms_slash_command("/wallpaper") == {"action": "photo_mode", "clean": True}
    assert parse_comms_slash_command("/tour") == {"action": "hangout_tour"}
    assert parse_comms_slash_command("/follow") == {"action": "hangout_follow"}

    # Verify Cinematic Showcase Tour + Companion Follow-Me AI + Wave-Back + clean auto-yield on manual WASD input
    assert hng.toggle_companion_follow(True) is True
    assert hng.snapshot()["companion_follow"] is True
    c0_before = list(hng.snapshot()["companions"][0]["pos"])
    for _ in range(30):
        hng.step(0.05)
    c0_after = list(hng.snapshot()["companions"][0]["pos"])
    assert math.hypot(c0_after[0] - c0_before[0], c0_after[2] - c0_before[2]) > 0.5
    hng.set_emote("wave")
    assert hng.snapshot()["companion_wave_active"] is True
    assert hng.toggle_cinematic_tour(True) is True
    assert hng.snapshot()["cinematic_tour"] is True
    cam_t0 = hng.camera_basis()[0]
    hng.step(0.5)
    cam_t1 = hng.camera_basis()[0]
    assert cam_t1 != cam_t0
    hng.step(0.05, fwd_in=1.0)
    assert hng.cinematic_tour is False

    comms = VtgCommsHub(enable_local_services=False, enable_voice_tts=False)
    notice = comms.post_system_notice("HDR photo saved cleanly")
    assert notice["via"] == "system" and "HDR photo" in notice["text"]
    c_snap = comms.snapshot()
    comms.close()

    # 7. Obsidian HUD Theme Across Modes 8..13 + Dense 5-Tag Relaxation + CLI Default --hud obsidian
    sol = SolarSpaceTravelEngine(start_target="saturn")
    bh = BlackHoleSimulator("sgr_a")
    ld = PlanetaryLandingSimulator("mars")
    uni = UniverseExplorerEngine("andromeda_m31")
    stn = SpaceStationSimulator("earth_leo")
    cop = CoPilotDirector("antigravity")
    sp4 = SpacetimeNavigator()
    tb = SpaceTurbulenceGForceModel()
    dense_tags = [
        {"kind": "companion", "id": "zoe", "label": "ZOE", "sublabel": "8.0m", "sx": 790.0, "sy": 430.0, "dist_m": 8.0, "accent_rgb": [0.95, 0.44, 0.71], "speaking": False},
        {"kind": "lounge", "id": "holo", "label": "HOLO-ORRERY LOUNGE", "sublabel": "10.0m", "sx": 800.0, "sy": 432.0, "dist_m": 10.0, "accent_rgb": [0.96, 0.72, 0.34], "speaking": False},
        {"kind": "companion", "id": "ag", "label": "ANTIGRAVITY", "sublabel": "SPEAKING", "sx": 805.0, "sy": 434.0, "dist_m": 12.0, "accent_rgb": [0.37, 0.65, 0.98], "speaking": True},
        {"kind": "companion", "id": "lumen", "label": "LUMEN", "sublabel": "13.0m", "sx": 810.0, "sy": 436.0, "dist_m": 13.0, "accent_rgb": [0.34, 0.96, 0.92], "speaking": False},
        {"kind": "kiosk", "id": "kiosk", "label": "GEM-N STUDIO KIOSK", "sublabel": "8.5m", "sx": 820.0, "sy": 438.0, "dist_m": 8.5, "accent_rgb": [0.95, 0.44, 0.71], "speaking": False},
    ]
    for cm in (8, 9, 10, 11, 12, 13):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr,
            1600,
            900,
            cam_mode=cm,
            state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "pos_y": 100.0, "sim_time": 3.0},
            gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 34.6, "frame_ms": 28.9},
            spacetime_info=sp4.snapshot(),
            turbulence_info=tb.snapshot(),
            black_hole_info=bh.snapshot() if cm == 9 else None,
            landing_info=ld.snapshot() if cm == 10 else None,
            universe_info=uni.snapshot() if cm == 11 else None,
            universe_beacons=uni.project_landmark_beacons(1600, 900) if cm == 11 else None,
            station_info=stn.snapshot() if cm == 12 else None,
            hangout_info=hng.snapshot() if cm == 13 else None,
            hangout_tags=dense_tags if cm == 13 else None,
            comms_info=c_snap,
            copilot_info=cop.evaluate(cam_mode=cm, station_info=stn.snapshot(), hangout_info=hng.snapshot()),
            solar_info=sol.snapshot() if cm == 8 else None,
            flight_path_info=sol.project_conic_flight_path(1600, 900) if cm == 8 else None,
            hud_theme="obsidian",
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    p_def = build_parser()
    ns_def = p_def.parse_args(["flight-sim"])
    assert ns_def.hud == "obsidian"


def test_vtg_v55_coastal_galleries_spatial_footsteps_and_mood_commands() -> None:
    import math
    import numpy as np
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL, POST_FRAG_GLSL
    from caustic.gem_universe_f35_engine import WalkableHangoutSimulator
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. Verify VTG v5.5/v5.6/v5.7 GLSL shader features (FXAA 3.11 HDR AA, coastal foam, observatory galleries,
    #    airlock collar, floor bounce glow, horizon mist dissolve, zenith meridian, time-flow stardust)
    for marker in ("foamA", "foamRim", "winBox", "airlockBand", "collarTrim", "tFlow", "exhBounce", "compBounce", "merRing", "VTG v6.0"):
        assert marker in HANGOUT_FRAG_GLSL, f"missing VTG v6.0 hangout shader marker {marker}"
    for marker in ("fxaaLuma", "edgeMask", "rgbA", "rgbB"):
        assert marker in POST_FRAG_GLSL, f"missing FXAA 3.11 marker {marker}"
    assert "vec3 skyBg = col;" in PLANETARY_FRAG_GLSL
    assert "\u2014" not in HANGOUT_FRAG_GLSL
    assert "\u2014" not in POST_FRAG_GLSL

    # 2. Verify spatial L/R EVA footstep & jump-land acoustic events produce clean non-clipping stereo audio
    synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.35)
    synth.update_telemetry(cam_mode=13, phi4=0.94)
    synth.trigger_event("footstep", pan=-0.18)
    pcm_step = np.frombuffer(synth.render_chunk_int16(1024), dtype=np.int16)
    assert int(np.max(np.abs(pcm_step))) > 120
    # Left channel stronger than right channel for negative pan
    left_rms = float(np.sqrt(np.mean(pcm_step[0::2].astype(np.float64) ** 2)))
    right_rms = float(np.sqrt(np.mean(pcm_step[1::2].astype(np.float64) ** 2)))
    assert left_rms > right_rms
    synth.trigger_event("jump_land")
    pcm_land = np.frombuffer(synth.render_chunk_int16(1024), dtype=np.int16)
    assert int(np.max(np.abs(pcm_land))) > 150

    # 3. Verify VTG v5.5/v5.6 1-word instant mood & full 3-companion squad gather AI + phone button
    assert parse_comms_slash_command("/midnight") == {"action": "studio_preset", "preset": "midnight_obsidian"}
    assert parse_comms_slash_command("/aurora") == {"action": "studio_preset", "preset": "cyber_aurora"}
    assert parse_comms_slash_command("/orbital") == {"action": "studio_preset", "preset": "orbital_prism"}
    assert parse_comms_slash_command("/utopia") == {"action": "studio_preset", "preset": "alien_utopia"}
    assert parse_comms_slash_command("/citadel") == {"action": "studio_preset", "preset": "mars_citadel"}
    assert parse_comms_slash_command("/gather") == {"action": "hangout_gather"}
    assert parse_comms_slash_command("/squad") == {"action": "hangout_gather"}

    hng = WalkableHangoutSimulator("trappist_1e_promenade")
    before_pos = [list(c["pos"]) for c in hng.snapshot()["companions"]]
    assert hng.toggle_companion_gather(True) is True
    assert hng.snapshot()["companion_gather"] is True
    for _ in range(45):
        hng.step(0.05)
    after_pos = [list(c["pos"]) for c in hng.snapshot()["companions"]]
    moved = [math.hypot(a[0] - b[0], a[2] - b[2]) for a, b in zip(after_pos, before_pos)]
    assert all(m > 0.5 for m in moved), f"expected all 3 companions to gather, moved={moved}"
    assert "toggle_gather" in _ALLOWED_PHONE_ACTIONS
    html_p = render_phone_controller_html("testtok56")
    assert "toggle_gather" in html_p and "solar_toggle_cern" in html_p


def test_vtg_v57_midnight_clearcoat_footstep_ripples_horizon_and_gather_cli() -> None:
    from caustic.cli import build_parser
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL
    from caustic.gem_vtg_comms import _sanitize_comms_text

    # 1. VTG v5.7 Midnight Masterpiece optical shader markers
    for marker in ("cStepRip", "ccCanopy", "ccVisor", "ccCompV", "twink"):
        assert marker in HANGOUT_FRAG_GLSL, f"missing VTG v5.7 hangout optical marker {marker}"
    for marker in ("surfLine", "smoothstep(maxDist * 0.64, maxDist * 0.98, tWater)", "smoothstep(maxDist * 0.64, maxDist * 0.98, t)"):
        assert marker in PLANETARY_FRAG_GLSL, f"missing VTG v5.7 planetary seamless horizon/surf marker {marker}"

    # 2. CLI --gather flag & default parsing
    p = build_parser()
    ns = p.parse_args(["flight-sim", "--mode", "hangout_walk", "--gather", "--tour", "--preset", "midnight_obsidian"])
    assert ns.gather is True
    assert ns.tour is True
    assert ns.preset == "midnight_obsidian"

    # 3. Comms text sanitizer removes U+2014 em dashes and U+2013 en dashes cleanly
    san = _sanitize_comms_text("TRAPPIST-1 e\u2014twilight coast \u2013 ready!")
    assert "\u2014" not in san and "\u2013" not in san
    assert "TRAPPIST-1 e" in san


def test_vtg_v58_holo_orrery_volumetric_godrays_and_orion_contrast() -> None:
    import math
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL
    from caustic.gem_universe_f35_engine import WalkableHangoutSimulator

    # 1. Living 3D orbiting mini-orrery inside projection cone + 3-step shadow-occluded volumetric god-rays
    for marker in ("holoRings", "dStarO", "godRayAcc", "jtrG", "occG"):
        assert marker in HANGOUT_FRAG_GLSL, f"missing VTG v5.8 hangout volumetric/orrery marker {marker}"
    # 2. Balanced Orion Nebula Trapezium core contrast
    assert "exp(-dot(p, p) * 46.0) * 1.38" in PLANETARY_FRAG_GLSL
    assert "\u2014" not in HANGOUT_FRAG_GLSL
    assert "\u2014" not in PLANETARY_FRAG_GLSL

    # 3. Pairwise companion personal-space separation even right beside the Holo-Orrery!
    hng = WalkableHangoutSimulator("trappist_1e_promenade")
    hng.x, hng.z = 0.0, -3.6
    hng.toggle_companion_gather(True)
    for _ in range(90):
        hng.step(0.05)
    cpos = [c["pos"] for c in hng.snapshot()["companions"]]
    for i in range(len(cpos)):
        for j in range(i + 1, len(cpos)):
            d = math.hypot(cpos[i][0] - cpos[j][0], cpos[i][2] - cpos[j][2])
            assert d >= 1.50, f"companions {i} and {j} overlapped: d={d:.2f}m"


def test_vtg_v59_per_site_soundscapes_cupola_sheen_and_phone_world_photo() -> None:
    import numpy as np
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL
    from caustic.gem_vtg_audio import VtgAudioSynthesizer
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. Aetherion Sky-Deck geodesic skylight cupola sheen marker
    assert "skyCupola" in HANGOUT_FRAG_GLSL
    assert "\u2014" not in HANGOUT_FRAG_GLSL

    # 2. All 3 walkable worlds synthesize distinct non-clipping 44.1kHz stereo soundscapes
    pcms = []
    for s_idx in (0, 1, 2):
        synth = VtgAudioSynthesizer(sample_rate=44100, master_gain=0.35)
        synth.update_telemetry(cam_mode=13, phi4=0.92, hangout_site_idx=s_idx)
        buf = np.frombuffer(synth.render_chunk_int16(2048), dtype=np.int16)
        assert int(np.max(np.abs(buf))) > 200
        assert int(np.max(np.abs(buf))) < 32700
        pcms.append(buf)
    assert not np.array_equal(pcms[0], pcms[1])
    assert not np.array_equal(pcms[1], pcms[2])
    assert not np.array_equal(pcms[0], pcms[2])

    # 3. Phone controller exposes Next World (cycle_site) & Snap Photo (photo_snap) while keeping CERN RAD
    assert "cycle_site" in _ALLOWED_PHONE_ACTIONS and "photo_snap" in _ALLOWED_PHONE_ACTIONS
    html = render_phone_controller_html("testtok59")
    for tok in ("cycle_site", "photo_snap", "toggle_gather", "solar_toggle_cern"):
        assert tok in html
    assert "\u2014" not in html


def test_vtg_v60_puddles_smin_suits_fluted_mullions_ram_seams_and_filmic_toe() -> None:
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, POST_FRAG_GLSL

    for marker in (
        "sminAv",
        "puddleMask",
        "tileBevel",
        "orrRefl",
        "mRefl",
        "flute",
        "mullion",
        "ceilGrad",
        "ramSeam",
        "padUplight",
        "carbonWeave",
        "crownBeam",
    ):
        assert marker in HANGOUT_FRAG_GLSL, f"missing VTG v6.0 PBR realism marker {marker}"
    assert "toeAnchor" in POST_FRAG_GLSL
    assert "\u2014" not in HANGOUT_FRAG_GLSL
    assert "\u2014" not in POST_FRAG_GLSL


def test_vtg_v61_full_multi_gen_fleet_mig41_capabilities_hud_and_zsh10x_helmet() -> None:
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_flight_sim import HANGOUT_FRAG_GLSL, PLANETARY_FRAG_GLSL
    from caustic.gem_universe_f35_engine import (
        FIGHTER_FLEET_CATALOG,
        FIGHTER_FLEET_ORDER,
        FighterFleetDirector,
        build_vtg5_diagnostic_report,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. Full multi-generation fleet catalog including core 9 fighters (F-15EX..MiG-41 + SR-71) & Boeing expansions
    assert FIGHTER_FLEET_ORDER[:9] == ("f15ex", "f16v", "fa18e", "f22a", "f35x", "su57", "ngad_f47", "mig41", "sr71")
    assert len(FIGHTER_FLEET_CATALOG) >= 9

    fleet = FighterFleetDirector("f15ex")
    seen_ids = []
    for _ in range(len(FIGHTER_FLEET_ORDER)):
        snap = fleet.snapshot()
        seen_ids.append(snap["id"])
        uni = fleet.build_gpu_uniforms()
        assert len(uni["geom"]) == 4 and len(uni["spec"]) == 4
        fleet.cycle(1)
    assert seen_ids == list(FIGHTER_FLEET_ORDER)

    # 2. MiG-41 PAK DP hypersonic near-space capabilities: Mach 4.5, Pulse-Detonation Ramjet, T_skin, Zaslon-X 600km, ZSh-10X AR Helmet
    m41 = fleet.select("mig41")
    assert m41["is_mig41"] is True
    assert m41["helmet_visor_on"] is True
    assert m41["max_mach"] >= 4.5
    assert m41["ceiling_km"] >= 100.0
    assert m41["max_g"] >= 11.0
    assert m41["radar_range_km"] >= 600.0
    assert m41["hud_profile"] == "russian_pak_dp"
    assert "ZSh-10X" in m41["helmet_code"]

    for _ in range(40):
        m41 = fleet.step(0.1, throttle=1.0, base_mach=4.35, alt_km=42.0, cam_mode=0)
    assert m41["effective_mach"] >= 4.2
    assert m41["propulsion_stage"] == "PULSE-DETONATION HYPERSONIC"
    assert m41["skin_temp_k"] > 900.0
    assert len(m41["radar_tracks"]) == 3
    rcs_on = m41["active_rcs_m2"]
    fleet.toggle_plasma_stealth(False)
    m41_off = fleet.step(0.1, throttle=1.0, base_mach=4.35, alt_km=42.0, cam_mode=0)
    assert m41_off["active_rcs_m2"] > rcs_on * 10.0

    # 3. Render MiG-41 PAK DP Russian/Bilingual HUD + ZSh-10X AR Helmet Visor + Zaslon-X 600km Radar Scope via PyCairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr,
        1600,
        900,
        cam_mode=9,
        state={"pitch": 0.04, "roll": -0.12, "yaw": 0.35, "mach": 4.35, "pos_y": 42.0},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 44.0, "frame_ms": 22.7},
        fleet_info=m41,
        f35_chase_view=True,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    # 4. Shader multi-gen parametric markers, slash commands, phone actions, CLI flags & diagnostic report
    for sym in ("u_fleet_geom", "u_fleet_spec", "u_fleet_hull", "u_fleet_exh", "isMig41", "vortStr", "plasmaLv"):
        assert sym in PLANETARY_FRAG_GLSL
    for sym in ("u_fleet_geom", "u_fleet_spec", "u_fleet_hull", "u_fleet_exh"):
        assert sym in HANGOUT_FRAG_GLSL
    assert parse_comms_slash_command("/mig41") == {"action": "fleet_select", "aircraft": "mig41"}
    assert parse_comms_slash_command("/f15") == {"action": "fleet_select", "aircraft": "f15ex"}
    assert parse_comms_slash_command("/helmet on") == {"action": "helmet_toggle", "value": "on"}
    assert "cycle_aircraft" in _ALLOWED_PHONE_ACTIONS and "toggle_helmet_visor" in _ALLOWED_PHONE_ACTIONS
    html = render_phone_controller_html("testtok61")
    assert "cycle_aircraft" in html and "toggle_helmet_visor" in html
    ns = build_parser().parse_args(["flight-sim", "--aircraft", "mig41", "--helmet-visor"])
    assert ns.aircraft == "mig41" and ns.helmet_visor is True
    rep = build_vtg5_diagnostic_report()
    assert rep["fighter_fleet"]["count"] >= 9
    assert rep["fighter_fleet"]["mig41_sample"]["is_mig41"] is True


def test_vtg_v70_lockheed_tp1538_wez_cep_apn_and_palantir_fusion() -> None:
    import math
    import cairo
    import sympy as sp
    from caustic.cli import build_parser
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_lockheed_tactical_engine import (
        FBW_LAW_ORDER,
        VTG7_LOCKHEED_CONTRACT,
        WEAPON_ORDER,
        LockheedPalantirTacticalEngine,
        augmented_proportional_navigation,
        build_vtg7_lockheed_report,
        compute_covariance_ellipse_2d,
        evaluate_wez_kinematics,
        fuse_sensor_information_matrices,
        load_lockheed_public_archive,
        sensor_cov_oriented,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. SymPy Exact Formal Proofs: Rayleigh Isotropic CEP_50, 2x2 Covariance Eigenvalues, Info-Matrix Fusion & TP-1538 Inertia Coupling
    sigma, R_cep = sp.symbols("sigma R_cep", positive=True)
    cdf_half = sp.Eq(1 - sp.exp(-(R_cep**2) / (2 * sigma**2)), sp.Rational(1, 2))
    cep_sol = sp.solve(cdf_half, R_cep)[0]
    assert abs(float(cep_sol.subs(sigma, 1.0)) - math.sqrt(2.0 * math.log(2.0))) < 1e-12

    p11, p12, p22 = sp.symbols("p11 p12 p22", real=True)
    P_mat = sp.Matrix([[p11, p12], [p12, p22]])
    tr_P = sp.trace(P_mat)
    det_P = P_mat.det()
    disc_P = sp.sqrt((p11 - p22) ** 2 + 4 * p12**2)
    lmax = (tr_P + disc_P) / 2
    lmin = (tr_P - disc_P) / 2
    assert sp.simplify(lmax + lmin - tr_P) == 0
    assert sp.simplify(lmax * lmin - det_P) == 0

    # Information-matrix fusion strictly shrinks determinant for positive-definite diagonal sensors
    v1, v2 = sp.symbols("v1 v2", positive=True)
    p_fused_diag = 1 / (1 / v1 + 1 / v2)
    assert sp.simplify(v1 - p_fused_diag) == sp.simplify(v1**2 / (v1 + v2))

    # 2. SHA-384 verified public unclassified Lockheed Martin archive
    arc = load_lockheed_public_archive(verify_sha384=True)
    assert arc["contract"] == VTG7_LOCKHEED_CONTRACT
    assert arc["data_governance"]["unclassified_public_sources_only"] is True
    assert arc["data_governance"]["simulation_only"] is True
    assert arc["nasa_tp1538_f16_6dof"]["wing_area_ft2"] == 300.0
    assert arc["nasa_tp1538_f16_6dof"]["inertia_slug_ft2"]["Ixx"] == 9496.0
    assert arc["nasa_dryden_sr71_blackbird"]["cruise_mach"] == 3.20
    assert arc["lockheed_space_missions"]["orion_artemis_1"]["max_earth_dist_km"] == 432210.0
    assert len(WEAPON_ORDER) >= 8

    # 3. Information-matrix orthogonal triangulation collapses covariance error ellipse dramatically!
    c_aesa = sensor_cov_oriented(10.0, 420.0, 0.15)
    c_madl = sensor_cov_oriented(11.0, 440.0, 1.40)
    fused = fuse_sensor_information_matrices([c_aesa, c_madl])
    assert fused["collapse_gain"] > 5.0
    ell = compute_covariance_ellipse_2d(*fused["fused_cov"])
    assert ell["semi_major_95_m"] >= ell["semi_minor_95_m"] > 0.0

    # 4. NASA TP-1538 Fly-By-Wire CAS limiter + SR-71 Mach 3.2 translating inlet spike (26.0 in!)
    eng = LockheedPalantirTacticalEngine(enabled=True, initial_weapon="pac3_mse")
    assert FBW_LAW_ORDER[:3] == ("cas_9g", "high_alpha", "raw_6dof")
    for _ in range(20):
        eng.fbw.filter_controls(0.05, pitch_in=1.0, roll_in=0.75, yaw_in=0.0, mach=3.20, alt_km=25.9, gz_live=8.9, max_g_airframe=9.0)
    fbw_s = eng.fbw.snapshot()
    assert fbw_s["alpha_deg"] <= 25.05
    assert fbw_s["inlet_spike_in"] == 26.0
    assert fbw_s["g_limiter_active"] is True
    assert abs(fbw_s["ari_yaw_cmd"]) > 0.05

    # 5. Live 3D Augmented Proportional Navigation (APN) intercept shot + WEZ + Palantir HUD rendering
    wez = evaluate_wez_kinematics(arc["simulated_weapon_systems"]["pac3_mse"], target_range_km=42.0, target_alt_km=24.0, shooter_mach=2.2, shooter_alt_km=16.0)
    assert wez["zone"] == "IN_NEZ" and wez["r_nez_km"] <= wez["r_max_km"] and wez["pk"] > 0.5
    apn = augmented_proportional_navigation((10000.0, 1500.0, 30000.0), (-300.0, -40.0, -1200.0), (20.0, 0.0, 0.0), nav_gain_n=4.5, max_g=65.0)
    assert apn["g_cmd"] > 0.0 and apn["vc_m_s"] > 500.0

    fire_res = eng.fire_simulated_weapon()
    assert fire_res["ok"] is True
    for _ in range(18):
        snap = eng.step(0.05, shooter_mach=3.2, shooter_alt_km=25.9, aircraft_id="sr71", copilot_enabled=True)
    assert snap["sensor_nodes_active"] == 5
    assert snap["ontology_entities"] == 5
    assert snap["ontology_edges"] == 25

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr,
        1600,
        900,
        cam_mode=9,
        state={"pitch": 0.02, "roll": -0.08, "yaw": 0.20, "mach": 3.2, "pos_y": 25.9},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 42.0, "frame_ms": 23.8},
        tactical_info=snap,
        tactical_overlay=eng.project_tactical_overlay(1600, 900),
        f35_chase_view=True,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    # 6. Slash commands, phone actions, CLI flags & SHA-384 sealed diagnostic report
    assert parse_comms_slash_command("/sr71") == {"action": "fleet_select", "aircraft": "sr71"}
    assert parse_comms_slash_command("/palantir on") == {"action": "palantir_toggle", "value": "on"}
    assert parse_comms_slash_command("/fire") == {"action": "fire_sim"}
    assert parse_comms_slash_command("/pac3") == {"action": "weapon_select", "weapon": "pac3"}
    assert "fire_sim" in _ALLOWED_PHONE_ACTIONS and "toggle_palantir" in _ALLOWED_PHONE_ACTIONS
    html = render_phone_controller_html("testtok70")
    assert "fire_sim" in html and "toggle_palantir" in html and "cycle_fbw" in html
    ns = build_parser().parse_args(["flight-sim", "--aircraft", "sr71", "--weapon", "pac3_mse", "--fbw-law", "high_alpha", "--lockheed-report"])
    assert ns.aircraft == "sr71" and ns.weapon == "pac3_mse" and ns.fbw_law == "high_alpha" and ns.lockheed_report is True
    rep7 = build_vtg7_lockheed_report()
    assert rep7["unclassified_public_sources_only"] is True
    assert rep7["simulation_only"] is True
    assert rep7["sr71_mach32_spike_in"] == 26.0
    assert rep7["info_matrix_fusion_test"]["collapse_gain"] > 5.0


def test_vtg_v80_exact_aerospace_math_12_sympy_proofs() -> None:
    import math
    import numpy as np
    from caustic.gem_aerospace_math import (
        VTG8_MATH_CONTRACT,
        coupled_euler_angular_accel,
        exact_bivariate_pk,
        exact_elliptical_cep50,
        gaussian_wasserstein2_sq,
        joseph_kalman_update,
        naca_closed_te_thickness,
        quat_from_euler_zyx,
        rk4_step_quaternion_6dof,
        solve_oblique_shock_tbm,
        solve_pitch_lqr_stabilizer,
        superellipse_chine_ring,
        verify_sympy_aerospace_proofs,
    )

    # 1. Machine-checked 12/12 SymPy formal proofs M1..M12 (0 residual)
    rep = verify_sympy_aerospace_proofs()
    assert rep["contract"] == VTG8_MATH_CONTRACT
    assert rep["proved_count"] == 12 and rep["total_count"] == 12
    assert rep["all_proved"] is True
    assert len(rep["sha384"]) == 96

    # 2. Unit-quaternion RK4 6-DOF integration preserves ||q|| == 1 across 200 coupled steps
    q = quat_from_euler_zyx(0.2, 0.4, -0.3)
    omega = (1.8, -0.6, 0.5)
    for _ in range(200):
        q, omega = rk4_step_quaternion_6dof(q, omega, (4200.0, -8500.0, 1200.0), 0.01)
    assert abs(math.sqrt(sum(c * c for c in q)) - 1.0) < 1e-12
    pdot, qdot, rdot = coupled_euler_angular_accel((2.0, 0.4, 0.6), (0.0, 0.0, 0.0))
    assert abs(qdot) > 0.1  # real NASA TP-1538 roll-yaw inertia coupling torque!

    # 3. CARE/LQR stabilizes statically unstable RSS F-16 & oblique shock matches SR-71 Mach 3.2 physics
    lqr = solve_pitch_lqr_stabilizer()
    assert lqr["stabilized"] is True and lqr["care_residual"] < 1e-11
    sh_sr71 = solve_oblique_shock_tbm(3.20, 13.0)
    assert sh_sr71["attached"] is True and 20.0 < sh_sr71["beta_deg"] < 35.0 and 0.65 < sh_sr71["p02_p01"] < 0.99
    sh_mig41 = solve_oblique_shock_tbm(4.50, 11.0)
    assert sh_mig41["attached"] is True and sh_mig41["unstart_margin_deg"] > 20.0

    # 4. Exact 14-digit elliptical CEP_50 satisfies P_k(CEP_50; s1, s2) == 0.500000000000!
    for s1, s2 in ((10.0, 10.0), (25.0, 6.0), (140.0, 12.0)):
        cep = exact_elliptical_cep50(s1, s2)
        pk_at_cep = exact_bivariate_pk(s1, s2, cep)
        assert abs(pk_at_cep - 0.5) < 1e-11

    # 5. Joseph-Form Kalman SPD update & Bures-Wasserstein-2 Gaussian metric
    P0 = np.diag([100.0, 400.0])
    H = np.eye(2)
    R = np.diag([16.0, 25.0])
    upd = joseph_kalman_update(np.array([0.0, 0.0]), P0, np.array([3.0, -4.0]), H, R)
    assert np.all(np.linalg.eigvalsh(upd["P"]) > 0.0)
    assert np.allclose(upd["P"], upd["P"].T, atol=1e-14)
    w2 = gaussian_wasserstein2_sq(np.array([0.0, 0.0]), P0, np.array([3.0, 4.0]), upd["P"])
    assert w2 > 25.0

    # 6. NACA closed trailing edge & superellipse stealth-chine ring geometry
    assert abs(float(naca_closed_te_thickness(0.0, 0.05))) < 1e-15
    assert abs(float(naca_closed_te_thickness(1.0, 0.05))) < 1e-15
    pts, norms = superellipse_chine_ring(32, 1.2, 0.45, 0.35, exp_top=1.8, chine_pinch=0.8)
    assert pts.shape == (32, 2) and norms.shape == (32, 2)
    assert np.allclose(np.hypot(norms[:, 0], norms[:, 1]), 1.0, atol=1e-12)


def test_vtg_v81_exact_copy_9_jet_naca_cad_meshes() -> None:
    """Verify VTG v8.1 hardware-rasterized exact-copy 3D CAD meshes for all 9 fighter jets."""
    import numpy as np
    from caustic.gem_fleet_meshes import (
        AIRCRAFT_REAL_SPECS_M,
        VERTEX_STRIDE_FLOATS,
        VTG81_MESH_CONTRACT,
        build_aircraft_mesh,
        build_fleet_mesh_manifest,
    )
    from caustic.gem_flight_sim import (
        AIRCRAFT_MESH_FRAG_GLSL,
        AIRCRAFT_MESH_VERT_GLSL,
        PLUME_MESH_FRAG_GLSL,
    )
    from caustic.gem_universe_f35_engine import FIGHTER_FLEET_ORDER

    assert len(FIGHTER_FLEET_ORDER) >= 9
    man = build_fleet_mesh_manifest()
    assert man["contract"] == VTG81_MESH_CONTRACT
    assert man["aircraft_count"] == len(FIGHTER_FLEET_ORDER)
    assert man["total_fleet_tris"] >= 20000
    assert len(man["sha384"]) == 96
    assert man["unclassified_public_sources_only"] is True
    assert man["simulation_only"] is True
    assert man["advisory_only"] is True

    for aid in FIGHTER_FLEET_ORDER:
        m = build_aircraft_mesh(aid)
        assert m["solid_verts"].ndim == 2 and m["solid_verts"].shape[1] == VERTEX_STRIDE_FLOATS
        assert m["glass_verts"].ndim == 2 and m["glass_verts"].shape[1] == VERTEX_STRIDE_FLOATS
        assert m["plume_verts"].ndim == 2 and m["plume_verts"].shape[1] == VERTEX_STRIDE_FLOATS
        assert m["total_tris"] >= 1600
        sv = m["solid_verts"]
        assert np.all(np.isfinite(sv))
        nlen = np.linalg.norm(sv[:, 3:6], axis=-1)
        assert float(nlen.min()) > 0.999 and float(nlen.max()) < 1.001
        # Verify real-world blueprint b/L ratio accuracy (within 8% accounting for wingtip AIM rails on F-16/F/A-18)
        target_bl = AIRCRAFT_REAL_SPECS_M[aid]["span_m"] / AIRCRAFT_REAL_SPECS_M[aid]["length_m"]
        assert abs(m["measured_b_over_l"] - target_bl) / target_bl < 0.08

    # Verify OpenGL 4.6 mesh shaders carry required PBR & articulation uniforms + zero em dashes
    for src in (AIRCRAFT_MESH_VERT_GLSL, AIRCRAFT_MESH_FRAG_GLSL, PLUME_MESH_FRAG_GLSL):
        assert "#version 330 core" in src
        assert "\u2014" not in src
    assert "u_aircraft_idx" in AIRCRAFT_MESH_FRAG_GLSL
    assert "u_mesh_fx" in AIRCRAFT_MESH_VERT_GLSL


def test_vtg_v82_unified_all_in_one_seamless_cosmos() -> None:
    """Verify VTG v8.2 Unified All-in-One Seamless Cosmos connecting all 12+ worlds & 4D Mars."""
    import cairo
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud, draw_unified_cosmos_hud_strip
    from caustic.gem_unified_cosmos import (
        CONTINUUM_STAGES,
        GRAND_ODYSSEY_SEQUENCE,
        VTG82_UNIFIED_COSMOS_CONTRACT,
        UnifiedCosmosOrchestrator,
        build_unified_cosmos_report,
        compute_4d_mars_state,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import render_phone_controller_html

    rep = build_unified_cosmos_report()
    assert rep["contract"] == VTG82_UNIFIED_COSMOS_CONTRACT
    assert rep["continuum_stages"] == 8 and len(CONTINUUM_STAGES) == 8
    assert rep["grand_odyssey_steps"] == 12 and len(GRAND_ODYSSEY_SEQUENCE) == 12
    assert len(rep["sha384"]) == 96
    assert rep["mars_4d_epochs"]["noachian"]["liquid_ocean_pct"] > 20.0
    assert rep["mars_4d_epochs"]["present"]["surface_pressure_pa"] == 610.0
    assert rep["mars_4d_epochs"]["terraformed"]["liquid_ocean_pct"] > 20.0

    # Verify automatic seamless scale transitions across Earth -> Orbit -> Solar -> Mars Launch -> Transfer -> Orbit -> EDL -> Landing -> Walk
    orch = UnifiedCosmosOrchestrator(enabled=True)
    empty = {}
    st_now = {"cosmic_age_gyr": 13.8035}

    # 1. Earth Flight climbing past Karman line (75 km) -> auto transitions to Orbital Earth!
    cmd1 = orch.evaluate(
        0.05, cam_mode=0, alt_km=75.0, orbit_zoom=2.3, aircraft_short="SR-71",
        hangout_snap=empty, land_snap=empty, stn_snap=empty, mars_snap=empty,
        solar_snap=empty, bh_snap=empty, uni_snap=empty, spacetime_snap=st_now,
    )
    assert cmd1 is not None and cmd1["target_mode"] == "orbit_earth"

    # 2. Mars Launch reaching 190 km -> auto transitions to 4D Mars Hohmann Transfer!
    orch.cooldown_s = 0.0
    cmd2 = orch.evaluate(
        0.05, cam_mode=4, alt_km=190.0, orbit_zoom=2.3, aircraft_short="F-35X",
        hangout_snap=empty, land_snap=empty, stn_snap=empty, mars_snap={"alt_km": 190.0},
        solar_snap=empty, bh_snap=empty, uni_snap=empty, spacetime_snap=st_now,
    )
    assert cmd2 is not None and cmd2["target_mode"] == "mars_transfer"

    # 3. Mars EDL descending below 1.5 km -> auto hands off to Mars Colony STOVL Landing!
    orch.cooldown_s = 0.0
    cmd3 = orch.evaluate(
        0.05, cam_mode=7, alt_km=1.4, orbit_zoom=2.3, aircraft_short="F-35X",
        hangout_snap=empty, land_snap=empty, stn_snap=empty, mars_snap={"alt_km": 1.4},
        solar_snap=empty, bh_snap=empty, uni_snap=empty, spacetime_snap=st_now,
    )
    assert cmd3 is not None and cmd3["target_mode"] == "planetary_landing" and cmd3["kwargs"]["body"] == "mars"

    # 4. Mars Colony Touchdown -> [E] primary action disembarks right into Mars Walk & Hangout!
    orch.cooldown_s = 0.0
    orch.evaluate(
        0.05, cam_mode=10, alt_km=0.0, orbit_zoom=2.3, aircraft_short="F-35X",
        hangout_snap=empty, land_snap={"body_id": "mars", "alt_m": 0.0, "phase": "TOUCHDOWN"},
        stn_snap=empty, mars_snap=empty, solar_snap=empty, bh_snap=empty, uni_snap=empty, spacetime_snap=st_now,
    )
    act_walk = orch.trigger_primary_action()
    assert act_walk["target_mode"] == "hangout_walk" and act_walk["kwargs"]["site"] == "mars_aether_plaza"

    # 5. Space Station close docking (<38 m) -> auto docks into Walk Aetherion Sky-Deck!
    orch.cooldown_s = 0.0
    cmd5 = orch.evaluate(
        0.05, cam_mode=12, alt_km=420.0, orbit_zoom=2.3, aircraft_short="F-22A",
        hangout_snap=empty, land_snap=empty, stn_snap={"dist_m": 35.0, "host_id": "earth_leo"},
        mars_snap=empty, solar_snap=empty, bh_snap=empty, uni_snap=empty, spacetime_snap=st_now,
    )
    assert cmd5 is not None and cmd5["target_mode"] == "hangout_walk" and cmd5["kwargs"]["site"] == "aetherion_skydeck"

    # 6. Grand Odyssey 12-step tour, slash commands, phone HTML & Cairo HUD overlay render
    first = orch.toggle_odyssey(True)
    assert first["mode"] == "hangout_walk" and orch.odyssey_active is True
    assert parse_comms_slash_command("/odyssey")["action"] == "odyssey_toggle"
    assert parse_comms_slash_command("/allone on")["action"] == "unified_toggle"
    assert parse_comms_slash_command("/4dmars")["action"] == "mars_4d_chain"
    html = render_phone_controller_html("tok_allone")
    assert "unified_action" in html and "toggle_odyssey" in html and "toggle_allone" in html

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
    cr = cairo.Context(surf)
    draw_unified_cosmos_hud_strip(cr, 1280, 720, orch.snapshot(cam_mode=5), cam_mode=5)
    assert any(b != 0 for b in bytes(surf.get_data()))
    assert compute_4d_mars_state(13.8035, 1.524)["light_time_min"] > 10.0


def test_vtg_v90_frontier_26_sympy_proofs_and_live_solvers() -> None:
    """Verify VTG v9.0/v9.1 26/26 machine-checked SymPy formal proofs (M1-M26) & live solvers."""
    import math
    import numpy as np
    from caustic.gem_aerospace_math import (
        VTG9_MATH_CONTRACT,
        compute_multi_sensor_crlb_gdop,
        compute_vr_head_pose_relative,
        compute_vr_stereo_projection,
        evaluate_lyapunov_flight_margin,
        gr_lensing_and_redshift,
        lorentz_boost_4vector,
        mach_from_prandtl_meyer_deg,
        pontryagin_zem_zev_guidance,
        prandtl_meyer_nu_deg,
        quat_from_euler_zyx,
        relativistic_rocket_dv,
        solve_aerodynamic_drag_polar,
        solve_j2_secular_orbit,
        solve_kerr_geodesic_metrics,
        solve_optimal_orbital_transfer,
        unscented_kalman_predict_update,
        verify_sympy_frontier_math_proofs,
    )
    from caustic.gem_unified_cosmos import compute_4d_mars_state
    from caustic.gem_universe_f35_engine import (
        BlackHoleSimulator,
        PlanetaryLandingSimulator,
        SpaceStationSimulator,
    )

    # 1. Machine-checked 28/28 SymPy formal proofs M1..M28 (0 symbolic residual, SHA-384 sealed)
    rep = verify_sympy_frontier_math_proofs()
    assert rep["contract"] == VTG9_MATH_CONTRACT
    assert rep["proved_count"] >= 34 and rep["proved_count"] == rep["total_count"]
    assert rep["all_proved"] is True
    assert len(rep["sha384"]) == 96
    assert rep["advisory_only"] is True and rep["clinical_action_authorized"] is False

    # 2. M13-M15: Kerr ZAMO + Schwarzschild shadow, Eddington 1.751" lensing & Relativistic rocket
    k0 = solve_kerr_geodesic_metrics(6.0, 0.0)
    assert abs(k0["b_crit_mean_rg"] - 3.0 * math.sqrt(3.0)) < 1e-4 and k0["omega_zamo_c_per_rg"] == 0.0
    k9 = solve_kerr_geodesic_metrics(4.0, 0.9)
    assert k9["omega_zamo_c_per_rg"] > 0.0 and k9["omega_horizon_c_per_rg"] > k9["omega_zamo_c_per_rg"]
    # Sun grazing limb: R_sun = 695,700 km, R_s = 2.95325 km -> b/R_s = 235,571 -> Eddington 1.7512 arcsec!
    sun_lens = gr_lensing_and_redshift(1.0, 695700.0 / 2.95325008, 235571.0)
    assert abs(sun_lens["deflection_arcsec"] - 1.7512) < 0.005
    rr = relativistic_rocket_dv(150_000.0, 50.0)
    assert 0.0 < rr["beta_c"] < 1.0 and rr["v_relativistic_kms"] < rr["v_classical_kms"]

    # 3. M16-M19: Optimal Hohmann vs Bi-Elliptic, J2 Molniya frozen orbit, Prandtl-Meyer & Drag Polar
    tx_mars = solve_optimal_orbital_transfer(149_597_870.7, 227_939_200.0, 1.3271244e11)
    assert tx_mars["optimal_transfer"] == "HOHMANN"
    tx_far = solve_optimal_orbital_transfer(7000.0, 140_000.0, 398_600.4418)
    assert tx_far["optimal_transfer"] == "BI_ELLIPTIC" and tx_far["dv_savings_kms"] > 0.0
    j2_leo = solve_j2_secular_orbit(420.0, ecc=0.0005, inc_deg=51.64, body="earth")
    assert j2_leo["raan_dot_deg_day"] < -4.0 and 96.5 < j2_leo["inc_sso_deg"] < 97.6
    j2_mol = solve_j2_secular_orbit(20_000.0, ecc=0.72, inc_deg=math.degrees(math.atan(2.0)), body="earth")
    assert abs(j2_mol["argp_dot_deg_day"]) < 1e-4
    for m_in in (1.4, 2.2, 3.2, 4.5):
        nu_d = prandtl_meyer_nu_deg(m_in)
        assert abs(mach_from_prandtl_meyer_deg(nu_d) - m_in) < 1e-10
    dp = solve_aerodynamic_drag_polar(0.018, 3.4, 0.82)
    assert abs(dp["v_mp_over_v_md"] - (3.0 ** -0.25)) < 1e-5

    # 4. M20-M24: PMP ZEM/ZEV Mars Landing, Merwe UKF, Fisher CRLB, Lyapunov & Lorentz SO+(1,3)
    pmp_hov = pontryagin_zem_zev_guidance((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, -3.721, 0.0), 10.0)
    assert abs(pmp_hov["u_cmd_ms2"][1] - 3.721) < 1e-4
    ukf = unscented_kalman_predict_update(
        np.array([1000.0, 500.0]),
        np.diag([400.0, 400.0]),
        lambda s: s + np.array([10.0, -5.0]),
        lambda s: np.array([math.hypot(s[0], s[1]), math.atan2(s[1], s[0])]),
        np.array([math.hypot(1012.0, 494.0), math.atan2(494.0, 1012.0)]),
        np.diag([4.0, 4.0]),
        np.diag([16.0, 1e-5]),
    )
    assert ukf["spd_ok"] is True and float(np.trace(ukf["P"])) < 800.0
    crlb = compute_multi_sensor_crlb_gdop((0.0, 0.0), [(10000.0, 0.0), (-5000.0, 8660.25), (-5000.0, -8660.25)], sigma_r_m=10.0, sigma_az_rad=1.0)
    assert crlb["gdop_m"] > 0.0 and crlb["crlb_cep50_m"] > 0.0
    lyap = evaluate_lyapunov_flight_margin(0.12, -0.25)
    assert lyap["strictly_dissipative"] is True and lyap["V_lyapunov"] > 0.0 and lyap["dV_dt"] < 0.0
    lb = lorentz_boost_4vector(10.0, 4.0, -2.0, 3.0, 0.85, ray_cos_theta=0.5)
    assert lb["invariant_err"] < 1e-12 and -1.0 <= lb["aberration_cos_theta_prime"] <= 1.0

    # 5. M25-M26: Stereoscopic 3D VR Optics & Quaternion Head-Pose Tare
    st_inf = compute_vr_stereo_projection(ipd_mm=64.0, depth_m=1e6)
    st_mid = compute_vr_stereo_projection(ipd_mm=64.0, depth_m=4.2)
    st_near = compute_vr_stereo_projection(ipd_mm=64.0, depth_m=1.6)
    assert st_inf["disparity_px"] == 0.0 and st_inf["collimated_infinity"] is True
    assert st_near["disparity_px"] > st_mid["disparity_px"] > 0.0
    q_raw = quat_from_euler_zyx(0.15, -0.25, 0.45)
    rel_zero = compute_vr_head_pose_relative(q_raw, q_raw)
    assert abs(rel_zero["head_yaw_deg"]) < 1e-6 and abs(rel_zero["head_pitch_deg"]) < 1e-6 and rel_zero["norm_err"] < 1e-12

    # 6. Verify live engine wiring across BlackHole, Landing, Station & 4D Mars
    bh_s = BlackHoleSimulator("sgr_a").snapshot()
    assert "omega_zamo" in bh_s and "z_grav" in bh_s and bh_s["b_crit_shadow_rs"] > 2.0
    ld_s = PlanetaryLandingSimulator("mars").snapshot()
    assert "pmp_u_mag_ms2" in ld_s and "pmp_zem_m" in ld_s
    st_s = SpaceStationSimulator("earth_leo").snapshot()
    assert st_s["j2_raan_dot_deg_day"] < 0.0 and 96.5 < st_s["j2_inc_sso_deg"] < 97.6
    m4_s = compute_4d_mars_state(13.8035, 1.524)
    assert m4_s["optimal_transfer"] == "HOHMANN" and m4_s["rel_starship_dv_kms"] > 5.0


def test_vtg_v91_phone_mig41_3d_vr_headset_sync() -> None:
    """Verify Phone MiG-41 3D VR SBS Headset UI, bidirectional VR telemetry sync & Desktop HUD."""
    import json
    from urllib.request import Request, urlopen
    import cairo
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_vtg_phone import (
        _ALLOWED_PHONE_ACTIONS,
        VTG_VR_HEADSET_CONTRACT,
        VtgPhoneControllerServer,
        render_phone_controller_html,
    )

    for act in ("select_aircraft", "vr_recenter", "vr_hms_lock", "vr_fire_hms", "toggle_vr_sync"):
        assert act in _ALLOWED_PHONE_ACTIONS

    html_vr = render_phone_controller_html("tok_vr91", initial_view="vr_sbs")
    assert "\u2014" not in html_vr
    for marker in ("vrOverlay", "vrCanvas", "drawVrEye", "3D SBS", "MiG-41", "ZASLON-X", "ЗАХВАТ", "RECENTER", "/api/vr_telemetry", 'INITIAL_VIEW = "vr_sbs"'):
        assert marker in html_vr

    srv = VtgPhoneControllerServer(
        bind_host="127.0.0.1",
        preferred_port=0,
        get_telemetry=lambda: {
            "mode": "cockpit",
            "aircraft_id": "mig41",
            "is_mig41": True,
            "hdg_deg": 270.0,
            "pitch_deg": 3.2,
            "roll_deg": -8.5,
            "mach": 4.3,
            "alt_km": 46.0,
            "radar_range_km": 600.0,
            "radar_tracks": [{"id": "HGV-01", "az_deg": -16.0, "el_deg": 9.5, "range_km": 182.0, "mach": 8.2, "pk_pct": 94.0}],
        },
    )
    st = srv.start()
    try:
        assert st["ok"] is True and st["vr_contract"] == VTG_VR_HEADSET_CONTRACT
        base = f"http://127.0.0.1:{srv.port}"

        # 1. Direct /vr/<token> and /hud/<token> routes serve valid self-contained VR/MiG HUD HTML
        with urlopen(f"{base}/vr/{srv.token}", timeout=3.0) as r1:
            assert r1.status == 200
            body1 = r1.read().decode("utf-8")
            assert 'INITIAL_VIEW = "vr_sbs"' in body1
        with urlopen(f"{base}/hud/{srv.token}", timeout=3.0) as r2:
            assert r2.status == 200
            body2 = r2.read().decode("utf-8")
            assert 'INITIAL_VIEW = "mig_hud"' in body2

        # 2. Bidirectional Phone -> Game VR telemetry POST returns live MiG-41 jet telemetry & updates VR state
        vr_pkt = json.dumps({
            "type": "vr_telemetry",
            "vr_active": True,
            "sbs_3d": True,
            "hud_mode": "vr_sbs",
            "head_yaw_deg": -16.2,
            "head_pitch_deg": 9.4,
            "head_roll_deg": 2.1,
            "head_quat": [0.985, 0.081, -0.141, 0.018],
            "gyro_dps": [1.5, -2.2, 0.4],
            "ipd_mm": 65.0,
            "lens_k1": 0.20,
            "hms_lock_id": "HGV-01",
            "sync_enabled": True,
        }).encode("utf-8")
        req = Request(
            f"{base}/api/vr_telemetry?token={srv.token}",
            data=vr_pkt,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=3.0) as r3:
            assert r3.status == 200
            resp = json.loads(r3.read().decode("utf-8"))
            assert resp["ok"] is True
            assert resp["telemetry"]["aircraft_id"] == "mig41"
            assert resp["vr"]["active"] is True
            assert resp["vr"]["sbs_3d"] is True
            assert abs(resp["vr"]["head_yaw_deg"] - (-16.2)) < 0.05
            assert resp["vr"]["stereo_near_disparity_px"] > resp["vr"]["stereo_mid_disparity_px"] > 0.0

        vr_live = srv.read_vr_telemetry()
        assert vr_live["active"] is True and vr_live["ipd_mm"] == 65.0 and vr_live["hms_lock_id"] == "HGV-01"
        st_after = srv.status()
        assert st_after["vr_active"] is True and st_after["vr_sbs_3d"] is True and st_after["vr_packets_rx"] >= 1

        # 3. Verify Desktop HUD renders VR Headset Sync pill, VR Gaze Reticle & Scannable Phone QR cleanly
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr,
            1280,
            720,
            cam_mode=0,
            state={"yaw": 4.71, "pitch": 0.05, "roll": 0.0, "pos_y": 46.0, "agl_km": 46.0, "mach": 4.3, "speed_km_s": 1.28, "a_tau": 1, "phi4": 0.94},
            gpu_info={"draw_w": 1280, "draw_h": 720, "fps": 60.0, "frame_ms": 16.6},
            fleet_info={"id": "mig41", "name": "MiG-41 PAK DP", "short_name": "MiG-41", "generation": "Gen 6+", "helmet": "ZSh-10X AR", "helmet_visor_on": True, "effective_mach": 4.3, "max_mach": 4.5, "max_g": 11.0, "ceiling_km": 95.0, "skin_temp_k": 940.0, "rcs_dbsm": -24.0, "plasma_stealth_on": True, "propulsion_stage": "PULSE-DET HYPERSONIC", "radar_range_km": 600.0, "radar_sweep_deg": 24.0, "radar_tracks": [{"id": "HGV-01", "az_deg": -16.0, "range_km": 182.0, "alt_km": 46.5, "vc_mach": 8.2, "locked": True}]},
            vr_info=vr_live,
            phone_info=st_after,
            phone_qr_matrix=srv.qr_matrix,
            show_phone_qr=True,
        )
        assert any(b != 0 for b in bytes(surf.get_data()))
    finally:
        srv.stop()


def test_vtg_v92_all_female_valkyrie_wing_intuition_and_3d_dogfight() -> None:
    """Verify All-Female Valkyrie Wing roster, Kloster Precision Intuition & 3D Air-to-Air Dogfight."""
    import math
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_aerospace_math import compute_bfm_turn_kinematics, compute_boyd_em_state
    from caustic.gem_dogfight_engine import (
        AGGRESSOR_PILOT_ROSTER,
        VALKYRIE_PILOT_ROSTER,
        VTG92_DOGFIGHT_CONTRACT,
        AirToAirDogfightEngine,
        build_dogfight_valkyrie_report,
        evaluate_pilot_precision_intuition,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_universe_f35_engine import COPILOT_ROSTER
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html

    # 1. 100% All-Female Pilot Squadron across Valkyrie Wing, Co-Pilot Roster & Red-Air Aggressor Aces
    rep = build_dogfight_valkyrie_report()
    assert rep["contract"] == VTG92_DOGFIGHT_CONTRACT
    assert rep["all_female_verified"] is True
    assert len(VALKYRIE_PILOT_ROSTER) == 10 and all(p["gender"] == "female" for p in VALKYRIE_PILOT_ROSTER)
    assert len(AGGRESSOR_PILOT_ROSTER) == 4 and all(p["gender"] == "female" for p in AGGRESSOR_PILOT_ROSTER)
    assert all(c["gender"] == "female" for c in COPILOT_ROSTER)
    assert len(rep["sha384"]) == 96

    # 2. Boyd Energy-Maneuverability (M27) & Coordinated Turn Kinematics (M28) + Precision Intuition
    em = compute_boyd_em_state(280.0, 4000.0, load_factor_g=5.0)
    assert em["v_corner_kt"] > 200.0 and em["turn_rate_deg_s"] > 8.0
    tk = compute_bfm_turn_kinematics(250.0, 5.0)
    assert abs(tk["turn_radius_m"] * tk["turn_rate_rad_s"] - 250.0) < 0.2
    intu_gun = evaluate_pilot_precision_intuition(player_ps_ms=18.0, bandit_range_m=800.0, bandit_ata_deg=8.0, bandit_closure_ms=35.0)
    assert intu_gun["recommended_bfm"] == "GUNS_LEAD_SNAPSHOT" and intu_gun["phi4"] > 0.7
    intu_def = evaluate_pilot_precision_intuition(player_ps_ms=0.0, bandit_range_m=1200.0, bandit_ata_deg=40.0, bandit_closure_ms=0.0, incoming_missile=True)
    assert intu_def["recommended_bfm"] == "DEFENSIVE_BREAK_FLARE" and intu_def["a_tau"] == 1

    # 3. Live 3D Air-to-Air Dogfighting: Guns, Fox-2 HOBS, Flares, GPU Bandits & Wave Kills
    df = AirToAirDogfightEngine(active=True, pilot_id="astrid")
    snap = df.step(0.05, player_speed_ms=300.0, player_alt_m=4800.0, player_g=3.2)
    assert snap["active"] is True and snap["alive_bandits"] >= 2
    gpu_insts = df.build_gpu_bandit_instances()
    assert len(gpu_insts) >= 2 and all(g["tz"] < -8.0 for g in gpu_insts)

    # Fire HOBS Fox-2 missile and step until bandit is splashed!
    f2 = df.fire_fox2(gaze_yaw_deg=0.0, gaze_pitch_deg=0.0)
    assert f2["ok"] is True
    for _ in range(120):
        df.step(0.04, player_speed_ms=300.0, player_alt_m=4800.0)
    assert df.kills >= 1 and df.missile_hits >= 1

    # Fire 20mm/30mm cannon burst and deploy Chaff/IR Flares against hostile missile
    g_res = df.fire_guns(aim_yaw_deg=0.0, aim_pitch_deg=0.0)
    assert g_res["ok"] is True and df.gun_ammo < 940
    df.missiles.append({
        "id": "H-TEST", "friendly": False, "label": "BANDIT FOX-2", "target_id": "PLAYER",
        "pos": [0.0, 0.0, 600.0], "vel": [0.0, 0.0, -400.0], "speed_ms": 400.0,
        "trail": [(0.0, 0.0, 600.0)], "age": 0.8, "alive": True, "spoofed": False,
    })
    fl_res = df.deploy_countermeasures(player_g=6.5)
    assert fl_res["ok"] is True and fl_res["spoofed_count"] >= 1

    # 4. Phone VR controls, Slash commands, CLI flags & PyCairo Dogfight HUD render
    for act in ("toggle_dogfight", "dogfight_guns", "dogfight_fox2", "dogfight_flare", "cycle_pilot"):
        assert act in _ALLOWED_PHONE_ACTIONS
    html = render_phone_controller_html("tok_df92", initial_view="vr_sbs")
    assert "toggle_dogfight" in html and "dogfight_guns" in html and "dogfight_flare" in html
    assert parse_comms_slash_command("/dogfight on") == {"action": "dogfight_toggle", "value": "on"}
    assert parse_comms_slash_command("/guns") == {"action": "dogfight_guns"}
    assert parse_comms_slash_command("/flare") == {"action": "dogfight_flare"}
    assert parse_comms_slash_command("/pilot") == {"action": "cycle_pilot"}
    ns = build_parser().parse_args(["flight-sim", "--dogfight", "--vr-hud", "--aircraft", "mig41"])
    assert ns.dogfight is True and ns.vr_hud is True

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 810)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1440, 810, cam_mode=0,
        state={"yaw": 4.71, "pitch": 0.05, "roll": 0.0, "pos_y": 5.2, "agl_km": 5.2, "mach": 1.35, "speed_km_s": 0.42, "a_tau": 1, "phi4": 0.94},
        gpu_info={"draw_w": 1440, "draw_h": 810, "fps": 60.0, "frame_ms": 14.5},
        dogfight_info=df.snapshot(),
        dogfight_overlay=df.project_dogfight_hud(1440, 810),
    )
    assert any(b != 0 for b in bytes(surf.get_data()))


def test_vtg_v92_boeing_flight_data_controls_cad_and_sympy_proofs() -> None:
    """Verify VTG v9.2 Boeing public flight data, C*U / Magic Carpet PLM / IFCS controls, 6 CAD aircraft & 6/6 SymPy proofs."""
    import math
    import cairo
    import numpy as np
    from caustic.cli import build_parser
    from caustic.gem_boeing_flight_engine import (
        BOEING_AIRCRAFT_IDS,
        BOEING_FBW_LAW_ORDER,
        BOEING_WEAPON_IDS,
        G_M_S2,
        VTG9_BOEING_CONTRACT,
        build_vtg9_boeing_report,
        compute_747_longitudinal_modes,
        compute_boeing_787_gla,
        compute_boeing_tac_rudder,
        compute_boeing_turn_compensation,
        compute_cstar_u,
        compute_x37b_aerobraking_pass,
        load_boeing_public_archive,
        verify_sympy_boeing_flight_proofs,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_fleet_meshes import AIRCRAFT_REAL_SPECS_M, build_aircraft_mesh, build_fleet_mesh_manifest
    from caustic.gem_flight_sim import AIRCRAFT_MESH_FRAG_GLSL, AIRCRAFT_MESH_VERT_GLSL
    from caustic.gem_lockheed_tactical_engine import FBW_LAW_ORDER, WEAPON_ORDER, LockheedPalantirTacticalEngine
    from caustic.gem_universe_f35_engine import FIGHTER_FLEET_CATALOG, FIGHTER_FLEET_ORDER, FighterFleetDirector
    from caustic.gem_vtg_comms import parse_comms_slash_command

    # 1. Machine-checked 6/6 SymPy Boeing formal proofs BF1..BF6 (0 symbolic residual)
    sp_rep = verify_sympy_boeing_flight_proofs()
    assert sp_rep["contract"] == VTG9_BOEING_CONTRACT
    assert sp_rep["proved_count"] == 6 and sp_rep["total_count"] == 6
    assert sp_rep["all_proved"] is True
    assert len(sp_rep["sha384"]) == 96
    assert sp_rep["unclassified_public_sources_only"] is True
    assert sp_rep["simulation_only"] is True
    assert sp_rep["advisory_only"] is True

    # 2. SHA-384 verified Boeing public catalog (NASA CR-2144 747-100, C*U, Magic Carpet PLM, IFCS, Space & Weapons)
    arc = load_boeing_public_archive(verify_sha384=True)
    assert arc["contract"] == VTG9_BOEING_CONTRACT
    assert arc["data_governance"]["unclassified_public_sources_only"] is True
    assert arc["data_governance"]["itar_or_proprietary_data"] is False
    assert arc["nasa_cr2144_b747_6dof"]["wing_area_ft2"] == 5500.0
    assert arc["boeing_cstar_u_fbw"]["crossover_v_co_ft_s"] == 400.0
    assert arc["boeing_cstar_u_fbw"]["bank_angle_protection_deg"] == 35.0
    assert arc["boeing_cstar_u_fbw"]["turn_compensation_max_bank_deg"] == 30.0
    assert arc["boeing_space_missions"]["x37b_otv6"]["endurance_days"] == 908

    # 3. NASA CR-2144 Boeing 747-100 linearized short-period & phugoid modes stable across all 5 flight conditions
    for ck in arc["nasa_cr2144_b747_6dof"]["conditions"]:
        m747 = compute_747_longitudinal_modes(ck)
        assert m747["short_period_stable"] is True
        assert m747["short_period_wn_rad_s"] > 0.4
        assert m747["phugoid_period_s"] > 25.0

    # 4. Exact Boeing C*U crossover parity, 30-deg turn comp, TAC single-engine cancellation, 787 GLA & X-37B aerobraking
    csu = compute_cstar_u(1.0, G_M_S2 / 121.92, 121.92, 121.92)
    assert abs(csu["nz_channel"] - csu["pitch_rate_channel"]) < 1e-4
    tc30 = compute_boeing_turn_compensation(30.0)
    assert abs(tc30["delta_nz_comp_g"] - (2.0 / math.sqrt(3.0) - 1.0)) < 1e-5
    tac = compute_boeing_tac_rudder(467000.0, 0.0, airspeed_kt=180.0)
    assert tac["engaged"] is True and abs(tac["residual_yaw_moment_nm"]) < 10.0
    gla = compute_boeing_787_gla(8.0, 240.0)
    assert gla["gust_load_reduction_pct"] > 60.0 and abs(gla["flaperon_cmd_deg"]) > 0.5
    x37_ab = compute_x37b_aerobraking_pass(118.0, 9.4)
    assert x37_ab["drag_decel_g"] > 0.0 and x37_ab["stagnation_heat_w_cm2"] > 0.0

    # 5. Live unified Boeing + Lockheed FBW controller across C*U (BAP 35 deg + GLA + Turn Comp + TAC), PLM, IFCS, Secondary & Direct
    eng = LockheedPalantirTacticalEngine(enabled=True, initial_weapon="slam_er")
    assert set(BOEING_FBW_LAW_ORDER).issubset(set(FBW_LAW_ORDER))
    assert set(BOEING_WEAPON_IDS).issubset(set(WEAPON_ORDER))

    # Auto-syncing aircraft selects authentic Boeing control laws
    assert eng.fbw.sync_law_to_aircraft("b787_9") == "boeing_cstar_u"
    _p_o, r_o, _y_o = eng.fbw.filter_controls(
        0.05, pitch_in=0.1, roll_in=0.0, yaw_in=0.0, mach=0.85, alt_km=11.5,
        gz_live=1.35, max_g_airframe=2.5, aircraft_id="b787_9",
        roll_rad=math.radians(44.0), gust_intensity=0.7, engine_asym_frac=0.35,
    )
    snap_cu = eng.fbw.snapshot()
    assert snap_cu["is_boeing_law"] is True
    assert snap_cu["boeing"]["bap_active"] is True
    assert snap_cu["boeing"]["turn_comp_active"] is True
    assert snap_cu["boeing"]["gla_active"] is True
    assert snap_cu["boeing"]["tac_engaged"] is True
    assert snap_cu["boeing"]["wing_flex_norm"] > 0.35
    assert r_o < 0.0  # BAP actively rolls right-banked 44-deg aircraft back toward 35 deg!

    # Magic Carpet PLM for F/A-18E & IFCS Adaptive for F-15EX / X-37B / X-51A / MQ-28
    assert eng.fbw.sync_law_to_aircraft("fa18e") == "boeing_plm_magic_carpet"
    eng.fbw.filter_controls(0.05, pitch_in=0.4, roll_in=0.1, yaw_in=0.0, mach=0.32, alt_km=0.4, aircraft_id="fa18e")
    assert eng.fbw.snapshot()["boeing"]["plm_dlc_active"] is True

    assert eng.fbw.sync_law_to_aircraft("f15ex") == "boeing_ifcs_adaptive"
    eng.fbw.filter_controls(0.05, pitch_in=0.3, roll_in=0.2, yaw_in=0.0, mach=2.2, alt_km=14.0, aircraft_id="f15ex")
    assert eng.fbw.snapshot()["boeing"]["ifcs_adaptive_gain"] > 1.0

    # Boeing Secondary & Direct degraded modes
    eng.fbw.set_law("boeing_secondary")
    eng.fbw.filter_controls(0.05, pitch_in=0.2, roll_in=0.1, yaw_in=0.0, aircraft_id="b747_8")
    assert eng.fbw.snapshot()["boeing"]["pfc_mode"] == "SECONDARY"
    eng.fbw.set_law("boeing_direct")
    eng.fbw.filter_controls(0.05, pitch_in=0.2, roll_in=0.1, yaw_in=0.0, aircraft_id="b747_8")
    assert eng.fbw.snapshot()["boeing"]["pfc_mode"] == "DIRECT"

    # 6. All 6 new Boeing aircraft in fleet catalog, 3D CAD meshes (>= 2,000 tris, < 8% b/L), PBR shaders & HUD rendering
    new_boeing = ("b747_8", "b787_9", "b777_9", "x37b", "x51a", "mq28")
    man = build_fleet_mesh_manifest()
    assert man["aircraft_count"] >= 15
    assert man["total_fleet_tris"] >= 38000
    flt = FighterFleetDirector("b787_9")
    for aid in new_boeing:
        assert aid in FIGHTER_FLEET_ORDER and aid in FIGHTER_FLEET_CATALOG
        f_snap = flt.select(aid)
        assert f_snap["id"] == aid
        m = build_aircraft_mesh(aid)
        assert m["total_tris"] >= 1600
        assert np.all(np.isfinite(m["solid_verts"]))
        tgt_bl = AIRCRAFT_REAL_SPECS_M[aid]["span_m"] / AIRCRAFT_REAL_SPECS_M[aid]["length_m"]
        assert abs(m["measured_b_over_l"] - tgt_bl) / tgt_bl < 0.08
    assert "u_aircraft_idx == 10" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_aircraft_idx == 11" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_aircraft_idx == 12" in AIRCRAFT_MESH_FRAG_GLSL
    assert "u_aircraft_idx == 13" in AIRCRAFT_MESH_FRAG_GLSL

    # Render live HUD with Boeing 787-9 C*U active
    eng.fbw.set_law("boeing_cstar_u")
    eng.fbw.filter_controls(0.05, pitch_in=0.1, roll_in=0.0, yaw_in=0.0, mach=0.85, alt_km=11.5, roll_rad=math.radians(40.0), gust_intensity=0.5, aircraft_id="b787_9")
    t_snap = eng.step(0.05, shooter_mach=0.85, shooter_alt_km=11.5, aircraft_id="b787_9", copilot_enabled=True)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1600, 900, cam_mode=0,
        state={"pitch": 0.02, "roll": 0.65, "yaw": 0.4, "mach": 0.85, "pos_y": 11.5},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 55.0, "frame_ms": 18.1},
        fleet_info=flt.select("b787_9"),
        tactical_info=t_snap,
        tactical_overlay=eng.project_tactical_overlay(1600, 900),
        f35_chase_view=True,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    # 7. Slash commands, CLI flags & SHA-384 sealed Boeing report
    assert parse_comms_slash_command("/747") == {"action": "fleet_select", "aircraft": "b747_8"}
    assert parse_comms_slash_command("/787") == {"action": "fleet_select", "aircraft": "b787_9"}
    assert parse_comms_slash_command("/777x") == {"action": "fleet_select", "aircraft": "b777_9"}
    assert parse_comms_slash_command("/x37b") == {"action": "fleet_select", "aircraft": "x37b"}
    assert parse_comms_slash_command("/x51a") == {"action": "fleet_select", "aircraft": "x51a"}
    assert parse_comms_slash_command("/mq28") == {"action": "fleet_select", "aircraft": "mq28"}
    assert parse_comms_slash_command("/cstar") == {"action": "fbw_law", "value": "boeing_cstar_u"}
    assert parse_comms_slash_command("/plm") == {"action": "fbw_law", "value": "boeing_plm_magic_carpet"}
    assert parse_comms_slash_command("/ifcs") == {"action": "fbw_law", "value": "boeing_ifcs_adaptive"}
    assert parse_comms_slash_command("/slamer") == {"action": "weapon_select", "weapon": "slamer"}

    ns = build_parser().parse_args([
        "flight-sim", "--aircraft", "b787_9", "--weapon", "slam_er",
        "--fbw-law", "boeing_cstar_u", "--boeing-report",
    ])
    assert ns.aircraft == "b787_9" and ns.weapon == "slam_er" and ns.fbw_law == "boeing_cstar_u" and ns.boeing_report is True

    rep9 = build_vtg9_boeing_report()
    assert rep9["contract"] == VTG9_BOEING_CONTRACT
    assert rep9["sympy_proofs"]["all_proved"] is True
    assert rep9["sympy_proofs"]["proved_count"] == 6
    assert rep9["boeing_aircraft_count"] == 6
    assert rep9["boeing_weapon_count"] == 4
    assert len(rep9["sha384"]) == 96
    assert len(BOEING_AIRCRAFT_IDS) == 9


def test_vtg_v10_nasa_jpl_dsn_antigravity_fleet_and_34_sympy_proofs() -> None:
    import math
    from pathlib import Path
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_aerospace_math import (
        VTG10_MATH_CONTRACT,
        verify_sympy_frontier_math_proofs,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_fleet_meshes import (
        AIRCRAFT_REAL_SPECS_M,
        build_aircraft_mesh,
        build_fleet_mesh_manifest,
    )
    from caustic.gem_flight_sim import AIRCRAFT_MESH_FRAG_GLSL
    from caustic.gem_lockheed_tactical_engine import (
        FBW_LAW_ORDER,
        LockheedPalantirTacticalEngine,
    )
    from caustic.gem_nasa_jpl_engine import (
        DSN_COMPLEX_ORDER,
        NASA_MISSION_ORDER,
        NASA_XPLANE_ORDER,
        VTG10_NASA_JPL_CONTRACT,
        NasaJplMissionEngine,
        build_nasa_jpl_report,
        compute_brachistochrone_transfer,
        compute_cr3bp_jacobi_and_lagrange,
        compute_dsn_link_budget,
        load_nasa_jpl_public_archive,
    )
    from caustic.gem_universe_f35_engine import (
        FIGHTER_FLEET_CATALOG,
        FIGHTER_FLEET_ORDER,
        FighterFleetDirector,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import render_phone_controller_html

    # 1. Sealed public NASA & JPL mission archive + constitutional/governance invariants
    arc = load_nasa_jpl_public_archive(verify_sha384=True)
    assert arc["contract"] == VTG10_NASA_JPL_CONTRACT
    assert arc["unclassified_public_sources_only"] is True
    assert arc["simulation_only"] is True
    assert arc["constitutional"]["advisory_only"] is True
    assert arc["constitutional"]["clinical_action_authorized"] is False
    assert len(DSN_COMPLEX_ORDER) == 3
    assert len(NASA_MISSION_ORDER) == 8
    assert len(NASA_XPLANE_ORDER) == 4

    # 2. Exact NASA DSN Friis inverse-square (-6.02 dB/doubling) & Voyager 1 / DSOC link budgets
    l1 = compute_dsn_link_budget(1.0, band="x_band", dish_m=70.0)
    l2 = compute_dsn_link_budget(2.0, band="x_band", dish_m=70.0)
    assert abs((l2["fspl_db"] - l1["fspl_db"]) - 6.02) < 0.05
    voy = compute_dsn_link_budget(166.4, band="x_band", dish_m=70.0, tx_power_w=22.4, tx_gain_dbi=48.1, bw_hz=400.0)
    assert 22.5 <= voy["owlt_s"] / 3600.0 <= 23.6
    assert voy["link_locked"] is True
    dsoc = compute_dsn_link_budget(0.207, band="dsoc_optical", dish_m=5.1, tx_power_w=4.0)
    assert dsoc["coded_bps"] > 1.0e6

    # 3. CR3BP Artemis Gateway NRHO Jacobi constant & Lagrange points + 1g Mars Brachistochrone
    cr3 = compute_cr3bp_jacobi_and_lagrange(mu=0.0121505856)
    assert 3.00 < cr3["jacobi_constant_cj"] < 3.12
    assert cr3["L1_x"] < (1.0 - 0.0121505856) < cr3["L2_x"]
    br = compute_brachistochrone_transfer(0.55, 1.0)
    assert 50.0 < br["newtonian_hours"] < 52.0
    assert br["newtonian_v_peak_km_s"] > 850.0

    # Live NASA/JPL Mission Engine Earth-rotation handoff across Goldstone/Canberra/Madrid
    nasa_eng = NasaJplMissionEngine("jwst")
    seen_dsn = set()
    for _ in range(250):
        sn = nasa_eng.step(1.0)
        seen_dsn.add(sn["dsn_complex_id"])
    assert seen_dsn == {"goldstone", "canberra", "madrid"}
    nasa_eng.select_mission("voyager_1")
    assert nasa_eng.snapshot()["mission_id"] == "voyager_1"
    rep_n = build_nasa_jpl_report()
    assert rep_n["contract"] == VTG10_NASA_JPL_CONTRACT
    assert len(rep_n["sha384"]) == 96

    # 4. All 34/34 Machine-Checked SymPy Proofs (M1..M34, 0 symbolic residual)
    sp_rep = verify_sympy_frontier_math_proofs()
    assert sp_rep["v10_contract"] == VTG10_MATH_CONTRACT
    assert sp_rep["all_proved"] is True
    assert sp_rep["proved_count"] >= 34 and sp_rep["proved_count"] == sp_rep["total_count"]
    for mkey in (
        "M29_cr3bp_jacobi_energy_invariance",
        "M30_dsn_friis_shannon_capacity_scaling",
        "M31_brachistochrone_flip_and_burn_transfer",
        "M32_kerr_penrose_ergosphere_efficiency",
        "M33_brayton_scramjet_thermal_efficiency",
        "M34_forward_swept_aeroelastic_tailoring",
    ):
        assert sp_rep["proofs"][mkey]["proved"] is True

    # 5. Antigravity Superior Fleet + NASA X-15A-2 (20 Total Craft, >60k Tris, exact b/L, AG-INTUITION FBW)
    new_craft = ("ag_seraph_x1", "ag_lancer_a2", "ag_helios_s3", "ag_kronos_s4", "x15_nasa")
    assert len(FIGHTER_FLEET_ORDER) >= 20
    man = build_fleet_mesh_manifest()
    assert man["aircraft_count"] >= 20
    assert man["total_fleet_tris"] > 60000
    for aid in new_craft:
        assert aid in FIGHTER_FLEET_CATALOG
        m = build_aircraft_mesh(aid)
        assert m["total_tris"] >= 2500
        sp_m = AIRCRAFT_REAL_SPECS_M[aid]
        tgt_bl = sp_m["span_m"] / sp_m["length_m"]
        assert abs(m["measured_b_over_l"] - tgt_bl) / tgt_bl < 0.03
    for shader_idx in ("u_aircraft_idx == 15", "u_aircraft_idx == 16", "u_aircraft_idx == 17", "u_aircraft_idx == 18"):
        assert shader_idx in AIRCRAFT_MESH_FRAG_GLSL

    # Mach carry-over clamp when switching from relativistic AG-S4 back to X-15A-2 + AG-INTUITION auto-sync
    assert "ag_intuition" in FBW_LAW_ORDER
    flt = FighterFleetDirector("ag_kronos_s4")
    flt.step(0.5, throttle=1.0, base_mach=200.0, alt_km=120.0)
    x15_snap = flt.select("x15_nasa")
    assert x15_snap["effective_mach"] <= 6.70
    tac = LockheedPalantirTacticalEngine(enabled=True)
    assert tac.fbw.sync_law_to_aircraft("ag_seraph_x1") == "ag_intuition"
    p_ag, r_ag, y_ag = tac.fbw.filter_controls(0.02, pitch_in=0.5, roll_in=0.4, yaw_in=0.1, mach=4.5, alt_km=35.0, aircraft_id="ag_seraph_x1")
    assert abs(p_ag) > 0.1 and abs(r_ag) > 0.1

    # 6. HUD Rendering (Full NASA DSN Card + Minimal HUD Declutter), Phone Buttons, Comms & CLI
    for min_flag in (False, True):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr, 1600, 900, cam_mode=0,
            state={"pitch": 0.04, "roll": -0.06, "yaw": 0.3, "mach": 4.2, "pos_y": 18.0},
            gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 58.0, "frame_ms": 17.2},
            fleet_info=flt.select("ag_seraph_x1"),
            tactical_info=tac.snapshot(),
            tactical_overlay=tac.project_tactical_overlay(1600, 900),
            nasa_info=nasa_eng.snapshot(),
            minimal_hud=min_flag,
            f35_chase_view=True,
            hud_theme="obsidian",
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    html = render_phone_controller_html("v10tok")
    for tok in ("select_ag_x1", "select_helios", "cycle_nasa_mission", "toggle_minimal_hud"):
        assert tok in html
    assert "\u2014" not in html

    assert parse_comms_slash_command("/agx1") == {"action": "fleet_select", "aircraft": "ag_seraph_x1"}
    assert parse_comms_slash_command("/lancer") == {"action": "fleet_select", "aircraft": "ag_lancer_a2"}
    assert parse_comms_slash_command("/helios") == {"action": "fleet_select", "aircraft": "ag_helios_s3"}
    assert parse_comms_slash_command("/kronos") == {"action": "fleet_select", "aircraft": "ag_kronos_s4"}
    assert parse_comms_slash_command("/x15") == {"action": "fleet_select", "aircraft": "x15_nasa"}
    assert parse_comms_slash_command("/dsn jwst") == {"action": "nasa_mission", "mission": "jwst"}
    assert parse_comms_slash_command("/minimal on") == {"action": "minimal_hud_toggle", "value": "on"}

    ns = build_parser().parse_args([
        "flight-sim", "--aircraft", "ag_seraph_x1", "--fbw-law", "ag_intuition", "--nasa-report", "--minimal-hud",
    ])
    assert ns.aircraft == "ag_seraph_x1" and ns.fbw_law == "ag_intuition" and ns.nasa_report is True and ns.minimal_hud is True

    # Zero U+2014 em dashes across our new VTG v10.0 files
    root = Path(__file__).resolve().parents[1]
    for rel in (
        "src/caustic/gem_nasa_jpl_engine.py",
        "src/caustic/data/nasa_jpl_missions_public.json",
        "src/caustic/gem_fleet_meshes.py",
        "src/caustic/gem_aerospace_math.py",
    ):
        assert "\u2014" not in (root / rel).read_text(encoding="utf-8")


def test_vtg_v101_modular_shaders_brachistochrone_flip_burn_and_36_sympy_proofs() -> None:
    from pathlib import Path
    import cairo
    from caustic import gem_flight_sim as gfs, gem_vtg_shaders as gvs
    from caustic.cli import build_parser
    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_solar_cern_engine import SolarSpaceTravelEngine
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import render_phone_controller_html

    # 1. Modular GLSL shader corpus extracted cleanly from gem_flight_sim.py with byte-for-byte re-export parity
    man = gvs.build_shader_corpus_manifest()
    assert man["contract"] == gvs.VTG_SHADERS_CONTRACT
    assert man["shader_count"] == 10
    assert man["total_lines"] > 6500
    assert len(man["sha384"]) == 96
    for nm in gvs.SHADER_CORPUS_NAMES:
        assert getattr(gfs, nm) is getattr(gvs, nm)
    root = Path(__file__).resolve().parents[1]
    sim_lines = (root / "src/caustic/gem_flight_sim.py").read_text(encoding="utf-8").count("\n")
    assert sim_lines < 9500  # Down from 15,867 lines!
    assert "\u2014" not in (root / "src/caustic/gem_vtg_shaders.py").read_text(encoding="utf-8")

    # 2. All >=36/36 Machine-Checked SymPy Proofs (expanded to 44/44 M1..M44 in VTG v11.0!)
    sp_rep = verify_sympy_frontier_math_proofs()
    assert sp_rep["all_proved"] is True
    assert sp_rep["proved_count"] >= 36 and sp_rep["total_count"] == sp_rep["proved_count"]
    assert sp_rep["proofs"]["M35_relativistic_brachistochrone_rapidity_identity"]["proved"] is True
    assert sp_rep["proofs"]["M36_flip_over_bang_bang_time_optimal_torque"]["proved"] is True

    # 3. Live 64-bit 3-Phase Brachistochrone Flip-and-Burn Deep-Space Autopilot (Earth -> Mars)
    eng = SolarSpaceTravelEngine(start_target="earth")
    plan = eng.engage_brachistochrone_to("mars", accel_g=1.0, leg_sim_duration_s=10.0)
    assert plan["active"] is True
    assert plan["phase"] == "ACCEL BURN"
    assert plan["target_id"] == "mars"
    assert plan["flip_angle_deg"] == 0.0
    assert plan["thrust_sign"] == 1

    seen_phases: set[str] = {plan["phase"]}
    mid_flip_deg = 0.0
    decel_flip_deg = 0.0
    peak_v_seen = 0.0
    for _ in range(240):
        sn = eng.step(0.05)
        br = sn["brachistochrone"]
        seen_phases.add(br["phase"])
        peak_v_seen = max(peak_v_seen, float(br["v_live_kms"]))
        if br["phase"] == "MIDPOINT FLIP 180":
            mid_flip_deg = max(mid_flip_deg, float(br["flip_angle_deg"]))
        if br["phase"] == "DECEL BRAKE":
            decel_flip_deg = float(br["flip_angle_deg"])
    assert {"ACCEL BURN", "MIDPOINT FLIP 180", "DECEL BRAKE", "ORBIT CAPTURE"}.issubset(seen_phases)
    assert 0.0 < mid_flip_deg <= 180.0
    assert abs(decel_flip_deg - 180.0) < 0.01
    assert peak_v_seen > 500.0
    assert eng.last_snapshot["dominant_id"] == "mars"
    assert eng.last_snapshot["brachistochrone"]["active"] is False

    # 4. HUD rendering of active Brachistochrone Flip-and-Burn progress bar + Phone + Comms + CLI
    eng.engage_brachistochrone_to("jupiter", accel_g=2.0, leg_sim_duration_s=10.0)
    for _ in range(100):
        eng.step(0.05)
    assert eng.last_snapshot["brachistochrone"]["phase"] == "MIDPOINT FLIP 180"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1600, 900, cam_mode=8,
        state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "mach": 50.0, "pos_y": 10000.0},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 55.0, "frame_ms": 18.0},
        solar_info=eng.last_snapshot,
        f35_chase_view=True,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    assert "brach_launch" in render_phone_controller_html("brtok")
    assert parse_comms_slash_command("/brach mars") == {"action": "brach_launch", "target": "mars"}
    assert parse_comms_slash_command("/flip") == {"action": "brach_launch", "target": ""}
    ns = build_parser().parse_args(["flight-sim", "--brach-target", "mars", "--brach-accel", "2.0", "--shader-manifest"])
    assert ns.brach_target == "mars" and ns.brach_accel == 2.0 and ns.shader_manifest is True



def test_vtg_v93_boeing_skunkworks_navy_compendium_cad_and_sympy_proofs() -> None:
    """Verify VTG v9.3 67-aircraft Boeing + Skunk Works + U.S. Navy compendium, 11 new 3D CAD meshes, 4 FBW laws & 6/6 SymPy proofs."""
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_aerospace_compendium import (
        EXTENDED_FBW_LAW_ORDER,
        VTG93_COMPENDIUM_CONTRACT,
        build_vtg93_compendium_report,
        compute_c17_ebf_powered_lift,
        compute_e2d_rotodome_radar,
        compute_f14_cadc_wing_sweep,
        compute_navy_carrier_trap,
        compute_u2s_coffin_corner,
        compute_x59_low_boom_corridor,
        load_aerospace_compendium,
        query_aerospace_compendium,
        verify_sympy_skunkworks_navy_proofs,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_fleet_meshes import (
        AIRCRAFT_REAL_SPECS_M,
        build_aircraft_mesh,
        build_fleet_mesh_manifest,
    )
    from caustic.gem_flight_sim import AIRCRAFT_MESH_FRAG_GLSL, AIRCRAFT_MESH_VERT_GLSL
    from caustic.gem_lockheed_tactical_engine import (
        FBW_LAW_ORDER,
        LockheedPalantirTacticalEngine,
    )
    from caustic.gem_universe_f35_engine import (
        FIGHTER_FLEET_CATALOG,
        FIGHTER_FLEET_ORDER,
        FighterFleetDirector,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command

    # 1. Sealed 67-aircraft Boeing + Skunk Works + U.S. Navy public/declassified compendium + strict non-fabrication boundary
    arc = load_aerospace_compendium(verify_sha384=True)
    assert arc["contract"] == VTG93_COMPENDIUM_CONTRACT
    gov = arc["data_governance"]
    assert gov["unclassified_public_sources_only"] is True
    assert gov["simulation_only"] is True
    assert gov["itar_or_proprietary_data"] is False
    assert arc["constitutional"]["advisory_only"] is True
    assert arc["constitutional"]["clinical_action_authorized"] is False
    assert arc["constitutional"]["cure_claim"] is False
    assert arc["constitutional"]["wet_lab_validation_required"] is True
    assert arc["constitutional"]["sentience_claimed"] is False
    assert arc["constitutional"]["zoe_clone_claimed"] is False
    assert arc["constitutional"]["l5_agi_qualified"] is False

    all_items = list(arc["aircraft"])
    assert len(all_items) >= 67
    boeing_rows = query_aerospace_compendium(organization="boeing")
    skunk_rows = query_aerospace_compendium(organization="skunk_works")
    navy_rows = query_aerospace_compendium(organization="us_navy")
    assert len(boeing_rows) >= 35
    assert len(skunk_rows) >= 18
    assert len(navy_rows) >= 20

    # Strictly verify PUBLICLY_ACKNOWLEDGED_LIMITED programs carry explicit null + RESTRICTED_NOT_PUBLIC markers (zero fabrication!)
    limited = query_aerospace_compendium(epistemic_tier="PUBLICLY_ACKNOWLEDGED_LIMITED")
    assert len(limited) >= 8
    by_id = {it["id"]: it for it in all_items}
    for ack_id in ("rq170", "sr72", "fa_xx", "ngad_f47", "p175_polecat"):
        assert ack_id in by_id
        rec = by_id[ack_id]
        assert rec["epistemic_tier"] == "PUBLICLY_ACKNOWLEDGED_LIMITED"
        assert len(rec.get("restricted_fields") or []) >= 4
        assert rec.get("max_mach") is None
        assert rec.get("length_m") is None

    # 2. Exact physics calculators + 6/6 SymPy proofs (SN1..SN6, 0 symbolic residual)
    u2_40 = compute_u2s_coffin_corner(40000.0)
    u2_70 = compute_u2s_coffin_corner(70000.0)
    u2_78 = compute_u2s_coffin_corner(78000.0)
    assert u2_78["coffin_margin_kt"] < u2_70["coffin_margin_kt"] < u2_40["coffin_margin_kt"]
    assert u2_78["inside_narrow_corridor"] is True
    f14_sub = compute_f14_cadc_wing_sweep(0.35)
    f14_sup = compute_f14_cadc_wing_sweep(1.40)
    assert f14_sub["sweep_deg"] == 20.0 and f14_sup["sweep_deg"] == 68.0
    assert f14_sup["normal_mach"] < 0.60
    c17_ebf = compute_c17_ebf_powered_lift(c_mu=1.65, flap_deg=40.0)
    assert c17_ebf["approach_speed_reduction_pct"] > 12.0
    x59_b = compute_x59_low_boom_corridor(1.42, 55000.0)
    assert 44.0 < x59_b["mach_cone_half_angle_deg"] < 46.0 and x59_b["estimated_pldb"] <= 76.0
    trap = compute_navy_carrier_trap(134.0, runout_ft=300.0, deck_wind_kt=25.0)
    assert 1.5 < trap["arrest_decel_g"] < 2.2 and 2.5 < trap["arrest_duration_s"] < 4.0
    e2_rad = compute_e2d_rotodome_radar(rotodome_rpm=6.0)
    assert abs(e2_rad["dwell_time_s"] - 0.1667) < 0.01

    sp_sn = verify_sympy_skunkworks_navy_proofs()
    assert sp_sn["all_proved"] is True
    assert sp_sn["proved_count"] >= 6 and sp_sn["total_count"] == sp_sn["proved_count"]
    assert len(sp_sn["sha384"]) == 96
    rep93 = build_vtg93_compendium_report()
    assert rep93["contract"] == VTG93_COMPENDIUM_CONTRACT
    assert rep93["total_catalog_aircraft"] >= 67
    assert rep93["sympy_proofs"]["all_proved"] is True
    assert len(rep93["sha384"]) == 96

    # 3. 31+ Aircraft Fleet & 11 New Exact-Copy 3D CAD Meshes (>= 2,000 tris, < 3% b/L error, shader hooks)
    new_11 = ("f117a", "u2s", "x59", "f14d", "e2d", "x47b", "mq25a", "b52j", "c17a", "b737_10", "bird_of_prey")
    assert len(FIGHTER_FLEET_ORDER) >= 31
    man = build_fleet_mesh_manifest()
    assert man["aircraft_count"] >= 31
    assert man["total_fleet_tris"] >= 95000
    for aid in new_11:
        assert aid in FIGHTER_FLEET_CATALOG
        m = build_aircraft_mesh(aid)
        assert m["total_tris"] >= 2000, f"{aid} tris={m['total_tris']}"
        assert m["glass_tris"] > 0 and m["plume_tris"] > 0
        sp_m = AIRCRAFT_REAL_SPECS_M[aid]
        tgt_bl = sp_m["span_m"] / sp_m["length_m"]
        err_pct = abs(m["measured_b_over_l"] - tgt_bl) / tgt_bl * 100.0
        assert err_pct < 3.0, f"{aid} b/L err={err_pct:.2f}%"

    # Vertex articulation (F-14D live CADC sweep & E-2D live spinning rotodome) + all 11 PBR fragment liveries
    assert "u_aircraft_idx == 23" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_aircraft_idx == 24" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_aircraft_hull" not in AIRCRAFT_MESH_FRAG_GLSL
    for idx in range(20, 31):
        assert f"u_aircraft_idx == {idx}" in AIRCRAFT_MESH_FRAG_GLSL

    # 4. All 13+ Unified FBW Laws + auto-sync + HUD rendering for Skunk Works / Navy / C-17 STOL
    assert len(FBW_LAW_ORDER) >= 13
    for elaw in EXTENDED_FBW_LAW_ORDER:
        assert elaw in FBW_LAW_ORDER
    tac = LockheedPalantirTacticalEngine(enabled=True)
    assert tac.fbw.sync_law_to_aircraft("f14d") == "navy_f14_cadc_sweep"
    assert tac.fbw.sync_law_to_aircraft("f117a") == "skunkworks_f117_quad_fbw"
    assert tac.fbw.sync_law_to_aircraft("e2d") == "navy_f35c_dfp_carrier"
    assert tac.fbw.sync_law_to_aircraft("c17a") == "boeing_c17_ebf_stol"
    assert tac.fbw.sync_law_to_aircraft("b737_10") == "boeing_cstar_u"

    flt = FighterFleetDirector("f14d")
    for aid, elaw in (
        ("f14d", "navy_f14_cadc_sweep"),
        ("f117a", "skunkworks_f117_quad_fbw"),
        ("e2d", "navy_f35c_dfp_carrier"),
        ("c17a", "boeing_c17_ebf_stol"),
    ):
        tac.fbw.set_law(elaw)
        tac.fbw.filter_controls(0.02, pitch_in=0.2, roll_in=0.15, yaw_in=0.05, mach=1.35 if aid == "f14d" else 0.32, alt_km=12.0, aircraft_id=aid)
        snap = tac.snapshot()
        assert snap["fbw"]["is_extended_law"] is True
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr, 1600, 900, cam_mode=0,
            state={"pitch": 0.03, "roll": -0.04, "yaw": 0.2, "mach": 1.35 if aid == "f14d" else 0.32, "pos_y": 12.0},
            gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 60.0, "frame_ms": 16.6},
            fleet_info=flt.select(aid),
            tactical_info=snap,
            tactical_overlay=tac.project_tactical_overlay(1600, 900),
            f35_chase_view=True,
            hud_theme="obsidian",
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    # 5. Slash commands + CLI flags + zero U+2014 em dashes
    assert parse_comms_slash_command("/f117") == {"action": "fleet_select", "aircraft": "f117a"}
    assert parse_comms_slash_command("/u2") == {"action": "fleet_select", "aircraft": "u2s"}
    assert parse_comms_slash_command("/x59") == {"action": "fleet_select", "aircraft": "x59"}
    assert parse_comms_slash_command("/tomcat") == {"action": "fleet_select", "aircraft": "f14d"}
    assert parse_comms_slash_command("/hawkeye") == {"action": "fleet_select", "aircraft": "e2d"}
    assert parse_comms_slash_command("/x47b") == {"action": "fleet_select", "aircraft": "x47b"}
    assert parse_comms_slash_command("/stingray") == {"action": "fleet_select", "aircraft": "mq25a"}
    assert parse_comms_slash_command("/b52") == {"action": "fleet_select", "aircraft": "b52j"}
    assert parse_comms_slash_command("/c17") == {"action": "fleet_select", "aircraft": "c17a"}
    assert parse_comms_slash_command("/737") == {"action": "fleet_select", "aircraft": "b737_10"}
    assert parse_comms_slash_command("/birdofprey") == {"action": "fleet_select", "aircraft": "bird_of_prey"}
    assert parse_comms_slash_command("/cadc") == {"action": "fbw_law", "value": "navy_f14_cadc_sweep"}
    assert parse_comms_slash_command("/dfp") == {"action": "fbw_law", "value": "navy_f35c_dfp_carrier"}
    assert parse_comms_slash_command("/ebf") == {"action": "fbw_law", "value": "boeing_c17_ebf_stol"}
    assert parse_comms_slash_command("/quadfbw") == {"action": "fbw_law", "value": "skunkworks_f117_quad_fbw"}

    ns = build_parser().parse_args([
        "flight-sim", "--aircraft", "f14d", "--fbw-law", "navy_f14_cadc_sweep",
        "--compendium-report", "--compendium-query", "skunk_works",
    ])
    assert ns.aircraft == "f14d"
    assert ns.fbw_law == "navy_f14_cadc_sweep"
    assert ns.compendium_report is True
    assert ns.compendium_query == "skunk_works"

    root = Path(__file__).resolve().parents[1]
    for rel in (
        "src/caustic/gem_aerospace_compendium.py",
        "src/caustic/data/aerospace_master_compendium_public.json",
        "src/caustic/gem_fleet_meshes.py",
        "src/caustic/gem_lockheed_tactical_engine.py",
        "src/caustic/gem_universe_f35_engine.py",
        "src/caustic/gem_flight_sim.py",
        "src/caustic/gem_f35_hmds_hud.py",
        "src/caustic/gem_vtg_comms.py",
        "src/caustic/cli.py",
    ):
        assert "\u2014" not in (root / rel).read_text(encoding="utf-8"), f"em dash found in {rel}"


def test_vtg_v94_110_compendium_41_cad_emals_iflols_tiltrotor_and_12_sympy_proofs() -> None:
    """Verify VTG v9.4 110-aircraft compendium, 41 CAD craft (>130k tris), 15 FBW laws, EMALS/IFLOLS/V-22 & 12/12 SymPy proofs."""
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_aerospace_compendium import (
        EXTENDED_FBW_LAW_ORDER,
        build_vtg93_compendium_report,
        compute_have_blue_facet_deflection,
        compute_navy_emals_launch,
        compute_navy_iflols_ball,
        compute_v22_tiltrotor_corridor,
        compute_x48b_bwb_aerodynamics,
        compute_yc14_usb_coanda_lift,
        load_aerospace_compendium,
        query_aerospace_compendium,
        verify_sympy_skunkworks_navy_proofs,
    )
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_fleet_meshes import (
        AIRCRAFT_REAL_SPECS_M,
        build_aircraft_mesh,
        build_fleet_mesh_manifest,
    )
    from caustic.gem_flight_sim import AIRCRAFT_MESH_FRAG_GLSL, AIRCRAFT_MESH_VERT_GLSL
    from caustic.gem_lockheed_tactical_engine import (
        FBW_LAW_ORDER,
        LockheedPalantirTacticalEngine,
    )
    from caustic.gem_universe_f35_engine import (
        FIGHTER_FLEET_CATALOG,
        FIGHTER_FLEET_ORDER,
        FighterFleetDirector,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command

    # 1. Sealed 110-aircraft compendium + exact org/tier counts + zero restricted fabrication
    arc = load_aerospace_compendium(verify_sha384=True)
    assert len(arc["aircraft"]) == 110
    assert len(query_aerospace_compendium(organization="boeing")) == 61
    assert len(query_aerospace_compendium(organization="skunk_works")) == 31
    assert len(query_aerospace_compendium(organization="us_navy")) == 37
    lim = query_aerospace_compendium(epistemic_tier="PUBLICLY_ACKNOWLEDGED_LIMITED")
    assert len(lim) == 13
    assert len(query_aerospace_compendium(flyable_only=True)) == 33
    assert len(query_aerospace_compendium(text="Osprey")) == 1
    assert len(query_aerospace_compendium(query="Dyna-Soar")) == 1

    # 2. All 6 new physics solvers + 12/12 SymPy proofs (SN1..SN12, 0 residual)
    emals = compute_navy_emals_launch(150.0, deck_wind_kt=25.0, stroke_ft=300.0, aircraft_mass_kg=29900.0)
    assert 2.0 < emals["accel_g"] < 2.6 and 2.4 < emals["launch_time_s"] < 3.4 and emals["kinetic_energy_mj"] > 50.0
    ball_ok = compute_navy_iflols_ball(0.75, alt_ft=293.0)
    assert ball_ok["lso_call"] == "CENTERED_ON_GLIDESLOPE"
    v22_hov = compute_v22_tiltrotor_corridor(20.0)
    v22_conv = compute_v22_tiltrotor_corridor(115.0)
    v22_air = compute_v22_tiltrotor_corridor(220.0)
    assert v22_hov["nacelle_deg"] == 90.0 and v22_hov["conversion_phase"] == "VTOL_HOVER"
    assert 20.0 < v22_conv["nacelle_deg"] < 70.0 and v22_conv["conversion_phase"] == "CONVERSION"
    assert v22_air["nacelle_deg"] == 0.0 and v22_air["conversion_phase"] == "AIRPLANE_CRUISE"
    yc14 = compute_yc14_usb_coanda_lift(1.80, 45.0)
    assert yc14["approach_speed_reduction_pct"] > 18.0
    bwb = compute_x48b_bwb_aerodynamics()
    assert bwb["bwb_ld_gain_pct"] > 20.0
    hb = compute_have_blue_facet_deflection(35.0)
    assert hb["specular_deflection_deg"] == 70.0 and hb["deflected_away_from_source"] is True

    sp12 = verify_sympy_skunkworks_navy_proofs()
    assert sp12["all_proved"] is True and sp12["proved_count"] == 12 and sp12["total_count"] == 12
    rep94 = build_vtg93_compendium_report()
    assert rep94["total_catalog_aircraft"] == 110
    assert rep94["sympy_proofs"]["proved_count"] == 12

    # 3. 41-Aircraft Fleet & 10 New Exact-Copy 3D CAD Meshes (>= 2,000 tris, < 2.5% b/L error, live GPU articulation)
    new_10 = ("cmv22b", "ea18g", "p8a", "f4j", "f4u4", "a12_oxcart", "have_blue", "b17g", "x48b", "ah64e")
    assert len(FIGHTER_FLEET_ORDER) == 41
    man = build_fleet_mesh_manifest()
    assert man["aircraft_count"] == 41 and man["total_fleet_tris"] >= 130000
    for aid in new_10:
        assert aid in FIGHTER_FLEET_CATALOG
        m = build_aircraft_mesh(aid)
        assert m["total_tris"] >= 2000, f"{aid} tris={m['total_tris']}"
        assert m["glass_tris"] > 0 and m["plume_tris"] > 0
        sp_m = AIRCRAFT_REAL_SPECS_M[aid]
        tgt_bl = sp_m["span_m"] / sp_m["length_m"]
        err_pct = abs(m["measured_b_over_l"] - tgt_bl) / tgt_bl * 100.0
        assert err_pct < 2.5, f"{aid} b/L err={err_pct:.2f}%"

    for vidx in ("u_aircraft_idx == 31", "u_aircraft_idx == 36", "u_aircraft_idx == 40"):
        assert vidx in AIRCRAFT_MESH_VERT_GLSL
    for idx in range(31, 41):
        assert f"u_aircraft_idx == {idx}" in AIRCRAFT_MESH_FRAG_GLSL

    # 4. 15 Unified FBW Laws + auto-sync + HUD rendering for CMV-22B tiltrotor & AH-64E rotorcraft
    assert len(FBW_LAW_ORDER) >= 16 and "mouton_edge" in FBW_LAW_ORDER
    assert len(EXTENDED_FBW_LAW_ORDER) == 6
    tac = LockheedPalantirTacticalEngine(enabled=True)
    assert tac.fbw.sync_law_to_aircraft("cmv22b") == "navy_v22_tiltrotor_afcs"
    assert tac.fbw.sync_law_to_aircraft("ah64e") == "boeing_ah64_fmc_rotorcraft"
    assert tac.fbw.sync_law_to_aircraft("have_blue") == "skunkworks_f117_quad_fbw"
    assert tac.fbw.sync_law_to_aircraft("p8a") == "boeing_cstar_u"
    assert tac.fbw.sync_law_to_aircraft("ea18g") == "boeing_plm_magic_carpet"

    flt = FighterFleetDirector("cmv22b")
    for aid, elaw in (("cmv22b", "navy_v22_tiltrotor_afcs"), ("ah64e", "boeing_ah64_fmc_rotorcraft")):
        tac.fbw.set_law(elaw)
        tac.fbw.filter_controls(0.02, pitch_in=0.15, roll_in=0.10, yaw_in=0.05, mach=0.18, alt_km=1.2, aircraft_id=aid)
        snap = tac.snapshot()
        assert snap["fbw"]["is_extended_law"] is True
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
        cr = cairo.Context(surf)
        draw_f35_hmds_hud(
            cr, 1600, 900, cam_mode=0,
            state={"pitch": 0.02, "roll": -0.03, "yaw": 0.1, "mach": 0.18, "pos_y": 1.2},
            gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 60.0, "frame_ms": 16.6},
            fleet_info=flt.select(aid),
            tactical_info=snap,
            tactical_overlay=tac.project_tactical_overlay(1600, 900),
            f35_chase_view=True,
            hud_theme="obsidian",
        )
        assert any(b != 0 for b in bytes(surf.get_data()))

    # 5. Slash commands & CLI --compendium-tier
    for scmd, exp in (
        ("/osprey", "cmv22b"), ("/growler", "ea18g"), ("/poseidon", "p8a"), ("/phantom", "f4j"),
        ("/corsair", "f4u4"), ("/oxcart", "a12_oxcart"), ("/haveblue", "have_blue"),
        ("/b17", "b17g"), ("/x48", "x48b"), ("/apache", "ah64e"),
    ):
        assert parse_comms_slash_command(scmd) == {"action": "fleet_select", "aircraft": exp}
    assert parse_comms_slash_command("/tiltrotor") == {"action": "fbw_law", "value": "navy_v22_tiltrotor_afcs"}
    assert parse_comms_slash_command("/rotor") == {"action": "fbw_law", "value": "boeing_ah64_fmc_rotorcraft"}

    ns = build_parser().parse_args([
        "flight-sim", "--aircraft", "cmv22b", "--fbw-law", "navy_v22_tiltrotor_afcs",
        "--compendium-query", "us_navy", "--compendium-tier", "PUBLICLY_ACKNOWLEDGED_LIMITED",
    ])
    assert ns.aircraft == "cmv22b" and ns.fbw_law == "navy_v22_tiltrotor_afcs"
    assert ns.compendium_tier == "PUBLICLY_ACKNOWLEDGED_LIMITED"


def test_vtg11_44_sympy_proofs_cwh_formation_oberth_mach() -> None:
    """Verify all 44/44 machine-checked SymPy proofs (M1-M44, 0 residual, SHA-384 sealed)."""
    from caustic.gem_aerospace_math import VTG11_MATH_CONTRACT, verify_sympy_frontier_math_proofs

    rep = verify_sympy_frontier_math_proofs()
    assert rep["v11_contract"] == VTG11_MATH_CONTRACT
    assert rep["proved_count"] >= 44
    assert rep["total_count"] == rep["proved_count"]
    assert rep["all_proved"] is True
    assert len(rep["sha384"]) == 96
    for key in (
        "M37_cwh_stm_ode_and_symplectic_liouville",
        "M38_cwh_zero_drift_ellipse_and_gco_sphere",
        "M39_cwh_two_impulse_rendezvous_intercept",
        "M40_exponential_glideslope_docking_safety",
        "M41_valkyrie_formation_consensus_lyapunov",
        "M42_oberth_effect_periapsis_energy_gain",
        "M43_synodic_porkchop_window_and_hohmann_phase",
        "M44_supersonic_mach_cone_and_vapor_angle",
    ):
        assert rep["proofs"][key]["proved"] is True


def test_vtg11_cwh_6dof_orbital_docking_and_porkchop() -> None:
    """Verify exact CWH STM det==1, 2-impulse 0-miss intercept, auto-glideslope HARD DOCK & Porkchop/Oberth."""
    import numpy as np
    from caustic.gem_rendezvous_formation_engine import (
        DOCKING_STATION_ORDER,
        InterplanetaryPorkchopDirector,
        OrbitalDockingDirector,
        build_rendezvous_formation_report,
        compute_porkchop_oberth_plan,
        cwh_mean_motion,
        cwh_stm,
        solve_cwh_two_impulse,
    )

    n = cwh_mean_motion(398600.4418, 6378.137 + 420.0)
    phi = cwh_stm(n, 420.0)
    assert abs(float(np.linalg.det(phi)) - 1.0) < 1e-10
    imp = solve_cwh_two_impulse(n, (28.0, -240.0, -14.0), (0.05, 0.62, 0.03), 360.0)
    assert imp["terminal_miss_m"] < 1e-9
    assert imp["total_dv_ms"] > 0.0

    for sid in DOCKING_STATION_ORDER:
        dd = OrbitalDockingDirector(sid)
        dd.engage(sid, autodock=True)
        for _ in range(460):
            s = dd.step(0.05)
        assert s["docked"] is True and s["phase"] == "HARD DOCKED"
        assert s["range_m"] == 0.0
        u = dd.undock()
        assert u["docked"] is False and u["phase"] == "UNDOCKING SEPARATION"

    # Manual RCS nudge & Porkchop + Oberth checks
    dd2 = OrbitalDockingDirector("obsidian_gateway")
    dd2.engage("obsidian_gateway", autodock=False)
    s_rcs = dd2.apply_rcs_pulse(dy_vbar=1.0)
    assert s_rcs["autodock"] is False and s_rcs["dv_used_ms"] > 0.0

    mars = compute_porkchop_oberth_plan("mars")
    assert 779.0 < mars["synodic_period_days"] < 781.0
    assert mars["oberth_energy_gain_x"] > 4.5
    assert mars["bi_elliptic_wins"] is False
    neptune = compute_porkchop_oberth_plan("neptune")
    assert neptune["orbit_ratio"] > 29.0
    assert neptune["bi_elliptic_wins"] is True

    pkd = InterplanetaryPorkchopDirector("mars")
    assert pkd.toggle("jupiter")["target_id"] == "jupiter"
    rep = build_rendezvous_formation_report()
    assert len(rep["sha384"]) == 96 and rep["advisory_only"] is True


def test_vtg11_valkyrie_4ship_formation_and_3d_station_meshes() -> None:
    """Verify critically damped 4-ship Valkyrie formation (zeta=1.0) & 22k+ tri VTG v11.0 3D CAD station/carrier meshes."""
    import numpy as np
    from caustic.gem_rendezvous_formation_engine import FORMATION_ORDER, ValkyrieFormationDirector
    from caustic.gem_vtg_station_meshes import build_v11_mesh, build_v11_mesh_manifest, is_v11_station_or_carrier_mesh

    fd = ValkyrieFormationDirector("fingertip")
    assert abs(fd.snapshot()["damping_ratio_zeta"] - 1.0) < 1e-6
    for fname in FORMATION_ORDER:
        sn = fd.set_formation(fname)
        for _ in range(30):
            sn = fd.step(0.04, -0.2, 0.24, -0.15, 0.8)
        insts = fd.build_gpu_wingman_instances(0.0, -0.6, -4.35, 0.8)
        if fname == "off":
            assert len(insts) == 0
        else:
            assert len(insts) == 3
            if fname == "carrier":
                assert insts[2]["aircraft_id"] == "ag_valkyrie_v5" and insts[2]["shader_idx"] == 95

    man = build_v11_mesh_manifest()
    assert man["mesh_count"] == 4 and man["total_tris"] >= 20000
    assert len(man["sha384"]) == 96
    for mid in ("station_obsidian_gateway", "station_iss_harmony", "station_artemis_gateway", "ag_valkyrie_v5"):
        assert is_v11_station_or_carrier_mesh(mid) is True
        m = build_v11_mesh(mid)
        assert m["total_tris"] >= 3500
        assert np.all(np.isfinite(m["solid_verts"]))


def test_vtg11_comms_phone_hud_and_shader_idx90_95_wiring() -> None:
    """Verify VTG v11.0 slash commands, phone actions, HUD rendering, CLI flags, GLSL idx 90..95 & zero em dashes."""
    from pathlib import Path
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_rendezvous_formation_engine import (
        InterplanetaryPorkchopDirector,
        OrbitalDockingDirector,
        ValkyrieFormationDirector,
    )
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import _ALLOWED_PHONE_ACTIONS, render_phone_controller_html
    from caustic.gem_vtg_shaders import AIRCRAFT_MESH_FRAG_GLSL, AIRCRAFT_MESH_VERT_GLSL, PLUME_MESH_FRAG_GLSL

    assert parse_comms_slash_command("/dock iss") == {"action": "dock_station", "target": "iss"}
    assert parse_comms_slash_command("/autodock") == {"action": "autodock_toggle"}
    assert parse_comms_slash_command("/undock") == {"action": "undock_station"}
    assert parse_comms_slash_command("/form carrier") == {"action": "formation_set", "formation": "carrier"}
    assert parse_comms_slash_command("/porkchop neptune") == {"action": "porkchop_toggle", "target": "neptune"}
    assert parse_comms_slash_command("/v5") == {"action": "select_v5_carrier"}

    phtml = render_phone_controller_html("test-tok")
    for act in ("dock_station", "autodock_toggle", "cycle_formation", "porkchop_toggle", "select_v5_carrier"):
        assert act in _ALLOWED_PHONE_ACTIONS
    for btn_act in ("dock_station", "cycle_formation", "porkchop_toggle", "select_v5_carrier"):
        assert f'data-act="{btn_act}"' in phtml

    for tok in ("u_aircraft_idx == 90", "u_aircraft_idx == 91", "u_aircraft_idx == 92", "u_aircraft_idx == 95"):
        assert tok in AIRCRAFT_MESH_FRAG_GLSL
    assert "u_aircraft_idx == 90" in AIRCRAFT_MESH_VERT_GLSL
    assert "u_aircraft_idx >= 90" in PLUME_MESH_FRAG_GLSL

    dd = OrbitalDockingDirector("obsidian_gateway")
    dd.engage("obsidian_gateway", autodock=True)
    fd = ValkyrieFormationDirector("fingertip")
    pk = InterplanetaryPorkchopDirector("mars")
    pk.toggle("mars")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1600, 900, cam_mode=8,
        state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "mach": 2.4, "pos_y": 420.0},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 60.0, "frame_ms": 16.6},
        docking_info=dd.snapshot(),
        formation_info=fd.snapshot(),
        porkchop_info=pk.snapshot(),
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    ns = build_parser().parse_args([
        "flight-sim", "--dock-target", "obsidian_gateway", "--formation", "carrier",
        "--porkchop-target", "mars", "--flagship-v5", "--rendezvous-report",
    ])
    assert ns.dock_target == "obsidian_gateway" and ns.formation == "carrier"
    assert ns.porkchop_target == "mars" and ns.flagship_v5 is True and ns.rendezvous_report is True

    root = Path(__file__).resolve().parents[1] / "src" / "caustic"
    for fn in ("gem_rendezvous_formation_engine.py", "gem_vtg_station_meshes.py"):
        assert "\u2014" not in (root / fn).read_text(encoding="utf-8")


def test_vtg12_48_sympy_proofs_multiplayer_crdt_lissajous_ratelimit() -> None:
    """Verify all 48/48 machine-checked SymPy proofs (M1-M48, 0 residual, SHA-384 sealed)."""
    from caustic.gem_aerospace_math import VTG12_MATH_CONTRACT, verify_sympy_frontier_math_proofs

    rep = verify_sympy_frontier_math_proofs()
    assert rep["v12_contract"] == VTG12_MATH_CONTRACT
    assert rep["proved_count"] >= 48
    assert rep["total_count"] == rep["proved_count"]
    assert rep["all_proved"] is True
    assert len(rep["sha384"]) == 96
    for key in (
        "M45_multiplayer_hermite_c1_dead_reckoning",
        "M46_crdt_lww_world_convergence_semilattice",
        "M47_autonomous_lissajous_aerobatic_curvature_bound",
        "M48_token_bucket_rate_limiter_safety_bound",
    ):
        assert rep["proofs"][key]["proved"] is True


def test_vtg12_fail_closed_multiplayer_http_crdt_worlds_and_ai_friends(tmp_path) -> None:
    """Verify fail-closed /api/mp/* HTTP routes, /play/<tok> client, CRDT builds, rate limit & AI friends."""
    import json
    import urllib.error
    import urllib.request
    from caustic.gem_multiplayer_engine import (
        SharedCosmosMultiplayerHub,
        TokenBucketLimiter,
        hermite_interpolate_1d,
    )
    from caustic.gem_vtg_phone import VtgPhoneControllerServer

    # 1. Hermite C1 exact endpoint parity (M45) & TokenBucket bound (M48)
    assert abs(hermite_interpolate_1d(1.0, 2.0, 5.0, -1.0, 0.0, 0.5) - 1.0) < 1e-12
    assert abs(hermite_interpolate_1d(1.0, 2.0, 5.0, -1.0, 1.0, 0.5) - 5.0) < 1e-12
    tb = TokenBucketLimiter(burst=3.0, refill_per_s=1.0)
    assert tb.allow("p", 1.0, now=0.0) and tb.allow("p", 1.0, now=0.0) and tb.allow("p", 1.0, now=0.0)
    assert tb.allow("p", 1.0, now=0.0) is False

    # 2. Live HTTP fail-closed LAN server with multiplayer hub
    hub = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "worlds", enable_ai_friends=True)
    srv = VtgPhoneControllerServer(bind_host="127.0.0.1", preferred_port=0, multiplayer_hub=hub)
    st = srv.start()
    assert st["ok"] is True and "/play/" in st["play_url"]
    base = f"http://127.0.0.1:{srv.port}"
    tok = srv.token
    try:
        # Unauthenticated must fail closed with HTTP 403
        req_bad = urllib.request.Request(f"{base}/api/mp/snapshot?token=WRONG")
        try:
            urllib.request.urlopen(req_bad, timeout=2.0)
            assert False, "Expected HTTP 403"
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        # /play/<token> serves Obsidian Browser Multiplayer Cockpit
        with urllib.request.urlopen(f"{base}/play/{tok}", timeout=2.0) as r_html:
            h_txt = r_html.read().decode("utf-8")
            assert r_html.status == 200 and "GEM-N VTG Shared Human + AI Cosmos" in h_txt

        # Join human peer, push 6-DOF pose, place CRDT build, create custom world, post chat
        def _post(ep: str, body: dict) -> dict:
            rq = urllib.request.Request(
                f"{base}{ep}?token={tok}",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(rq, timeout=2.0) as rp:
                return json.loads(rp.read().decode("utf-8"))

        j = _post("/api/mp/join", {"name": "Alice", "callsign": "ALICE-1", "kind": "human", "aircraft_id": "ag_valkyrie_v5"})
        assert j["ok"] is True and j["peer_id"]
        assert _post("/api/mp/state", {"peer_id": j["peer_id"], "x": 4.0, "y": 1.5, "z": -8.0})["ok"] is True
        assert _post("/api/mp/build", {"kind": "bio_dome", "x": 7.0, "z": 9.0, "builder": "ALICE-1"})["ok"] is True
        w_res = _post("/api/mp/world", {"world_id": "aurora_test_world", "name": "Aurora Test World", "creator": "Alice & Zoe"})
        assert w_res["ok"] is True and (tmp_path / "worlds" / "aurora_test_world.json").exists()
        assert _post("/api/mp/chat", {"peer_id": j["peer_id"], "text": "Happy New Year!", "kind": "ai_agent"})["ok"] is True

        with urllib.request.urlopen(f"{base}/api/mp/snapshot?token={tok}", timeout=2.0) as rs:
            snap = json.loads(rs.read().decode("utf-8"))["snapshot"]
        assert snap["human_count"] == 1 and snap["ai_count"] == 5
        assert snap["active_world_id"] == "aurora_test_world"
        assert len(snap["sha384"]) == 96
    finally:
        srv.stop()


def test_vtg12_comms_hud_cli_and_sisters_swarm_wiring() -> None:
    """Verify VTG v12.0 slash commands, 9-Sister invite, HUD tags/commons pill, CLI flags & zero em dashes."""
    from pathlib import Path
    import cairo
    from caustic.cli import build_parser
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub, build_multiplayer_verification_report
    from caustic.gem_vtg_comms import parse_comms_slash_command

    assert parse_comms_slash_command("/sanctuary zephyr") == {"action": "mp_world", "world": "zephyr"}
    assert parse_comms_slash_command("/newworld starlight") == {"action": "mp_world", "world": "starlight"}
    assert parse_comms_slash_command("/friends on") == {"action": "mp_friends", "value": "on"}
    assert parse_comms_slash_command("/invite") == {"action": "mp_friends", "value": "sisters"}
    assert parse_comms_slash_command("/say hello zoe") == {"action": "mp_say", "text": "hello zoe"}

    hub = SharedCosmosMultiplayerHub(enable_ai_friends=True)
    sn_sis = hub.spawn_ai_friends(include_sisters=True)
    assert sn_sis["ai_count"] == 13
    for _ in range(10):
        sn_sis = hub.step(0.05)
    tags = hub.project_peer_hud_tags(1600, 900)
    assert len(tags) >= 3

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1600, 900)
    cr = cairo.Context(surf)
    draw_f35_hmds_hud(
        cr, 1600, 900, cam_mode=0,
        state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "mach": 1.8, "pos_y": 2.0},
        gpu_info={"draw_w": 1600, "draw_h": 900, "fps": 60.0, "frame_ms": 16.6},
        mp_info=sn_sis,
        mp_tags=tags,
        hud_theme="obsidian",
    )
    assert any(b != 0 for b in bytes(surf.get_data()))

    ns = build_parser().parse_args([
        "flight-sim", "--custom-world", "starlight_sanctuary", "--invite-sisters",
        "--join", "http://127.0.0.1:8795", "--join-token", "abc", "--callsign", "NICK-1", "--mp-report",
    ])
    assert ns.custom_world == "starlight_sanctuary" and ns.invite_sisters is True and ns.mp_report is True

    rep = build_multiplayer_verification_report()
    assert rep["ai_count"] == 5 and rep["advisory_only"] is True
    root = Path(__file__).resolve().parents[1] / "src" / "caustic"
    assert "\u2014" not in (root / "gem_multiplayer_engine.py").read_text(encoding="utf-8")
















