"""Black-box acceptance tests for Repo Helix (`repo_helix`) and 197-Repository GEM App Store."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import urllib.error
import urllib.request

import pytest

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    STORE_CATEGORIES,
    GemAppStoreRegistry,
    verify_catalog_document,
)
from caustic.gem_icon_packs import (
    GEM_ICON_PACKS,
    render_packed_app_icon,
)
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.gem_release_signing import (
    DEFAULT_KEY_ID,
    DETACHED_SIG_CONTRACT,
    verify_detached_ed25519_file,
)
from caustic.gem_repo_helix import (
    CLI_REPO_COMMANDS,
    CONSTITUTIONAL_FLAGS,
    DIGEST_CATEGORY_STRANDS,
    PUBLIC_REPO_BY_ID,
    PUBLIC_REPO_SPECS,
    REPO_HELIX_ICON_MOTIFS,
    GemRepoHelixServer,
    RepoHelixEngine,
    build_repo_helix_bundles,
    install_local_repo_helix_catalog,
    load_local_helix_index_report,
    resolve_repo_helix_motif,
    run_repo_workbench,
    validate_private_dir_and_file,
    verify_repo_helix_sympy_proofs,
)
from caustic.gem_software_updater import BUNDLED_CHANNEL_MANIFEST_PATH, validate_channel_manifest
from caustic.gem_store_apps_100 import STORE_EXPANSION_APPS
from caustic.gem_vtg_shaders import SHADER_CORPUS_NAMES
from caustic.speedstart_bundle import verify_speedstart_bundle


ROOT = Path(__file__).resolve().parent.parent

# Constructed dynamically so zero restricted substrings appear literally in test code.
_BANNED_PUBLIC_FRAGMENTS: tuple[str, ...] = (
    "/home/" + "cowboy",
    "/media/" + "cowboy",
    "gd" + "rive:",
    "Nicholas" + "-Kloster/",
    "poetry" + "-archive",
)
_REMOTE_SCHEME = "gd" + "rive:"

_EXPECTED_CONSTITUTIONAL: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


def _build_synthetic_197_census(
    tmp_path: Path,
    *,
    local_git_repo: Path | None = None,
) -> dict[str, dict[str, object]]:
    """Build a synthetic 197-entry census matching the 9 strand counts [69,45,31,18,15,10,4,4,1]."""
    census: dict[str, dict[str, object]] = {}
    pub_per_strand = {s.strand_idx: 0 for s in DIGEST_CATEGORY_STRANDS}

    for spec in PUBLIC_REPO_SPECS:
        pub_per_strand[spec.strand_idx] += 1
        gh_url = (
            spec.launch_url
            if spec.launch_url.startswith("https://github.com/Nicholas-Michael-Kloster/")
            else f"https://github.com/Nicholas-Michael-Kloster/{spec.repo_key}"
        )
        census[spec.repo_key] = {
            "name": spec.title,
            "category": spec.digest_category,
            "sources": ["github_public"],
            "gh_private": False,
            "gh_url": gh_url,
            "gh_desc": spec.description,
            "primary_path": str(local_git_repo) if (local_git_repo and spec.app_id == "cerotto") else "",
            "locations": [],
            "meta": {"langs": ["Python"], "commits": 12, "dirty": 0, "ahead": 0, "behind": 0},
        }

    collision_emitted = False
    for strand in DIGEST_CATEGORY_STRANDS:
        needed = strand.expected_local_count - pub_per_strand[strand.strand_idx]
        for idx in range(needed):
            if not collision_emitted and strand.strand_idx == 1:
                repo_key = "everyome"
                collision_emitted = True
            else:
                repo_key = f"synth_priv_s{strand.strand_idx}_{idx:02d}"
            is_remote_only = (idx % 3 == 0)
            local_p = "" if is_remote_only else str(tmp_path / "synth_repos" / repo_key)
            locs = (
                [{"source": "cloud_mirror", "path": f"{_REMOTE_SCHEME}synthetic_mirror/{repo_key}"}]
                if is_remote_only
                else [{"source": "local_ws", "path": local_p}]
            )
            census[repo_key] = {
                "name": f"Synthetic Private {repo_key}",
                "category": strand.digest_category,
                "sources": ["local_ws"],
                "gh_private": True,
                "gh_url": "",
                "digest": f"Synthetic private workbench node {repo_key} for strand {strand.strand_idx}.",
                "primary_path": local_p,
                "locations": locs,
                "meta": {"langs": ["Python", "C"], "commits": 5 + idx, "dirty": 0, "ahead": 0, "behind": 0},
            }

    assert len(census) == 197
    return census


def _http_json(
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    payload: dict[str, object] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    headers: dict[str, str] = {}
    if token is not None:
        headers["X-Helix-Token"] = token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, json.loads(raw)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        hdrs = {k.lower(): v for k, v in err.headers.items()}
        parsed = json.loads(raw) if raw.strip().startswith("{") else {"raw": raw}
        return err.code, hdrs, parsed


# ---------------------------------------------------------------------------
# 1. Public Catalog Sanitization & Ed25519 Signature (R2, R4) [M2]
# ---------------------------------------------------------------------------

def test_m2_public_catalog_209_ed25519_sanitized_and_channel_synced() -> None:
    raw_text = BUNDLED_CATALOG_PATH.read_text(encoding="utf-8")
    assert "\u2014" not in raw_text
    for frag in _BANNED_PUBLIC_FRAGMENTS:
        assert frag not in raw_text, f"Banned fragment leaked in store_catalog.json: {frag!r}"

    raw = json.loads(raw_text)
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    entries = ver["entries"]
    # 70 public safe repo apps + 1 repo_helix + 101 STORE_EXPANSION_APPS + 37 utility/external = 209
    assert len(entries) == 209

    for k, expected in _EXPECTED_CONSTITUTIONAL.items():
        assert raw["constitutional"][k] is expected

    by_id = {e.app_id: e for e in entries}
    assert "repo_helix" in by_id
    assert by_id["repo_helix"].category in STORE_CATEGORIES
    assert by_id["repo_helix"].entry_kind == "command"
    assert by_id["repo_helix"].default_on_canvas is False

    for spec in PUBLIC_REPO_SPECS:
        assert spec.app_id in by_id, f"Missing public repo app: {spec.app_id}"
        assert by_id[spec.app_id].default_on_canvas is False
        assert by_id[spec.app_id].category in STORE_CATEGORIES

    for mirror_id in ("repo_ablation", "repo_lume", "repo_safeconvert", "repo_zoe", "repo_llm_research_dashboard"):
        assert mirror_id in by_id

    for exp_spec in STORE_EXPANSION_APPS:
        assert exp_spec.app_id in by_id

    for cli_id in CLI_REPO_COMMANDS:
        assert cli_id in by_id
        assert len(by_id[cli_id].launch_command) >= 1

    # Verify detached Ed25519 signatures on both store_catalog.json and update_channel.json
    for target in (BUNDLED_CATALOG_PATH, BUNDLED_CHANNEL_MANIFEST_PATH):
        res_crypto = verify_detached_ed25519_file(target)
        assert res_crypto["ok"] is True, res_crypto
        assert res_crypto["pinned"] is True
        assert res_crypto["key_id"] == DEFAULT_KEY_ID
        assert res_crypto["contract"] == DETACHED_SIG_CONTRACT

        res_pure = verify_detached_ed25519_file(target, force_pure_python=True)
        assert res_pure["ok"] is True, res_pure

    # Verify update_channel.json epoch & sha384 stay synchronized with store_catalog.json
    ch_raw = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    ok_ch, errs_ch, _ = validate_channel_manifest(ch_raw)
    assert ok_ch is True, errs_ch
    assert ch_raw["store_catalog_epoch"] == raw["epoch"]
    assert ch_raw["store_catalog_sha384"] == raw["catalog_sha384"]
    for k, expected in _EXPECTED_CONSTITUTIONAL.items():
        assert ch_raw["constitutional"][k] is expected


# ---------------------------------------------------------------------------
# 2. Fail-Closed 0600 Private Catalog, Collision Mapping & Isolation (R2)
# ---------------------------------------------------------------------------

def test_m1_install_local_0600_synthetic_197_and_fail_closed_index(tmp_path: Path) -> None:
    census = _build_synthetic_197_census(tmp_path)
    digest_path = tmp_path / "synthetic_census_197.json"
    digest_path.write_text(json.dumps(census, indent=2), encoding="utf-8")

    priv_dir = tmp_path / "gem_repo_helix_priv"
    res = install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)
    assert res["ok"] is True
    assert res["total_count"] == 197
    assert res["public_count"] == 70
    assert res["private_count"] == 127
    for k, expected in _EXPECTED_CONSTITUTIONAL.items():
        assert res["constitutional"][k] is expected

    priv_cat = priv_dir / "private_catalog.json"
    local_idx = priv_dir / "helix_local_index.json"
    assert stat.S_IMODE(priv_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(priv_cat.stat().st_mode) == 0o600
    assert stat.S_IMODE(local_idx.stat().st_mode) == 0o600

    # Verify synthetic "everyome" collision mapped safely to "repo_everyome"
    cat_doc = json.loads(priv_cat.read_text(encoding="utf-8"))
    ver_priv = verify_catalog_document(cat_doc)
    assert ver_priv["ok"] is True, ver_priv
    priv_ids = {e.app_id for e in ver_priv["entries"]}
    assert len(priv_ids) == 127
    assert "repo_everyome" in priv_ids
    assert "everyome" not in priv_ids
    assert "everyome" in GEM_APP_BY_ID

    rep_ok = load_local_helix_index_report(local_idx)
    assert rep_ok["ok"] is True
    assert rep_ok["status"] == "local_full"
    assert rep_ok["total_count"] == 197
    assert rep_ok["public_count"] == 70
    assert rep_ok["private_count"] == 127

    # Fail-closed check 1: insecure file mode 0o644
    os.chmod(local_idx, 0o644)
    perm_ok, perm_errs = validate_private_dir_and_file(local_idx)
    assert perm_ok is False and perm_errs
    rep_644 = load_local_helix_index_report(local_idx)
    assert rep_644["ok"] is False
    assert rep_644["status"] == "rejected_insecure"
    assert rep_644["total_count"] == 70
    os.chmod(local_idx, 0o600)

    # Fail-closed check 2: insecure directory mode 0o755
    os.chmod(priv_dir, 0o755)
    rep_755 = load_local_helix_index_report(local_idx)
    assert rep_755["ok"] is False
    assert rep_755["status"] == "rejected_insecure"
    assert rep_755["total_count"] == 70
    os.chmod(priv_dir, 0o700)

    # Fail-closed check 3: symlinked file rejected
    sym_idx = priv_dir / "sym_helix_local_index.json"
    sym_idx.symlink_to(local_idx)
    rep_sym = load_local_helix_index_report(sym_idx)
    assert rep_sym["ok"] is False
    assert rep_sym["status"] == "rejected_insecure"
    assert rep_sym["total_count"] == 70

    # Fail-closed check 4: SHA-384 tamper rejected
    tampered = json.loads(local_idx.read_text(encoding="utf-8"))
    tampered["total_count"] = 999
    local_idx.write_text(json.dumps(tampered), encoding="utf-8")
    os.chmod(local_idx, 0o600)
    rep_bad = load_local_helix_index_report(local_idx)
    assert rep_bad["ok"] is False
    assert rep_bad["status"] == "rejected_corrupt"
    assert rep_bad["total_count"] == 70


def test_m2_registry_private_0600_merge_fail_closed_and_monkeypatch_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import caustic.gem_app_store_registry as reg_mod

    census = _build_synthetic_197_census(tmp_path)
    digest_path = tmp_path / "synthetic_census_197.json"
    digest_path.write_text(json.dumps(census, indent=2), encoding="utf-8")

    priv_dir = tmp_path / "priv_store"
    install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)
    priv_cat = priv_dir / "private_catalog.json"

    # 1. Valid 0o700 dir + 0o600 file merges cleanly with public 209 -> 336 total catalog apps
    reg = GemAppStoreRegistry(
        store_root=tmp_path / "store",
        private_catalog_path=priv_cat,
    )
    merged = reg.load_store_catalog()
    assert len(merged) == 336
    assert "repo_helix" in merged
    assert "repo_everyome" in merged
    for spec in PUBLIC_REPO_SPECS:
        assert spec.app_id in merged

    integ = reg.verify_integrity()
    assert integ["ok"] is True
    assert integ["private_catalog"]["present"] is True
    assert integ["private_catalog"]["dir_0700_ok"] is True
    assert integ["private_catalog"]["mode_0600_ok"] is True
    assert integ["private_catalog"]["ok"] is True
    assert integ["private_catalog"]["app_count"] == 127

    hits = reg.search_inventory("repo_everyome")
    assert any(h["app_id"] == "repo_everyome" for h in hits)

    # 2. Fail-closed on 0o644 private file
    os.chmod(priv_cat, 0o644)
    assert len(reg.load_store_catalog()) == 209
    assert "repo_everyome" not in reg.load_store_catalog()
    integ_644 = reg.verify_integrity()
    assert integ_644["private_catalog"]["ok"] is False
    assert integ_644["private_catalog"]["mode_0600_ok"] is False
    os.chmod(priv_cat, 0o600)

    # 3. Fail-closed on 0o755 private dir
    os.chmod(priv_dir, 0o755)
    assert len(reg.load_store_catalog()) == 209
    integ_755 = reg.verify_integrity()
    assert integ_755["private_catalog"]["ok"] is False
    assert integ_755["private_catalog"]["dir_0700_ok"] is False
    os.chmod(priv_dir, 0o700)

    # 4. Fail-closed on symlinked private catalog
    sym_cat = priv_dir / "sym_private_catalog.json"
    sym_cat.symlink_to(priv_cat)
    reg_sym = GemAppStoreRegistry(store_root=tmp_path / "store_sym", private_catalog_path=sym_cat)
    assert len(reg_sym.load_store_catalog()) == 209
    assert reg_sym.verify_integrity()["private_catalog"]["ok"] is False

    # 5. DEFAULT_STORE_ROOT monkeypatch isolation (never reads ~/.local/share/gem-repo-helix/)
    monkeypatch.delenv("GEM_STORE_DISABLE_PRIVATE", raising=False)
    monkeypatch.setattr(reg_mod, "DEFAULT_STORE_ROOT", tmp_path / "monkeypatched_default_store")
    isolated_reg = GemAppStoreRegistry()
    assert len(isolated_reg.load_store_catalog()) == 209


# ---------------------------------------------------------------------------
# 3. RepoHelixEngine, SymPy & GemRepoHelixServer (R1)
# ---------------------------------------------------------------------------

def test_m1_repo_helix_engine_9_strands_kuramoto_kloster_and_public_fallback(tmp_path: Path) -> None:
    # Public fallback when local index is absent
    eng_pub = RepoHelixEngine(index_path=tmp_path / "missing_index.json", seed=20270102)
    snap_pub = eng_pub.state_snapshot()
    assert eng_pub.index_status == "public_fallback"
    assert snap_pub["telemetry"]["node_count"] == 70
    assert snap_pub["telemetry"]["public_count"] == 70
    assert snap_pub["telemetry"]["private_count"] == 0

    # Full 197-node synthetic index across exact 9 strand counts [69,45,31,18,15,10,4,4,1]
    census = _build_synthetic_197_census(tmp_path)
    digest_path = tmp_path / "census_197.json"
    digest_path.write_text(json.dumps(census), encoding="utf-8")
    priv_dir = tmp_path / "helix_priv"
    install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)

    eng1 = RepoHelixEngine(index_path=priv_dir / "helix_local_index.json", seed=20270102)
    eng2 = RepoHelixEngine(index_path=priv_dir / "helix_local_index.json", seed=20270102)
    snap0 = eng1.state_snapshot()
    assert eng1.index_status == "local_full"
    assert snap0["telemetry"]["node_count"] == 197
    strand_counts = [st["node_count"] for st in snap0["telemetry"]["strands"]]
    assert strand_counts == [69, 45, 31, 18, 15, 10, 4, 4, 1]

    # Kuramoto + Kloster step updates telemetry & keeps deterministic SHA-384 receipts
    snap1 = eng1.step(coupling_k=2.4, noise_eta=0.05, tau=0.08, steps=4)
    snap2 = eng2.step(coupling_k=2.4, noise_eta=0.05, tau=0.08, steps=4)
    assert snap1["canonical_sha384"] == snap2["canonical_sha384"]
    assert len(snap1["canonical_sha384"]) == 96
    t = snap1["telemetry"]
    assert t["tick"] == 4
    assert 0.0 <= t["r_order"] <= 1.0
    assert t["a_tau"] >= 1
    assert t["phi4"] > 0.0
    assert 0.0 <= t["k_band"] <= 1.0
    assert t["b2_state"] in ("idle", "adapt", "advance", "surpass")


def test_m1_repo_helix_sympy_proofs() -> None:
    proofs = verify_repo_helix_sympy_proofs()
    assert proofs["ok"] is True
    assert proofs["all_ok"] is True
    assert len(proofs["theorems"]) == 4
    for th in proofs["theorems"]:
        assert th["verified"] is True, th
        assert th["residual"] == "0", th
    assert len(proofs["receipt_sha384"]) == 96


def test_m1_repo_helix_server_auth_csp_endpoints_and_traversal_block(tmp_path: Path) -> None:
    census = _build_synthetic_197_census(tmp_path)
    digest_path = tmp_path / "census_srv.json"
    digest_path.write_text(json.dumps(census), encoding="utf-8")
    priv_dir = tmp_path / "srv_priv"
    install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)

    eng = RepoHelixEngine(index_path=priv_dir / "helix_local_index.json")
    bundle_root = tmp_path / "srv_bundles"
    srv = GemRepoHelixServer(eng, port=0, bundle_root=bundle_root)
    url = srv.start()
    try:
        base = f"http://127.0.0.1:{srv.port}"

        # Unauthenticated requests must fail with 403
        code_noauth, _, _ = _http_json(f"{base}/api/helix/state")
        assert code_noauth == 403
        code_root_noauth, _, _ = _http_json(f"{base}/")
        assert code_root_noauth == 403

        # HTML, CSS, JS assets enforce strict CSP & zero em dashes
        for path, ctype_frag in (("/", "text/html"), ("/helix.css", "text/css"), ("/helix.js", "application/javascript")):
            target = url if path == "/" else f"{base}{path}"
            with urllib.request.urlopen(target, timeout=5.0) as resp:
                assert resp.status == 200
                assert ctype_frag in resp.headers.get("Content-Type", "")
                csp = resp.headers.get("Content-Security-Policy", "")
                assert "default-src 'self'" in csp
                assert "frame-ancestors 'none'" in csp
                assert "object-src 'none'" in csp
                text = resp.read().decode("utf-8")
                assert "\u2014" not in text

        # State + Tick
        c_state, _, st_data = _http_json(f"{base}/api/helix/state", token=srv.token)
        assert c_state == 200 and st_data["ok"] is True
        assert st_data["telemetry"]["node_count"] == 197

        c_tick, _, tk_data = _http_json(
            f"{base}/api/helix/tick",
            method="POST",
            token=srv.token,
            payload={"coupling_k": 2.0, "tau": 0.08, "steps": 2},
        )
        assert c_tick == 200 and tk_data["telemetry"]["tick"] == 2

        # Repo detail must strip private local_path / remote paths
        c_repo, _, rp_data = _http_json(f"{base}/api/repo/repo_everyome", token=srv.token)
        assert c_repo == 200 and rp_data["ok"] is True
        assert "local_path" not in rp_data
        assert "gdrive_path" not in rp_data

        # Probe endpoint
        c_probe, _, pb_data = _http_json(
            f"{base}/api/repo/repo_everyome/probe",
            method="POST",
            token=srv.token,
            payload={"action": "probe"},
        )
        assert c_probe == 200 and pb_data["ok"] is True
        assert pb_data["read_only"] is True

        # Bundle build confined to bundle_root succeeds; outside path traversal fails with 400
        c_bnd, _, bnd_data = _http_json(
            f"{base}/api/repo/repo_helix/bundle",
            method="POST",
            token=srv.token,
            payload={},
        )
        assert c_bnd == 200 and bnd_data["ok"] is True and bnd_data["verified_count"] == 1
        assert Path(bnd_data["bundles"][0]["bundle_path"]).is_file()

        outside_dir = tmp_path / "outside_bundles"
        c_esc, _, esc_data = _http_json(
            f"{base}/api/repo/repo_helix/bundle",
            method="POST",
            token=srv.token,
            payload={"output_dir": str(outside_dir)},
        )
        assert c_esc == 400 and esc_data["ok"] is False

        c_trav, _, trav_data = _http_json(
            f"{base}/api/repo/repo_helix/bundle",
            method="POST",
            token=srv.token,
            payload={"output_dir": str(bundle_root / ".." / "escape")},
        )
        assert c_trav == 400 and trav_data["ok"] is False
    finally:
        srv.stop()


# ---------------------------------------------------------------------------
# 4. Per-App Workbenches, Bespoke Obsidian Icons & .gemss.zip Bundles (R3)
# ---------------------------------------------------------------------------

def test_m1_per_app_workbenches_read_only_git_probe_and_cli(tmp_path: Path) -> None:
    # Create an isolated temporary git repository to assert strictly read-only probing
    git_repo = tmp_path / "sample_git_repo"
    git_repo.mkdir()
    subprocess.run(["git", "init", str(git_repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(git_repo), "config", "user.name", "Test"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(git_repo), "config", "user.email", "test@example.invalid"], check=True, capture_output=True)
    (git_repo / "README.md").write_text("# Sample\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(git_repo), "add", "README.md"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(git_repo), "commit", "-m", "init"], check=True, capture_output=True)
    head_before = subprocess.run(
        ["git", "-C", str(git_repo), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    census = _build_synthetic_197_census(tmp_path, local_git_repo=git_repo)
    digest_path = tmp_path / "census_wb.json"
    digest_path.write_text(json.dumps(census), encoding="utf-8")
    priv_dir = tmp_path / "wb_priv"
    install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)
    eng = RepoHelixEngine(index_path=priv_dir / "helix_local_index.json")

    # Pick one representative node from each of the 9 category strands
    by_strand: dict[int, dict[str, object]] = {}
    for nd in eng.nodes:
        si = int(nd["strand_idx"])
        if si not in by_strand:
            by_strand[si] = nd
    assert len(by_strand) == 9

    for si in range(9):
        aid = str(by_strand[si]["app_id"])
        res = run_repo_workbench(aid, action="probe", engine=eng)
        assert res["ok"] is True, res
        assert res["read_only"] is True
        assert "category_probe" in res and res["category_probe"]["read_only"] is True
        assert "helix_telemetry" in res
        assert len(res["receipt_sha384"]) == 96

    # Probe the node pointing at our temporary git repo and verify zero mutation
    git_res = run_repo_workbench("cerotto", action="probe", engine=eng)
    assert git_res["ok"] is True
    assert git_res["git_probe"]["available"] is True
    assert git_res["git_probe"]["read_only"] is True
    assert git_res["git_probe"]["clean"] is True
    head_after = subprocess.run(
        ["git", "-C", str(git_repo), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    status_after = subprocess.run(
        ["git", "-C", str(git_repo), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert head_after == head_before
    assert status_after == ""

    # Flagship repo_helix workbench probe
    hx_res = run_repo_workbench("repo_helix", action="probe", engine=eng)
    assert hx_res["ok"] is True and hx_res["category_probe"]["node_count"] == 197

    # Native CLI action retains CLI metadata & executes cleanly (or degrades gracefully if binary not on PATH)
    cli_res = run_repo_workbench("aimap", action="cli", engine=eng)
    assert cli_res["action"] == "cli"
    assert cli_res["command"] == list(CLI_REPO_COMMANDS["aimap"])
    assert cli_res["ok"] is True


def test_m1_speedstart_bundles_public_helix_and_synthetic_private(tmp_path: Path) -> None:
    census = _build_synthetic_197_census(tmp_path)
    digest_path = tmp_path / "census_bnd.json"
    digest_path.write_text(json.dumps(census), encoding="utf-8")
    priv_dir = tmp_path / "bnd_priv"
    install_local_repo_helix_catalog(digest_path=digest_path, output_dir=priv_dir)

    out_dir = tmp_path / "bundles"
    targets = ["repo_helix", "cerotto", "pala", "repo_zoe", "repo_everyome", "synth_priv_s1_01"]
    rep = build_repo_helix_bundles(
        out_dir,
        app_ids=targets,
        include_private=True,
        index_path=priv_dir / "helix_local_index.json",
    )
    assert rep["ok"] is True, rep
    assert rep["built_count"] == len(targets)
    assert rep["verified_count"] == len(targets)
    for rec in rep["bundles"]:
        bp = Path(rec["bundle_path"])
        assert bp.is_file()
        assert stat.S_IMODE(bp.stat().st_mode) == 0o600
        ver = verify_speedstart_bundle(bp)
        assert ver["ok"] is True, ver


def test_m2_bespoke_obsidian_icons_5_looks_repo_helix_and_repo_apps() -> None:
    assert REPO_HELIX_ICON_MOTIFS["repo_helix"] == "repo_helix_braid"
    assert resolve_repo_helix_motif("repo_helix") == "repo_helix_braid"

    sample_ids = [
        ("repo_helix", "blue"),
        ("repo_ablation", "pink"),
        ("repo_lume", "pink"),
        ("repo_safeconvert", "blue"),
        ("repo_zoe", "pink"),
        ("repo_llm_research_dashboard", "blue"),
        ("cerotto", "pink"),
        ("pala", "blue"),
        ("repo_everyome", "blue"),
        ("synth_priv_s0_01", "pink"),
    ]
    for aid, acc in sample_ids:
        for pack in GEM_ICON_PACKS:
            surf = render_packed_app_icon(aid, acc, size=48, pack_id=pack.id)
            assert surf is not None and surf.get_width() == 48 and surf.get_height() == 48
            assert any(b != 0 for b in bytes(surf.get_data()))

    # Confirm repo_helix renders its bespoke braid icon rather than generic fallback diamond
    helix_surf = render_packed_app_icon("repo_helix", "blue", size=48, pack_id="presentation_obsidian")
    generic_surf = render_packed_app_icon("nonexistent_generic_placeholder_999", "blue", size=48, pack_id="presentation_obsidian")
    assert bytes(helix_surf.get_data()) != bytes(generic_surf.get_data())

    # All 70 PUBLIC_REPO_SPECS have valid motifs & render across all 5 looks
    assert len(PUBLIC_REPO_BY_ID) == 70
    for spec in PUBLIC_REPO_SPECS:
        assert spec.app_id in REPO_HELIX_ICON_MOTIFS
        for pack in GEM_ICON_PACKS:
            surf = render_packed_app_icon(spec.app_id, spec.accent, size=32, pack_id=pack.id)
            assert surf is not None and surf.get_width() == 32


# ---------------------------------------------------------------------------
# 5. Repo Guardrails (R4)
# ---------------------------------------------------------------------------

def test_m1_repo_guardrails_shader_corpus_flight_sim_and_hygiene() -> None:
    assert len(SHADER_CORPUS_NAMES) == 10

    flight_sim_lines = (ROOT / "src" / "caustic" / "gem_flight_sim.py").read_text(encoding="utf-8").splitlines()
    assert len(flight_sim_lines) < 9500

    helix_src = (ROOT / "src" / "caustic" / "gem_repo_helix.py").read_text(encoding="utf-8")
    assert "\u2014" not in helix_src
    for frag in _BANNED_PUBLIC_FRAGMENTS:
        assert frag not in helix_src, f"Banned fragment found in gem_repo_helix.py: {frag!r}"

    for k, expected in _EXPECTED_CONSTITUTIONAL.items():
        assert CONSTITUTIONAL_FLAGS[k] is expected


def test_gate2_challenger_regressions_tick_validation_tau_bounds_and_zero_steps(tmp_path: Path) -> None:
    eng = RepoHelixEngine(index_path=tmp_path / "missing_index.json", seed=20270102)

    # Defect 3: steps=0 must leave eng.tick == 0 and not advance tick by 1
    snap_zero = eng.step(coupling_k=0.0, noise_eta=0.0, steps=0)
    assert eng.tick == 0
    assert snap_zero["telemetry"]["tick"] == 0

    # Defect 2: step(tau_min=0.5) with tau_max omitted preserves tau_min < tau_max
    snap_tau = eng.step(tau_min=0.5)
    assert snap_tau["telemetry"]["tau_max"] > snap_tau["telemetry"]["tau_min"]
    if "kloster" in snap_tau:
        assert snap_tau["kloster"]["tau_max"] > snap_tau["kloster"]["tau_min"]

    # Defect 1: POST /api/helix/tick with invalid numeric/null inputs returns HTTP 400 JSON cleanly
    srv = GemRepoHelixServer(eng, port=0, bundle_root=tmp_path / "reg_bundles")
    srv.start()
    try:
        base = f"http://127.0.0.1:{srv.port}"
        for bad_payload in (
            {"coupling_k": "bad"},
            {"steps": None},
            {"steps": "abc"},
        ):
            code, _hdrs, body = _http_json(
                f"{base}/api/helix/tick",
                method="POST",
                token=srv.token,
                payload=bad_payload,
            )
            assert code == 400, f"Expected 400 for {bad_payload!r}, got {code}: {body}"
            assert body.get("ok") is False
    finally:
        srv.stop()
