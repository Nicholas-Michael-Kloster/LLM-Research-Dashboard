"""Comprehensive tests for GEM's Ubuntu-Style Login Screen, Isolated SQLite Password Vault,
Background Peppered Verifier, True 2FA (CAC + Password), Brute-Force Lockout, & Tamper Seals."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import NameOID

from caustic.gem_auth_hardening import (
    AntiReplayChallengeCache,
    AuthLockoutGuard,
    AuthStorageSymlinkError,
    ProfileStoreIntegritySeal,
    SessionEpochManager,
    hash_password_v2,
    password_needs_rehash,
    verify_password_compat,
)
from caustic.gem_cac_verifier import (
    CacAuditLedger,
    parse_x509_certificate,
    verify_cac_hardware_possession,
)
from caustic.gem_cac_view import CAC_VIEW_CSS
from caustic.gem_password_vault import (
    BackgroundPasswordVerifier,
    CURRENT_FORMULA_VERSION,
)
from caustic.gem_profiles_app import GemProfileManager
from caustic.gem_ubuntu_login import UBUNTU_LOGIN_CSS, UbuntuGemLoginOverlay


def _make_ca_and_leaf(
    *,
    key_bits: int = 2048,
    cn: str = "SYNTHETIC.UBUNTU.CAC.9000099999",
) -> tuple[rsa.RSAPrivateKey, x509.Certificate, bytes, bytes, rsa.RSAPrivateKey, int]:
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Synthetic Lab PKI"),
        x509.NameAttribute(NameOID.COMMON_NAME, "Synthetic Root CA"),
    ])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=365)).not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=True, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=key_bits)
    leaf_serial = x509.random_serial_number()
    leaf_name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Synthetic Lab"),
        x509.NameAttribute(NameOID.COMMON_NAME, cn),
    ])
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name).issuer_name(ca_name).public_key(leaf_key.public_key())
        .serial_number(leaf_serial)
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    return (
        ca_key,
        ca_cert,
        ca_cert.public_bytes(Encoding.PEM),
        leaf_cert.public_bytes(Encoding.PEM),
        leaf_key,
        leaf_serial,
    )


def test_css_and_em_dash_hygiene() -> None:
    assert "background-color" not in UBUNTU_LOGIN_CSS.lower()
    assert "background-color" not in CAC_VIEW_CSS.lower()
    repo = Path(__file__).resolve().parents[1]
    for rel in (
        "src/caustic/gem_auth_hardening.py",
        "src/caustic/gem_password_vault.py",
        "src/caustic/gem_ubuntu_login.py",
        "src/caustic/gem_cac_view.py",
        "src/caustic/gem_cac_verifier.py",
        "src/caustic/gem_profiles_app.py",
        "src/caustic/gem_defense_security.py",
    ):
        txt = (repo / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {rel}"


def test_isolated_sqlite_password_vault_binary_oracle_and_pepper_rotation(tmp_path: Path) -> None:
    db_p = tmp_path / "auth_vault.db"
    kr_p = tmp_path / "verifier_pepper_keyring.json"
    ledger = CacAuditLedger(tmp_path / "audit.jsonl")
    verifier = BackgroundPasswordVerifier(db_path=db_p, keyring_path=kr_p)
    try:
        secret_pw = "UltraSecretPassphrase#2026!"
        stored = verifier.set_password("alice", secret_pw)
        assert stored["ok"] is True
        assert stored["pepper_epoch"] == 1
        assert stat.S_IMODE(os.lstat(db_p).st_mode) == 0o600
        assert stat.S_IMODE(os.lstat(kr_p).st_mode) == 0o600

        # Plaintext password NEVER exists anywhere inside SQLite DB or keyring!
        assert secret_pw.encode("utf-8") not in db_p.read_bytes()
        assert secret_pw.encode("utf-8") not in kr_p.read_bytes()

        # Binary oracle: wrong -> BYE; right -> MATCH (never leaks raw hash/salt/pepper)
        r_bad = verifier.verify_password_oracle("alice", "WrongGuess!")
        assert r_bad["ok"] is False and r_bad["verdict"] == "BYE"
        assert "salt" not in r_bad and "hash" not in r_bad

        r_ok = verifier.verify_password_oracle("alice", secret_pw)
        assert r_ok["ok"] is True and r_ok["verdict"] == "MATCH"

        # Zero-downtime pepper epoch rotation (1 -> 2 -> 3) WITHOUT plaintext passwords!
        rot1 = verifier.rotate_pepper_epoch(audit_ledger=ledger)
        assert rot1["ok"] is True and rot1["active_epoch"] == 2 and rot1["rewrapped_records"] == 1
        rot2 = verifier.rotate_pepper_epoch(audit_ledger=ledger)
        assert rot2["ok"] is True and rot2["active_epoch"] == 3 and rot2["rewrapped_records"] == 1

        # User authenticates cleanly after rotation AND inner pre-pepper evolves to epoch 3 on login!
        r_rot = verifier.verify_password_oracle("alice", secret_pw)
        assert r_rot["ok"] is True and r_rot["verdict"] == "MATCH"
        assert r_rot["upgraded_on_login"] is True
        assert r_rot["pepper_epoch"] == 3
        rec_after = verifier.db.get_record("alice")
        assert rec_after is not None and rec_after["pepper_epoch"] == 3 and rec_after["wrap_epoch"] == 3

        # Tampering the SQLite ciphertext fails closed via AES-256-GCM AAD verification!
        conn = sqlite3.connect(str(db_p))
        conn.execute("UPDATE password_hashes SET sealed_hash_b64 = 'AAAA' WHERE profile_id = 'alice';")
        conn.commit()
        conn.close()
        r_tamp = verifier.verify_password_oracle("alice", secret_pw)
        assert r_tamp["ok"] is False and r_tamp["verdict"] == "BYE"
        assert r_tamp["reason"] == "vault_integrity_error"
        assert ledger.verify_chain()["ok"] is True
    finally:
        verifier.close()


def test_legacy_hash_migration_and_transparent_v3_upgrade(tmp_path: Path) -> None:
    store_p = tmp_path / "team_profiles.json"
    # Construct a legacy N=16384 inline hash inside team_profiles.json
    legacy_pw = "LegacyPassword2025!"
    salt = os.urandom(16)
    legacy_dk = hashlib.scrypt(legacy_pw.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    assert password_needs_rehash(legacy_dk) is True
    assert verify_password_compat(legacy_pw, salt.hex(), legacy_dk) is True

    _, v2_hash = hash_password_v2(legacy_pw)
    assert v2_hash.startswith("scrypt$65536$8$1$")
    assert password_needs_rehash(v2_hash) is False

    store_p.write_text(
        json.dumps({
            "schema": 1,
            "active_profile_id": "admin",
            "locked": True,
            "profiles": [{
                "id": "admin",
                "display_name": "Workspace Admin",
                "role": "admin",
                "has_password": True,
                "pw_salt": salt.hex(),
                "pw_hash": legacy_dk,
            }],
        }),
        encoding="utf-8",
    )

    mgr = GemProfileManager(store_path=store_p)
    try:
        # Inline hash is automatically migrated to auth_vault.db and scrubbed from team_profiles.json!
        disk_json = store_p.read_text(encoding="utf-8")
        assert legacy_dk not in disk_json
        assert salt.hex() not in disk_json
        assert mgr.password_vault.has_password("admin") is True

        # Signing in succeeds AND transparently upgrades to CURRENT_FORMULA_VERSION (N=65536 + HMAC pepper + AES-GCM)
        ok, msg = mgr.switch_profile("admin", legacy_pw)
        assert ok is True, msg
        rec = mgr.password_vault.db.get_record("admin")
        assert rec is not None
        assert rec["formula_version"] == CURRENT_FORMULA_VERSION
        assert rec["cost_n"] == 65536
        assert rec["pepper_epoch"] >= 1
    finally:
        mgr.password_vault.close()


def test_exponential_lockout_persistence_and_profile_store_tamper_detection(tmp_path: Path) -> None:
    now_t = [1_700_000_000.0]
    guard = AuthLockoutGuard(tmp_path / "auth_lockout.json", clock_fn=lambda: now_t[0])
    store_p = tmp_path / "team_profiles.json"
    mgr = GemProfileManager(store_path=store_p, lockout_guard=guard)
    try:
        mgr.set_password("admin", "StrongUbuntuPass#99")
        mgr.lock_workspace()

        # 3 failed attempts are tolerated (grace), 4th triggers persistent 2s lockout
        for i in range(4):
            ok, msg = mgr.switch_profile("admin", f"wrong-{i}")
            assert ok is False
        locked, rem, fails = guard.check_locked("admin", channel="software")
        assert locked is True and fails == 4 and rem >= 1.9

        # Even with the RIGHT password, locked profile fails closed until cooldown expires!
        ok_blocked, msg_blocked = mgr.switch_profile("admin", "StrongUbuntuPass#99")
        assert ok_blocked is False and "Try again in" in msg_blocked

        # Restarting AuthLockoutGuard preserves lockout state across process restarts!
        guard_reloaded = AuthLockoutGuard(tmp_path / "auth_lockout.json", clock_fn=lambda: now_t[0])
        locked2, _, fails2 = guard_reloaded.check_locked("admin", channel="software")
        assert locked2 is True and fails2 == 4

        # Advance virtual clock past 2s cooldown -> valid password unlocks & resets counter!
        now_t[0] += 3.0
        ok_good, _ = mgr.switch_profile("admin", "StrongUbuntuPass#99")
        assert ok_good is True
        assert guard.check_locked("admin", channel="software")[2] == 0

        # Out-of-band tamper detection: manually edit team_profiles.json to flip locked=false!
        mgr.lock_workspace()
        raw = json.loads(store_p.read_text(encoding="utf-8"))
        raw["locked"] = False
        store_p.write_text(json.dumps(raw, indent=2), encoding="utf-8")

        mgr_tampered = GemProfileManager(store_path=store_p)
        try:
            assert mgr_tampered.tamper_detected is True
            assert mgr_tampered.integrity_status["status"] == "TAMPER_DETECTED"
            assert mgr_tampered.locked is True  # Fail-closed!
        finally:
            mgr_tampered.password_vault.close()
    finally:
        mgr.password_vault.close()


def test_true_2fa_cac_and_password_crl_revocation_and_weak_algo_gating(tmp_path: Path) -> None:
    ca_key, ca_cert, ca_pem, leaf_pem, leaf_key, leaf_serial = _make_ca_and_leaf(key_bits=2048)
    ledger = CacAuditLedger(tmp_path / "audit.jsonl")
    store_p = tmp_path / "team_profiles.json"
    mgr = GemProfileManager(store_path=store_p)
    try:
        mgr.set_password("admin", "SecondFactor#2026")
        cert_info = parse_x509_certificate(leaf_pem, slot_id="01")
        ok, _, _codes = mgr.enroll_cac(
            "admin",
            cert_info,
            lock_policy="cac_and_password",
            audit_ledger=ledger,
        )
        assert ok is True
        mgr.lock_workspace()

        signer_calls: list[int] = []

        def rsa_signer(payload: bytes, _cid: str, _pin: str) -> bytes:
            signer_calls.append(1)
            return leaf_key.sign(payload, padding.PKCS1v15(), hashes.SHA256())

        # 1. Password-only switch MUST fail closed under cac_and_password!
        ok_pw, _ = mgr.switch_profile("admin", "SecondFactor#2026")
        assert ok_pw is False and mgr.locked is True

        # 2. CAC-only without password MUST fail closed BEFORE touching smartcard signer_fn!
        ok_no_pw, msg_no_pw, _ = mgr.unlock_with_cac(
            "admin",
            password="",
            signer_fn=rsa_signer,
            audit_ledger=ledger,
        )
        assert ok_no_pw is False and "2FA" in msg_no_pw
        assert len(signer_calls) == 0  # Protected smartcard PIN counter!

        # 3. Wrong password with CAC MUST fail closed BEFORE touching smartcard signer_fn!
        ok_bad_pw, _, _ = mgr.unlock_with_cac(
            "admin",
            password="WrongPassword!",
            signer_fn=rsa_signer,
            audit_ledger=ledger,
        )
        assert ok_bad_pw is False
        assert len(signer_calls) == 0

        # 4. Offline CRL revocation MUST fail closed BEFORE touching smartcard signer_fn!
        crl_dir = tmp_path / "crls"
        crl_dir.mkdir()
        now = datetime.now(timezone.utc)
        rev_entry = x509.RevokedCertificateBuilder().serial_number(leaf_serial).revocation_date(now - timedelta(hours=1)).build()
        crl = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(ca_cert.subject).last_update(now - timedelta(hours=2)).next_update(now + timedelta(days=7))
            .add_revoked_certificate(rev_entry)
            .sign(ca_key, hashes.SHA256())
        )
        (crl_dir / "revoked.crl").write_bytes(crl.public_bytes(Encoding.PEM))

        ok_rev, msg_rev, _ = mgr.unlock_with_cac(
            "admin",
            password="SecondFactor#2026",
            dod_ca_dir=tmp_path / "no_dod",
            extra_ca_pem=ca_pem.decode("ascii"),
            crl_dir=crl_dir,
            signer_fn=rsa_signer,
            audit_ledger=ledger,
        )
        assert ok_rev is False and "REVOKED" in msg_rev
        assert len(signer_calls) == 0  # Revoked cert never spent a PIN attempt!

        # 5. Clean unrevoked CRL + valid password + valid CAC -> True 2FA unlock succeeds!
        ok_2fa, msg_2fa, _ = mgr.unlock_with_cac(
            "admin",
            password="SecondFactor#2026",
            dod_ca_dir=tmp_path / "no_dod",
            extra_ca_pem=ca_pem.decode("ascii"),
            crl_dir=tmp_path / "empty_crl",
            signer_fn=rsa_signer,
            audit_ledger=ledger,
        )
        assert ok_2fa is True, msg_2fa
        assert "2FA" in msg_2fa
        assert len(signer_calls) == 1
        assert mgr.locked is False

        # 6. Weak RSA-1024 cert rejected by NIST SP 800-78-5 gate BEFORE touching signer_fn!
        _, _, _, weak_pem, weak_key, _ = _make_ca_and_leaf(key_bits=1024)
        weak_calls: list[int] = []
        v_weak = verify_cac_hardware_possession(
            weak_pem.decode("ascii"),
            dod_ca_dir=tmp_path / "no_dod",
            crl_dir=tmp_path / "empty_crl",
            signer_fn=lambda p, _c, _k: (weak_calls.append(1), weak_key.sign(p, padding.PKCS1v15(), hashes.SHA256()))[1],
            audit_ledger=ledger,
        )
        assert v_weak["ok"] is False and "NIST SP 800-78-5" in v_weak["error"]
        assert len(weak_calls) == 0
    finally:
        mgr.password_vault.close()


def test_anti_replay_cache_session_epoch_and_symlink_rejection(tmp_path: Path) -> None:
    cache = AntiReplayChallengeCache()
    digest = "a" * 64
    assert cache.register_and_consume(digest) is True
    assert cache.register_and_consume(digest) is False  # Replay blocked!

    epoch_mgr = SessionEpochManager()
    ep1, fp1 = epoch_mgr.rotate_on_unlock()
    assert ep1 == 1 and len(fp1) == 16 and epoch_mgr.is_active is True
    epoch_mgr.zeroize_on_lock()
    assert epoch_mgr.is_active is False
    ep2, fp2 = epoch_mgr.rotate_on_unlock()
    assert ep2 == 2 and fp2 != fp1

    # Symlink rejection on auth_vault.db
    real_f = tmp_path / "target.db"
    real_f.write_bytes(b"")
    sym_db = tmp_path / "sym_vault.db"
    sym_db.symlink_to(real_f)
    with pytest.raises(AuthStorageSymlinkError):
        BackgroundPasswordVerifier(db_path=sym_db, keyring_path=tmp_path / "kr.json")


def test_gtk_ubuntu_login_states_2fa_keyboard_and_popout_lockdown(tmp_path: Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    store_p = tmp_path / "team_profiles.json"
    ledger = CacAuditLedger(tmp_path / "ui_audit.jsonl")
    mgr = GemProfileManager(store_path=store_p)
    mgr.set_password("admin", "UbuntuClean#2026")
    mgr.create_profile("Alex Chen", role="member", password="MemberPass#2026")

    _, _, _, leaf_pem, _, _ = _make_ca_and_leaf(key_bits=2048)
    cert_info = parse_x509_certificate(leaf_pem, slot_id="01")
    ok, _, codes = mgr.enroll_cac("admin", cert_info, lock_policy="cac_and_password", audit_ledger=ledger)
    assert ok is True

    # 1. Test UbuntuGemLoginOverlay 4 stack views + fail-closed visibility
    overlay = UbuntuGemLoginOverlay(profile_manager=mgr, audit_ledger=ledger)
    overlay.show_lock(reason="Lock test")
    assert overlay.is_locked() is True
    assert overlay.stack.get_visible_child_name() == "prompt"
    assert overlay.cac_box.get_visible() is True
    assert overlay.twofa_pw_row.get_visible() is True
    assert overlay.pw_box.get_visible() is False  # Strictly hidden under cac_and_password!

    overlay.show_user_picker()
    assert overlay.stack.get_visible_child_name() == "users"
    overlay.show_curtain()
    assert overlay.stack.get_visible_child_name() == "curtain"
    overlay.lift_curtain()
    assert overlay.stack.get_visible_child_name() == "prompt"
    overlay.show_recovery_view()
    assert overlay.stack.get_visible_child_name() == "recovery"

    # Keyboard containment: Ctrl+K and F1 MUST be consumed (blocked) while locked!
    class _FakeKeyEv:
        def __init__(self, keyval: int, state: int = 0) -> None:
            self.keyval = keyval
            self.state = state

    assert overlay.handle_key_event(_FakeKeyEv(Gdk.KEY_k, int(Gdk.ModifierType.CONTROL_MASK))) is True
    assert overlay.handle_key_event(_FakeKeyEv(Gdk.KEY_F1, 0)) is True
    assert overlay.handle_key_event(_FakeKeyEv(Gdk.KEY_v, int(Gdk.ModifierType.CONTROL_MASK))) is False  # Paste allowed

    # 2. Test CausticWindow popout window lockdown & restoration!
    sess = CausticSession(session_dir=tmp_path / "sess_ub")
    win = CausticWindow(sess)
    popout = Gtk.Window(title="GEM Secondary Popout")
    try:
        win.show_all()
        popout.show_all()
        pump(timeout=0.10)
        assert popout.get_visible() is True

        win._shared_profile_manager = mgr
        win.cac_lock_overlay.profile_manager = mgr
        win.cac_lock_overlay.audit_ledger = ledger

        win.lock_gem_workspace("Popout anti-bypass test")
        win.show_all()
        pump(timeout=0.08)

        assert win.is_workspace_locked() is True
        assert popout.get_visible() is False  # Popout hidden on lock!
        assert popout.get_sensitive() is False
        assert win.cac_lock_overlay.pw_box.get_visible() is False

        # Unlock via recovery code -> secondary popout automatically restored!
        win.cac_lock_overlay.rec_entry.set_text(codes[0])
        win.cac_lock_overlay._on_unlock_recovery()
        pump(timeout=0.08)

        assert win.is_workspace_locked() is False
        assert popout.get_visible() is True
        assert popout.get_sensitive() is True
    finally:
        popout.destroy()
        win.destroy()
        mgr.password_vault.close()
        pump(timeout=0.05)
