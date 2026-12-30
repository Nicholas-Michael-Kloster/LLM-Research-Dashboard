"""Comprehensive tests for GEM CAC Smartcard Verifier, Profile Lockdown, PDF Signature Toolkit, & Lock Shield."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

import pytest

from caustic.gem_cac_verifier import (
    CONSTITUTIONAL_INVARIANTS,
    REGULATORY_BOUNDARIES,
    CacAuditLedger,
    CacVerifierError,
    generate_recovery_codes,
    mask_sensitive_id,
    parse_x509_certificate,
    probe_cac_environment,
    sign_file_detached_cac,
    sign_pdf_document,
    validate_pin_locally,
    verify_and_consume_recovery_code,
    verify_cac_hardware_possession,
    verify_file_detached_cac,
    verify_pdf_signature,
    verify_x509_pem_chain,
)
from caustic.gem_profiles_app import GemProfileManager


def _make_test_ca_and_leaf(
    *,
    key_type: str = "rsa",
    expired: bool = False,
    cn: str = "TEST.USER.SYNTHETIC.9000012345",
) -> tuple[bytes, bytes, object]:
    """Generate a synthetic test CA + leaf cert + private key in memory (zero real PII)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID

    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Synthetic Test PKI"),
        x509.NameAttribute(NameOID.COMMON_NAME, "Synthetic Test Root CA"),
    ])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=3650))
        .not_valid_after(now + timedelta(days=3650))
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

    if key_type == "ecdsa":
        leaf_key = ec.generate_private_key(ec.SECP256R1())
    else:
        leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    leaf_name = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Synthetic Test Org"),
        x509.NameAttribute(NameOID.COMMON_NAME, cn),
    ])
    nb = now - timedelta(days=730) if expired else now - timedelta(days=1)
    na = now - timedelta(days=30) if expired else now + timedelta(days=365)
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(nb)
        .not_valid_after(na)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    return ca_cert.public_bytes(Encoding.PEM), leaf_cert.public_bytes(Encoding.PEM), leaf_key


def _make_minimal_pdf(path: Path) -> Path:
    """Write a minimal valid single-page PDF 1.4 file cleanly for signing tests."""
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(buf))
    return path


def test_masking_pin_validation_and_constitutional_invariants() -> None:
    assert mask_sensitive_id("DOE.JANE.A.1234567890") == "DOE.JANE.A.12*****890"
    assert mask_sensitive_id("normal text 12345") == "normal text 12345"

    ok, _ = validate_pin_locally("123456")
    assert ok is True
    for bad in ("", "12", "123", "1" * 20, "12 45", "1234\n"):
        ok_b, msg_b = validate_pin_locally(bad)
        assert ok_b is False and msg_b

    assert CONSTITUTIONAL_INVARIANTS["advisory_only"] is True
    assert CONSTITUTIONAL_INVARIANTS["clinical_action_authorized"] is False
    assert CONSTITUTIONAL_INVARIANTS["sentience_claimed"] is False


def test_x509_two_axis_chain_validation_valid_and_expired(tmp_path: Path) -> None:
    ca_pem, leaf_pem, _ = _make_test_ca_and_leaf(key_type="rsa", expired=False)
    ca_exp_pem, leaf_exp_pem, _ = _make_test_ca_and_leaf(key_type="rsa", expired=True)

    parsed = parse_x509_certificate(leaf_pem, slot_id="01")
    assert parsed["slot_id"] == "01"
    assert parsed["key_algorithm"] == "RSA"
    assert parsed["key_bits"] == 2048
    assert parsed["is_expired"] is False
    assert len(parsed["sha256_fingerprint"]) == 64
    assert len(parsed["sha384_fingerprint"]) == 96
    assert "90*****345" in parsed["common_name_masked"]

    # Valid chain against custom CA
    v_ok = verify_x509_pem_chain(leaf_pem.decode("ascii"), dod_ca_dir=tmp_path / "empty", extra_ca_pem=ca_pem.decode("ascii"))
    assert v_ok["chain_signature_valid"] is True
    assert v_ok["time_valid"] is True
    assert v_ok["status"] == "VALID_CUSTOM_CA_CHAIN"

    # Expired cert still separates valid CA chain signature from temporal expiry
    v_exp = verify_x509_pem_chain(leaf_exp_pem.decode("ascii"), dod_ca_dir=tmp_path / "empty", extra_ca_pem=ca_exp_pem.decode("ascii"))
    assert v_exp["chain_signature_valid"] is True
    assert v_exp["is_expired"] is True
    assert v_exp["status"] == "EXPIRED_CUSTOM_CA_CHAIN"

    # Untrusted against wrong CA
    v_bad = verify_x509_pem_chain(leaf_pem.decode("ascii"), dod_ca_dir=tmp_path / "empty", extra_ca_pem=ca_exp_pem.decode("ascii"))
    assert v_bad["chain_signature_valid"] is False
    assert v_bad["status"] == "UNTRUSTED_CHAIN"


