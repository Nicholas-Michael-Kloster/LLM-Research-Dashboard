"""Tests for detached Ed25519 release signing on GEM App Center and Software Updater (R1)."""
from __future__ import annotations

import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Iterator

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    GemAppStoreRegistry,
    StoreAppEntry,
    atomic_write_json,
    seal_catalog_document,
)
from caustic.gem_release_signing import (
    DEFAULT_KEY_ID,
    DETACHED_SIG_CONTRACT,
    PINNED_RELEASE_PUBKEY_B64,
    RELEASE_PUBKEY_PATH,
    decode_ed25519_pubkey_b64,
    load_pinned_pubkey_b64,
    main as signing_cli_main,
    sign_detached_ed25519_bytes,
    sign_detached_ed25519_file,
    verify_detached_ed25519_bytes,
    verify_detached_ed25519_file,
)
from caustic.gem_software_updater import (
    BUNDLED_CHANNEL_MANIFEST_PATH,
    GemSoftwareUpdater,
    UPDATER_CONTRACT,
    compute_manifest_sha384,
    sign_ed25519_payload,
)


def _generate_ephemeral_keypair() -> tuple[str, str]:
    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_b64 = base64.b64encode(pub_raw).decode("ascii")
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return priv_pem, pub_b64


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _serve_dir(directory: Path) -> tuple[ThreadingHTTPServer, str, threading.Thread]:
    handler = partial(_QuietHandler, directory=str(directory))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{port}", th


