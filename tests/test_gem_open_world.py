"""GEM-N VTG v16.0 Seamless Open-World Universe ('Colonize The Starz') Acceptance & E2E Tests."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from caustic.gem_open_world_universe import (
    COLONY_MODULE_KINDS,
    COLONY_TIERS,
    NAMED_OPEN_WORLD_BODIES,
    UNIVERSE_CATALOG_TOTAL_OBJECTS,
    UNIVERSE_SQLITE_DEFAULT,
    VTG16_OPEN_WORLD_CONTRACT,
    VTG16_OPEN_WORLD_MATH_CONTRACT,
    OpenWorldUniverseEngine,
    verify_sympy_open_world_proofs,
)


def _pump_nodes(nodes: list, rounds: int = 18, dt: float = 0.015) -> None:
    for _ in range(rounds):
        for n in nodes:
            n.poll(max_packets=64)
        time.sleep(dt)


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"raw": raw}
        return int(exc.code), body


# ============================================================================
# 1. 3-Node Live UDP SkyMesh Open-World E2E
# ============================================================================


def test_3node_live_udp_skymesh_open_world_eva_colonize_crdt_and_meet(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub
    from caustic.gem_skymesh import SKYMESH_WAN_MTU_BYTES, SkyMeshNode

    ow_a = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "colonies_a.json",
        local_peer_id="peer_alpha",
        local_callsign="ALPHA-1",
        local_aircraft_id="sr71",
    )
    ow_b = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "colonies_b.json",
        local_peer_id="peer_bravo",
        local_callsign="BRAVO-2",
        local_aircraft_id="f35x",
    )
    ow_c = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "colonies_c.json",
        local_peer_id="peer_charlie",
        local_callsign="CHARLIE-3",
        local_aircraft_id="mig41",
    )

    hub_a = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "worlds_a", enable_ai_friends=False)
    hub_a.attach_open_world(ow_a)

    node_a = SkyMeshNode(
        mp_hub=hub_a,
        open_world=ow_a,
        mode="lan",
        bind_host="127.0.0.1",
        port=0,
        callsign="ALPHA-1",
        aircraft_id="sr71",
        enable_multicast=False,
        ephemeral_identity=True,
        worlds_dir=tmp_path / "worlds_a",
    )
    node_b = SkyMeshNode(
        open_world=ow_b,
        mode="lan",
        bind_host="127.0.0.1",
        port=0,
        callsign="BRAVO-2",
        aircraft_id="f35x",
        enable_multicast=False,
        ephemeral_identity=True,
        worlds_dir=tmp_path / "worlds_b",
    )
    node_c = SkyMeshNode(
        open_world=ow_c,
        mode="lan",
        bind_host="127.0.0.1",
        port=0,
        callsign="CHARLIE-3",
        aircraft_id="mig41",
        enable_multicast=False,
        ephemeral_identity=True,
        worlds_dir=tmp_path / "worlds_c",
    )

    nodes = [node_a, node_b, node_c]
    try:
        for n in nodes:
            n.start()
            assert n.bound_port > 0

        # Mesh topology: B <-> A and C <-> B, Kademlia FIND_NODE introduces A <-> C
        node_b.connect_peer("127.0.0.1", node_a.bound_port)
        _pump_nodes(nodes, rounds=12)
        node_c.connect_peer("127.0.0.1", node_b.bound_port)
        _pump_nodes(nodes, rounds=20)

        assert node_a.dht.peer_count() == 2
        assert node_b.dht.peer_count() == 2
        assert node_c.dht.peer_count() == 2

        # Node A visits Earth KEDW and disembarks SR-71A on foot
        res_a_vis = ow_a.visit_body("earth_kedw")
        assert res_a_vis["ok"] is True
        res_a_eva = ow_a.disembark(aircraft_id="sr71", x=2.0, z=-10.0)
        assert res_a_eva["ok"] is True
        assert res_a_eva["eva"]["on_foot"] is True
        assert res_a_eva["eva"]["aircraft_id"] == "sr71"
        assert res_a_eva["eva"]["parked_jet"]["aircraft_id"] == "sr71"

        # Node B visits Mars Jezero, disembarks F-35X, builds all 10 COLONY_MODULE_KINDS + 2 extra -> INTERSTELLAR CAPITAL
        assert ow_b.visit_body("Mars Jezero")["ok"] is True
        res_b_eva = ow_b.disembark(aircraft_id="f35x", x=-4.0, z=6.0)
        assert res_b_eva["eva"]["aircraft_id"] == "f35x"

        # Node C visits TRAPPIST-1 e, then Sagittarius A* Halo, disembarks MiG-41
        assert ow_c.visit_body("TRAPPIST-1 e")["ok"] is True
        assert ow_c.visit_body("Sagittarius A* Halo")["ok"] is True
        res_c_eva = ow_c.disembark(aircraft_id="mig41", x=5.5, y=0.0, z=7.5)
        assert res_c_eva["eva"]["body_id"] == "sgr_a_halo"
        assert res_c_eva["eva"]["aircraft_id"] == "mig41"

        # Build all 10 module kinds on Mars Jezero from Node B (+ 2 extra modules to reach >= 12 for INTERSTELLAR CAPITAL)
        mars_modules_plan = list(COLONY_MODULE_KINDS) + ["hydroponics_bay", "fusion_reactor"]
        last_col_res: dict = {}
        for idx, kind in enumerate(mars_modules_plan):
            last_col_res = ow_b.colonize_body(
                "mars_jezero",
                name="Jezero Horizon",
                module=kind,
                module_id=f"bravo_mod_{idx:02d}",
                builder="BRAVO-2",
            )
            assert last_col_res["ok"] is True

        mars_col_b = last_col_res["colony"]
        assert mars_col_b["tier"] == "INTERSTELLAR CAPITAL"
        assert mars_col_b["module_count"] == 12
        assert mars_col_b["life_support"]["o2_margin"] > 0.0
        assert mars_col_b["life_support"]["power_margin_kw"] > 0.0
        assert mars_col_b["life_support"]["water_margin_l"] > 0.0
        assert mars_col_b["life_support"]["stable"] is True

        # Verify UDP COLONY_SYNC packet chunking is strictly <= 1200 B (SKYMESH_WAN_MTU_BYTES)
        envelopes_b = node_b.build_colony_sync_packets(mars_col_b)
        assert len(envelopes_b) >= 2
        for env in envelopes_b:
            raw_bytes = json.dumps(env, sort_keys=True, separators=(",", ":")).encode("utf-8")
            assert len(raw_bytes) <= SKYMESH_WAN_MTU_BYTES

        # Concurrent CRDT build from Node C on the SAME Mars Jezero colony
        res_c_col = ow_c.colonize_body(
            "mars_jezero",
            name="Jezero Horizon",
            module="quantum_beacon",
            module_id="charlie_beacon_99",
            builder="CHARLIE-3",
        )
        assert res_c_col["ok"] is True

        # Broadcast both colonies over real UDP sockets; HLC LWW-CRDT converges across all 3 nodes!
        assert node_b.send_colony_sync(mars_col_b) >= 2
        _pump_nodes(nodes, rounds=16)
        assert node_c.send_colony_sync(res_c_col["colony"]) >= 2
        _pump_nodes(nodes, rounds=16)
        # Re-broadcast Node B's full 12 modules + Node C's concurrent module merged on A/B/C
        assert node_b.send_colony_sync(ow_b.list_colonies("mars_jezero")[0]) >= 2
        _pump_nodes(nodes, rounds=16)

        col_a_list = ow_a.list_colonies("mars_jezero")
        col_b_list = ow_b.list_colonies("mars_jezero")
        col_c_list = ow_c.list_colonies("mars_jezero")
        assert len(col_a_list) == 1 and len(col_b_list) == 1 and len(col_c_list) == 1

        col_a, col_b, col_c = col_a_list[0], col_b_list[0], col_c_list[0]
        expected_mod_ids = {f"bravo_mod_{i:02d}" for i in range(12)} | {"charlie_beacon_99"}
        assert set(col_a["modules"].keys()) == expected_mod_ids
        assert set(col_b["modules"].keys()) == expected_mod_ids
        assert set(col_c["modules"].keys()) == expected_mod_ids
        assert col_a["tier"] == col_b["tier"] == col_c["tier"] == "INTERSTELLAR CAPITAL"
        assert col_a["habitability_score"] == col_b["habitability_score"] == col_c["habitability_score"]
        assert col_a["population_cap"] == col_b["population_cap"] == col_c["population_cap"]
        assert col_a["life_support"] == col_b["life_support"] == col_c["life_support"]
        for mid in expected_mod_ids:
            assert col_a["modules"][mid]["kind"] == col_b["modules"][mid]["kind"] == col_c["modules"][mid]["kind"]
            assert col_a["modules"][mid]["builder"] == col_b["modules"][mid]["builder"] == col_c["modules"][mid]["builder"]
        assert len(col_a["sha384"]) == 96 and len(col_b["sha384"]) == 96 and len(col_c["sha384"]) == 96

        # Broadcast EVA_POSE over real UDP from Node C (on foot at Sagittarius A* Halo with MiG-41)
        sent_eva = node_c.broadcast_eva_pose(
            on_foot=True,
            body_id="sgr_a_halo",
            colony_id="col_sgr_a_halo",
            aircraft_id="mig41",
            emote="wave",
            x=5.5,
            y=0.0,
            z=7.5,
            grounded=True,
        )
        assert sent_eva >= 2
        _pump_nodes(nodes, rounds=14)

        players_a = ow_a.list_players()
        charlie_on_a = [p for p in players_a if p["callsign"] == "CHARLIE-3"]
        assert len(charlie_on_a) == 1
        assert charlie_on_a[0]["on_foot"] is True
        assert charlie_on_a[0]["body_id"] == "sgr_a_halo"
        assert charlie_on_a[0]["aircraft_id"] == "mig41"

        # /meet CHARLIE-3 warps Node A to Sagittarius A* Halo surface with (+3.2, 0.0, +2.0) offset
        meet_res = ow_a.meet_pilot("CHARLIE-3")
        assert meet_res["ok"] is True
        assert meet_res["body"]["body_id"] == "sgr_a_halo"
        eva_a_after = meet_res["eva"]
        assert eva_a_after["on_foot"] is True
        assert eva_a_after["body_id"] == "sgr_a_halo"
        assert math.isclose(eva_a_after["x"] - 5.5, 3.2, abs_tol=1e-2)
        assert math.isclose(eva_a_after["y"], 0.0, abs_tol=1e-2)
        assert math.isclose(eva_a_after["z"] - 7.5, 2.0, abs_tol=1e-2)
        # Verify Node A's parked jet remains its exact aircraft_id ("sr71")
        assert eva_a_after["aircraft_id"] == "sr71"
        assert eva_a_after["parked_jet"]["aircraft_id"] == "sr71"
    finally:
        for n in nodes:
            n.stop()


# ============================================================================
# 2. 20+ Named Bodies & Dynamic 361,119-Object Catalog
# ============================================================================


def test_20_named_bodies_and_dynamic_361119_catalog_fts5_sanitization(tmp_path: Path) -> None:
    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "catalog_colonies.json")

    assert len(NAMED_OPEN_WORLD_BODIES) >= 20
    for bid, body in NAMED_OPEN_WORLD_BODIES.items():
        assert body.body_id == bid
        assert body.landable is True
        assert body.walkable is True
        assert body.colonizable is True
        assert body.g_surf_m_s2 > 0.0
        assert body.temp_k > 0.0
        assert body.atmo_desc
        assert len(body.sky_rgb) == 3
        assert len(body.ground_rgb) == 3
        assert len(body.dust_rgb) == 3
        assert len(body.accent_rgb) == 3

        # Verify each named body is visitable, disembarkable, and colonizable
        assert ow.visit_body(bid)["ok"] is True
        assert ow.disembark()["ok"] is True
        assert ow.board()["ok"] is True

    # Special character lookups must succeed without FTS5 errors
    for special in ("Sagittarius A*", "TRAPPIST-1 e", "55 Cancri e", "Kepler-186f", "Andromeda M31"):
        res = ow.catalog.resolve(special)
        assert res is not None, f"Failed to resolve {special!r}"
        hits = ow.search_bodies(special, limit=10)
        assert len(hits) >= 1

    # Adversarial FTS5 operator strings must never raise sqlite3.OperationalError
    for tricky in ('* "AND" OR NOT NEAR : -', "NGC*1300-AND", "((unclosed"):
        res_tricky = ow.search_bodies(tricky, limit=8)
        assert isinstance(res_tricky, list)

    # Dynamic 361,119-object SQLite catalog verification
    if UNIVERSE_SQLITE_DEFAULT.is_file():
        assert ow.catalog.total_catalog_count() == UNIVERSE_CATALOG_TOTAL_OBJECTS
        # Pick an arbitrary non-named object directly from SQLite and resolve it dynamically
        conn = sqlite3.connect(f"file:{UNIVERSE_SQLITE_DEFAULT}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT uid, name FROM cosmic_objects WHERE name IS NOT NULL AND length(name) > 4 LIMIT 1 OFFSET 12345"
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        uid, name = str(row[0]), str(row[1])
        dyn_body = ow.catalog.resolve(uid)
        assert dyn_body is not None
        assert dyn_body.catalog_uid == uid
        assert dyn_body.landable is True and dyn_body.walkable is True and dyn_body.colonizable is True
        assert dyn_body.g_surf_m_s2 > 0.0
        assert ow.visit_body(uid)["ok"] is True
        assert ow.colonize_body(uid, module="obsidian_spire")["ok"] is True
        # Also test search by name
        assert len(ow.search_bodies(name, limit=5)) >= 1


def test_compatibility_aliases_and_runway_22l_eva_proposal() -> None:
    from caustic.gem_solar_cern_engine import SolarSpaceTravelEngine
    from caustic.gem_unified_cosmos import UnifiedCosmosOrchestrator
    from caustic.gem_universe_f35_engine import (
        BlackHoleSimulator,
        PlanetaryLandingSimulator,
        UniverseExplorerEngine,
        WalkableHangoutSimulator,
    )

    land = PlanetaryLandingSimulator()
    assert land.select_body("europa")["body_id"] == "europa"

    solar = SolarSpaceTravelEngine()
    assert solar.select_target("mars")["target_id"] == "mars"

    bh = BlackHoleSimulator()
    assert bh.select("sgr_a")["id"] == "sgr_a"

    uni = UniverseExplorerEngine()
    assert uni.select_landmark("andromeda_m31")["id"] == "andromeda_m31"

    hng = WalkableHangoutSimulator()
    p0 = hng.third_person
    p1 = hng.toggle_perspective()
    assert p1 != p0

    # Runway 22L weight_on_wheels in Earth flight proposes EVA disembark
    orch = UnifiedCosmosOrchestrator()
    orch.evaluate(
        0.016,
        cam_mode=0,
        alt_km=0.0,
        orbit_zoom=1.0,
        aircraft_short="SR-71A",
        hangout_snap={},
        land_snap={},
        stn_snap={},
        mars_snap={},
        solar_snap={},
        bh_snap={},
        uni_snap={},
        spacetime_snap={},
        weight_on_wheels=True,
    )
    prop = orch.snapshot(cam_mode=0)["prompt"]
    assert prop["ready"] is True
    assert prop["target_mode"] == "hangout_walk"
    assert "DISEMBARK" in prop["label"].upper() or "EVA" in prop["label"].upper()


# ============================================================================
# 3. Atomic 0600 Persistence & Corrupt Recovery
# ============================================================================


def test_atomic_0600_persistence_reload_and_corrupt_recovery(tmp_path: Path) -> None:
    cpath = tmp_path / "open_world_colonies.json"
    ow1 = OpenWorldUniverseEngine(colonies_path=cpath, local_callsign="PERSIST-1")
    res = ow1.colonize_body("europa", name="Europa Ice Citadel", module="bio_dome")
    assert res["ok"] is True
    assert cpath.is_file()

    # Verify strict 0600 file permissions
    mode = stat.S_IMODE(os.stat(cpath).st_mode)
    assert mode == 0o600
    original_sha = res["colony"]["sha384"]

    # Full reload preserves colony, modules, tier, and SHA-384 seal
    ow2 = OpenWorldUniverseEngine(colonies_path=cpath, local_callsign="PERSIST-2")
    cols2 = ow2.list_colonies("europa")
    assert len(cols2) == 1
    assert cols2[0]["name"] == "Europa Ice Citadel"
    assert cols2[0]["sha384"] == original_sha
    assert cols2[0]["module_count"] == 1

    # Corrupt JSON recovery: quarantines broken file and boots cleanly
    cpath.write_text("{corrupt-json-payload!!!", encoding="utf-8")
    ow3 = OpenWorldUniverseEngine(colonies_path=cpath, local_callsign="RECOVER-3")
    assert ow3.list_colonies() == []
    quarantined = list(tmp_path.glob("open_world_colonies.json.corrupt.*"))
    assert len(quarantined) == 1

    # New colony writes cleanly with 0600 after recovery
    res_new = ow3.colonize_body("titan", name="Titan Methane Hub", module="fusion_reactor")
    assert res_new["ok"] is True
    assert stat.S_IMODE(os.stat(cpath).st_mode) == 0o600


# ============================================================================
# 4. Token-Gated /api/openworld/*, /play/ Cockpit, HUD, Comms & CLI
# ============================================================================


def test_token_gated_api_openworld_and_play_cockpit(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub, render_multiplayer_browser_html
    from caustic.gem_vtg_phone import VtgPhoneControllerServer

    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "api_colonies.json", local_callsign="WEB-1")
    hub = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "api_worlds", enable_ai_friends=False)
    hub.attach_open_world(ow)

    srv = VtgPhoneControllerServer(
        bind_host="127.0.0.1",
        preferred_port=0,
        multiplayer_hub=hub,
        open_world=ow,
    )
    info = srv.start()
    try:
        port = int(info["port"])
        tok = srv.token
        base = f"http://127.0.0.1:{port}"

        # Fail closed without token or with wrong token on all GET + POST /api/openworld/* endpoints
        for ep in ("status", "bodies", "colonies", "players"):
            code_no, _ = _http_json(f"{base}/api/openworld/{ep}")
            code_bad, _ = _http_json(f"{base}/api/openworld/{ep}?token=WRONG_TOKEN")
            assert code_no == 403
            assert code_bad == 403

        for ep, body in (
            ("visit", {"body": "mars_jezero"}),
            ("eva", {"action": "disembark"}),
            ("colonize", {"body": "mars_jezero", "module": "habitat_dome"}),
            ("meet", {"callsign": "ZOE-0"}),
        ):
            code_no, _ = _http_json(f"{base}/api/openworld/{ep}", method="POST", payload=body)
            code_bad, _ = _http_json(f"{base}/api/openworld/{ep}?token=WRONG_TOKEN", method="POST", payload=body)
            assert code_no == 403
            assert code_bad == 403

        # Valid token workflow across all endpoints
        c, st = _http_json(f"{base}/api/openworld/status?token={tok}")
        assert c == 200 and st["contract"] == VTG16_OPEN_WORLD_CONTRACT

        c, bds = _http_json(f"{base}/api/openworld/bodies?q=Europa&limit=5&token={tok}")
        assert c == 200 and bds["ok"] is True and bds["count"] >= 1

        c, vis = _http_json(f"{base}/api/openworld/visit?token={tok}", method="POST", payload={"body": "europa"})
        assert c == 200 and vis["ok"] is True and vis["body"]["body_id"] == "europa"

        c, eva = _http_json(
            f"{base}/api/openworld/eva?token={tok}",
            method="POST",
            payload={"action": "disembark", "aircraft_id": "sr71"},
        )
        assert c == 200 and eva["ok"] is True and eva["eva"]["on_foot"] is True

        c, col = _http_json(
            f"{base}/api/openworld/colonize?token={tok}",
            method="POST",
            payload={"body": "europa", "name": "Europa Spire", "module": "obsidian_spire"},
        )
        assert c == 200 and col["ok"] is True and col["colony"]["body_id"] == "europa"

        c, cols = _http_json(f"{base}/api/openworld/colonies?token={tok}")
        assert c == 200 and cols["ok"] is True and cols["count"] == 1

        c, pls = _http_json(f"{base}/api/openworld/players?token={tok}")
        assert c == 200 and pls["ok"] is True and pls["count"] >= 1

        c, mt = _http_json(f"{base}/api/openworld/meet?token={tok}", method="POST", payload={"callsign": "ZOE-0"})
        assert c == 200 and mt["ok"] is True and mt["body"]["body_id"] == "trappist_1e"

        # Verify /play/ Obsidian cockpit HTML renders directory, EVA toggle, 10 modules, and Meet/Visit controls
        html = render_multiplayer_browser_html(tok)
        assert "/api/openworld/bodies" in html
        assert "/api/openworld/visit" in html
        assert "/api/openworld/eva" in html
        assert "/api/openworld/colonize" in html
        assert "/api/openworld/meet" in html
        assert "btnEvaToggle" in html
        assert "searchCatalog" in html
        assert "meetPilot" in html
        for mod_kind in COLONY_MODULE_KINDS:
            assert mod_kind in html
    finally:
        srv.stop()


def test_cairo_hud_open_world_card_eva_and_flight_modes(tmp_path: Path) -> None:
    import cairo
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud

    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "hud_colonies.json")
    ow.visit_body("trappist_1e")
    ow.disembark(aircraft_id="sr71")
    ow.colonize_body("trappist_1e", name="TRAPPIST Prime", module="habitat_dome")
    ow_info_eva = ow.build_hud_payload()

    # 1. EVA mode (cam_mode == 13)
    surf_eva = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 900)
    cr_eva = cairo.Context(surf_eva)
    draw_f35_hmds_hud(
        cr_eva,
        1440,
        900,
        cam_mode=13,
        state={"pitch": 0.0, "roll": 0.0, "yaw": 0.0, "pos_y": 0.0, "agl_km": 0.0, "mach": 0.0, "speed_km_s": 0.0},
        gpu_info={"draw_w": 1440, "draw_h": 900, "fps": 60.0, "frame_ms": 11.2},
        hangout_info={
            "site_name": "TRAPPIST-1 e",
            "x": 0.0,
            "y": 0.0,
            "z": -14.5,
            "emote": "idle",
            "interact_prompt": "[E] Board SR-71A  ·  WASD Walk  ·  Space Jump",
        },
        hangout_tags=[{"label": "ZOE-0", "sublabel": "EVA", "sx": 720.0, "sy": 420.0, "speaking": False}],
        fleet_info={"id": "sr71", "short_name": "SR-71A", "name": "Lockheed SR-71A Blackbird"},
        open_world_info=ow_info_eva,
    )
    assert any(b != 0 for b in bytes(surf_eva.get_data()))

    # 2. Flight mode (cam_mode == 0)
    ow.board()
    ow_info_fly = ow.build_hud_payload()
    surf_fly = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1440, 900)
    cr_fly = cairo.Context(surf_fly)
    draw_f35_hmds_hud(
        cr_fly,
        1440,
        900,
        cam_mode=0,
        state={
            "pitch": 0.04,
            "roll": 0.0,
            "yaw": 4.12,
            "pos_y": 10.2,
            "agl_km": 10.2,
            "mach": 1.45,
            "speed_km_s": 0.44,
            "g_load": 1.0,
            "vsi_fpm": 100.0,
            "a_tau": 1,
            "phi4": 0.94,
        },
        gpu_info={"draw_w": 1440, "draw_h": 900, "fps": 60.0, "frame_ms": 11.5},
        fleet_info={"id": "f35x", "short_name": "F-35X", "name": "F-35X Void Lightning"},
        open_world_info=ow_info_fly,
    )
    assert any(b != 0 for b in bytes(surf_fly.get_data()))


def test_comms_openworld_slash_commands_and_walk_compat() -> None:
    from caustic.gem_vtg_comms import parse_comms_slash_command

    assert parse_comms_slash_command("/meet ZOE-0") == {"action": "openworld_meet", "callsign": "ZOE-0"}
    assert parse_comms_slash_command("/goto TRAPPIST-1 e") == {"action": "openworld_goto", "target": "TRAPPIST-1 e"}
    assert parse_comms_slash_command("/colonize Ares Prime") == {"action": "openworld_colonize", "name": "Ares Prime"}
    assert parse_comms_slash_command("/exit") == {"action": "openworld_exit"}
    assert parse_comms_slash_command("/board") == {"action": "openworld_board"}
    assert parse_comms_slash_command("/colonies") == {"action": "openworld_colonies"}
    assert parse_comms_slash_command("/players") == {"action": "openworld_players"}

    # Backward compatibility for /walk
    walk_cmd = parse_comms_slash_command("/walk mars")
    assert walk_cmd == {"action": "mode", "mode": "hangout_walk", "site": "mars"}


def test_cli_openworld_subcommands_isolated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from caustic import cli

    isolated_colonies = tmp_path / "cli_colonies.json"
    monkeypatch.setattr("caustic.gem_open_world_universe.OPEN_WORLD_COLONIES_PATH", isolated_colonies)

    # 1. status --json
    assert cli.main(["openworld", "status", "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    assert st["contract"] == VTG16_OPEN_WORLD_CONTRACT
    assert st["named_count"] >= 20

    # 2. galaxies --query Mars --json
    assert cli.main(["openworld", "galaxies", "--query", "Mars", "--limit", "5", "--json"]) == 0
    gal = json.loads(capsys.readouterr().out)
    assert gal["ok"] is True and gal["count"] >= 1

    # 3. visit --body europa --json
    assert cli.main(["openworld", "visit", "--body", "europa", "--json"]) == 0
    vis = json.loads(capsys.readouterr().out)
    assert vis["ok"] is True and vis["body"]["body_id"] == "europa"

    # 4. colonize --body europa --name "Europa Test Base" --module starport_pad --json
    assert cli.main([
        "openworld", "colonize",
        "--body", "europa",
        "--name", "Europa Test Base",
        "--module", "starport_pad",
        "--json",
    ]) == 0
    col = json.loads(capsys.readouterr().out)
    assert col["ok"] is True and col["colony"]["body_id"] == "europa"
    assert isolated_colonies.is_file()

    # 5. colonies --json
    assert cli.main(["openworld", "colonies", "--json"]) == 0
    cols = json.loads(capsys.readouterr().out)
    assert cols["ok"] is True and cols["count"] == 1

    # 6. meet --callsign ZOE-0 --json
    assert cli.main(["openworld", "meet", "--callsign", "ZOE-0", "--json"]) == 0
    mt = json.loads(capsys.readouterr().out)
    assert mt["ok"] is True and mt["body"]["body_id"] == "trappist_1e"

    # 7. proofs --json
    assert cli.main(["openworld", "proofs", "--json"]) == 0
    prf = json.loads(capsys.readouterr().out)
    assert prf["all_proved"] is True and prf["proved_count"] == 6

    # 8. Real subprocess invocation of `gem-dashboard openworld` under isolated HOME
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "subproc_home")
    repo_root = Path(__file__).resolve().parent.parent
    env["PYTHONPATH"] = str(repo_root / "src")
    proc = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "openworld", "status", "--json"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    sub_st = json.loads(proc.stdout)
    assert sub_st["contract"] == VTG16_OPEN_WORLD_CONTRACT


# ============================================================================
# 5. Formal Proofs (74/74 PROVED) & Baseline Invariants
# ============================================================================


def test_sympy_open_world_proofs_74_of_74_and_baseline_invariants() -> None:
    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs
    from caustic.gem_vtg_shaders import SHADER_CORPUS_NAMES

    # 1. Modular M69-M74 open-world proofs
    ow_rep = verify_sympy_open_world_proofs()
    assert ow_rep["contract"] == VTG16_OPEN_WORLD_MATH_CONTRACT
    assert ow_rep["all_proved"] is True
    assert ow_rep["proved_count"] == 6 and ow_rep["total_count"] == 6
    for thm in (
        "M69_floating_origin_interstellar_translation_invariance",
        "M70_colony_life_support_carrying_capacity_monotonicity",
        "M71_local_gravity_eva_ballistics_and_escape_ratio",
        "M72_interstellar_colony_relay_connectivity_and_availability",
        "M73_jet_to_eva_kinematic_continuity_and_zero_impulse",
        "M74_multi_star_crdt_colony_semilattice_and_sha384_binding",
    ):
        assert ow_rep["proofs"][thm]["proved"] is True
    assert len(ow_rep["sha384"]) == 96

    # 2. Full unified SymPy proof suite (M1-M74 + layered graphics M75-M80 + Cosmos living universe M81-M84)
    full = verify_sympy_frontier_math_proofs()
    assert full["all_proved"] is True
    assert full["proved_count"] >= 74 and full["proved_count"] == full["total_count"]
    assert full["v16_contract"] == VTG16_OPEN_WORLD_MATH_CONTRACT
    assert len(full["sha384"]) == 96
    assert full["advisory_only"] is True
    assert full["clinical_action_authorized"] is False
    assert full["cure_claim"] is False
    assert full["wet_lab_validation_required"] is True
    assert full["sentience_claimed"] is False
    assert full["zoe_clone_claimed"] is False
    assert full["l5_agi_qualified"] is False
    assert full["unclassified_public_sources_only"] is True
    assert full["simulation_only"] is True

    # 3. Baseline invariants: SHADER_CORPUS_NAMES == 10, gem_flight_sim.py < 9500 lines, zero U+2014 em dashes
    assert len(SHADER_CORPUS_NAMES) == 10
    repo_root = Path(__file__).resolve().parent.parent
    flight_sim_path = repo_root / "src" / "caustic" / "gem_flight_sim.py"
    line_count = len(flight_sim_path.read_text(encoding="utf-8").splitlines())
    assert line_count < 9500, f"gem_flight_sim.py line count {line_count} exceeded 9500"

    this_test_text = Path(__file__).read_text(encoding="utf-8")
    assert "\u2014" not in this_test_text


# ============================================================================
# 6. Gate 2 Permanent Regression Tests
# ============================================================================


def _raw_http_post(url: str, raw_bytes: bytes) -> tuple[int, dict]:
    req = urllib.request.Request(
        url,
        data=raw_bytes,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"raw": raw}
        return int(exc.code), body


def test_crdt_concurrent_claim_sec_and_sha384_equality(tmp_path: Path) -> None:
    from caustic.gem_skymesh import SkyMeshNode

    ow_a = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "sec_a.json",
        local_peer_id="peer_a",
        local_callsign="ALPHA-1",
    )
    ow_b = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "sec_b.json",
        local_peer_id="peer_b",
        local_callsign="BRAVO-2",
    )
    ow_ab = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "sec_ab.json",
        local_peer_id="peer_ab",
        local_callsign="OBS-AB",
    )
    ow_ba = OpenWorldUniverseEngine(
        colonies_path=tmp_path / "sec_ba.json",
        local_peer_id="peer_ba",
        local_callsign="OBS-BA",
    )

    # Concurrent claim on europa with different colony names & 3/4-decimal coordinates
    res_a1 = ow_a.colonize_body(
        "europa",
        name="Europa Alpha Citadel",
        module="habitat_dome",
        x=1.234,
        z=-2.345,
        yaw=0.1234,
        scale=1.125,
        module_id="mod_alpha_01",
        builder="ALPHA-1",
    )
    time.sleep(0.004)
    res_b1 = ow_b.colonize_body(
        "europa",
        name="Europa Bravo Bastion",
        module="fusion_reactor",
        x=-3.456,
        z=4.567,
        yaw=1.2345,
        scale=1.375,
        module_id="mod_bravo_01",
        builder="BRAVO-2",
    )
    time.sleep(0.004)
    res_a2 = ow_a.colonize_body(
        "europa",
        module="starport_pad",
        x=5.678,
        z=-6.789,
        yaw=-0.4321,
        scale=1.25,
        module_id="mod_alpha_02",
        builder="ALPHA-1",
    )
    assert res_a1["ok"] and res_b1["ok"] and res_a2["ok"]

    col_a_snap = ow_a.list_colonies("europa")[0]
    col_b_snap = ow_b.list_colonies("europa")[0]

    # Order 1: A -> AB, then B -> AB over real UDP SkyMeshNode
    node_a = SkyMeshNode(
        open_world=ow_a, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="ALPHA-1", enable_multicast=False, ephemeral_identity=True,
    )
    node_b = SkyMeshNode(
        open_world=ow_b, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="BRAVO-2", enable_multicast=False, ephemeral_identity=True,
    )
    node_ab = SkyMeshNode(
        open_world=ow_ab, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="OBS-AB", enable_multicast=False, ephemeral_identity=True,
    )
    node_ba = SkyMeshNode(
        open_world=ow_ba, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="OBS-BA", enable_multicast=False, ephemeral_identity=True,
    )
    nodes = [node_a, node_b, node_ab, node_ba]
    try:
        for n in nodes:
            n.start()

        # AB receives A first, then B
        node_a.connect_peer("127.0.0.1", node_ab.bound_port)
        _pump_nodes([node_a, node_ab], rounds=10)
        assert node_a.send_colony_sync(col_a_snap) >= 1
        _pump_nodes([node_a, node_ab], rounds=16)

        node_b.connect_peer("127.0.0.1", node_ab.bound_port)
        _pump_nodes([node_b, node_ab], rounds=10)
        assert node_b.send_colony_sync(col_b_snap) >= 1
        _pump_nodes([node_b, node_ab], rounds=16)

        # BA receives B first, then A
        node_b.connect_peer("127.0.0.1", node_ba.bound_port)
        _pump_nodes([node_b, node_ba], rounds=10)
        assert node_b.send_colony_sync(col_b_snap) >= 1
        _pump_nodes([node_b, node_ba], rounds=16)

        node_a.connect_peer("127.0.0.1", node_ba.bound_port)
        _pump_nodes([node_a, node_ba], rounds=10)
        assert node_a.send_colony_sync(col_a_snap) >= 1
        _pump_nodes([node_a, node_ba], rounds=16)

        c_ab = ow_ab.list_colonies("europa")[0]
        c_ba = ow_ba.list_colonies("europa")[0]
        assert c_ab["founder"] == c_ba["founder"]
        assert c_ab["claimed_at"] == c_ba["claimed_at"]
        assert c_ab["name"] == c_ba["name"] == "Europa Bravo Bastion"
        assert c_ab["tier"] == c_ba["tier"]
        assert c_ab["life_support"] == c_ba["life_support"]
        assert c_ab["modules"] == c_ba["modules"]
        assert c_ab["modules"]["mod_alpha_01"]["x"] == 1.234
        assert c_ab["modules"]["mod_alpha_01"]["z"] == -2.345
        assert c_ab["modules"]["mod_alpha_01"]["yaw"] == 0.1234
        assert c_ab["sha384"] == c_ba["sha384"]
        assert len(c_ab["sha384"]) == 96
    finally:
        for n in nodes:
            n.stop()

    # Direct merge_colony_sync(col.to_dict()) where modules is a dict must preserve all modules
    ow_direct = OpenWorldUniverseEngine(colonies_path=tmp_path / "sec_direct.json")
    assert isinstance(col_a_snap["modules"], dict)
    mres = ow_direct.merge_colony_sync(col_a_snap)
    assert mres["ok"] is True
    assert mres["module_count"] == 2
    c_dir = ow_direct.list_colonies("europa")[0]
    assert set(c_dir["modules"].keys()) == {"mod_alpha_01", "mod_alpha_02"}
    assert c_dir["sha384"] == col_a_snap["sha384"]


def test_openworld_http_strict_validation_and_skymesh_broadcasts(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub
    from caustic.gem_skymesh import SkyMeshNode
    from caustic.gem_vtg_phone import VtgPhoneControllerServer

    ow_srv = OpenWorldUniverseEngine(colonies_path=tmp_path / "http_srv.json", local_callsign="HTTP-SRV")
    ow_peer = OpenWorldUniverseEngine(colonies_path=tmp_path / "http_peer.json", local_callsign="HTTP-PEER")
    hub_srv = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "http_worlds", enable_ai_friends=False)
    hub_srv.attach_open_world(ow_srv)

    node_srv = SkyMeshNode(
        mp_hub=hub_srv, open_world=ow_srv, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="HTTP-SRV", aircraft_id="sr71", enable_multicast=False, ephemeral_identity=True,
    )
    node_peer = SkyMeshNode(
        open_world=ow_peer, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="HTTP-PEER", aircraft_id="f35x", enable_multicast=False, ephemeral_identity=True,
    )
    srv = VtgPhoneControllerServer(
        bind_host="127.0.0.1",
        preferred_port=0,
        multiplayer_hub=hub_srv,
        skymesh_node=node_srv,
        open_world=ow_srv,
    )
    try:
        node_srv.start()
        node_peer.start()
        node_peer.connect_peer("127.0.0.1", node_srv.bound_port)
        _pump_nodes([node_srv, node_peer], rounds=12)

        info = srv.start()
        base = f"http://127.0.0.1:{int(info['port'])}"
        tok = srv.token

        # 1. Malformed JSON, non-dict JSON, NaN/Infinity, and non-numeric floats -> 400 Bad Request, zero mutation
        bad_eva_payloads = [
            b"{bad-json",
            b"[1, 2, 3]",
            b'{"action":"move","x":NaN,"y":0.0,"z":0.0,"yaw":0.0}',
            b'{"action":"move","x":Infinity,"y":0.0,"z":0.0,"yaw":0.0}',
            b'{"action":"move","x":"not-a-float","y":0.0,"z":0.0,"yaw":0.0}',
        ]
        for raw_b in bad_eva_payloads:
            code, resp = _raw_http_post(f"{base}/api/openworld/eva?token={tok}", raw_b)
            assert code == 400, f"Expected 400 for {raw_b!r}, got {code}: {resp}"
            assert resp.get("ok") is False

        bad_col_payloads = [
            b"{not json",
            b'["array"]',
            b'{"body":"mars_jezero","x":NaN}',
            b'{"body":"mars_jezero","z":Infinity}',
            b'{"body":"mars_jezero","x":"invalid"}',
        ]
        for raw_b in bad_col_payloads:
            code, resp = _raw_http_post(f"{base}/api/openworld/colonize?token={tok}", raw_b)
            assert code == 400, f"Expected 400 for {raw_b!r}, got {code}: {resp}"
            assert resp.get("ok") is False

        assert ow_srv.list_colonies() == []
        assert ow_srv.eva_pose.on_foot is False

        # 2. Valid POST /api/openworld/eva & /api/openworld/colonize broadcast over attached SkyMeshNode
        c_eva, r_eva = _http_json(
            f"{base}/api/openworld/eva?token={tok}",
            method="POST",
            payload={"action": "disembark", "aircraft_id": "sr71"},
        )
        assert c_eva == 200 and r_eva["ok"] is True

        c_col, r_col = _http_json(
            f"{base}/api/openworld/colonize?token={tok}",
            method="POST",
            payload={"body": "mars_jezero", "name": "HTTP Sync Base", "module": "obsidian_spire", "x": 4.25, "z": -3.75},
        )
        assert c_col == 200 and r_col["ok"] is True

        _pump_nodes([node_srv, node_peer], rounds=16)

        peer_players = [p for p in ow_peer.list_players() if p["callsign"] == "HTTP-SRV"]
        assert len(peer_players) == 1 and peer_players[0]["on_foot"] is True
        peer_cols = ow_peer.list_colonies("mars_jezero")
        assert len(peer_cols) == 1 and peer_cols[0]["name"] == "HTTP Sync Base"
    finally:
        srv.stop()
        node_srv.stop()
        node_peer.stop()


def test_cli_openworld_scale_named_filter_and_invalid_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from caustic import cli

    monkeypatch.setattr("caustic.gem_open_world_universe.OPEN_WORLD_COLONIES_PATH", tmp_path / "scale_colonies.json")

    rc_ok = cli.main(["openworld", "galaxies", "--scale", "solar", "--limit", "10", "--json"])
    assert rc_ok == 0
    out_ok = json.loads(capsys.readouterr().out)
    assert out_ok["ok"] is True and out_ok["count"] >= 1
    assert all(int(b["scale_id"]) == 1 for b in out_ok["bodies"])

    rc_bad = cli.main(["openworld", "galaxies", "--scale", "bogus_invalid", "--json"])
    assert rc_bad != 0
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["ok"] is False


def test_eva_proximity_e_meet_pilot_mode_switch_and_mp_hub_peers_dict(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub

    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "eva_prox_colonies.json", local_callsign="PROX-1")
    hub = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "eva_prox_worlds", enable_ai_friends=False)

    class _DummySim:
        def __init__(self) -> None:
            self._cam_mode = 13
            self._hangout_snap = {"pos": [10.0, 0.0, -3.0], "ship_pos": [-13.5, 0.0, -3.0]}
            self._hangout_sim = type("HS", (), {"x": 10.0, "y": 0.0, "z": -3.0, "yaw": 0.0, "pitch": 0.0, "emote": "idle", "grounded": True, "snapshot": lambda self: {"pos": [self.x, self.y, self.z]}})()
            self._fleet_dir = type("FD", (), {"aircraft_id": "sr71"})()
            self._mp_hub = hub
            self._skymesh = None
            self._phone_srv = None
            self._land_sim = None
            self._unified = None
            self.modes_set: list[str] = []

        def set_mode(self, mode: str) -> None:
            self.modes_set.append(mode)
            if mode == "hangout_walk":
                self._cam_mode = 13
            elif mode == "cockpit":
                self._cam_mode = 0
            elif mode == "planetary_landing":
                self._cam_mode = 10
            elif mode == "solar_flight":
                self._cam_mode = 9

    sim = _DummySim()
    ow.attach_flight_sim(sim)
    ow.disembark(body_id="earth_kedw", aircraft_id="sr71")

    # 1. >= 15.0m from parked jet -> toggle_eva_at_current_location returns False (preserves kiosk/lounge [E])
    assert ow.toggle_eva_at_current_location(sim) is False
    assert sim._cam_mode == 13
    assert ow.eva_pose.on_foot is True

    # 2. < 15.0m from parked jet -> returns True, boards aircraft, and leaves cam_mode 13
    sim._hangout_snap = {"pos": [-10.0, 0.0, -3.0], "ship_pos": [-13.5, 0.0, -3.0]}
    assert ow.toggle_eva_at_current_location(sim) is True
    assert ow.eva_pose.on_foot is False
    assert sim._cam_mode != 13

    # 3. Return to cam_mode == 13 and meet an in-flight pilot (LUMEN-9, on_foot=False) -> switches out of cam_mode 13
    sim._cam_mode = 13
    ow.disembark(body_id="earth_kedw", aircraft_id="sr71")
    meet_res = ow.meet_pilot("LUMEN-9")
    assert meet_res["ok"] is True
    assert meet_res["target"]["on_foot"] is False
    assert sim._cam_mode != 13
    assert sim.modes_set[-1] in ("cockpit", "solar_flight")

    # 4. mp_hub.join_peer syncs cleanly into ow.list_players() via peers_dict() in step_frame
    joined = hub.join_peer({"peer_id": "web_wing_77", "callsign": "WING-77", "aircraft_id": "f35x", "on_foot": False})
    assert joined["ok"] is True
    assert "web_wing_77" in hub.peers_dict()
    ow.step_frame(sim, 0.016)
    assert any(p["peer_id"] == "web_wing_77" and p["callsign"] == "WING-77" for p in ow.list_players())

