"""Tests for GEM's 4 Defense-Grade Security Pillars (`src/caustic/gem_defense_security.py`).

Covers:
  - Pillar 1 (SC-28 / SC-13): `.nuclide.seal` v1 AES-256-GCM + PBKDF2-HMAC-SHA-384 (600,000 iter)
    sealing/unsealing, tamper detection, downgrade rejection, O_NOFOLLOW symlink rejection,
    CAC Slot 9D RSA-OAEP-SHA-256 hardware-wrapped + hybrid 2FA vault, and RAM cache zeroization.
  - Pillar 2 (AC-11 / SC-7): Air-Gap / SCIF Mode loopback-only enforcement (blocking external hosts,
    spoofed 127.0.0.1.evil.com, Hugging Face, GitHub, and OCSP), plus test-guarded `loginctl` OS lock.
  - Pillar 3 (IA-5(2) / MP-6 / AC-3): Offline DoD/CERN CRL import & `nextUpdate` expiry auditing,
    opt-in OCSP blocked under Air-Gap, 20s hash-checked clipboard auto-wipe (wipes secret, preserves
    newer unrelated text), and 0700/0600/O_NOFOLLOW local filesystem permission enforcer.
  - Pillar 4 (AU-9 / SI-7 / CM-8): Live 12-control NIST SP 800-53 / DISA ASD STIG / CISA SSDF
    self-audit, CycloneDX 1.5 SBOM export, and CLI `gem-dashboard security` integration.

Strictly software/synthetic keys only; NEVER touches physical smartcard PIN counters.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import stat
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

from caustic.gem_cac_verifier import CacAuditLedger
from caustic.gem_defense_security import (
    AirGapBlockedError,
    SEAL_CONTRACT_CAC9D,
    SEAL_CONTRACT_PASSPHRASE,
    VaultPolicyError,
    VaultSymlinkError,
    assert_url_allowed_under_airgap,
    audit_local_fs_permissions,
    build_airgap_blocked_html,
    check_certificate_ocsp_live,
    enforce_local_fs_permissions,
    generate_cyclonedx_sbom,
    import_crl_file,
    is_airgap_mode_enabled,
    is_loopback_or_local_url,
    list_installed_crls,
    register_sensitive_buffer,
    register_sensitive_wipe_hook,
    remove_crl_file,
    run_defense_security_audit,
    schedule_clipboard_wipe,
    seal_vault_bytes,
    seal_vault_file,
    set_airgap_mode,
    trigger_os_screen_lock,
    unseal_vault_bytes,
    unseal_vault_file,
    unregister_sensitive_wipe_hook,
    verify_vault_seal,
    wipe_runtime_sensitive_caches,
)
from caustic.gem_profiles_app import GemProfileManager


def _make_synthetic_rsa_cert(cn: str = "SYNTHETIC.CAC.9D") -> tuple[rsa.RSAPrivateKey, str, x509.Certificate]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subj)
        .issuer_name(subj)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    return key, cert.public_bytes(serialization.Encoding.PEM).decode("utf-8"), cert


def _make_synthetic_crl(
    ca_key: rsa.RSAPrivateKey,
    ca_cert: x509.Certificate,
    *,
    expired: bool = False,
    revoked_serials: list[int] | None = None,
) -> bytes:
    now = datetime.now(timezone.utc)
    if expired:
        last_u = now - timedelta(days=10)
        next_u = now - timedelta(days=1)
    else:
        last_u = now - timedelta(hours=1)
        next_u = now + timedelta(days=14)
    builder = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca_cert.subject)
        .last_update(last_u)
        .next_update(next_u)
    )
    for ser in (revoked_serials or []):
        rev = x509.RevokedCertificateBuilder().serial_number(ser).revocation_date(last_u).build()
        builder = builder.add_revoked_certificate(rev)
    crl = builder.sign(private_key=ca_key, algorithm=hashes.SHA256())
    return crl.public_bytes(serialization.Encoding.DER)


# --------------------------------------------------------------------------- Pillar 1 Tests


def test_pillar1_passphrase_vault_seal_verify_unseal_and_tamper(tmp_path: Path) -> None:
    src = tmp_path / "mission_notes.txt"
    payload = b"Classified-style synthetic research payload for AES-256-GCM SC-28 testing.\n"
    src.write_bytes(payload)
    env_p = tmp_path / "mission_notes.nuclide.seal"
    rec_p = tmp_path / "mission_notes.receipt.json"
    out_p = tmp_path / "recovered.txt"
    ledger = CacAuditLedger(tmp_path / "audit.jsonl")

    sealed = seal_vault_file(
        src,
        env_p,
        passphrase="CorrectHorseBatteryStaple2026!",
        receipt_path=rec_p,
        audit_ledger=ledger,
    )
    assert sealed["ok"] is True
    assert sealed["contract"] == SEAL_CONTRACT_PASSPHRASE
    assert stat.S_IMODE(os.lstat(env_p).st_mode) == 0o600

    ver = verify_vault_seal(env_p, rec_p)
    assert ver["ok"] is True
    assert ver["status"] == "VERIFIED_INTACT"

    unsealed = unseal_vault_file(
        env_p,
        out_p,
        passphrase="CorrectHorseBatteryStaple2026!",
        audit_ledger=ledger,
    )
    assert unsealed["ok"] is True
    assert out_p.read_bytes() == payload

    # Wrong passphrase fails closed
    with pytest.raises(VaultPolicyError):
        unseal_vault_file(env_p, tmp_path / "bad.txt", passphrase="WrongPassphrase2026!")

    # Header AAD tamper fails closed
    tampered = json.loads(env_p.read_text(encoding="utf-8"))
    tampered["header"]["filename"] = "evil.txt"
    tampered_p = tmp_path / "tampered.nuclide.seal"
    tampered_p.write_text(json.dumps(tampered), encoding="utf-8")
    assert verify_vault_seal(tampered_p, rec_p)["status"] == "TAMPER_DETECTED"
    with pytest.raises(VaultPolicyError):
        unseal_vault_file(tampered_p, tmp_path / "bad2.txt", passphrase="CorrectHorseBatteryStaple2026!")

    # Iteration downgrade (<600k) rejected before KDF
    downgraded = json.loads(env_p.read_text(encoding="utf-8"))
    downgraded["header"]["iterations"] = 1000
    with pytest.raises(VaultPolicyError):
        unseal_vault_bytes(downgraded, passphrase="CorrectHorseBatteryStaple2026!")

    # Symlink rejected via O_NOFOLLOW
    sym = tmp_path / "symlink_input.txt"
    sym.symlink_to(src)
    with pytest.raises(VaultSymlinkError):
        seal_vault_file(sym, tmp_path / "sym.seal", passphrase="CorrectHorseBatteryStaple2026!")

    assert ledger.verify_chain()["ok"] is True


def test_pillar1_cac9d_hybrid_vault_and_ram_wipe(tmp_path: Path) -> None:
    key, cert_pem, _cert = _make_synthetic_rsa_cert("SYNTHETIC.SLOT9D.KEYMGMT")
    secret_payload = b"CAC Slot 9D RSA-OAEP-SHA-256 + PBKDF2-SHA-384 2FA encrypted vault payload."

    env, rec = seal_vault_bytes(
        secret_payload,
        passphrase="SecondFactorPassphrase99!",
        cac_cert_pem=cert_pem,
        cac_slot_id="03",
        filename="profile_backup.json",
    )
    assert env["header"]["contract"] == SEAL_CONTRACT_CAC9D
    assert env["header"]["passphrase_protected"] is True
    assert rec["aad_bound"] is True

    def _mock_slot9d_decrypt(wrapped_dek: bytes, slot_id: str, cert_fp: str) -> bytes:
        assert slot_id == "03"
        assert len(cert_fp) == 64
        return key.decrypt(
            wrapped_dek,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    plain, hdr = unseal_vault_bytes(
        env,
        passphrase="SecondFactorPassphrase99!",
        decrypt_dek_fn=_mock_slot9d_decrypt,
    )
    assert plain == secret_payload
    assert hdr["cac_slot_id"] == "03"

    # Missing or wrong 2FA passphrase fails closed even with valid CAC 9D key
    with pytest.raises(VaultPolicyError):
        unseal_vault_bytes(env, passphrase="", decrypt_dek_fn=_mock_slot9d_decrypt)
    with pytest.raises(VaultPolicyError):
        unseal_vault_bytes(env, passphrase="WrongSecondFactor99!", decrypt_dek_fn=_mock_slot9d_decrypt)

    # RAM wipe on lock zeroes tracked bytearrays & calls registered wipe hooks
    secret_buf = register_sensitive_buffer(bytearray(b"TOP_SECRET_RUNTIME_TOKEN_12345678"))
    hook_called: list[str] = []
    register_sensitive_wipe_hook("test_token_cache", lambda: hook_called.append("wiped"))
    try:
        ledger = CacAuditLedger(tmp_path / "wipe_audit.jsonl")
        wipe_res = wipe_runtime_sensitive_caches(reason="cac_card_removed", audit_ledger=ledger)
        assert wipe_res["ok"] is True
        assert wipe_res["wiped_buffers"] >= 1
        assert "test_token_cache" in wipe_res["hooks_run"]
        assert hook_called == ["wiped"]
        assert bytes(secret_buf) == b"\x00" * len(secret_buf)
        assert ledger.verify_chain()["ok"] is True
    finally:
        unregister_sensitive_wipe_hook("test_token_cache")


# --------------------------------------------------------------------------- Pillar 2 Tests


def test_pillar2_airgap_killswitch_and_os_lock_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_p = tmp_path / "defense_security.json"
    ledger = CacAuditLedger(tmp_path / "airgap_audit.jsonl")
    monkeypatch.delenv("GEM_AIRGAP_MODE", raising=False)

    assert is_airgap_mode_enabled(cfg_p) is False
    set_airgap_mode(True, config_path=cfg_p, audit_ledger=ledger)
    assert is_airgap_mode_enabled(cfg_p) is True
    assert stat.S_IMODE(os.lstat(cfg_p).st_mode) == 0o600

    # Loopback & internal schemes allowed
    for allowed_url in (
        "http://127.0.0.1:8088/v1/chat/completions",
        "http://localhost:11434/api/tags",
        "http://[::1]:8770/",
        "gem://home",
        "file:///tmp/local.pdf",
        "about:blank",
    ):
        ok, _reason = is_loopback_or_local_url(allowed_url)
        assert ok is True, allowed_url
        assert_url_allowed_under_airgap(allowed_url, config_path=cfg_p)

    # External & deceptive loopback-lookalike hosts strictly blocked
    for blocked_url in (
        "https://huggingface.co/api/whoami-v2",
        "https://api.github.com/user",
        "https://127.0.0.1.evil.example/steal",
        "https://8.8.8.8/dns-query",
        "wss://external.example.org/stream",
    ):
        ok, _reason = is_loopback_or_local_url(blocked_url)
        assert ok is False, blocked_url
        with pytest.raises(AirGapBlockedError):
            assert_url_allowed_under_airgap(blocked_url, config_path=cfg_p)

    html = build_airgap_blocked_html("https://example.org", "external_host:example.org")
    assert "AIR-GAP / SCIF LOCK ACTIVE" in html

    # Verify HF & GitHub clients obey Air-Gap Mode via env override
    monkeypatch.setenv("GEM_AIRGAP_MODE", "1")
    from caustic.gem_github_app import _github_api_get_json
    from caustic.gem_huggingface_app import _hf_api_get_json

    with pytest.raises(AirGapBlockedError):
        _hf_api_get_json("/api/whoami-v2")
    with pytest.raises(AirGapBlockedError):
        _github_api_get_json("/user")

    # Verify OS screen lock is safely test-guarded under pytest (never locks host desktop in CI)
    os_lock = trigger_os_screen_lock(dry_run=True)
    assert os_lock["executed"] is False
    if os_lock["command"] is not None:
        assert os_lock["ok"] is True


# --------------------------------------------------------------------------- Pillar 3 Tests


def test_pillar3_crl_manager_ocsp_airgap_clipboard_and_fs_hardening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ca_key, ca_pem, ca_cert = _make_synthetic_rsa_cert("SYNTHETIC.DOD.CA")
    fresh_crl_p = tmp_path / "dod_fresh.crl"
    expired_crl_p = tmp_path / "dod_expired.crl"
    fresh_crl_p.write_bytes(_make_synthetic_crl(ca_key, ca_cert, expired=False, revoked_serials=[1001, 1002]))
    expired_crl_p.write_bytes(_make_synthetic_crl(ca_key, ca_cert, expired=True, revoked_serials=[9999]))

    crl_dir = tmp_path / "trusted_crls"
    ledger = CacAuditLedger(tmp_path / "crl_audit.jsonl")

    imp1 = import_crl_file(fresh_crl_p, crl_dir=crl_dir, audit_ledger=ledger)
    assert imp1["ok"] is True
    assert imp1["crl"]["freshness"] == "FRESH"
    assert imp1["crl"]["revoked_count"] == 2
    assert stat.S_IMODE(os.lstat(imp1["crl"]["path"]).st_mode) == 0o600

    imp2 = import_crl_file(expired_crl_p, crl_dir=crl_dir, audit_ledger=ledger)
    assert imp2["crl"]["freshness"] == "EXPIRED"

    listed = list_installed_crls(crl_dir=crl_dir)
    assert listed["count"] == 2
    assert listed["fresh_count"] == 1
    assert listed["expired_count"] == 1

    # Remove expired CRL cleanly
    rem = remove_crl_file(imp2["crl"]["filename"], crl_dir=crl_dir, audit_ledger=ledger)
    assert rem["ok"] is True
    assert list_installed_crls(crl_dir=crl_dir)["expired_count"] == 0

    # Opt-in OCSP blocked when Air-Gap Mode is enabled
    cfg_p = tmp_path / "ag_cfg.json"
    set_airgap_mode(True, config_path=cfg_p)
    monkeypatch.delenv("GEM_AIRGAP_MODE", raising=False)
    ocsp_res = check_certificate_ocsp_live(ca_pem, config_path=cfg_p, audit_ledger=ledger)
    assert ocsp_res["ok"] is False
    assert ocsp_res["status"] == "BLOCKED_BY_AIRGAP"

    # 20s Clipboard Auto-Wipe: wipes unchanged secret, skips if user copied newer text
    clip_state = {"val": "ABCD-1234-EFGH-5678"}
    w1 = schedule_clipboard_wipe(
        lambda: clip_state["val"],
        lambda: clip_state.__setitem__("val", ""),
        "ABCD-1234-EFGH-5678",
        delay_seconds=0.05,
    )
    time.sleep(0.15)
    assert w1["state"]["wiped"] is True
    assert clip_state["val"] == ""

    clip_state2 = {"val": "ABCD-1234-EFGH-5678"}
    w2 = schedule_clipboard_wipe(
        lambda: clip_state2["val"],
        lambda: clip_state2.__setitem__("val", ""),
        "ABCD-1234-EFGH-5678",
        delay_seconds=0.08,
    )
    clip_state2["val"] = "User copied a new research note"
    time.sleep(0.18)
    assert w2["state"]["wiped"] is False
    assert w2["state"]["skipped_changed"] is True
    assert clip_state2["val"] == "User copied a new research note"

    # Filesystem 0700/0600 & O_NOFOLLOW enforcer
    sec_dir = tmp_path / "caustic_sec"
    sec_dir.mkdir(mode=0o755)
    os.chmod(sec_dir, 0o755)
    prof_f = sec_dir / "team_profiles.json"
    prof_f.write_text("{}", encoding="utf-8")
    os.chmod(prof_f, 0o644)

    before = audit_local_fs_permissions([sec_dir])
    assert before["ok"] is False
    assert before["violation_count"] == 2

    fixed = enforce_local_fs_permissions([sec_dir], audit_ledger=ledger)
    assert fixed["ok"] is True
    assert fixed["fixed_count"] == 2
    assert stat.S_IMODE(os.lstat(sec_dir).st_mode) == 0o700
    assert stat.S_IMODE(os.lstat(prof_f).st_mode) == 0o600

    # Symlink inside security dir is flagged and NEVER chmodded
    evil_link = sec_dir / "evil.json"
    evil_link.symlink_to(fresh_crl_p)
    after_sym = enforce_local_fs_permissions([sec_dir])
    assert after_sym["ok"] is False
    assert len(after_sym["skipped_symlinks"]) == 1


# --------------------------------------------------------------------------- Pillar 4 Tests


def test_pillar4_12_control_audit_sbom_and_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEM_AIRGAP_MODE", raising=False)
    sec_dir = tmp_path / "sec_store"
    sec_dir.mkdir(mode=0o700)
    os.chmod(sec_dir, 0o700)
    cfg_p = sec_dir / "defense_security.json"
    set_airgap_mode(True, config_path=cfg_p)

    ledger = CacAuditLedger(sec_dir / "cac_audit_ledger.jsonl")
    ledger.append("audit_init", ok=True, detail="synthetic self-audit test")

    crl_dir = sec_dir / "trusted_crls"
    ca_key, _ca_pem, ca_cert = _make_synthetic_rsa_cert("SYNTHETIC.AUDIT.CA")
    crl_src = tmp_path / "fresh.crl"
    crl_src.write_bytes(_make_synthetic_crl(ca_key, ca_cert, expired=False))
    import_crl_file(crl_src, crl_dir=crl_dir, audit_ledger=ledger)

    pm = GemProfileManager(store_path=sec_dir / "team_profiles.json")
    enforce_local_fs_permissions([sec_dir])

    rep = run_defense_security_audit(
        profile_manager=pm,
        audit_ledger=ledger,
        config_path=cfg_p,
        crl_dir=crl_dir,
        fs_directories=[sec_dir],
    )
    assert rep["ok"] is True
    assert rep["total_controls"] == 12
    assert rep["failed"] == 0
    assert rep["airgap_mode"] is True
    assert len(rep["report_sha384"]) == 96
    assert rep["regulatory_boundaries"]["dod_endorsed"] is False
    assert rep["regulatory_boundaries"]["authority_to_operate"] is False
    assert rep["regulatory_boundaries"]["fips_140_cmvp_certified"] is False
    assert rep["constitution"]["advisory_only"] is True

    # CycloneDX 1.5 SBOM export
    sbom_path = tmp_path / "gem_sbom.cdx.json"
    sbom_res = generate_cyclonedx_sbom(out_path=sbom_path)
    assert sbom_res["ok"] is True
    assert sbom_res["bomFormat"] == "CycloneDX"
    assert sbom_res["specVersion"] == "1.5"
    assert sbom_res["component_count"] >= 4
    assert sbom_path.is_file()
    assert stat.S_IMODE(os.lstat(sbom_path).st_mode) == 0o600
    parsed_sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
    assert parsed_sbom["metadata"]["component"]["supplier"]["name"] == "Nuclide Research |||"

    # CLI parser registration check for `gem-dashboard security`
    from caustic.cli import build_parser

    parser = build_parser()
    ns = parser.parse_args(["security", "audit", "--json"])
    assert ns.cmd == "security"
    assert ns.sec_action == "audit"
    assert ns.json is True
