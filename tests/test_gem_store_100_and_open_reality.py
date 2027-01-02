"""Verification suite for GEM App Store 100-App Expansion + Open Reality (Blue Bloods & Red Bloods)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import urllib.request

import pytest

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    STORE_CATEGORIES,
    GemAppStoreRegistry,
    verify_catalog_document,
)
from caustic.gem_icon_packs import (
    EXPANSION_STORE_ICON_MOTIFS,
    GEM_ICON_PACKS,
    render_packed_app_icon,
)
from caustic.gem_open_reality import (
    ALL_WOMEN_CAST,
    BLOODLINE_BLUE,
    BLOODLINE_RED,
    BLUE_BLOOD_HEX,
    OPEN_REALITY_CONTRACT,
    OPEN_REALITY_STRUCTURE_KINDS,
    RED_BLOOD_HEX,
    OpenRealityEngine,
    OpenRealityStudioServer,
    render_citizen_portrait_svg,
    verify_sympy_open_reality_proofs,
)
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.gem_store_apps_100 import (
    STORE_EXPANSION_APPS,
    STORE_EXPANSION_BY_ID,
    compute_hashes,
    eval_rpn,
    mcnemar_exact_pvalue,
    run_store_app,
    wcag_contrast_ratio,
)
from caustic.gem_vtg_shaders import HANGOUT_FRAG_GLSL


ROOT = Path(__file__).resolve().parent.parent


def test_store_expansion_100_apps_catalog_sealed_zero_overlap_and_all_icons(tmp_path: Path) -> None:
    # 100 net-new Store Apps + flagship #101 (open_reality) = 101 new entries
    assert len(STORE_EXPANSION_APPS) == 101
    assert len(STORE_EXPANSION_BY_ID) == 101

    # Zero overlap with built-in GEM_APP_BY_ID
    for spec in STORE_EXPANSION_APPS:
        assert spec.app_id not in GEM_APP_BY_ID, f"Overlap with built-in GEM OS app: {spec.app_id}"
        assert spec.category in STORE_CATEGORIES
        assert "\u2014" not in spec.description

    # Sealed store_catalog.json must have 176 apps and pass SHA-384 verification
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    assert len(ver["entries"]) == 176
    assert ver["epoch"] >= 9

    # Pull-only contract: default_on_canvas == False on every expansion app
    by_id = {e.app_id: e for e in ver["entries"]}
    for spec in STORE_EXPANSION_APPS:
        assert spec.app_id in by_id
        assert by_id[spec.app_id].default_on_canvas is False

    # Every single expansion app renders cleanly across all 5 GEM App Looks
    for spec in STORE_EXPANSION_APPS:
        assert spec.app_id in EXPANSION_STORE_ICON_MOTIFS
        for pack in GEM_ICON_PACKS:
            surf = render_packed_app_icon(spec.app_id, spec.accent, size=48, pack_id=pack.id)
            assert surf is not None and surf.get_width() == 48

    # Lifecycle check: install -> offload -> restore on flagship + sample expansion apps
    reg = GemAppStoreRegistry(store_root=tmp_path / "store")
    for aid in ("open_reality", "kanban_rail", "omnicalc_rpn", "statsgate", "hash_verifier"):
        assert reg.app_state(aid) == "available"
        ins = reg.install_store_app(aid)
        assert ins["ok"] is True and ins["added_to_canvas"] is False
        assert reg.app_state(aid) == "installed"
        off = reg.offload_app(aid)
        assert off["ok"] is True and off["user_data_preserved"] is True
        assert reg.app_state(aid) == "offloaded"
        rst = reg.restore_app(aid)
        assert rst["ok"] is True and reg.app_state(aid) == "installed"


def test_store_expansion_local_tools_execute_real_logic(tmp_path: Path) -> None:
    assert abs(eval_rpn("3 4 + 2 * 5 -") - 9.0) < 1e-9
    wc = wcag_contrast_ratio("#FFFFFF", "#0A0D14")
    assert wc["aa_normal"] is True and wc["aaa_normal"] is True and wc["ratio"] > 18.0
    dg = compute_hashes("Nuclide Research")
    assert len(dg["sha384"]) == 96 and len(dg["sha256"]) == 64
    mc = mcnemar_exact_pvalue(18, 2)
    assert mc["n_discordant"] == 20 and mc["p_exact"] < 0.001

    for aid, extra in (
        ("kanban_rail", []),
        ("omnicalc_rpn", ["5", "5", "*"]),
        ("colorprism", ["#60A5FA", "#020306"]),
        ("hash_verifier", ["GEM"]),
        ("statsgate", ["16", "2"]),
        ("regex_workbench", [r"GEM-\d+", "GEM-101"]),
        ("nuclide_chart", ["Fe-56"]),
        ("unitdim_verifier", []),
        ("seqalign_bench", ["ATGGCCGG"]),
        ("tokenizer_xray", ["Open Reality Blue Bloods"]),
        ("disk_sentinel", []),
        ("gpu_thermal_dyno", []),
        ("pipewire_patchbay", []),
        ("cronpilot", []),
    ):
        out = run_store_app(aid, extra, store_root=tmp_path / "store")
        assert out["ok"] is True, out
        assert out["constitutional"]["advisory_only"] is True
        assert out["constitutional"]["clinical_action_authorized"] is False


def test_open_reality_all_women_blue_and_red_bloods_living_universe(tmp_path: Path) -> None:
    eng = OpenRealityEngine(
        state_path=tmp_path / "open_reality_state.json",
        colonies_path=tmp_path / "open_reality_colonies.json",
        seed=42,
    )
    summary = eng.reality_summary()
    assert summary["contract"] == OPEN_REALITY_CONTRACT
    assert summary["all_women_cast"] is True and ALL_WOMEN_CAST is True
    assert summary["male_count"] == 0
    assert summary["blue_blood_count"] == 24
    assert summary["red_blood_count"] == 1
    assert summary["total_catalog_stars"] == 361_119
    assert summary["sentience_claimed"] is False
    assert summary["simulation_only"] is True

    # Strictly reject any non-woman citizen attempt
    with pytest.raises(ValueError, match="all-women cast"):
        eng.spawn_citizen(name="Alex", bloodline=BLOODLINE_RED, gender="man")
    with pytest.raises(ValueError, match="all-women cast"):
        eng.spawn_citizen(name="Bot", bloodline=BLOODLINE_BLUE, gender="male")

    # Spawn a new Red Blood human explorer and a new Blue Blood AI architect
    rb2 = eng.spawn_citizen(name="Elena", bloodline=BLOODLINE_RED, body_id="mars")
    bb25 = eng.spawn_citizen(name="Cassiopeia", bloodline=BLOODLINE_BLUE, body_id="europa")
    assert rb2.gender == "woman" and rb2.bloodline == BLOODLINE_RED and rb2.accent_hex == RED_BLOOD_HEX
    assert bb25.gender == "woman" and bb25.bloodline == BLOODLINE_BLUE and bb25.accent_hex == BLUE_BLOOD_HEX

    # Manifest a brand-new custom Open Reality world, warp there, and co-build with Blue & Red Bloods
    man = eng.manifest_reality_world(name="Rose Quartz Lagoon", creator_id=rb2.citizen_id, g_earth=0.55)
    assert man["ok"] is True
    wid = man["world"]["body_id"]
    b_red = eng.colonize_and_build(citizen_id=rb2.citizen_id, body_id=wid, structure_kind="crystal_palace")
    b_blue = eng.colonize_and_build(citizen_id=bb25.citizen_id, body_id=wid, structure_kind="starlight_garden")
    assert b_red["ok"] is True and b_blue["ok"] is True
    cm = b_blue["colony_metrics"]
    assert cm["structure_count"] == 2
    assert cm["red_blood_structures"] == 1
    assert cm["blue_blood_structures"] == 1
    assert cm["o2_net"] > 0 and cm["wonder_score"] >= 47.0

    # Advance living AI Blue Blood universe for 10 ticks
    tick_res = eng.tick_living_universe(steps=10)
    assert tick_res["ok"] is True and len(tick_res["actions"]) >= 20
    after = eng.reality_summary()
    assert after["total_structures"] > 2
    assert after["blue_blood_dispersal_a_tau"] >= 2
    assert after["all_women_cast"] is True and after["male_count"] == 0

    # Persistent 0600 SHA-384 save & reload
    saved = eng.save_state()
    assert saved.is_file()
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    reloaded = OpenRealityEngine(state_path=saved, colonies_path=tmp_path / "open_reality_colonies.json")
    assert reloaded.reality_summary()["total_structures"] == after["total_structures"]

    # High-fashion portraits for Blue Blood & Red Blood (zero <ellipse>, distinct bloodline badges)
    svg_blue = render_citizen_portrait_svg(bb25)
    svg_red = render_citizen_portrait_svg(rb2)
    for svg, tag in ((svg_blue, "BLUE BLOOD"), (svg_red, "RED BLOOD")):
        assert svg.startswith("<svg") and "</svg>" in svg
        assert "<ellipse" not in svg.lower()
        assert tag in svg
        stripped = svg.replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in stripped and "https://" not in stripped

    # 3D GLSL shader carries sculpted feminine Open Reality avatar + Blue/Red bloodline radiance
    assert "vec2 sdAvatarWoman(" in HANGOUT_FRAG_GLSL
    assert "redBloodGlow" in HANGOUT_FRAG_GLSL
    assert "Blue Bloods" in HANGOUT_FRAG_GLSL

    # Machine-checked SymPy formal proofs M75-M77
    proofs = verify_sympy_open_reality_proofs()
    assert proofs["all_proved"] is True and proofs["proved_count"] == 3
    assert len(proofs["sha384"]) == 96


def test_open_reality_studio_server_strict_csp_and_api(tmp_path: Path) -> None:
    eng = OpenRealityEngine(
        state_path=tmp_path / "srv_state.json",
        colonies_path=tmp_path / "srv_col.json",
    )
    srv = OpenRealityStudioServer(eng, port=0)
    url = srv.start()
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            assert resp.status == 200
            csp = resp.headers.get("Content-Security-Policy", "")
            assert "default-src 'self'" in csp
            assert "frame-ancestors 'none'" in csp
            body = resp.read().decode("utf-8")
            assert "Blue Bloods" in body and "Red Bloods" in body
            assert "\u2014" not in body

        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/api/portrait/bb_zoe?t={srv.token}", timeout=4.0) as p_resp:
            assert p_resp.status == 200
            psvg = p_resp.read().decode("utf-8")
            assert "BLUE BLOOD" in psvg and "<ellipse" not in psvg.lower()

        req = urllib.request.Request(
            f"http://127.0.0.1:{srv.port}/api/build?t={srv.token}",
            data=json.dumps({"citizen_id": "rb_player_1", "body_id": "trappist_1_e", "structure_kind": "crystal_palace"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4.0) as b_resp:
            b_data = json.loads(b_resp.read().decode("utf-8"))
            assert b_data["ok"] is True
            assert b_data["structure"]["kind"] == "crystal_palace"
    finally:
        srv.stop()


def test_unified_cosmos_merge_style_salon_chat_events_and_2x_png(tmp_path: Path) -> None:
    from caustic.gem_multiplayer_engine import ALLOWED_BUILD_KINDS, SharedCosmosMultiplayerHub
    from caustic.gem_open_reality import (
        COUTURE_OUTFITS,
        HAIRSTYLES,
        TIARA_STYLES,
        render_citizen_collector_card_png,
    )
    from caustic.gem_open_world_universe import OpenWorldUniverseEngine
    from caustic.gem_vtg_comms import parse_comms_slash_command

    # 1. Unified Cosmos engine merge with OpenWorldUniverseEngine & SharedCosmosMultiplayerHub
    ow = OpenWorldUniverseEngine(colonies_path=tmp_path / "ow_col.json")
    eng = OpenRealityEngine(open_world=ow, state_path=tmp_path / "cos_state.json")
    hub = SharedCosmosMultiplayerHub(worlds_dir=tmp_path / "mp_worlds", enable_ai_friends=False)
    hub.attach_open_world(ow)
    hub.attach_open_reality(eng)
    assert "crystal_palace" in ALLOWED_BUILD_KINDS and "aurora_amphitheater" in ALLOWED_BUILD_KINDS
    assert hub.sync_open_reality_peers() >= 25

    # Custom world manifests directly into 3D OpenWorld catalog + CRDT colony mirroring works
    mw = eng.manifest_reality_world(name="Sapphire Rose Citadel", creator_id="rb_player_1")
    assert mw["ok"] is True
    wid = mw["world"]["body_id"]
    assert ow.catalog.resolve(wid) is not None
    b_res = eng.colonize_and_build(citizen_id="rb_player_1", body_id=wid, structure_kind="crystal_palace", x=5.5, z=-3.2)
    assert b_res["ok"] is True
    assert b_res["structure"]["x"] == 5.5 and b_res["structure"]["z"] == -3.2
    assert len(ow.list_colonies(wid)) == 1
    assert ow.cosmos_summary()["cosmos_title"] == "Cosmos"

    # Slash commands parse cleanly for unified Cosmos
    assert parse_comms_slash_command("/manifest Starlight Cove")["action"] == "cosmos_manifest"
    assert parse_comms_slash_command("/festival Aurora Gala")["action"] == "cosmos_festival"
    assert parse_comms_slash_command("/ask zoe Build a crystal palace")["action"] == "cosmos_chat"
    assert parse_comms_slash_command("/wonder starlight_garden")["action"] == "cosmos_build"
    assert parse_comms_slash_command("/blueprint rose_nebula_resort")["action"] == "cosmos_blueprint"

    # 2. Style Salon, 1-Click Meet, Blue Blood Chat (with build + wingwoman + festival actions)
    sty = eng.customize_citizen_style(
        "rb_player_1",
        name="Aurora Prime",
        hairstyle=HAIRSTYLES[2],
        outfit=COUTURE_OUTFITS[1],
        tiara=TIARA_STYLES[2],
        aircraft_id="valkyrie_x",
    )
    assert sty["ok"] is True and sty["citizen"]["name"] == "Aurora Prime"
    assert "<ellipse" not in sty["portrait_svg"].lower()

    meet = eng.meet_citizen("rb_player_1", "bb_seraphina")
    assert meet["ok"] is True
    assert meet["visitor"]["body_id"] == meet["target"]["body_id"]

    c_build = eng.chat_with_blue_blood("bb_zoe", "Please build a Starlight Garden here!", use_ollama=False)
    assert c_build["ok"] is True and c_build["executed_action"]["type"] == "build"
    assert c_build["executed_action"]["structure"]["kind"] == "starlight_garden"

    c_wing = eng.chat_with_blue_blood("bb_nova", "Fly as my wingwoman!", use_ollama=False)
    assert c_wing["ok"] is True and c_wing["executed_action"]["type"] == "wingwoman"

    c_fest = eng.chat_with_blue_blood("bb_lyra", "Host a Star-Festival right now!", use_ollama=False)
    assert c_fest["ok"] is True and c_fest["executed_action"]["type"] == "festival"

    bp_res = eng.deploy_shared_blueprint(blueprint_id="rose_nebula_resort", body_id=wid, citizen_id="rb_player_1")
    assert bp_res["ok"] is True and bp_res["built_count"] == 4
    evs = eng.list_events()
    assert len(evs["festivals"]) >= 1 and len(evs["milestones"]) >= 2 and len(evs["blueprints"]) == 3

    # 3. 2x Retina PNG Collector Card + all 7 hairstyles / 6 outfits / 4 tiaras SVG check
    zoe = eng.citizens["bb_zoe"]
    png_bytes = render_citizen_collector_card_png(zoe, world_name="TRAPPIST-1 e", scale=2)
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n" and len(png_bytes) > 8000
    for hs in HAIRSTYLES:
        zoe.beauty.hairstyle = hs
        s = render_citizen_portrait_svg(zoe)
        assert "<ellipse" not in s.lower()

    # 4. Server endpoints for /api/style, /api/meet, /api/chat, /api/events, /api/portrait/<id>.png
    srv = OpenRealityStudioServer(eng, port=0)
    srv.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/api/portrait/bb_zoe.png?t={srv.token}", timeout=4.0) as r_png:
            assert r_png.status == 200 and r_png.headers.get("Content-Type") == "image/png"
            assert r_png.read()[:8] == b"\x89PNG\r\n\x1a\n"
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/api/events?t={srv.token}", timeout=4.0) as r_ev:
            ev_data = json.loads(r_ev.read().decode("utf-8"))
            assert ev_data["ok"] is True and len(ev_data["blueprints"]) == 3
    finally:
        srv.stop()


def test_store_workbenches_speedstart_bundles_and_smart_discovery(tmp_path: Path) -> None:
    from caustic.gem_app_store_registry import CURATED_COLLECTIONS, fuzzy_search_score
    from caustic.gem_store_workbenches import (
        TOP_WORKBENCH_IDS,
        GemStoreWorkbenchServer,
        build_expansion_bundles,
        execute_workbench_action,
    )

    # 1. All 10 flagship interactive workbenches execute cleanly
    assert len(TOP_WORKBENCH_IDS) == 10
    assert execute_workbench_action("kanban_rail", {"op": "add", "title": "Ship Cosmos"}, store_root=tmp_path)["ok"] is True
    assert abs(execute_workbench_action("omnicalc_rpn", {"expr": "6 7 *"}, store_root=tmp_path)["result"] - 42.0) < 1e-9
    assert execute_workbench_action("colorprism", {"fg": "#FFFFFF", "bg": "#03050A"}, store_root=tmp_path)["contrast"]["aaa_normal"] is True
    assert execute_workbench_action("pipewire_patchbay", {}, store_root=tmp_path)["ok"] is True
    assert execute_workbench_action("gpu_thermal_dyno", {}, store_root=tmp_path)["ok"] is True
    assert execute_workbench_action("statsgate", {"b": 20, "c": 1}, store_root=tmp_path)["mcnemar"]["p_exact"] < 0.001
    assert len(execute_workbench_action("nuclide_chart", {"query": "U-"}, store_root=tmp_path)["nuclides"]) == 2
    assert "4E 75 63" in execute_workbench_action("hexlens", {"text": "Nuclide"}, store_root=tmp_path)["hex"]
    assert execute_workbench_action("sqlite_studio_gem", {"sql": "SELECT COUNT(*) FROM gem_apps;"}, store_root=tmp_path)["rows"][0][0] == 101
    assert "<h2>Cosmos</h2>" in execute_workbench_action("markdown_press", {"markdown": "# Cosmos"}, store_root=tmp_path)["html"]

    # 2. Real SHA-384 .gemss.zip SpeedStart bundles build & pass cryptographic verification
    bnd_rep = build_expansion_bundles(tmp_path / "bundles", app_ids=["kanban_rail", "omnicalc_rpn", "open_reality"])
    assert bnd_rep["ok"] is True and bnd_rep["count"] == 3
    for rec in bnd_rep["bundles"]:
        assert rec["verified"] is True and len(rec["sha384"]) == 96 and Path(rec["bundle_path"]).is_file()

    # 3. Workbench HTTP server enforces strict CSP and serves /api/apps + /api/run + /api/bundle
    wsrv = GemStoreWorkbenchServer(store_root=tmp_path / "wb_store", port=0)
    wurl = wsrv.start()
    try:
        with urllib.request.urlopen(wurl, timeout=4.0) as resp:
            assert resp.status == 200
            assert "default-src 'self'" in resp.headers.get("Content-Security-Policy", "")
            assert "\u2014" not in resp.read().decode("utf-8")
        with urllib.request.urlopen(f"http://127.0.0.1:{wsrv.port}/api/apps?t={wsrv.token}", timeout=4.0) as aresp:
            adata = json.loads(aresp.read().decode("utf-8"))
            assert adata["ok"] is True and len(adata["apps"]) == 101
    finally:
        wsrv.stop()

    # 4. Smart fuzzy search, 5 Curated Collections & persistent Recents across all 176 apps
    reg = GemAppStoreRegistry(store_root=tmp_path / "disc_store")
    assert len(CURATED_COLLECTIONS) == 5 and len(reg.list_collections()) == 5
    hits = reg.search_inventory("cosmos")
    assert hits and hits[0]["app_id"] == "open_reality" and hits[0]["title"] == "Cosmos"
    assert fuzzy_search_score("rpn calc", app_id="omnicalc_rpn", title="OmniCalc RPN", keywords=("calculator", "rpn")) > 30.0
    col_hits = reg.search_inventory("", collection_id="zero_cloud_science")
    assert any(h["app_id"] == "statsgate" for h in col_hits)
    reg.record_app_launch("open_reality")
    reg.record_app_launch("kanban_rail")
    assert reg.get_recent_apps()[:2] == ["kanban_rail", "open_reality"]