def test_pinned_pubkey_matches_data_file_and_hygiene() -> None:
    assert RELEASE_PUBKEY_PATH.is_file()
    disk_pub = RELEASE_PUBKEY_PATH.read_text(encoding="utf-8").strip()
    assert disk_pub == PINNED_RELEASE_PUBKEY_B64
    assert load_pinned_pubkey_b64() == PINNED_RELEASE_PUBKEY_B64
    raw_pub = decode_ed25519_pubkey_b64(PINNED_RELEASE_PUBKEY_B64)
    assert len(raw_pub) == 32

    src_signing = (Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_release_signing.py").read_text(encoding="utf-8")
    assert "\u2014" not in src_signing


def test_bundled_catalog_and_channel_verify_both_backends() -> None:
    for target in (BUNDLED_CATALOG_PATH, BUNDLED_CHANNEL_MANIFEST_PATH):
        assert target.is_file()
        assert Path(f"{target}.sig").is_file()

        res_crypto = verify_detached_ed25519_file(target)
        assert res_crypto["ok"] is True, res_crypto
        assert res_crypto["pinned"] is True
        assert res_crypto["key_id"] == DEFAULT_KEY_ID
        assert res_crypto["contract"] == DETACHED_SIG_CONTRACT
        assert res_crypto["constitutional"]["advisory_only"] is True
        assert res_crypto["constitutional"]["clinical_action_authorized"] is False

        res_pure = verify_detached_ed25519_file(target, force_pure_python=True)
        assert res_pure["ok"] is True, res_pure
        assert res_pure["verifier"] == "stdlib-rfc8032-ed25519"
        assert res_pure["pinned"] is True


def test_fail_closed_tamper_missing_corrupt_and_unpinned_key(tmp_path: Path) -> None:
    priv_pem, custom_pub_b64 = _generate_ephemeral_keypair()
    payload_file = tmp_path / "sample.json"
    payload_bytes = b'{"hello":"world","epoch":1}\n'
    payload_file.write_bytes(payload_bytes)

    key_file = tmp_path / "ephemeral.key"
    key_file.write_text(priv_pem, encoding="utf-8")
    sign_res = sign_detached_ed25519_file(payload_file, privkey_path=key_file)
    assert sign_res["ok"] is True
    sig_file = Path(f"{payload_file}.sig")
    assert sig_file.is_file()

    # 1. Unpinned key MUST fail closed unless allow_custom_pubkey=True
    res_unpinned_default = verify_detached_ed25519_file(payload_file)
    assert res_unpinned_default["ok"] is False

    res_unpinned_supplied = verify_detached_ed25519_file(
        payload_file,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=False,
    )
    assert res_unpinned_supplied["ok"] is False
    assert "Unpinned" in res_unpinned_supplied["error"]

    # 2. Explicit allow_custom_pubkey=True succeeds for both backends
    res_custom_ok = verify_detached_ed25519_file(
        payload_file,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=True,
    )
    assert res_custom_ok["ok"] is True
    assert res_custom_ok["pinned"] is False
    assert verify_detached_ed25519_file(
        payload_file,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=True,
        force_pure_python=True,
    )["ok"] is True

    # 3. Tampered payload (even 1 byte) fails closed
    tampered = tmp_path / "tampered.json"
    tampered.write_bytes(b'{"hello":"world","epoch":2}\n')
    assert verify_detached_ed25519_file(
        tampered,
        sig_path=sig_file,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=True,
    )["ok"] is False

    # 4. Corrupted signature JSON / corrupted signature bytes fails closed
    corrupt_sig = tmp_path / "corrupt.sig"
    corrupt_sig.write_text("{not-json", encoding="utf-8")
    assert verify_detached_ed25519_file(
        payload_file,
        sig_path=corrupt_sig,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=True,
    )["ok"] is False

    env = json.loads(sig_file.read_text(encoding="utf-8"))
    raw_sig = bytearray(base64.b64decode(env["signature_b64"]))
    raw_sig[0] ^= 0xFF
    env["signature_b64"] = base64.b64encode(bytes(raw_sig)).decode("ascii")
    bad_sig_bytes = tmp_path / "bad_bytes.sig"
    bad_sig_bytes.write_text(json.dumps(env), encoding="utf-8")
    assert verify_detached_ed25519_file(
        payload_file,
        sig_path=bad_sig_bytes,
        expected_pubkey_b64=custom_pub_b64,
        allow_custom_pubkey=True,
    )["ok"] is False

    # 5. Missing .sig file fails closed
    missing_sig = tmp_path / "missing.sig"
    assert verify_detached_ed25519_file(payload_file, sig_path=missing_sig)["ok"] is False


def test_cli_verify_and_pubkey_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert signing_cli_main(["pubkey", "--json"]) == 0
    pub_out = json.loads(capsys.readouterr().out)
    assert pub_out["pubkey_b64"] == PINNED_RELEASE_PUBKEY_B64

    assert signing_cli_main(["verify", str(BUNDLED_CATALOG_PATH), "--json"]) == 0
    ver_cat = json.loads(capsys.readouterr().out)
    assert ver_cat["ok"] is True

    assert signing_cli_main(["verify", str(BUNDLED_CHANNEL_MANIFEST_PATH), "--json"]) == 0
    ver_ch = json.loads(capsys.readouterr().out)
    assert ver_ch["ok"] is True

    # Tampered copy of store_catalog.json checked against real .sig MUST return exit 2
    tampered_cat = tmp_path / "store_catalog.json"
    tampered_cat.write_bytes(BUNDLED_CATALOG_PATH.read_bytes() + b" ")
    rc_bad = signing_cli_main([
        "verify",
        str(tampered_cat),
        "--sig",
        str(Path(f"{BUNDLED_CATALOG_PATH}.sig")),
        "--json",
    ])
    assert rc_bad == 2
    bad_out = json.loads(capsys.readouterr().out)
    assert bad_out["ok"] is False


def test_registry_verify_integrity_and_remote_sync_fail_closed(tmp_path: Path) -> None:
    # 1. Default bundled catalog passes full SHA-384 + pinned Ed25519 audit
    reg = GemAppStoreRegistry(store_root=tmp_path / "store_default")
    integ = reg.verify_integrity()
    assert integ["ok"] is True, integ
    assert integ["bundled_catalog_ed25519_verified"] is True
    assert integ["checks"]["bundled_catalog"]["ed25519_verified"] is True

    # 2. Custom bundled catalog without .sig fails when require_signature=True
    custom_cat = tmp_path / "custom_cat.json"
    doc = seal_catalog_document(
        [
            StoreAppEntry(
                app_id="orbit_lab",
                title="Orbit Lab",
                version="1.0.0",
                category="Science & Bio",
                description="Test optional app.",
                launch_url="https://example.org/orbit",
            )
        ],
        epoch=12,
    )
    atomic_write_json(custom_cat, doc)
    reg_custom = GemAppStoreRegistry(store_root=tmp_path / "store_custom", bundled_catalog_path=custom_cat)
    assert reg_custom.verify_integrity()["ok"] is True
    assert reg_custom.verify_integrity(require_signature=True)["ok"] is False

    # 3. Remote HTTP feed without .sig MUST fail closed and NOT write synced_catalog.json
    feed_dir = tmp_path / "http_feed"
    feed_dir.mkdir()
    remote_cat = feed_dir / "store_catalog.json"
    atomic_write_json(remote_cat, doc)
    srv, base_url, _th = _serve_dir(feed_dir)
    try:
        res_missing = reg.sync_catalog(feed_url=f"{base_url}/store_catalog.json")
        assert res_missing["ok"] is False
        assert res_missing["ed25519_verified"] is False
        assert not reg.synced_catalog_path.exists()

        # 4. Signed with an unpinned key -> remote sync MUST fail closed by default
        priv_pem, custom_pub_b64 = _generate_ephemeral_keypair()
        env = sign_detached_ed25519_bytes(remote_cat.read_bytes(), priv_pem, target_name="store_catalog.json")
        (feed_dir / "store_catalog.json.sig").write_text(json.dumps(env), encoding="utf-8")
        res_unpinned = reg.sync_catalog(feed_url=f"{base_url}/store_catalog.json")
        assert res_unpinned["ok"] is False
        assert not reg.synced_catalog_path.exists()

        # 5. Explicit allow_custom_pubkey=True with matching trusted_pubkey_b64 succeeds
        res_ok = reg.sync_catalog(
            feed_url=f"{base_url}/store_catalog.json",
            trusted_pubkey_b64=custom_pub_b64,
            allow_custom_pubkey=True,
        )
        assert res_ok["ok"] is True, res_ok
        assert res_ok["ed25519_verified"] is True
        assert reg.synced_catalog_path.is_file()

        # 6. Tampering JSON after signing fails closed on a fresh registry
        reg2 = GemAppStoreRegistry(store_root=tmp_path / "store_fresh")
        remote_cat.write_bytes(remote_cat.read_bytes() + b"\n")
        res_tampered = reg2.sync_catalog(
            feed_url=f"{base_url}/store_catalog.json",
            trusted_pubkey_b64=custom_pub_b64,
            allow_custom_pubkey=True,
        )
        assert res_tampered["ok"] is False
        assert not reg2.synced_catalog_path.exists()
    finally:
        srv.shutdown()
        srv.server_close()


def test_updater_pinned_migration_bundled_sig_and_no_http200_fallback(tmp_path: Path) -> None:
    # 1. Legacy state.json with empty trusted_pubkey_b64 migrates to PINNED_RELEASE_PUBKEY_B64
    upd_root = tmp_path / "upd_migrate"
    upd_root.mkdir()
    (upd_root / "state.json").write_text(
        json.dumps({"channel": "stable", "trusted_pubkey_b64": ""}),
        encoding="utf-8",
    )
    upd = GemSoftwareUpdater(updater_root=upd_root)
    assert upd.get_settings()["trusted_pubkey_b64"] == PINNED_RELEASE_PUBKEY_B64

    # Explicit custom key stays preserved
    upd_custom_root = tmp_path / "upd_custom"
    upd_custom_root.mkdir()
    _priv, custom_pub = _generate_ephemeral_keypair()
    (upd_custom_root / "state.json").write_text(
        json.dumps({"channel": "stable", "trusted_pubkey_b64": custom_pub, "allow_custom_pubkey": True}),
        encoding="utf-8",
    )
    upd_custom = GemSoftwareUpdater(updater_root=upd_custom_root)
    assert upd_custom.get_settings()["trusted_pubkey_b64"] == custom_pub

    # 2. Bundled update_channel.json + .sig passes check_for_updates and verify_bundled_signature
    sig_chk = upd.verify_bundled_signature()
    assert sig_chk["ok"] is True, sig_chk
    assert sig_chk["pinned"] is True

    chk_bundled = upd.check_for_updates(manifest_source=BUNDLED_CHANNEL_MANIFEST_PATH)
    assert chk_bundled["ok"] is True, chk_bundled
    assert chk_bundled["manifest_summary"]["detached_sig_verified"] is True
    assert chk_bundled["manifest_summary"]["ed25519_verified"] is True

    # 3. Remote HTTP 200 feed MUST NEVER fall back to bundled manifest on missing/invalid signature
    http_dir = tmp_path / "upd_http"
    http_dir.mkdir()
    remote_manifest = {
        "contract": UPDATER_CONTRACT,
        "publisher": "Nuclide Research",
        "repository": "Nicholas-Michael-Kloster/LLM-Research-Dashboard",
        "channel": "stable",
        "epoch": 99,
        "version": "9.9.9",
        "git_sha": "abcdef1",
        "released_at": "2027-01-01T20:00:00Z",
        "min_python": "3.10",
        "security_advisory": False,
        "release_notes": ["Remote signed test"],
        "artifacts": {},
        "constitutional": {"advisory_only": True, "clinical_action_authorized": False},
    }
    remote_manifest["manifest_sha384"] = compute_manifest_sha384(remote_manifest)
    manifest_file = http_dir / "update_channel.json"
    atomic_write_json(manifest_file, remote_manifest)

    srv, base_url, _th = _serve_dir(http_dir)
    try:
        # 3a. HTTP 200 unsigned JSON + 404 .sig -> MUST fail closed (no offline fallback!)
        res_unsigned = upd.check_for_updates(
            manifest_source=f"{base_url}/update_channel.json",
            offline_fallback=True,
        )
        assert res_unsigned["ok"] is False
        assert res_unsigned.get("used_offline_fallback") is not True

        # 3b. HTTP 200 invalid JSON -> MUST fail closed (no offline fallback!)
        bad_json_file = http_dir / "broken.json"
        bad_json_file.write_text("{broken json", encoding="utf-8")
        res_broken = upd.check_for_updates(
            manifest_source=f"{base_url}/broken.json",
            offline_fallback=True,
        )
        assert res_broken["ok"] is False
        assert res_broken.get("used_offline_fallback") is not True

        # 3c. HTTP 200 JSON signed with custom key -> rejected without allow_custom_pubkey=True
        priv_pem, pub_b64 = _generate_ephemeral_keypair()
        sig_env = sign_detached_ed25519_bytes(manifest_file.read_bytes(), priv_pem, target_name="update_channel.json")
        (http_dir / "update_channel.json.sig").write_text(json.dumps(sig_env), encoding="utf-8")
        res_unpinned = upd.check_for_updates(
            manifest_source=f"{base_url}/update_channel.json",
            offline_fallback=True,
        )
        assert res_unpinned["ok"] is False
        assert res_unpinned.get("used_offline_fallback") is not True

        # 3d. Configured custom key + allow_custom_pubkey=True succeeds
        upd.update_settings(trusted_pubkey_b64=pub_b64, allow_custom_pubkey=True)
        res_signed_ok = upd.check_for_updates(
            manifest_source=f"{base_url}/update_channel.json",
            offline_fallback=True,
        )
        assert res_signed_ok["ok"] is True, res_signed_ok
        assert res_signed_ok["manifest_summary"]["detached_sig_verified"] is True

        # 3e. Inline ed25519_sig fallback when .sig absent on HTTP 200
        inline_dir = tmp_path / "upd_inline"
        inline_dir.mkdir()
        inline_m = dict(remote_manifest)
        inline_m["epoch"] = 100
        body_bytes = json.dumps(
            {k: v for k, v in inline_m.items() if k not in ("manifest_sha384", "ed25519_sig")},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        inline_m["ed25519_sig"] = sign_ed25519_payload(body_bytes, priv_pem)
        inline_m["manifest_sha384"] = compute_manifest_sha384(inline_m)
        atomic_write_json(inline_dir / "inline_channel.json", inline_m)
        srv2, base_url2, _th2 = _serve_dir(inline_dir)
        try:
            res_inline = upd.check_for_updates(
                manifest_source=f"{base_url2}/inline_channel.json",
                offline_fallback=True,
            )
            assert res_inline["ok"] is True, res_inline
            assert res_inline["manifest_summary"]["ed25519_verified"] is True
        finally:
            srv2.shutdown()
            srv2.server_close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_updater_file_uri_with_adjacent_sig_fails_closed(tmp_path: Path) -> None:
    """Regression test: file:// URI with adjacent .sig must verify signature and fail closed on tamper."""
    upd = GemSoftwareUpdater(updater_root=tmp_path / "upd_file_uri")
    tampered_manifest = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    tampered_manifest["version"] = "9.9.9"
    tampered_manifest["manifest_sha384"] = compute_manifest_sha384(tampered_manifest)

    target_json = tmp_path / "update_channel.json"
    atomic_write_json(target_json, tampered_manifest)
    Path(f"{target_json}.sig").write_bytes(Path(f"{BUNDLED_CHANNEL_MANIFEST_PATH}.sig").read_bytes())

    res = upd.check_for_updates(manifest_source=target_json.as_uri(), offline_fallback=False)
    assert res["ok"] is False, f"file:// URI bypassed adjacent .sig verification: {res}"

