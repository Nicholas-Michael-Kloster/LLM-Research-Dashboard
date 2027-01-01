"""GEM-N SkyMesh (VTG v15.0) Live Multi-Node UDP Swarm, Security & SymPy Tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import stat
import time
import urllib.error
import urllib.request

import pytest

from caustic.gem_skymesh import (
    KademliaRoutingTable,
    ReplayWindow,
    SKYMESH_MAX_PACKET_BYTES,
    SkyMeshIdentity,
    SkyMeshNode,
    SpatialSectorRouter,
    VTG15_SKYMESH_CONTRACT,
    WorldChunkSwarm,
    compute_merkle_root,
    compute_mesh_strength_metrics,
    parse_skymesh_invite,
    verify_sympy_skymesh_proofs,
    xor_distance,
)


def _pump_nodes(nodes: list[SkyMeshNode], rounds: int = 18, dt: float = 0.015) -> None:
    for _ in range(rounds):
        for n in nodes:
            n.poll(max_packets=64)
        time.sleep(dt)


def test_sympy_skymesh_proofs_m63_m68_and_unified_68() -> None:
    rep = verify_sympy_skymesh_proofs()
    assert rep["contract"] == VTG15_SKYMESH_CONTRACT
    assert rep["all_proved"] is True
    assert rep["proved_count"] == 6 and rep["total_count"] == 6
    for k in (
        "M63_skymesh_self_strengthening_availability",
        "M64_skymesh_kademlia_and_epidemic_log_scaling",
        "M65_skymesh_swarm_throughput_vs_central_bottleneck",
        "M66_skymesh_spatial_sector_o1_bandwidth",
        "M67_skymesh_optin_relay_invariance_and_token_bucket",
        "M68_skymesh_crdt_semilattice_and_merkle_antientropy",
    ):
        assert rep["proofs"][k]["proved"] is True
    assert rep["advisory_only"] is True
    assert rep["clinical_action_authorized"] is False
    assert rep["sentience_claimed"] is False
    assert rep["unclassified_public_sources_only"] is True
    assert rep["simulation_only"] is True
    assert len(rep["sha384"]) == 96

    from caustic.gem_aerospace_math import verify_sympy_frontier_math_proofs

    full = verify_sympy_frontier_math_proofs()
    assert full["all_proved"] is True
    assert full["proved_count"] == full["total_count"]
    assert full["proved_count"] >= 68
    assert full["v15_contract"] == VTG15_SKYMESH_CONTRACT


def test_ed25519_identity_0600_persistence_and_signature_verification(tmp_path: Path) -> None:
    id_file = tmp_path / "skymesh_identity.json"
    ident = SkyMeshIdentity(identity_path=id_file, callsign="VIPER-1")
    assert id_file.exists()
    mode = stat.S_IMODE(os.stat(id_file).st_mode)
    assert mode == 0o600
    assert len(ident.node_id) == 64

    ident2 = SkyMeshIdentity(identity_path=id_file, callsign="VIPER-1")
    assert ident2.node_id == ident.node_id
    assert ident2.pub_bytes == ident.pub_bytes

    env = ident.sign_envelope("PING", {"cs": "VIPER-1", "t0": 1.25})
    ok, reason = SkyMeshIdentity.verify_envelope(env)
    assert ok is True and reason == "ok"

    # Tampered payload rejected
    tampered = dict(env)
    tampered["b"] = {"cs": "SPOOF", "t0": 1.25}
    ok_t, _ = SkyMeshIdentity.verify_envelope(tampered)
    assert ok_t is False

    # Spoofed sender_id mismatched against pubkey rejected
    spoof = dict(env)
    spoof["sid"] = "f" * 64
    ok_s, r_s = SkyMeshIdentity.verify_envelope(spoof)
    assert ok_s is False and r_s == "node_id_pubkey_mismatch"


def test_kademlia_xor_metric_lru_subnet_eclipse_cap_and_replay_window() -> None:
    a = SkyMeshIdentity(ephemeral=True).node_id
    b = SkyMeshIdentity(ephemeral=True).node_id
    assert xor_distance(a, a) == 0
    assert xor_distance(a, b) == xor_distance(b, a) > 0

    dht = KademliaRoutingTable(a, k=6, subnet_cap=2)
    # Create 4 peers guaranteed to fall in the same highest bucket (flip MSB of a)
    msb_bit = 1 << 255
    same_bucket_ids = [f"{(int(a, 16) ^ msb_bit ^ i):064x}" for i in range(1, 5)]
    r1 = dht.upsert(same_bucket_ids[0], "198.51.100.11", 47895, now=10.0)
    r2 = dht.upsert(same_bucket_ids[1], "198.51.100.22", 47895, now=10.5)
    r3 = dht.upsert(same_bucket_ids[2], "198.51.100.33", 47895, now=11.0)
    r4 = dht.upsert(same_bucket_ids[3], "203.0.113.44", 47895, now=11.5)
    assert r1["accepted"] is True
    assert r2["accepted"] is True
    assert r3["accepted"] is False and r3["reason"] == "subnet_diversity_cap"
    assert r4["accepted"] is True

    # Phi-Accrual suspicion rises strictly as peer stays silent
    phi_fresh = dht.phi_suspicion(same_bucket_ids[0], now=11.0)
    phi_stale = dht.phi_suspicion(same_bucket_ids[0], now=60.0)
    assert phi_stale > phi_fresh

    # 64-packet sliding anti-replay window
    rw = ReplayWindow(64)
    assert rw.check_and_record("p1", 100, 1) is True
    assert rw.check_and_record("p1", 100, 1) is False  # exact duplicate
    assert rw.check_and_record("p1", 100, 5) is True
    assert rw.check_and_record("p1", 100, 3) is True   # out-of-order within window
    assert rw.check_and_record("p1", 100, 3) is False  # duplicate out-of-order
    assert rw.check_and_record("p1", 100, 80) is True
    assert rw.check_and_record("p1", 100, 2) is False  # outside 64-pkt window
    assert rw.check_and_record("p1", 99, 999) is False  # old epoch


def test_spatial_sector_sharding_o1_cap_and_hysteresis() -> None:
    router = SpatialSectorRouter(cell_m=256.0, hysteresis=0.15, max_peers=16)
    s0 = router.update_position("starlight_sanctuary", 250.0, 10.0)
    assert s0.endswith(".0.0")
    # Crossing 256m by only 10m (< 15% of 256m = 38.4m) stays in cell (0,0) (zero thrash!)
    s1 = router.update_position("starlight_sanctuary", 266.0, 10.0)
    assert s1 == s0
    # Crossing beyond 256 + 38.4 = 294.4m cleanly advances to cell (1,0)
    s2 = router.update_position("starlight_sanctuary", 300.0, 10.0)
    assert s2.endswith(".1.0")

    # 60 peers inside subscribed sectors -> strictly bounded to <= 16 (O(1) bandwidth M66)
    peers = [
        {"node_id": f"{i:064x}", "host": "127.0.0.1", "port": 50000 + i, "rtt_ms": 10.0 + (i % 9), "sector": s2}
        for i in range(60)
    ]
    selected = router.select_active_neighbors(peers)
    assert len(selected) == 16


def test_live_3_node_udp_swarm_discovery_gossip_and_hub_injection(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub

    hub_a = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "worlds_a", enable_ai_friends=False)
    node_a = SkyMeshNode(
        mp_hub=hub_a, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="ALPHA-1", aircraft_id="sr71", enable_multicast=False,
        ephemeral_identity=True, worlds_dir=tmp_path / "worlds_a",
    )
    node_b = SkyMeshNode(
        mode="lan", bind_host="127.0.0.1", port=0,
        callsign="BRAVO-2", aircraft_id="f35x", enable_multicast=False,
        ephemeral_identity=True, worlds_dir=tmp_path / "worlds_b",
    )
    node_c = SkyMeshNode(
        mode="lan", bind_host="127.0.0.1", port=0,
        callsign="CHARLIE-3", aircraft_id="mig41", enable_multicast=False,
        ephemeral_identity=True, worlds_dir=tmp_path / "worlds_c",
    )
    nodes = [node_a, node_b, node_c]
    try:
        for n in nodes:
            n.start()
            assert n.bound_port > 0

        # Chain bootstrap: B -> A, C -> B; Kademlia FIND_NODE/NODES introduces C <-> A!
        node_b.connect_peer("127.0.0.1", node_a.bound_port)
        _pump_nodes(nodes, rounds=12)
        node_c.connect_peer("127.0.0.1", node_b.bound_port)
        _pump_nodes(nodes, rounds=20)

        assert node_a.dht.peer_count() == 2
        assert node_b.dht.peer_count() == 2
        assert node_c.dht.peer_count() == 2
        assert node_a.dht.get_peer(node_c.node_id) is not None

        # Node C broadcasts live flight pose over UDP -> injected into Node A's SharedCosmosMultiplayerHub!
        sent = node_c.broadcast_pose(
            x=4.5, y=2.1, z=-11.2, vx=1.2, vy=0.1, vz=-0.4,
            yaw=-0.15, pitch=0.12, roll=0.25, throttle=0.88,
            world_id="starlight_sanctuary", aircraft_id="mig41",
        )
        assert sent >= 2
        _pump_nodes(nodes, rounds=10)

        snap_a = hub_a.step(0.05)
        assert snap_a["human_count"] >= 1
        assert any(p["callsign"] == "CHARLIE-3" and p["aircraft_id"] == "mig41" for p in snap_a["peers"])
        assert snap_a["skymesh"]["peer_count"] == 3
        assert snap_a["skymesh"]["tier"] == "SQUADRON MESH"
        gpu_insts = hub_a.build_gpu_peer_instances()
        assert any(g["callsign"] == "CHARLIE-3" for g in gpu_insts)

        # CRDT build gossip from Node B -> Node A hub
        before_builds = len(hub_a.snapshot()["builds"])
        node_b.send_crdt_build({
            "build_id": "skymesh_beacon_01",
            "kind": "beacon_pillar",
            "x": 7.2, "y": 0.0, "z": 5.4,
            "scale": 1.4, "color_idx": 2, "builder": "BRAVO-2",
        })
        _pump_nodes(nodes, rounds=10)
        assert any(b["build_id"] == "skymesh_beacon_01" for b in hub_a.snapshot()["builds"])
        assert len(hub_a.snapshot()["builds"]) >= before_builds
    finally:
        for n in nodes:
            n.stop()


def test_live_udp_world_chunk_swarming_merkle_and_tamper_rejection(tmp_path: Path) -> None:
    # Build a rich custom world (> 4 KB so it splits into >= 5 verified 1024 B Merkle chunks!)
    big_world = {
        "id": "skymesh_citadel",
        "name": "SkyMesh Obsidian Citadel",
        "creator": "Zoe & Valkyrie Wing",
        "tagline": "Decentralized SHA-384 Merkle swarmed floating orbital observatory.",
        "studio_preset": "nuclide_obsidian",
        "hangout_site": "trappist_1e_promenade",
        "time_preset": "golden",
        "props": [
            {
                "kind": "obsidian_spire" if i % 2 == 0 else "quantum_crystal",
                "x": round(-14.0 + i * 0.7, 2),
                "y": 0.0,
                "z": round(4.0 + (i % 7) * 1.6, 2),
                "scale": 1.15,
                "color_idx": i % 3,
                "builder": f"VALK-{i:02d}",
                "note": f"structural_anchor_sector_{i:03d}_verified_obsidian",
            }
            for i in range(42)
        ],
    }

    seeder = SkyMeshNode(
        mode="lan", bind_host="127.0.0.1", port=0, callsign="SEED-A",
        enable_multicast=False, ephemeral_identity=True, worlds_dir=tmp_path / "seed_w",
    )
    leecher = SkyMeshNode(
        mode="lan", bind_host="127.0.0.1", port=0, callsign="FETCH-B",
        enable_multicast=False, ephemeral_identity=True, worlds_dir=tmp_path / "fetch_w",
    )
    try:
        seeder.start()
        leecher.start()
        leecher.connect_peer("127.0.0.1", seeder.bound_port)
        _pump_nodes([seeder, leecher], rounds=10)

        pub = seeder.publish_and_announce_world(big_world)
        man = pub["manifest"]
        cid = man["content_id"]
        assert man["chunk_count"] >= 5
        assert man["merkle_root"] == compute_merkle_root(man["chunk_hashes"])

        # Leecher pulls manifest and every 1024 B SHA-384 chunk over real UDP!
        _pump_nodes([seeder, leecher], rounds=8)
        leecher.request_world(cid)
        _pump_nodes([seeder, leecher], rounds=30)

        assert leecher.swarm.is_complete(cid) is True
        assert leecher.swarm.chunks_verified >= man["chunk_count"]
        persisted = tmp_path / "fetch_w" / "skymesh_citadel.json"
        assert persisted.exists()
        assert stat.S_IMODE(os.stat(persisted).st_mode) == 0o600
        loaded = json.loads(persisted.read_text(encoding="utf-8"))
        assert loaded["name"] == "SkyMesh Obsidian Citadel"
        assert len(loaded["props"]) == 42

        # Zero-pollution test: 1-byte tampered chunk is rejected immediately
        good_chunk = seeder.swarm.get_chunk(cid, 0)
        assert good_chunk is not None
        bad_chunk = bytes([good_chunk[0] ^ 0xFF]) + good_chunk[1:]
        ok_bad, reason = leecher.swarm.verify_and_store_chunk(cid, 0, bad_chunk)
        assert ok_bad is False and reason == "sha384_chunk_mismatch"
        assert leecher.swarm.tamper_rejected >= 1

        # HLC +-5000 ms clock-drift rejection
        now_ms = int(time.time() * 1000)
        assert leecher.swarm.validate_hlc_timestamp(now_ms + 1200, now_ms=now_ms) is True
        assert leecher.swarm.validate_hlc_timestamp(now_ms + 60000, now_ms=now_ms) is False
        assert leecher.swarm.hlc_drift_rejected >= 1
    finally:
        seeder.stop()
        leecher.stop()


def test_live_udp_nat_hole_punch_and_opt_in_signed_relay(tmp_path: Path) -> None:
    hub_c = None
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub

    hub_c = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "wc", enable_ai_friends=False)
    node_a = SkyMeshNode(mode="global", bind_host="127.0.0.1", port=0, callsign="NAT-A", enable_multicast=False, ephemeral_identity=True)
    relay_b = SkyMeshNode(mode="global", bind_host="127.0.0.1", port=0, callsign="RELAY-B", relay_opt_in=True, enable_multicast=False, ephemeral_identity=True)
    node_c = SkyMeshNode(mp_hub=hub_c, mode="global", bind_host="127.0.0.1", port=0, callsign="NAT-C", enable_multicast=False, ephemeral_identity=True)
    nodes = [node_a, relay_b, node_c]
    try:
        for n in nodes:
            n.start()
        # Only connect A <-> B and C <-> B first (simulating NATed peers meeting at relay B)
        node_a.connect_peer("127.0.0.1", relay_b.bound_port)
        node_c.connect_peer("127.0.0.1", relay_b.bound_port)
        _pump_nodes(nodes, rounds=14)

        # 1. Opt-in signed relay forwarding A -> B -> C
        ok_rel = node_a.send_via_relay(
            relay_b.node_id,
            node_c.node_id,
            "GOSSIP_POSE",
            {"mid": "relpose01", "ttl": 1, "cs": "NAT-A", "ac": "sr71", "wid": "starlight_sanctuary", "x": 3.0, "y": 1.5, "z": -9.0},
        )
        assert ok_rel is True
        _pump_nodes(nodes, rounds=12)
        assert relay_b.relayed_packets >= 1
        assert any(p["callsign"] == "NAT-A" for p in hub_c.snapshot()["peers"])

        # 2. Coordinated UDP hole-punching A <-> C via introducer B
        assert node_a.request_hole_punch(relay_b.node_id, node_c.node_id) is True
        _pump_nodes(nodes, rounds=16)
        assert (node_a.hole_punches_ok + node_c.hole_punches_ok) >= 1
        # Peer-assisted STUN reflexive address observed
        assert node_a._observed_external is not None
    finally:
        for n in nodes:
            n.stop()


def test_security_replay_oversize_tamper_and_rate_limit_rejection() -> None:
    target = SkyMeshNode(mode="lan", bind_host="127.0.0.1", port=0, callsign="GUARD", enable_multicast=False, ephemeral_identity=True)
    sender_id = SkyMeshIdentity(ephemeral=True, callsign="PROBE")
    raw_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        target.start()
        dest = ("127.0.0.1", target.bound_port)

        # 1. Oversize (> 4096 B) datagram dropped immediately
        raw_sock.sendto(b"X" * (SKYMESH_MAX_PACKET_BYTES + 64), dest)
        target.poll()
        assert target.oversize_dropped >= 1

        # 2. Tampered signature rejected
        bad_env = sender_id.sign_envelope("PING", {"cs": "PROBE", "t0": 1.0})
        bad_env["b"]["cs"] = "TAMPERED"
        raw_sock.sendto(json.dumps(bad_env).encode("utf-8"), dest)
        target.poll()
        assert target.sig_rejected >= 1

        # 3. Exact replay of valid signed packet rejected
        good_env = sender_id.sign_envelope("PING", {"cs": "PROBE", "t0": 1.0})
        raw_good = json.dumps(good_env, sort_keys=True, separators=(",", ":")).encode("utf-8")
        raw_sock.sendto(raw_good, dest)
        raw_sock.sendto(raw_good, dest)
        target.poll()
        assert target.packets_rx >= 1
        assert target.replay_rejected >= 1

        # 4. Burst flood triggers M48 TokenBucketLimiter
        for _ in range(90):
            raw_sock.sendto(raw_good, dest)
        target.poll(max_packets=128)
        assert target.rate_limited >= 1
    finally:
        raw_sock.close()
        target.stop()


def test_self_strengthening_monotone_scaling_with_n() -> None:
    counts = [0, 1, 4, 11, 39]  # total N = 1, 2, 5, 12, 40
    results = [
        compute_mesh_strength_metrics(
            active_peers=ap,
            relay_peers=max(0, ap // 4),
            worlds_seeded=2,
            chunks_verified=20,
            sector_neighbors=min(ap, 16),
            sector_key="skymesh.world.starlight_sanctuary.sector.0.0",
            mode="global",
        )
        for ap in counts
    ]
    for prev, nxt in zip(results, results[1:]):
        assert nxt["availability_pct"] > prev["availability_pct"]
        assert nxt["swarm_speedup_x"] > prev["swarm_speedup_x"]
        assert nxt["mesh_strength_score"] > prev["mesh_strength_score"]
        assert nxt["sector_neighbors"] <= 16
    assert [r["tier"] for r in results] == [
        "SOLO SEED",
        "WINGMAN LINK",
        "SQUADRON MESH",
        "REGIONAL SWARM",
        "PLANETARY CONSTELLATION",
    ]
    host, port, pref = parse_skymesh_invite("gem-skymesh://peer/192.168.1.42:47895/abcdef1234567890")
    assert (host, port, pref) == ("192.168.1.42", 47895, "abcdef1234567890")


def test_phone_api_mesh_endpoints_comms_hud_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from caustic.cli import main as cli_main
    from caustic.gem_f35_hmds_hud import draw_f35_hmds_hud
    from caustic.gem_multiplayer_engine import SharedCosmosMultiplayerHub
    from caustic.gem_vtg_comms import parse_comms_slash_command
    from caustic.gem_vtg_phone import VtgPhoneControllerServer

    # 1. Comms slash command parsing
    assert parse_comms_slash_command("/mesh global") == {"action": "skymesh_cmd", "sub": "mode", "arg": "global"}
    assert parse_comms_slash_command("/join 127.0.0.1:47895") == {"action": "skymesh_cmd", "sub": "join", "arg": "127.0.0.1:47895"}
    assert parse_comms_slash_command("/peers") == {"action": "skymesh_cmd", "sub": "peers", "arg": ""}
    assert parse_comms_slash_command("/shareworld") == {"action": "skymesh_cmd", "sub": "shareworld", "arg": ""}

    # 2. Fail-closed token-gated /api/mesh/* endpoints
    hub = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "hub_w", enable_ai_friends=False)
    node = SkyMeshNode(
        mp_hub=hub, mode="lan", bind_host="127.0.0.1", port=0,
        callsign="API-1", enable_multicast=False, ephemeral_identity=True,
        worlds_dir=tmp_path / "hub_w",
    )
    srv = VtgPhoneControllerServer(bind_host="127.0.0.1", preferred_port=0, multiplayer_hub=hub, skymesh_node=node)
    try:
        node.start()
        st_srv = srv.start()
        base = f"http://127.0.0.1:{st_srv['port']}"
        tok = srv.token

        # Unauthenticated request -> 403 Forbidden
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{base}/api/mesh/status", timeout=2.0)
        assert exc.value.code == 403

        # Authenticated GET /api/mesh/status, /peers, /worlds
        with urllib.request.urlopen(f"{base}/api/mesh/status?token={tok}", timeout=2.0) as r:
            obj = json.loads(r.read().decode("utf-8"))
        assert obj["ok"] is True and obj["mesh"]["mode"] == "lan"

        with urllib.request.urlopen(f"{base}/api/mesh/peers?token={tok}", timeout=2.0) as r:
            obj_p = json.loads(r.read().decode("utf-8"))
        assert obj_p["ok"] is True and isinstance(obj_p["peers"], list)

        # Authenticated POST /api/mesh/mode -> global, POST /api/mesh/seed
        req_m = urllib.request.Request(
            f"{base}/api/mesh/mode?token={tok}",
            data=json.dumps({"mode": "global"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_m, timeout=2.0) as r:
            obj_m = json.loads(r.read().decode("utf-8"))
        assert obj_m["ok"] is True and obj_m["mode"] == "global"

        req_s = urllib.request.Request(
            f"{base}/api/mesh/seed?token={tok}",
            data=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_s, timeout=2.0) as r:
            obj_s = json.loads(r.read().decode("utf-8"))
        assert obj_s["ok"] is True and obj_s["manifest"]["chunk_count"] >= 1

        # 3. Cairo HUD renders SkyMesh status pill cleanly with zero exceptions
        import cairo

        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1280, 720)
        ctx = cairo.Context(surf)
        draw_f35_hmds_hud(
            ctx,
            1280,
            720,
            cam_mode=0,
            state={"speed_kms": 0.9, "alt_km": 12.0, "pitch_rad": 0.05, "roll_rad": 0.0, "yaw_rad": 0.0, "throttle": 0.8},
            gpu_info={"fps": 60.0, "gpu_name": "TestGPU"},
            mp_info=hub.snapshot(),
            hud_theme="obsidian",
        )
        assert surf.get_width() == 1280
    finally:
        srv.stop()
        node.stop()

    # 4. CLI `gem-dashboard skymesh status --port 0 --json` & `proofs --json`
    rc1 = cli_main(["skymesh", "status", "--bind", "127.0.0.1", "--port", "0", "--json"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["contract"] == VTG15_SKYMESH_CONTRACT
    assert out1["peer_count"] == 1

    rc2 = cli_main(["skymesh", "proofs", "--json"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["all_proved"] is True and out2["proved_count"] == 6
