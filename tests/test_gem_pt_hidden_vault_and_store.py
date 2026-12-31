"""End-to-end verification suite for:
  1. Native C99 Secure Vault Library (`libgem_secure_vault_vdi.so`):
     - POSIX mlock() + MADV_DONTDUMP + OPENSSL_cleanse()/explicit_bzero() secret buffers
     - NIST FIPS 203 ML-KEM-1024 (CNSA 2.0 KEM) keygen / encapsulate / decapsulate
     - NIST FIPS 204 ML-DSA-87 (CNSA 2.0 signature) keygen / sign / verify
     - Kloster A_tau(p), Phi_4(p), Shannon H_0(X) byte-uniformity verifier
     - Deterministic Per-Device Anti-Phishing VDI Geometric Seal (ARGB32 + Cairo)
  2. Presentation Team (.PTP) Headerless Cryptographic Hidden Vault (`gem_pt_hidden_vault.py`):
     - Valid 1990 PT 2.0 .PTP deck compatibility (`parse_pt2_ptp_manifest` + C99 `dri_storage_scan_ptp_tlv`)
     - Fixed 32 KiB zero-magic-header opaque compartment passing C99 Kloster uniformity audit
     - Dual-slot VeraCrypt-style Outer + Hidden plausible deniability
     - GF(256) Shamir 2-of-3 split-key custody across ML-KEM-1024, device_keyring, CAC 9D, and offline Share C
     - Key-committing AES-256-GCM + HMAC-SHA-384 tamper rejection & carrier drift detection
     - CNSA 2.0 Hybrid (ML-DSA-87 + Ed25519) passwordless server challenge-response
     - Separate-process 0600 AF_UNIX SO_PEERCRED password verifier oracle bridge
  3. Live CryptoGate CycloneDX 1.5 CBOM + 12-control audit + Ubuntu Lock Shield VDI Seal
  4. GEM App Store optional catalog entries for Cerotto Forensics & PALA Recovery (0 Canvas clutter).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import stat

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    GemAppStoreRegistry,
    verify_catalog_document,
)
from caustic.gem_defense_security import (
    generate_cryptogate_cbom,
    generate_cyclonedx_sbom,
    run_defense_security_audit,
)
from caustic.gem_formats.pt2_compiler import parse_pt2_ptp_manifest
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_password_vault import BackgroundPasswordVerifier
from caustic.gem_pt_hidden_vault import (
    COMPARTMENT_TOTAL_BYTES,
    DeviceRootKeystore,
    HiddenVaultAuthError,
    NativeSecureVaultKernel,
    PasswordVerifierSocketClient,
    PasswordVerifierSocketServer,
    create_cnsa2_hybrid_identity,
    create_ptp_hidden_vault,
    decode_recovery_share,
    encode_recovery_share,
    open_ptp_hidden_vault,
    render_antiphish_seal_cairo_surface,
    shamir_combine,
    shamir_split,
    sign_cnsa2_login_challenge,
    verify_cnsa2_login_challenge,
)
from caustic.gem_software_updater import BUNDLED_CHANNEL_MANIFEST_PATH, validate_channel_manifest
from caustic.gem_storage import GemStorageKernel
from caustic.gem_ubuntu_login import UBUNTU_LOGIN_CSS


def _drain_gtk(rounds: int = 8) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


# --------------------------------------------------------------------------- 1. C99 Kernel Tests


def test_c99_mlock_secbuf_cnsa2_pqc_entropy_and_vdi_seal() -> None:
    kernel = NativeSecureVaultKernel()
    assert kernel.abi_version == 0x01000000
    assert kernel.has_cnsa2_pqc() is True

    # SecureMemorySlot write -> read -> wipe -> destroy
    secret_payload = b"top-secret-dek-material-256bit!!"
    with kernel.open_secret_slot(capacity=256) as slot:
        slot.write(secret_payload)
        info_active = slot.info()
        assert info_active["length"] == len(secret_payload)
        assert info_active["wiped"] is False
        assert slot.read() == secret_payload
        assert kernel.ct_equal(slot.read(), secret_payload) is True
        assert kernel.ct_equal(slot.read(), b"X" * len(secret_payload)) is False

        slot.wipe()
        info_wiped = slot.info()
        assert info_wiped["length"] == 0
        assert info_wiped["wiped"] is True
        assert slot.read() == b""

    # NIST FIPS 203 ML-KEM-1024 roundtrip
    pub1, priv1 = kernel.mlkem1024_keygen()
    pub2, priv2 = kernel.mlkem1024_keygen()
    assert len(pub1) > 1000 and len(priv1) > 1000
    ct, ss_enc = kernel.mlkem1024_encapsulate(pub1)
    assert len(ct) == 1568 and len(ss_enc) == 32
    ss_dec = kernel.mlkem1024_decapsulate(priv1, ct)
    assert ss_dec == ss_enc
    # Implicit rejection under wrong ML-KEM private key yields distinct pseudo-random secret
    ss_wrong = kernel.mlkem1024_decapsulate(priv2, ct)
    assert ss_wrong != ss_enc

    # NIST FIPS 204 ML-DSA-87 roundtrip
    dsa_pub, dsa_priv = kernel.mldsa87_keygen()
    msg = b"GEM-CNSA2-FIPS204-TEST-TRANSCRIPT"
    sig = kernel.mldsa87_sign(dsa_priv, msg)
    assert len(sig) == 4627
    assert kernel.mldsa87_verify(dsa_pub, msg, sig) is True
    assert kernel.mldsa87_verify(dsa_pub, msg + b"!", sig) is False
    bad_sig = bytes([sig[0] ^ 0xFF]) + sig[1:]
    assert kernel.mldsa87_verify(dsa_pub, msg, bad_sig) is False

    # Kloster A_tau(p) & Shannon H_0(X) entropy verifier
    ent_rand = kernel.audit_entropy(secrets.token_bytes(16_384))
    assert ent_rand["uniform_pass"] is True
    assert ent_rand["shannon_h0_bits"] >= 7.85
    assert ent_rand["phi4_sharpness"] <= 0.030
    assert ent_rand["a_tau"] >= 200

    ent_biased = kernel.audit_entropy(b"PASSWORD_HEADER_JSON" * 800)
    assert ent_biased["uniform_pass"] is False
    assert ent_biased["shannon_h0_bits"] < 5.0

    # Deterministic Per-Device Anti-Phishing VDI Geometric Seal
    seed_a = secrets.token_bytes(32)
    seed_b = secrets.token_bytes(32)
    s1 = kernel.render_antiphish_seal(seed_a, width=72, height=72)
    s2 = kernel.render_antiphish_seal(seed_a, width=72, height=72)
    s3 = kernel.render_antiphish_seal(seed_b, width=72, height=72)
    assert s1["seal_code"].startswith("GEM-")
    assert s1["seal_code"] == s2["seal_code"]
    assert s1["argb32_sha384"] == s2["argb32_sha384"]
    assert s1["argb32_sha384"] != s3["argb32_sha384"]
    assert s1["aes_modal_flag"] is True
    assert s1["vdi_opcode_count"] >= 12

    surf, meta = render_antiphish_seal_cairo_surface(seed_a, width=64, height=64, kernel=kernel)
    assert surf.get_width() == 64 and surf.get_height() == 64
    assert meta["seal_code"] == s1["seal_code"]
    assert any(b != 0 for b in bytes(surf.get_data()))


# --------------------------------------------------------------------------- 2. GF(256) Shamir Split-Key Tests


def test_gf256_shamir_2of3_split_combine_and_recovery_codes() -> None:
    secret = secrets.token_bytes(32)
    shares = shamir_split(secret, threshold=2, total_shares=3)
    assert len(shares) == 3

    # Any 2 of 3 shares reconstruct exact secret
    assert shamir_combine([shares[0], shares[1]]) == secret
    assert shamir_combine([shares[0], shares[2]]) == secret
    assert shamir_combine([shares[1], shares[2]]) == secret

    # Single share rejected
    with pytest.raises(Exception):
        shamir_combine([shares[0]])

    # Offline recovery share encoding + checksum tamper rejection
    code = encode_recovery_share(shares[2])
    assert code.startswith("GEM-SHAMIR-V1-03-")
    assert decode_recovery_share(code) == shares[2]
    tampered = code[:-1] + ("0" if code[-1] != "0" else "F")
    with pytest.raises(HiddenVaultAuthError):
        decode_recovery_share(tampered)


# --------------------------------------------------------------------------- 3. Headerless .PTP Hidden Vault Tests


def test_ptp_headerless_dual_compartment_mlkem1024_recovery_and_tamper(tmp_path: Path) -> None:
    kernel = NativeSecureVaultKernel()
    dk_owner = DeviceRootKeystore(tmp_path / "device_owner.json", kernel=kernel)
    dk_other = DeviceRootKeystore(tmp_path / "device_attacker.json", kernel=kernel)

    # Create a CNSA 2.0 hybrid identity to store inside the hidden compartment
    identity = create_cnsa2_hybrid_identity(label="workstation-primary", origin="portal.nuclide.local", kernel=kernel)
    outer_data = {
        "vault_mode": "outer_decoy",
        "notes": "Quarterly engineering slide budget notes.",
        "entries": [{"site": "example-public.org", "username": "demo"}],
    }
    hidden_data = {
        "vault_mode": "hidden_primary",
        "personal_credentials": [
            {"site": "vault.internal.local", "username": "nkloster", "secret": "UltraSecret#99!"}
        ],
        "cnsa2_identity": identity["private_bundle"],
    }

    ptp_path = tmp_path / "Q4BOARD.PTP"
    created = create_ptp_hidden_vault(
        ptp_path,
        outer_payload=outer_data,
        outer_passphrase="OuterDeckPassphrase2026!",
        hidden_payload=hidden_data,
        hidden_passphrase="HiddenVaultPassphrase#2026!",
        device_keystore=dk_owner,
        custody_mode="ml_kem_1024",
        scrypt_n=16384,  # fast test parameter; production default is 65536
        kernel=kernel,
    )
    assert created["ok"] is True
    assert stat.S_IMODE(os.lstat(ptp_path).st_mode) == 0o600
    assert created["compartment_bytes"] == COMPARTMENT_TOTAL_BYTES
    assert created["entropy_audit"]["uniform_pass"] is True

    # 1. File opens as a valid 1990 Presentation Team 2.0 .PTP deck in BOTH Python & C99 TLV parsers!
    raw_ptp = ptp_path.read_bytes()
    parsed = parse_pt2_ptp_manifest(raw_ptp)
    assert parsed["actual_slide_count"] == 2
    assert parsed["declared_slide_count"] == 2
    assert parsed["trailing_bytes"] == 0

    stor_kernel = GemStorageKernel()
    scan = stor_kernel.scan_ptp_tlv(raw_ptp)
    assert scan["valid_tlv"] is True
    assert scan["has_pt2_header"] is True
    assert scan["slide_records"] == 2

    # 2. Zero cleartext headers or secrets anywhere in the raw .PTP binary!
    for forbidden in (b"PTV1", b"UltraSecret#99!", b"hidden_primary", b"outer_decoy", b"ML-DSA-87", b"cnsa2_identity"):
        assert forbidden not in raw_ptp

    # 3. Outer passphrase reveals ONLY outer decoy payload
    opened_outer = open_ptp_hidden_vault(
        ptp_path,
        passphrase="OuterDeckPassphrase2026!",
        slot="auto",
        device_keystore=dk_owner,
        custody_mode="ml_kem_1024",
        scrypt_n=16384,
        kernel=kernel,
    )
    assert opened_outer["ok"] is True
    assert opened_outer["slot"] == "outer"
    assert opened_outer["carrier_public_intact"] is True
    assert opened_outer["data"] == outer_data

    # 4. Hidden passphrase + owner ML-KEM-1024 device key unlocks hidden compartment
    opened_hidden = open_ptp_hidden_vault(
        ptp_path,
        passphrase="HiddenVaultPassphrase#2026!",
        slot="auto",
        device_keystore=dk_owner,
        custody_mode="ml_kem_1024",
        scrypt_n=16384,
        kernel=kernel,
    )
    assert opened_hidden["ok"] is True
    assert opened_hidden["slot"] == "hidden"
    assert opened_hidden["carrier_public_intact"] is True
    assert opened_hidden["data"]["personal_credentials"][0]["secret"] == "UltraSecret#99!"

    # 5. Stealing .PTP + knowing passphrase WITHOUT owner's ML-KEM-1024 device key FAILS CLOSED (0 bits!)
    with pytest.raises(HiddenVaultAuthError):
        open_ptp_hidden_vault(
            ptp_path,
            passphrase="HiddenVaultPassphrase#2026!",
            slot="hidden",
            device_keystore=dk_other,
            custody_mode="ml_kem_1024",
            scrypt_n=16384,
            kernel=kernel,
        )

    # 6. Offline Share C recovery succeeds even when the original device keystore is completely lost!
    recovery_code = created["hidden_receipt"]["recovery_share_code"]
    assert isinstance(recovery_code, str) and recovery_code.startswith("GEM-SHAMIR-V1-03-")
    recovered = open_ptp_hidden_vault(
        ptp_path,
        passphrase="HiddenVaultPassphrase#2026!",
        slot="hidden",
        device_keystore=None,
        recovery_share_code=recovery_code,
        scrypt_n=16384,
        kernel=kernel,
    )
    assert recovered["ok"] is True
    assert recovered["data"]["personal_credentials"][0]["secret"] == "UltraSecret#99!"

    # 7. Sign & verify CNSA 2.0 hybrid passwordless server challenge using unlocked identity
    nonce = secrets.token_bytes(32)
    signed = sign_cnsa2_login_challenge(
        opened_hidden["data"]["cnsa2_identity"],
        server_nonce=nonce,
        origin="portal.nuclide.local",
        kernel=kernel,
    )
    assert signed["mldsa87_sig_bytes"] == 4627
    assert signed["ed25519_sig_bytes"] == 64

    ver_ok = verify_cnsa2_login_challenge(
        identity["public_bundle"],
        signed,
        expected_nonce=nonce,
        expected_origin="portal.nuclide.local",
        kernel=kernel,
    )
    assert ver_ok["ok"] is True and ver_ok["decision"] == "MATCH"
    assert ver_ok["mldsa87_ok"] is True and ver_ok["ed25519_ok"] is True

    # Tampered origin, nonce, or either signature fails closed -> BYE
    ver_bad_origin = verify_cnsa2_login_challenge(
        identity["public_bundle"],
        signed,
        expected_nonce=nonce,
        expected_origin="evil.attacker.local",
        kernel=kernel,
    )
    assert ver_bad_origin["ok"] is False and ver_bad_origin["decision"] == "BYE"

    bad_signed = dict(signed)
    bad_signed["ed25519_sig_b64"] = signed["ed25519_sig_b64"][:-4] + "AAAA"
    ver_bad_ed = verify_cnsa2_login_challenge(
        identity["public_bundle"],
        bad_signed,
        expected_nonce=nonce,
        expected_origin="portal.nuclide.local",
        kernel=kernel,
    )
    assert ver_bad_ed["ok"] is False and ver_bad_ed["decision"] == "BYE"

    # 8. 1-bit tamper anywhere in the hidden compartment fails closed
    tampered_bytes = bytearray(raw_ptp)
    tampered_bytes[-200] ^= 0x01
    tampered_ptp = tmp_path / "TAMPERED.PTP"
    tampered_ptp.write_bytes(bytes(tampered_bytes))
    with pytest.raises(HiddenVaultAuthError):
        open_ptp_hidden_vault(
            tampered_ptp,
            passphrase="HiddenVaultPassphrase#2026!",
            slot="hidden",
            device_keystore=dk_owner,
            custody_mode="ml_kem_1024",
            scrypt_n=16384,
            kernel=kernel,
        )


def test_ptp_vault_cac9d_and_device_keyring_custody_modes(tmp_path: Path) -> None:
    kernel = NativeSecureVaultKernel()
    dk = DeviceRootKeystore(tmp_path / "dev_root.json", kernel=kernel)

    # Device keyring mode
    ptp_kr = tmp_path / "KEYRING.PTP"
    create_ptp_hidden_vault(
        ptp_kr,
        hidden_payload={"k": "device-keyring-ok"},
        hidden_passphrase="KeyringPassphrase2026!",
        device_keystore=dk,
        custody_mode="device_keyring",
        also_write_pts_slides=False,
        scrypt_n=16384,
        kernel=kernel,
    )
    res_kr = open_ptp_hidden_vault(
        ptp_kr,
        passphrase="KeyringPassphrase2026!",
        slot="hidden",
        device_keystore=dk,
        custody_mode="device_keyring",
        scrypt_n=16384,
        kernel=kernel,
    )
    assert res_kr["ok"] is True and res_kr["data"]["k"] == "device-keyring-ok"

    # Synthetic CAC Slot 9D RSA-OAEP-SHA-256 hardware wrap mode (zero physical card touches)
    rsa_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ptp_cac = tmp_path / "CAC9D.PTP"
    create_ptp_hidden_vault(
        ptp_cac,
        hidden_payload={"k": "cac-9d-hardware-ok"},
        hidden_passphrase="CacNineDPassphrase2026!",
        custody_mode="cac_9d",
        cac9d_public_key=rsa_priv.public_key(),
        also_write_pts_slides=False,
        scrypt_n=16384,
        kernel=kernel,
    )

    def _mock_cac9d_decrypt(ct: bytes) -> bytes:
        return rsa_priv.decrypt(
            ct,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    res_cac = open_ptp_hidden_vault(
        ptp_cac,
        passphrase="CacNineDPassphrase2026!",
        slot="hidden",
        custody_mode="cac_9d",
        cac9d_decrypt_fn=_mock_cac9d_decrypt,
        scrypt_n=16384,
        kernel=kernel,
    )
    assert res_cac["ok"] is True and res_cac["data"]["k"] == "cac-9d-hardware-ok"


# --------------------------------------------------------------------------- 4. Isolated AF_UNIX Oracle Bridge


def test_af_unix_0600_so_peercred_password_verifier_oracle(tmp_path: Path) -> None:
    verifier = BackgroundPasswordVerifier(
        db_path=tmp_path / "auth_vault.db",
        keyring_path=tmp_path / "verifier_pepper_keyring.json",
    )
    verifier.set_password("alice", "CorrectHorseBattery2026!")

    sock_path = tmp_path / "verifier.sock"
    srv = PasswordVerifierSocketServer(verifier, socket_path=sock_path)
    srv.start()
    try:
        assert stat.S_IMODE(os.lstat(sock_path).st_mode) == 0o600
        cli = PasswordVerifierSocketClient(socket_path=sock_path)
        assert cli.verify_password_oracle("alice", "CorrectHorseBattery2026!") == "MATCH"
        assert cli.verify_password_oracle("alice", "WrongPassword!") == "BYE"
        assert cli.verify_password_oracle("ghost", "CorrectHorseBattery2026!") == "BYE"
        st = cli.get_status()
        assert st["ok"] is True
        assert st["isolation"] == "af_unix_0600_so_peercred"
        assert st["total_records"] == 1
    finally:
        srv.stop()


# --------------------------------------------------------------------------- 5. CryptoGate CBOM & Defense Audit


def test_cryptogate_cbom_sbom_and_12_control_audit(tmp_path: Path) -> None:
    cbom_out = tmp_path / "gem_security_cbom.cdx.json"
    res = generate_cryptogate_cbom(out_path=cbom_out)
    assert res["ok"] is True
    assert res["bomFormat"] == "CycloneDX"
    assert res["specVersion"] == "1.5"
    assert res["cnsa2_pqc_live"] is True
    assert res["cnsa2_readiness_pct"] >= 80.0
    assert res["entropy_audit"]["uniform_pass"] is True
    assert stat.S_IMODE(os.lstat(cbom_out).st_mode) == 0o600

    names = {c["name"] for c in res["cbom"]["components"]}
    assert {"ML-KEM-1024", "ML-DSA-87", "AES-256-GCM", "SHA-384", "HMAC-SHA-384", "Ed25519"}.issubset(names)

    sbom_res = generate_cyclonedx_sbom()
    sbom_names = {c["name"] for c in sbom_res["sbom"]["components"]}
    assert "caustic/gem_pt_hidden_vault.py" in sbom_names
    assert "native/c99/libgem_secure_vault_vdi.so" in sbom_names

    audit = run_defense_security_audit(fs_directories=[tmp_path])
    by_id = {c["id"]: c for c in audit["controls"]}
    assert "ML-KEM-1024+ML-DSA-87" in by_id["SC-13"]["evidence"]
    assert "Presentation Team (.PTP)" in by_id["SC-28"]["evidence"]
    assert "CryptoGate-CNSA2" in by_id["CM-8"]["evidence"]


# --------------------------------------------------------------------------- 6. App Store Cerotto & PALA Tests


def test_app_store_cerotto_and_pala_optional_only_and_icons(tmp_path: Path) -> None:
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    assert ver["epoch"] >= 2

    by_id = {e.app_id: e for e in ver["entries"]}
    assert "cerotto" in by_id
    assert "pala" in by_id

    cerotto = by_id["cerotto"]
    pala = by_id["pala"]
    assert cerotto.category == "System & Privacy"
    assert cerotto.entry_kind == "command"
    assert cerotto.default_on_canvas is False
    assert "forensics" in cerotto.keywords

    assert pala.category == "System & Privacy"
    assert pala.entry_kind == "command"
    assert pala.default_on_canvas is False
    assert "recovery" in pala.keywords

    # Software updater manifest stays strictly synced with store_catalog.json
    ch = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    ok_ch, errs_ch, _ = validate_channel_manifest(ch)
    assert ok_ch, errs_ch
    assert ch["store_catalog_epoch"] == raw["epoch"]
    assert ch["store_catalog_sha384"] == raw["catalog_sha384"]

    # Both icons render crisply across all 5 GEM icon packs at 1x and 2x HiDPI
    for aid, acc in (("cerotto", "pink"), ("pala", "blue")):
        for pack in GEM_ICON_PACKS:
            for sc in (1, 2):
                surf = render_packed_app_icon(aid, acc, size=40, scale=sc, pack_id=pack.id)
                assert surf.get_width() == 40 * sc and surf.get_height() == 40 * sc
                assert any(b != 0 for b in bytes(surf.get_data()))

    # Lifecycle: available -> install (0 canvas push) -> offload -> restore
    reg = GemAppStoreRegistry(store_root=tmp_path / "store")
    for aid in ("cerotto", "pala"):
        assert reg.app_state(aid) == "available"
        inst = reg.install_store_app(aid)
        assert inst["ok"] is True and inst["added_to_canvas"] is False
        assert reg.app_state(aid) == "installed"
        off = reg.offload_app(aid)
        assert off["ok"] is True and reg.app_state(aid) == "offloaded"
        rest = reg.restore_app(aid)
        assert rest["ok"] is True and reg.app_state(aid) == "installed"


def test_gtk_ubuntu_shield_vdi_seal_and_app_store_cerotto_pala_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "background-color" not in UBUNTU_LOGIN_CSS.lower()
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available for GTK integration test.")

    from caustic import gem_app_store_view as store_mod
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    monkeypatch.setattr(store_mod, "OFFLOADED_STORE_PATH", tmp_path / "offloaded_apps.json")
    monkeypatch.setattr("caustic.gtk_app.load_prefs", lambda: {})
    monkeypatch.setattr("caustic.gtk_app.save_prefs", lambda _p: None)
    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")

    sess = CausticSession(session_dir=tmp_path / "sess_pt_vault")
    win = CausticWindow(sess)
    try:
        win.show_all()
        _drain_gtk(8)

        # 1. Installing Cerotto and PALA from App Store never adds them to user's Canvas!
        before_canvas = list(win._get_shell_prefs()["shell_canvas_icons"])
        for aid in ("cerotto", "pala"):
            res = win.install_store_app(aid)
            assert res["ok"] is True, res
            assert list(win._get_shell_prefs()["shell_canvas_icons"]) == before_canvas
            win.activate_shell_app(aid)
            _drain_gtk(3)

        # 2. Ubuntu Lock Shield popover renders live C99 Per-Device VDI Anti-Phishing Seal
        win.lock_gem_workspace("Verify VDI Anti-Phishing Seal")
        _drain_gtk(6)
        overlay = win.cac_lock_overlay
        overlay._open_security_popover(overlay.bottom_shield_btn)
        _drain_gtk(6)
        assert overlay._last_antiphish_seal_meta.get("seal_code", "").startswith("GEM-")
        assert overlay._last_antiphish_seal_meta.get("aes_modal_flag") is True
    finally:
        win.destroy()
        _drain_gtk(5)
