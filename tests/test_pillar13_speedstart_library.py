"""Tests for Pillar 13: SpeedStart Zero-Install App Bundles, Curated Library Shelf & Live Bus."""
from __future__ import annotations

import json
import os
import pathlib
import re
import tempfile
import threading
import zipfile

import pytest

from caustic.gem_app_library import (
    APP_LIBRARY_CSS,
    BUILTIN_LIBRARY_APPS,
    BUILTIN_TUTORIALS,
    LIBRARY_SHELVES,
    AppLibraryModel,
    GemAppLibraryView,
    OnScreenTutorialStep,
)
from caustic.speedstart_bundle import (
    ALLOWED_CAPABILITIES,
    CONSTITUTIONAL_FLAGS,
    DEFAULT_BUS_TOPICS,
    FORBIDDEN_CAPABILITIES,
    MANIFEST_FILENAME,
    RUNTIME_SHIM_FILENAME,
    SPEEDSTART_CONTRACT,
    SpeedStartBus,
    SpeedStartManifest,
    build_speedstart_bundle,
    launch_speedstart_bundle,
    verify_speedstart_bundle,
)
from caustic.usb_bundle import (
    _FORBIDDEN_NAME_RE,
    stage_usb_appliance,
    verify_usb_appliance,
)


def _sample_manifest_meta(**overrides) -> dict:
    base = {
        "contract": SPEEDSTART_CONTRACT,
        "app_id": "gem_brochure_pack",
        "title": "GEM Brochure Linker",
        "version": "1.2.0",
        "category": "publishing_graphics",
        "entrypoint": "app/entry.json",
        "required_abi": "1.1.0",
        "capabilities": ("bus_publish", "bus_subscribe", "doc_export", "sandbox_read"),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    base.update(overrides)
    return base


def _sample_files_map() -> dict[str, str | bytes]:
    entry = {
        "kind": "declarative_app",
        "action": "publish_brochure_stub",
        "bus_publish": [
            {
                "topic": "publisher.doc",
                "payload": {"doc_id": "brochure-01", "pages": 4, "linked_topics": ["graph.dataset"]},
            }
        ],
    }
    return {
        "app/entry.json": json.dumps(entry, sort_keys=True, indent=2) + "\n",
        "assets/template.txt": "Clean-room GEM brochure column layout v1.\n",
        "data/metrics.bin": b"\x00\x01\x02\x03GEMSS",
    }


# ---------------------------------------------------------------------------
# A. SpeedStart Zero-Install Portable App Bundles
# ---------------------------------------------------------------------------


def test_speedstart_deterministic_build_and_verify(tmp_path: pathlib.Path) -> None:
    b1 = tmp_path / "pack_a.gemss.zip"
    b2 = tmp_path / "pack_b.gemss.zip"

    res1 = build_speedstart_bundle(b1, _sample_manifest_meta(), _sample_files_map(), include_runtime_shim=True)
    res2 = build_speedstart_bundle(b2, _sample_manifest_meta(), _sample_files_map(), include_runtime_shim=True)

    assert res1["ok"] is True
    assert res2["ok"] is True
    assert res1["bundle_sha384"] == res2["bundle_sha384"]
    assert res1["manifest_sha384"] == res2["manifest_sha384"]
    assert b1.read_bytes() == b2.read_bytes()

    ver = verify_speedstart_bundle(b1)
    assert ver["ok"] is True
    assert ver["errors"] == []
    assert ver["bundle_sha384"] == res1["bundle_sha384"]
    assert ver["manifest"]["contract"] == SPEEDSTART_CONTRACT
    assert ver["manifest"]["required_abi"] == "1.1.0"
    assert RUNTIME_SHIM_FILENAME in ver["manifest"]["files"]
    assert ver["manifest"]["constitutional"] == CONSTITUTIONAL_FLAGS

    # Also support SpeedStartManifest dataclass directly and include_runtime_shim=False
    man_dc = SpeedStartManifest(
        app_id="pure_calc",
        title="Pure Metric Pack",
        version="0.9.1",
        category="data_telemetry",
        entrypoint="app/main.json",
        capabilities=("telemetry_read",),
    )
    b3 = tmp_path / "no_shim.gemss.zip"
    res3 = build_speedstart_bundle(b3, man_dc, {"app/main.json": '{"kind":"calc"}\n'}, include_runtime_shim=False)
    assert res3["ok"] is True
    ver3 = verify_speedstart_bundle(b3)
    assert ver3["ok"] is True
    assert RUNTIME_SHIM_FILENAME not in ver3["manifest"]["files"]


def test_speedstart_capability_allowlist_and_constitutional_enforcement(tmp_path: pathlib.Path) -> None:
    # Every explicitly forbidden capability must fail at build time
    for bad_cap in ("raw_block_write", "network_unrestricted", "shell_unbounded", "clinical_action"):
        assert bad_cap in FORBIDDEN_CAPABILITIES
        with pytest.raises(ValueError, match="Forbidden capability"):
            build_speedstart_bundle(
                tmp_path / f"bad_{bad_cap}.gemss.zip",
                _sample_manifest_meta(capabilities=("telemetry_read", bad_cap)),
                _sample_files_map(),
            )

    # Unknown capability outside allowlist must also fail
    with pytest.raises(ValueError, match="allowlist"):
        build_speedstart_bundle(
            tmp_path / "unknown_cap.gemss.zip",
            _sample_manifest_meta(capabilities=("unknown_magic_cap",)),
            _sample_files_map(),
        )

    assert "telemetry_read" in ALLOWED_CAPABILITIES

    # Flipping ANY of the 7 constitutional flags must fail at build time
    for flag_key, expected_val in CONSTITUTIONAL_FLAGS.items():
        mutated = dict(CONSTITUTIONAL_FLAGS)
        mutated[flag_key] = not expected_val
        with pytest.raises(ValueError, match="Constitutional invariant violation"):
            build_speedstart_bundle(
                tmp_path / f"const_{flag_key}.gemss.zip",
                _sample_manifest_meta(constitutional=mutated),
                _sample_files_map(),
            )

    # Omitting a constitutional flag must fail
    incomplete = dict(CONSTITUTIONAL_FLAGS)
    del incomplete["wet_lab_validation_required"]
    with pytest.raises(ValueError, match="Missing constitutional invariant"):
        build_speedstart_bundle(
            tmp_path / "const_missing.gemss.zip",
            _sample_manifest_meta(constitutional=incomplete),
            _sample_files_map(),
        )


def test_speedstart_secret_firewall_traversal_and_tamper_detection(tmp_path: pathlib.Path) -> None:
    # Secret & proprietary filenames blocked at build time (parity with usb_bundle._FORBIDDEN_NAME_RE)
    forbidden_samples = (
        ".env",
        "secrets/.env.prod",
        "keys/id_ed25519",
        "keys/priv.pem",
        "keys/tls.key",
        "proton-recovery-phrase.txt",
        "poems/draft.txt",
        "Concurrent_CPM-86_1.0_1.IMD",
        "config/client_secret.json",
        "config/credentials.json",
        "config/token.json",
        "config/settings.json",
    )
    for bad_name in forbidden_samples:
        assert _FORBIDDEN_NAME_RE.search(bad_name) is not None
        with pytest.raises(ValueError):
            build_speedstart_bundle(
                tmp_path / "blocked.gemss.zip",
                _sample_manifest_meta(),
                {bad_name: b"blocked"},
            )

    # Path traversal blocked at build time
    for bad_path in ("../escape.txt", "/etc/passwd", "a/../b.txt", "a\\b.txt"):
        with pytest.raises(ValueError):
            build_speedstart_bundle(
                tmp_path / "trav.gemss.zip",
                _sample_manifest_meta(),
                {bad_path: b"x"},
            )

    # Craft a clean bundle then test 5 adversarial archive mutations at verify time
    clean = tmp_path / "clean.gemss.zip"
    build_speedstart_bundle(clean, _sample_manifest_meta(), _sample_files_map())

    # 1. Single-byte tamper in bundled payload file
    tampered_file = tmp_path / "tampered_file.gemss.zip"
    with zipfile.ZipFile(clean, "r") as src, zipfile.ZipFile(tampered_file, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == "assets/template.txt":
                raw = raw + b"!"
            dst.writestr(zi, raw)
    v_tamp = verify_speedstart_bundle(tampered_file)
    assert v_tamp["ok"] is False
    assert any("SHA-384 tamper" in e for e in v_tamp["errors"])

    # 2. Tamper constitutional flag + recompute manifest_sha384 (verify must STILL reject!)
    tampered_const = tmp_path / "tampered_const.gemss.zip"
    with zipfile.ZipFile(clean, "r") as src, zipfile.ZipFile(tampered_const, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == MANIFEST_FILENAME:
                obj = json.loads(raw.decode("utf-8"))
                obj["constitutional"]["clinical_action_authorized"] = True
                man = SpeedStartManifest.from_dict(obj)
                obj["manifest_sha384"] = man.compute_manifest_sha384()
                raw = json.dumps(obj, sort_keys=True, indent=2).encode("utf-8")
            dst.writestr(zi, raw)
    v_const = verify_speedstart_bundle(tampered_const)
    assert v_const["ok"] is False
    assert any("Constitutional invariant violation" in e for e in v_const["errors"])

    # 3. Raw ZIP path traversal member injected directly
    traversal_zip = tmp_path / "traversal.gemss.zip"
    with zipfile.ZipFile(clean, "r") as src, zipfile.ZipFile(traversal_zip, "w") as dst:
        for zi in src.infolist():
            dst.writestr(zi, src.read(zi.filename))
        dst.writestr("../evil_escape.txt", b"escape")
    v_trav = verify_speedstart_bundle(traversal_zip)
    assert v_trav["ok"] is False
    assert any("traversal" in e.lower() for e in v_trav["errors"])

    # 4. Unmanifested stowaway file injected directly
    stowaway_zip = tmp_path / "stowaway.gemss.zip"
    with zipfile.ZipFile(clean, "r") as src, zipfile.ZipFile(stowaway_zip, "w") as dst:
        for zi in src.infolist():
            dst.writestr(zi, src.read(zi.filename))
        dst.writestr("extra/stowaway.txt", b"hidden")
    v_stow = verify_speedstart_bundle(stowaway_zip)
    assert v_stow["ok"] is False
    assert any("stowaway" in e.lower() for e in v_stow["errors"])

    # 5. Tamper manifest_sha384 directly
    bad_sha_zip = tmp_path / "bad_sha.gemss.zip"
    with zipfile.ZipFile(clean, "r") as src, zipfile.ZipFile(bad_sha_zip, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == MANIFEST_FILENAME:
                obj = json.loads(raw.decode("utf-8"))
                obj["manifest_sha384"] = "0" * 96
                raw = json.dumps(obj, sort_keys=True, indent=2).encode("utf-8")
            dst.writestr(zi, raw)
    v_badsha = verify_speedstart_bundle(bad_sha_zip)
    assert v_badsha["ok"] is False
    assert any("manifest_sha384 mismatch" in e for e in v_badsha["errors"])


def test_speedstart_isolated_launch_dry_run_live_and_tamper_refusal(tmp_path: pathlib.Path) -> None:
    bundle = tmp_path / "brochure.gemss.zip"
    build_speedstart_bundle(bundle, _sample_manifest_meta(), _sample_files_map())

    # Dry run with work_root=None cleans up isolated ephemeral dir automatically
    rec_dry = launch_speedstart_bundle(bundle, work_root=None, dry_run=True)
    assert rec_dry["ok"] is True
    assert rec_dry["dry_run"] is True
    assert rec_dry["launched"] is False
    assert rec_dry["ephemeral_cleaned"] is True
    assert rec_dry["global_pip_mutated"] is False
    assert rec_dry["host_os_mutated"] is False
    assert len(rec_dry["receipt_sha384"]) == 96
    assert not pathlib.Path(rec_dry["ephemeral_dir"]).exists()

    # Non-dry-run with explicit work_root and SpeedStartBus executes declarative publish
    work_root = tmp_path / "isolated_runs"
    bus = SpeedStartBus()
    received: list[dict] = []
    bus.subscribe("publisher.doc", "decks", received.append)

    rec_live = launch_speedstart_bundle(bundle, work_root=work_root, dry_run=False, bus=bus)
    assert rec_live["ok"] is True
    assert rec_live["launched"] is True
    assert rec_live["ephemeral_cleaned"] is False
    eph = pathlib.Path(rec_live["ephemeral_dir"])
    assert eph.is_relative_to(work_root.resolve())
    assert (eph / "app" / "entry.json").is_file()
    assert (eph / ".speedstart_launch_state.json").is_file()
    assert len(received) == 1
    assert received[0]["source_app"] == "gem_brochure_pack"
    assert received[0]["payload"]["doc_id"] == "brochure-01"

    # Tampered bundle is refused BEFORE unpacking anything into work_root
    bad_bundle = tmp_path / "tampered.gemss.zip"
    with zipfile.ZipFile(bundle, "r") as src, zipfile.ZipFile(bad_bundle, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == "assets/template.txt":
                raw = b"tampered"
            dst.writestr(zi, raw)
    empty_work = tmp_path / "must_stay_empty"
    rec_bad = launch_speedstart_bundle(bad_bundle, work_root=empty_work, dry_run=False)
    assert rec_bad["ok"] is False
    assert rec_bad["launched"] is False
    assert not empty_work.exists()

    # System directories are strictly blocked as work_root
    with pytest.raises(ValueError, match="Blocked system"):
        launch_speedstart_bundle(bundle, work_root="/etc", dry_run=True)


# ---------------------------------------------------------------------------
# B. SpeedStartBus Live Cross-App Data-Exchange Bus
# ---------------------------------------------------------------------------


def test_speedstart_bus_pubsub_audit_ring_and_thread_safety() -> None:
    bus = SpeedStartBus(max_history=64)
    assert set(DEFAULT_BUS_TOPICS) >= {
        "telemetry.session",
        "access.records",
        "graph.dataset",
        "draw.figure",
        "scan.bitmap",
        "publisher.doc",
    }

    pub_events: list[dict] = []
    deck_events: list[dict] = []
    bus.subscribe("graph.dataset", "publisher", pub_events.append)
    bus.subscribe("graph.dataset", "decks", deck_events.append)

    # Faulty subscriber must not break atomic delivery to healthy subscribers
    def _boom(_env: dict) -> None:
        raise RuntimeError("simulated subscriber error")

    bus.subscribe("graph.dataset", "faulty_app", _boom)

    payload = {"series": [0.12, 0.45, 0.88], "metric": "A_tau"}
    env1 = bus.publish("graph.dataset", "graphs", payload)
    # Mutating caller dict after publish must not corrupt stored state
    payload["series"].append(999.0)

    assert env1["rev"] == 1
    assert env1["topic_rev"] == 1
    assert env1["source_app"] == "graphs"
    assert env1["timestamp_utc"].endswith("Z")
    assert len(env1["payload_sha384"]) == 96
    assert len(env1["delivery_errors"]) == 1
    assert len(pub_events) == 1 and len(deck_events) == 1
    assert pub_events[0]["payload"]["series"] == [0.12, 0.45, 0.88]
    assert bus.latest("graph.dataset")["payload"]["series"] == [0.12, 0.45, 0.88]

    # Unsubscribe removes subscriber cleanly
    assert bus.unsubscribe("graph.dataset", "faulty_app") is True
    assert bus.unsubscribe("graph.dataset", "faulty_app") is False
    assert bus.unsubscribe("graph.dataset", "decks") is True

    env2 = bus.publish("graph.dataset", "graphs", {"series": [0.22]})
    assert env2["rev"] == 2
    assert len(pub_events) == 2
    assert len(deck_events) == 1  # unsubscribed
    assert env2["delivery_errors"] == []

    # Bounded audit ring retains strictly max_history=64 entries
    for idx in range(78):
        bus.publish("telemetry.session", "live", {"tick": idx})
    snap = bus.snapshot()
    assert snap["rev"] == 80
    assert snap["max_history"] == 64
    assert snap["history_count"] == 64
    assert len(snap["history"]) == 64
    assert snap["history"][0]["rev"] == 17
    assert snap["history"][-1]["rev"] == 80
    assert snap["constitutional"] == CONSTITUTIONAL_FLAGS

    # Concurrent multi-thread publish stress test
    t_bus = SpeedStartBus(max_history=64)
    seen_revs: list[int] = []
    seen_lock = threading.Lock()

    def _collect(e: dict) -> None:
        with seen_lock:
            seen_revs.append(e["rev"])

    t_bus.subscribe("access.records", "evaluate", _collect)

    def _worker(wid: int) -> None:
        for i in range(25):
            t_bus.publish("access.records", f"worker_{wid}", {"wid": wid, "i": i})

    threads = [threading.Thread(target=_worker, args=(w,)) for w in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    t_snap = t_bus.snapshot()
    assert t_snap["rev"] == 100
    assert len(seen_revs) == 100
    assert sorted(seen_revs) == list(range(1, 101))
    assert t_snap["history_count"] == 64


# ---------------------------------------------------------------------------
# C. Curated GEM / CP/M Application Library Shelf & On-Screen Tutorials
# ---------------------------------------------------------------------------


def test_library_shelves_tutorials_and_model_scanning(tmp_path: pathlib.Path) -> None:
    # Verify exact 4 shelves and required app IDs
    assert len(LIBRARY_SHELVES) == 4
    shelf_map = {s.title: set(s.app_ids) for s in LIBRARY_SHELVES}
    assert shelf_map["Data & Telemetry"] == {
        "live",
        "dashboard",
        "graphs",
        "optics",
        "sunburst",
        "discordance",
        "evaluate",
    }
    assert shelf_map["Publishing & Graphics"] == {
        "wordchart",
        "decks",
        "publisher",
        "artline",
        "draw",
        "scan",
        "first_word",
    }
    assert shelf_map["Kernel & Debug"] == {
        "systat",
        "sid_debug",
        "automaton",
        "browser",
        "intercept",
    }
    assert shelf_map["Safety & Evals"] == {
        "evals",
        "models",
        "repeater",
        "fuzzer",
        "attest",
        "ptq_audit",
    }
    assert len(BUILTIN_LIBRARY_APPS) == 25

    # Verify all 5 built-in 5-step On-Screen Tutorials
    expected_tuts = {"speedstart_exchange", "publisher_brochure", "sid_passpoints", "access_btree", "cdos_v86"}
    assert set(BUILTIN_TUTORIALS.keys()) == expected_tuts
    for tid, tut in BUILTIN_TUTORIALS.items():
        assert len(tut.steps) == 5, f"{tid} must have exactly 5 steps"
        assert [s.step_number for s in tut.steps] == [1, 2, 3, 4, 5]
        for s in tut.steps:
            assert isinstance(s, OnScreenTutorialStep)
            assert s.target_app in {a.app_id for a in BUILTIN_LIBRARY_APPS}

    # Build 1 valid bundle + 1 tampered bundle in a scan directory
    valid_b = tmp_path / "valid_pack.gemss.zip"
    build_speedstart_bundle(valid_b, _sample_manifest_meta(), _sample_files_map())

    bad_b = tmp_path / "tampered_pack.gemss.zip"
    with zipfile.ZipFile(valid_b, "r") as src, zipfile.ZipFile(bad_b, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == "assets/template.txt":
                raw = b"corrupted"
            dst.writestr(zi, raw)

    model = AppLibraryModel()
    scan_results = model.scan_bundle_dir(tmp_path)
    assert len(scan_results) == 2
    assert sum(1 for r in scan_results if r["ok"]) == 1
    assert len(model.rejected_bundles) == 1

    # Valid SpeedStart bundle appears on Publishing & Graphics shelf
    pub_apps = model.filter_apps(shelf_id="Publishing & Graphics")
    assert any(a.app_id == "gem_brochure_pack" and a.source == "speedstart" for a in pub_apps)
    assert len(model.filter_apps(query="brochure")) >= 2

    # Interactive tutorial stepping
    st0 = model.start_tutorial("sid_passpoints")
    assert st0["step_number"] == 1 and st0["can_prev"] is False and st0["can_next"] is True
    for expected_step in (2, 3, 4, 5):
        st = model.next_tutorial_step()
        assert st["step_number"] == expected_step
    assert st["completed"] is True and st["can_next"] is False
    # Stepping past end clamps safely
    assert model.next_tutorial_step()["step_number"] == 5
    assert model.prev_tutorial_step()["step_number"] == 4
    assert model.reset_tutorial()["step_number"] == 1

    # Live SpeedStartBus inspection
    model.bus.subscribe("publisher.doc", "publisher", lambda _e: None)
    model.bus.publish("publisher.doc", "gem_brochure_pack", {"pages": 4})
    links = model.inspect_bus_links()
    assert links["bus_rev"] == 1
    pub_ch = next(c for c in links["channels"] if c["topic"] == "publisher.doc")
    assert pub_ch["source_app"] == "gem_brochure_pack"
    assert "publisher" in pub_ch["live_subscribers"]


def test_library_css_theme_neutrality_and_zero_em_dashes() -> None:
    # Theme-neutral CSS: zero `background-color` and zero hardcoded hex colors
    assert "background-color" not in APP_LIBRARY_CSS.lower()
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", APP_LIBRARY_CSS) is None

    # Zero U+2014 em dashes across all Pillar 13 source files
    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "caustic"
    for fname in ("speedstart_bundle.py", "gem_app_library.py", "usb_bundle.py"):
        txt = (root / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash detected in {fname}"


def test_gem_app_library_gtk3_view_interactions(tmp_path: pathlib.Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No display server for GTK3 widget test")

    launched: list[str] = []
    statuses: list[str] = []
    model = AppLibraryModel()
    view = GemAppLibraryView(model, on_launch_app=launched.append, on_status=statuses.append)

    assert len(view._card_widgets) == 25

    # Shelf filtering
    view.select_shelf("kernel_debug")
    assert set(view._card_widgets.keys()) == {"systat", "sid_debug", "automaton", "browser", "intercept"}

    # Search filtering
    view.select_shelf(None)
    view.set_search_query("mcnemar")
    assert "discordance" in view._card_widgets

    # 1-click launch callback
    view.trigger_launch("publisher")
    assert launched == ["publisher"]

    # Verify a real .gemss.zip bundle through the view's verifier flow
    bundle = tmp_path / "ui_verified.gemss.zip"
    build_speedstart_bundle(bundle, _sample_manifest_meta(), _sample_files_map())
    view.set_search_query("")
    verdict = view.verify_bundle_path(bundle)
    assert verdict["ok"] is True
    assert "gem_brochure_pack" in view._card_widgets

    # Live SpeedStartBus channel table updates when a message publishes
    model.bus.publish("graph.dataset", "graphs", {"series": [1, 2, 3]})
    rows = [list(row) for row in view.bus_store]
    graph_row = next(r for r in rows if r[0] == "graph.dataset")
    assert graph_row[1] == "1"
    assert graph_row[2] == "graphs"
    assert len(graph_row[4]) == 16

    # Interactive On-Screen Tutorial stepper
    st1 = view.select_tutorial("publisher_brochure")
    assert st1["step_number"] == 1
    assert view.tut_prev_btn.get_sensitive() is False
    st2 = view.step_tutorial_next()
    assert st2["step_number"] == 2
    assert view.tut_prev_btn.get_sensitive() is True
    st1_back = view.step_tutorial_prev()
    assert st1_back["step_number"] == 1


# ---------------------------------------------------------------------------
# D. USB Appliance Packager Integration with SpeedStart Bundles
# ---------------------------------------------------------------------------


def test_usb_bundle_stages_verifies_and_detects_tampered_speedstart(tmp_path: pathlib.Path) -> None:
    valid_bundle = tmp_path / "brochure_pack.gemss.zip"
    build_speedstart_bundle(valid_bundle, _sample_manifest_meta(), _sample_files_map())

    # Reject invalid/tampered SpeedStart bundle BEFORE staging any files
    bad_bundle = tmp_path / "bad_pack.gemss.zip"
    with zipfile.ZipFile(valid_bundle, "r") as src, zipfile.ZipFile(bad_bundle, "w") as dst:
        for zi in src.infolist():
            raw = src.read(zi.filename)
            if zi.filename == "assets/template.txt":
                raw = b"tampered"
            dst.writestr(zi, raw)

    with tempfile.TemporaryDirectory(prefix="gem_usb_ss_") as td:
        blocked_target = pathlib.Path(td) / "should_not_exist"
        with pytest.raises(ValueError, match="failed verification"):
            stage_usb_appliance(
                blocked_target,
                mode="unified",
                dry_run=False,
                allow_temp_test_target=True,
                run_ci_proof=False,
                speedstart_bundles=[bad_bundle],
            )
        assert not blocked_target.exists()

        target = pathlib.Path(td) / "nuclide-speedstart-usb"
        dry = stage_usb_appliance(
            target,
            mode="unified",
            dry_run=True,
            allow_temp_test_target=True,
            run_ci_proof=False,
            speedstart_bundles=[valid_bundle],
        )
        assert dry["ok"] is True
        assert len(dry["speedstart_bundles"]) == 1
        assert dry["speedstart_bundles"][0]["file"] == "speedstart/brochure_pack.gemss.zip"
        assert not target.exists()

        staged = stage_usb_appliance(
            target,
            mode="unified",
            dry_run=False,
            allow_temp_test_target=True,
            run_ci_proof=False,
            speedstart_bundles=[valid_bundle],
        )
        assert staged["ok"] is True
        staged_zip = target / "speedstart" / "brochure_pack.gemss.zip"
        assert staged_zip.is_file()
        sums_txt = (target / "SHA384SUMS.usb").read_text(encoding="utf-8")
        assert "speedstart/brochure_pack.gemss.zip" in sums_txt

        ver = verify_usb_appliance(target)
        assert ver["ok"] is True
        assert len(ver["speedstart_verification"]) == 1
        assert ver["speedstart_verification"][0]["ok"] is True

        # 1-byte tamper on staged SpeedStart bundle fails offline USB verification loudly
        buf = bytearray(staged_zip.read_bytes())
        buf[-1] ^= 0xFF
        staged_zip.write_bytes(bytes(buf))
        ver_bad = verify_usb_appliance(target)
        assert ver_bad["ok"] is False
        assert any("tamper" in e.lower() for e in ver_bad["errors"])