def test_hardware_challenge_response_rsa_and_raw_ecdsa(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    ledger = CacAuditLedger(tmp_path / "audit.jsonl")

    # 1. RSA-2048 PKCS#1 v1.5 SHA-256
    ca_pem, leaf_pem, rsa_key = _make_test_ca_and_leaf(key_type="rsa", expired=False)

    def rsa_signer(payload: bytes, _cid: str, _pin: str) -> bytes:
        return rsa_key.sign(payload, padding.PKCS1v15(), hashes.SHA256())

    res = verify_cac_hardware_possession(
        leaf_pem.decode("ascii"),
        cert_id="01",
        profile_id="admin",
        signer_fn=rsa_signer,
        audit_ledger=ledger,
    )
    assert res["ok"] is True
    assert "SHA256-RSA-PKCS" in res["signature_detail"]

    # Forged signature fails closed
    res_bad = verify_cac_hardware_possession(
        leaf_pem.decode("ascii"),
        cert_id="01",
        profile_id="admin",
        signer_fn=lambda p, _c, _k: b"\x00" * 256,
        audit_ledger=ledger,
    )
    assert res_bad["ok"] is False

    # 2. ECDSA P-256 returning raw PKCS#11 r||s (64 bytes)
    _, ec_pem, ec_key = _make_test_ca_and_leaf(key_type="ecdsa", expired=False)

    def raw_ecdsa_signer(payload: bytes, _cid: str, _pin: str) -> bytes:
        der = ec_key.sign(payload, ec.ECDSA(hashes.SHA256()))
        r_v, s_v = decode_dss_signature(der)
        return r_v.to_bytes(32, "big") + s_v.to_bytes(32, "big")

    res_ec = verify_cac_hardware_possession(
        ec_pem.decode("ascii"),
        cert_id="01",
        profile_id="admin",
        signer_fn=raw_ecdsa_signer,
        audit_ledger=ledger,
    )
    assert res_ec["ok"] is True
    assert "ECDSA-SHA256" in res_ec["signature_detail"]

    # 3. Expired cert enforced when require_unexpired=True, allowed when False
    _, exp_pem, exp_key = _make_test_ca_and_leaf(key_type="rsa", expired=True)
    res_exp_strict = verify_cac_hardware_possession(
        exp_pem.decode("ascii"),
        cert_id="01",
        require_unexpired=True,
        signer_fn=lambda p, _c, _k: exp_key.sign(p, padding.PKCS1v15(), hashes.SHA256()),
        audit_ledger=ledger,
    )
    assert res_exp_strict["ok"] is False
    res_exp_pinned = verify_cac_hardware_possession(
        exp_pem.decode("ascii"),
        cert_id="01",
        require_unexpired=False,
        signer_fn=lambda p, _c, _k: exp_key.sign(p, padding.PKCS1v15(), hashes.SHA256()),
        audit_ledger=ledger,
    )
    assert res_exp_pinned["ok"] is True

    # Verify SHA-384 audit ledger chain integrity and tamper detection
    ch = ledger.verify_chain()
    assert ch["ok"] is True and ch["entries"] == 5
    raw_lines = ledger.path.read_text(encoding="utf-8").splitlines()
    raw_lines[2] = raw_lines[2].replace("cac_verify_ok", "cac_tampered")
    ledger.path.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    ch_bad = ledger.verify_chain()
    assert ch_bad["ok"] is False


def test_profile_manager_cac_lockdown_recovery_and_fail_closed_policy(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    store_p = tmp_path / "team_profiles.json"
    ledger = CacAuditLedger(tmp_path / "cac_audit.jsonl")
    mgr = GemProfileManager(store_path=store_p)
    mgr.set_password("admin", "StrongPass!2026")

    _, leaf_pem, rsa_key = _make_test_ca_and_leaf(key_type="rsa", expired=False)
    cert_info = parse_x509_certificate(leaf_pem, slot_id="01")

    ok, msg, codes = mgr.enroll_cac(
        "admin",
        cert_info,
        lock_policy="cac_required",
        auto_lock_on_remove=True,
        lock_on_startup=True,
        audit_ledger=ledger,
    )
    assert ok is True, msg
    assert len(codes) == 4
    assert mgr.is_cac_enrolled("admin") is True
    assert mgr.should_lock_on_startup() is True

    # Verify plaintext recovery codes are NEVER persisted on disk
    disk_text = store_p.read_text(encoding="utf-8")
    for c in codes:
        assert c not in disk_text
        assert c.replace("-", "") not in disk_text

    # Reload from disk and verify persistence
    mgr2 = GemProfileManager(store_path=store_p)
    assert mgr2.is_cac_enrolled("admin") is True
    mgr2.lock_workspace()
    assert mgr2.locked is True

    # Under cac_required policy, password-only switch MUST fail closed!
    ok_pw, msg_pw = mgr2.switch_profile("admin", "StrongPass!2026")
    assert ok_pw is False
    assert "CAC" in msg_pw
    assert mgr2.locked is True

    # Hardware challenge-response unlocks cleanly
    ok_cac, msg_cac, _ = mgr2.unlock_with_cac(
        "admin",
        signer_fn=lambda p, _c, _k: rsa_key.sign(p, padding.PKCS1v15(), hashes.SHA256()),
        audit_ledger=ledger,
    )
    assert ok_cac is True, msg_cac
    assert mgr2.locked is False

    # Switch policy to cac_or_password -> password works, wrong password fails
    ok_u, _ = mgr2.update_cac_policy("admin", lock_policy="cac_or_password")
    assert ok_u is True
    mgr2.lock_workspace()
    ok_bad_pw, _ = mgr2.switch_profile("admin", "WrongPassword")
    assert ok_bad_pw is False
    ok_good_pw, _ = mgr2.switch_profile("admin", "StrongPass!2026")
    assert ok_good_pw is True and mgr2.locked is False

    # Emergency single-use recovery code works ONCE and cannot be replayed
    mgr2.update_cac_policy("admin", lock_policy="cac_required")
    mgr2.lock_workspace()
    ok_rec1, _ = mgr2.unlock_with_recovery_code("admin", codes[0], unbind_cac=False, audit_ledger=ledger)
    assert ok_rec1 is True and mgr2.locked is False
    mgr2.lock_workspace()
    ok_replay, _ = mgr2.unlock_with_recovery_code("admin", codes[0], unbind_cac=False, audit_ledger=ledger)
    assert ok_replay is False and mgr2.locked is True

    # Second recovery code with unbind_cac=True unlocks & removes CAC binding
    ok_rec2, _ = mgr2.unlock_with_recovery_code("admin", codes[1], unbind_cac=True, audit_ledger=ledger)
    assert ok_rec2 is True and mgr2.locked is False and mgr2.is_cac_enrolled("admin") is False


def test_pdf_sign_verify_cac_cross_check_and_tamper_detection(tmp_path: Path) -> None:
    env = probe_cac_environment()
    if not (env["tools"].get("pdfsig") and env["tools"].get("openssl") and env["tools"].get("certutil") and env["tools"].get("pk12util")):
        pytest.skip("poppler-utils / libnss3-tools / openssl not installed")

    ledger = CacAuditLedger(tmp_path / "pdf_audit.jsonl")
    unsigned_pdf = _make_minimal_pdf(tmp_path / "sample.pdf")

    # Unsigned PDF reported honestly
    u_res = verify_pdf_signature(unsigned_pdf, check_inserted_cac=False, audit_ledger=ledger)
    assert u_res["ok"] is False and u_res["verdict"] == "UNSIGNED_PDF"

    # Sign using Ablation RSA-3072 detached workflow
    signed_pdf = tmp_path / "sample-signed.pdf"
    s_res = sign_pdf_document(
        unsigned_pdf,
        signed_pdf,
        mode="self_signed",
        signer="Synthetic Test Signer",
        signer_id="9000012345",
        force=True,
        audit_ledger=ledger,
    )
    assert s_res["ok"] is True
    assert signed_pdf.is_file()
    cert_pem = Path(s_res["certificate_pem"])
    rec_json = Path(s_res["record_json"])
    p7s_file = Path(s_res["detached_p7s"])
    assert cert_pem.is_file() and rec_json.is_file() and p7s_file.is_file()

    signer_fp = parse_x509_certificate(cert_pem.read_bytes())["sha256_fingerprint"]

    # Verify signed PDF + record + detached CMS + enrolled profile fingerprint match
    v_res = verify_pdf_signature(
        signed_pdf,
        record_path=rec_json,
        certificate_path=cert_pem,
        detached_path=p7s_file,
        no_cert_validation=True,
        expected_cac_sha256=signer_fp,
        check_inserted_cac=False,
        audit_ledger=ledger,
    )
    assert v_res["ok"] is True
    assert v_res["verdict"] == "VERIFIED_CRYPTO_SELF_SIGNED"
    assert v_res["signature"]["total_document_signed"] is True
    assert v_res["record_verified"] is True
    assert v_res["matches_enrolled_profile_cac"] is True

    # Tamper a byte in the signed PDF -> MUST fail closed!
    tampered = tmp_path / "sample-tampered.pdf"
    raw = bytearray(signed_pdf.read_bytes())
    raw[20] ^= 0x01
    tampered.write_bytes(bytes(raw))
    t_res = verify_pdf_signature(
        tampered,
        no_cert_validation=True,
        check_inserted_cac=False,
        audit_ledger=ledger,
    )
    assert t_res["ok"] is False
    assert t_res["verdict"] == "TAMPERED_OR_INVALID"


def test_recovery_code_roundtrip() -> None:
    codes, hashes = generate_recovery_codes(4)
    assert len(codes) == 4 and len(hashes) == 4
    ok, rem = verify_and_consume_recovery_code(codes[2].lower().replace("-", " "), hashes)
    assert ok is True and len(rem) == 3
    ok2, rem2 = verify_and_consume_recovery_code(codes[2], rem)
    assert ok2 is False and len(rem2) == 3


def test_gtk_cac_view_lock_overlay_and_icon_render(tmp_path: Path) -> None:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from caustic.gem_cac_view import GemCacLockOverlay, GemCacVerifierView
    from caustic.gem_icon_packs import render_packed_app_icon

    # Icon renders cleanly across multiple icon packs
    for pack in ("presentation_obsidian", "atari_sm124", "gem3_classic"):
        surf = render_packed_app_icon("cac_verifier", "pink", size=48, scale=2, pack_id=pack)
        assert surf.get_width() == 96 and surf.get_height() == 96

    mgr = GemProfileManager(store_path=tmp_path / "profiles.json")
    ledger = CacAuditLedger(tmp_path / "audit.jsonl")
    _, leaf_pem, _ = _make_test_ca_and_leaf(key_type="rsa", expired=False)
    cert_info = parse_x509_certificate(leaf_pem, slot_id="01")
    ok, _, codes = mgr.enroll_cac("admin", cert_info, lock_policy="cac_required", audit_ledger=ledger)
    assert ok is True

    # 3-tab CAC Verifier view builds cleanly without blocking
    view = GemCacVerifierView(profile_manager=mgr, audit_ledger=ledger, auto_probe=False)
    assert isinstance(view.widget, Gtk.Box)
    assert view.notebook.get_n_pages() == 3

    # Full-window Lock Shield enforces cac_required (hides password box) & unlocks via recovery code
    unlocked_profiles: list[dict] = []
    overlay = GemCacLockOverlay(
        profile_manager=mgr,
        audit_ledger=ledger,
        on_unlocked=lambda p: unlocked_profiles.append(p),
    )
    assert overlay.is_locked() is False
    overlay.show_lock(reason="Unit test lock")
    assert overlay.is_locked() is True
    assert overlay.cac_box.get_visible() is True
    assert overlay.pw_box.get_visible() is False  # fail-closed: password hidden under cac_required!

    overlay.rec_entry.set_text(codes[0])
    overlay._on_unlock_recovery()
    assert overlay.is_locked() is False
    assert len(unlocked_profiles) == 1


def test_gtk_dashboard_window_cac_lock_shield_and_panel_activation(tmp_path: Path) -> None:
    import os
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_cac")
    win = CausticWindow(sess)
    try:
        win.show_all()
        pump(timeout=0.10)
        mgr = GemProfileManager(store_path=tmp_path / "team_profiles.json")
        test_ledger = CacAuditLedger(tmp_path / "window_audit.jsonl")
        win._shared_profile_manager = mgr
        win.cac_lock_overlay.profile_manager = mgr
        win.cac_lock_overlay.audit_ledger = test_ledger

        _, leaf_pem, _ = _make_test_ca_and_leaf(key_type="rsa", expired=False)
        cert_info = parse_x509_certificate(leaf_pem, slot_id="01")
        ok, _, codes = mgr.enroll_cac("admin", cert_info, lock_policy="cac_required", audit_ledger=test_ledger)
        assert ok is True

        # Activate dedicated CAC Verifier app panel cleanly
        win.activate_shell_app("cac_verifier")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "cac_verifier"

        # Lock entire GEM workspace -> workspace_outer disabled, Lock Shield active, password hidden
        win.lock_gem_workspace("Test hardware lockdown")
        win.show_all()  # verify show_all() cannot leak password box under cac_required
        pump(timeout=0.08)
        assert win.is_workspace_locked() is True
        assert win.workspace_outer.get_sensitive() is False
        assert win.cac_lock_overlay.pw_box.get_visible() is False

        # Unlock via emergency recovery code -> workspace restored cleanly
        win.cac_lock_overlay.rec_entry.set_text(codes[0])
        win.cac_lock_overlay._on_unlock_recovery()
        pump(timeout=0.08)
        assert win.is_workspace_locked() is False
        assert win.workspace_outer.get_sensitive() is True
    finally:
        win.destroy()
        pump(timeout=0.05)


def test_cli_cac_status_and_zero_em_dashes() -> None:
    repo = Path(__file__).resolve().parents[1]
    for rel in (
        "src/caustic/gem_cac_verifier.py",
        "src/caustic/gem_cac_view.py",
        "src/caustic/gem_profiles_app.py",
    ):
        txt = (repo / rel).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {rel}"

    r = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "cac", "status", "--json"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["ok"] is True
    assert payload["constitution"]["advisory_only"] is True
    assert payload["regulatory"]["dod_endorsed"] is False
    assert payload["regulatory"]["zero_argv_pin_exposure"] is True


def test_rfc5280_nist_800_78_cern_crl_revocation_and_zero_argv_cac_attestation(tmp_path: Path) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID, ObjectIdentifier

    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "CERN"),
        x509.NameAttribute(NameOID.COMMON_NAME, "CERN Synthetic Grid CA"),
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
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_serial = x509.random_serial_number()
    leaf_name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "CERN"),
        x509.NameAttribute(NameOID.COMMON_NAME, "RESEARCHER.SYNTHETIC"),
    ])
    leaf_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name).issuer_name(ca_name).public_key(leaf_key.public_key())
        .serial_number(leaf_serial)
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.CertificatePolicies([x509.PolicyInformation(ObjectIdentifier("1.3.6.1.4.1.96.1.1.1"), None)]),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    ca_pem = ca_cert.public_bytes(Encoding.PEM).decode("ascii")
    leaf_pem = leaf_cert.public_bytes(Encoding.PEM).decode("ascii")

    # 1. CERN PKI domain & policy detection + NIST SP 800-78-5 pass
    parsed = parse_x509_certificate(leaf_pem.encode("ascii"), slot_id="02")
    assert parsed["pki_domain"] == "CERN_GRID_PKI"
    assert "CERN Certification Authority Policy" in parsed["certificate_policies"]
    assert parsed["nist_800_78_compliant"] is True

    # 2. Offline validation without CRL reports NOT_CHECKED_OFFLINE honestly
    v_off = verify_x509_pem_chain(leaf_pem, dod_ca_dir=tmp_path / "no_dod", extra_ca_pem=ca_pem, crl_dir=tmp_path / "no_crl")
    assert v_off["status"] == "VALID_CERN_CHAIN"
    assert v_off["revocation_status"] == "NOT_CHECKED_OFFLINE"

    # 3. Offline local CRL revoking leaf_serial MUST fail closed with REVOKED_CERTIFICATE!
    crl_dir = tmp_path / "crls"
    crl_dir.mkdir()
    revoked_cert = x509.RevokedCertificateBuilder().serial_number(leaf_serial).revocation_date(now - timedelta(hours=1)).build()
    crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca_name).last_update(now - timedelta(hours=2)).next_update(now + timedelta(days=7))
        .add_revoked_certificate(revoked_cert)
        .sign(ca_key, hashes.SHA256())
    )
    (crl_dir / "cern.crl").write_bytes(crl.public_bytes(Encoding.PEM))
    v_rev = verify_x509_pem_chain(leaf_pem, dod_ca_dir=tmp_path / "no_dod", extra_ca_pem=ca_pem, crl_dir=crl_dir)
    assert v_rev["status"] == "REVOKED_CERTIFICATE"
    assert v_rev["revocation_status"] == "REVOKED_BY_CRL"

    # 4. Weak RSA-1024 cert rejected by NIST SP 800-78-5 gate
    weak_key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    weak_cert = (
        x509.CertificateBuilder()
        .subject_name(leaf_name).issuer_name(leaf_name).public_key(weak_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
        .sign(weak_key, hashes.SHA256())
    )
    weak_parsed = parse_x509_certificate(weak_cert.public_bytes(Encoding.PEM))
    assert weak_parsed["nist_800_78_compliant"] is False
    v_weak = verify_x509_pem_chain(weak_cert.public_bytes(Encoding.PEM).decode("ascii"), dod_ca_dir=tmp_path / "no_dod")
    assert v_weak["status"] == "ALGORITHM_NON_COMPLIANT"

    # 5. Embedded pdfsig mode='cac' refuses argv PIN leak cleanly
    sample_pdf = _make_minimal_pdf(tmp_path / "doc.pdf")
    with pytest.raises(CacVerifierError, match="Zero-argv PIN policy"):
        sign_pdf_document(sample_pdf, tmp_path / "doc-signed.pdf", mode="cac", cac_pin="123456")

    # 6. Zero-argv detached hardware attestation signs, verifies, and catches tampering
    ledger = CacAuditLedger(tmp_path / "det_audit.jsonl")
    att_res = sign_file_detached_cac(
        sample_pdf,
        cert_id="02",
        signer_cert_pem=leaf_pem,
        signer_fn=lambda p, _c, _k: leaf_key.sign(p, padding.PKCS1v15(), hashes.SHA256()),
        dod_ca_dir=tmp_path / "no_dod",
        audit_ledger=ledger,
    )
    assert att_res["ok"] is True
    att_p = Path(att_res["attestation_path"])
    ver_ok = verify_file_detached_cac(sample_pdf, att_p, dod_ca_dir=tmp_path / "no_dod", extra_ca_pem=ca_pem, crl_dir=tmp_path / "no_crl")
    assert ver_ok["ok"] is True and ver_ok["verdict"] == "VERIFIED_CAC_ATTESTATION"

    # Revoked CRL fails detached attestation closed!
    ver_rev = verify_file_detached_cac(sample_pdf, att_p, dod_ca_dir=tmp_path / "no_dod", extra_ca_pem=ca_pem, crl_dir=crl_dir)
    assert ver_rev["ok"] is False

    # Tampered PDF fails detached attestation closed!
    sample_pdf.write_bytes(sample_pdf.read_bytes() + b"\n%tamper\n")
    ver_tamp = verify_file_detached_cac(sample_pdf, att_p, dod_ca_dir=tmp_path / "no_dod", extra_ca_pem=ca_pem, crl_dir=tmp_path / "no_crl")
    assert ver_tamp["ok"] is False and ver_tamp["verdict"] == "TAMPERED_OR_INVALID"
    assert REGULATORY_BOUNDARIES["no_cac_visual_reproduction"] is True
