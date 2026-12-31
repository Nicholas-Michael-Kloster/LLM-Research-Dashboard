# GEM Defense-Grade Security, CAC / PIV Smartcard & PKI Compliance Audit

**Scope:** `src/caustic/gem_ubuntu_login.py`, `src/caustic/gem_auth_hardening.py`, `src/caustic/gem_password_vault.py`, `src/caustic/gem_pt_hidden_vault.py`, `native/c99/gem_secure_vault_vdi.c`, `src/caustic/gem_cac_verifier.py`, `src/caustic/gem_defense_security.py`, `src/caustic/gem_cac_view.py`, `src/caustic/gem_profiles_app.py`, `src/caustic/gtk_app.py` (Ubuntu GDM-Style Lock Shield, Per-Device VDI Anti-Phishing Seal, Popout Lockdown, Keyboard Containment & Air-Gap Badge), `src/caustic/gem_browser.py` / `gem_huggingface_app.py` / `gem_github_app.py` (Air-Gap Boundary), `src/caustic/data/store_catalog.json` (Optional App Store: Cerotto Forensics & PALA Recovery), `src/caustic/cli.py` (`gem-dashboard cac` & `gem-dashboard security`).

This document mirrors Ablation's `docs/standards-ablation.md` and `docs/audit-transparency.md` standards, mapping GEM's hardware smartcard verifier and 4-pillar defense-grade security suite against federal law, DoD/Federal PIV specifications, CERN/IGTF scientific PKI conventions, NIST SP 800-53 Rev 5, DISA ASD STIG, NIST SP 800-218 (SSDF v1.1), and CISA Secure by Design.

---

## 1. Explicit Legal & Regulatory Boundaries (Non-Endorsement & Non-ATO)

- **Not DoD-Endorsed / No Authority to Operate (ATO):** GEM is an independent local workstation research and personal security utility (`dod_endorsed=False`, `authority_to_operate=False`, `fips_140_cmvp_certified=False`, `advisory_only=True`). It does **not** replace OS PAM, Active Directory, DoD Enterprise PKI login, or agency-accredited access control systems.
- **18 U.S.C. 701 & DoDI/DoDM 1000.13 (DoD Identification Cards):**
  - GEM contains **zero visual reproductions, facsimiles, layouts, barcodes, or seals** of U.S. Government or DoD Common Access Cards (`no_cac_visual_reproduction=True`).
  - GEM performs **strictly read-only PKCS#11 public certificate extraction**, standard `C_Sign` proof-of-possession, and Slot `9D` `C_Decrypt` key unwrapping via approved system middleware (OpenSC `opensc-pkcs11.so`, ActivClient, or user-configured PKCS#11 library). GEM **never writes to, modifies, initializes, flashes, unlocks, or attempts to clone** any physical CAC, PIV, or CERN smartcard (`read_only_smartcard_access=True`).
  - **PII Minimization:** 10-digit DoD EDIPI values are masked by default (`15*****089`) in UI labels, CLI summaries, and SHA-384 audit logs. No real personal EDIPI, certificate, or serial number is committed to source code or tests.
- **18 U.S.C. 1001 & CISA Attestation Honesty:** GEM explicitly distinguishes verified cryptographic checks from unchecked offline controls (e.g., `revocation_status: "NOT_CHECKED_OFFLINE"` when air-gapped without local CRLs) and never claims FIPS 140-3 CMVP validation.

---

## 2. Four Defense-Grade Security Pillars (NIST SP 800-53 Rev 5 & DISA ASD STIG)

| Pillar | Controls | GEM Implementation | Verification |
|---|---|---|---|
| **1. Data-at-Rest Vault, Isolated SQLite Hash DB, .PTP Hidden Vault & RAM Wipe** | `SC-28`, `SC-13`, `MP-6`, `V-222596` | Misuse-proof `.nuclide.seal` v1 (`AES-256-GCM` + `PBKDF2-HMAC-SHA-384` 600,000 iter + canonical header AAD + `O_NOFOLLOW` + `0600`), **Presentation Team (`.PTP`) 32 KiB Headerless Cryptographic Hidden Vault** (dual Outer/Hidden slots, GF(256) Shamir 2-of-3 split-key custody across `.PTP` + device **NIST FIPS 203 `ML-KEM-1024`** / keyring / CAC `9D` + offline Share C, key-committing `AES-256-GCM` + `HMAC-SHA-384`, zero cleartext headers, C99 Kloster `A_tau(p)` uniformity verified), **CNSA 2.0 Hybrid (`ML-DSA-87` + `Ed25519`)** passwordless challenge-response, **Isolated SQLite WAL Password Hash Vault (`auth_vault.db`)** + `0600` AF_UNIX `SO_PEERCRED` binary `MATCH`/`BYE` oracle bridge, and native C99 `mlock()` + `MADV_DONTDUMP` + `OPENSSL_cleanse()` / `explicit_bzero()` RAM wipe | Automated tests (`test_gem_defense_security.py`, `test_gem_ubuntu_login_security.py`, `test_gem_pt_hidden_vault_and_store.py`) |
| **2. Ubuntu-Style Lock Shield, VDI Anti-Phishing Seal, Brute-Force Guard & Air-Gap** | `SC-7`, `AC-11`, `AC-7`, `V-222577`, `V-222400` | Full-window Ubuntu GDM-style Login & CAC Lock Shield (`gem_ubuntu_login.py`) with blurred wallpaper, deterministic C99 **Per-Device VDI Anti-Phishing Geometric Seal (`GEM-XXXX-YYYY`)**, 5s auto-re-masking reveal eye, live Caps Lock + PC/SC hot-plug, **True 2FA (`cac_and_password`)**, persistent **`AuthLockoutGuard`** exponential backoff (`pam_faillock`+), **HMAC-SHA-384 profile store tamper seal**, **popout window hiding & keyboard shortcut containment**, inactivity auto-lock, persistent Air-Gap / SCIF Mode (`127.0.0.1`/`::1` only), and opt-in `loginctl lock-session` coupling | Automated tests + live visual & browser/API enforcement |
| **3. Offline CRL Manager, Opt-In OCSP & FS Hygiene** | `IA-5(2)`, `AC-3`, `MP-6`, `V-222536`, `V-222602` | Built-in Offline DoD/CERN CRL Manager (`~/.local/share/caustic/trusted_crls/`) with live `nextUpdate` freshness tracking (`FRESH` / `EXPIRING_SOON` / `EXPIRED`), opt-in RFC 6960 OCSP probe (blocked in Air-Gap Mode), 20-second SHA-256-checked clipboard auto-wipe, and `0700` dir / `0600` file / `O_NOFOLLOW` permission auditor & enforcer | Automated tests + live CLI `harden-fs` |
| **4. Continuous Assurance, CryptoGate CBOM & Zero-CVE Supply Chain** | `AU-9`, `SI-7`, `CM-8`, `RA-5`, `SSDF RV.1` | Live 12-control NIST SP 800-53 / DISA ASD STIG / CISA SSDF workstation self-audit (`gem-dashboard security audit`), CycloneDX 1.5 SBOM + **CryptoGate CNSA 2.0 CBOM** (`generate_cryptogate_cbom()` with live `ML-KEM-1024`/`ML-DSA-87` probe & C99 Kloster `A_tau(p)` CSPRNG audit), SHA-384 hash-chained audit ledger, and upgraded `cryptography==51.0.1` (`0` CVEs via `pip-audit`) | Live `pip-audit`, `FORGE`, CLI & pytest |

---

## 3. Cryptographic & Smartcard Standards Alignment

| Standard | Scope | GEM Implementation | Status |
|---|---|---|---|
| **FIPS 201-3 & NIST SP 800-73-5** | PIV/CAC card data model & slot roles (`9A`, `9C`, `9D`, `9E`) | Single-session `ctypes` PKCS#11 read across slots `01` (PIV Auth `9A`), `02` (Digital Signature `9C`), `03` (Key Management `9D`), `04` (Card Auth `9E`); zero card writes | ALIGNED |
| **NIST SP 800-78-5** | Approved cryptographic algorithms & key sizes | Enforces RSA >= 2048-bit or ECDSA P-256/P-384/P-521 or Ed25519 + SHA-256/384/512 signature hashes; rejects weak MD5/SHA-1/RSA<2048 and CA:TRUE leaves | ALIGNED |
| **NIST SP 800-63B (AAL3 Model)** | Hardware-bound proof-of-possession authentication | Fresh 256-bit CSPRNG domain-separated challenge signed by hardware private key (`C_Sign`), verified against pinned public key; `cac_required` blocks password-only bypass | ALIGNED (Local Advisory) |
| **RFC 5280 & RFC 6960** | X.509 path validation, Certificate Policies, CRL & OCSP | System OpenSSL 3.5.5 path validation separating CA chain signature from wall-clock expiry; parses DoD/Federal/CERN policy OIDs; offline local CRL (`-crl_check`) + opt-in OCSP (`check_ocsp=False` default, blocked under Air-Gap) | ALIGNED |
| **CERN / IGTF Grid PKI** | Scientific facility smartcards & X.509 trust anchors | Recognizes CERN CA (`1.3.6.1.4.1.96.1.1.1`) & IGTF Classic/MICS (`1.2.840.113612.5.2.2.*`) OIDs; loads user-dropped CA PEMs from `~/.local/share/caustic/trusted_cas/` and CRLs from `~/.local/share/caustic/trusted_crls/` | ALIGNED |
| **PIN Lockout Protection** | Smartcard 3-strike PIN counter safety | Pre-validates PIN format locally before touching card; verifies enrolled card fingerprint before `C_Login`; passes PIN in-memory only and immediately zeroes via `ctypes.memset`; zero auto-retries; refuses `pdfsig -kpw` argv exposure | ENFORCED |

---

## 4. CISA Secure by Design & NIST SP 800-218 (SSDF v1.1) Verification

| Control ID | Framework | Verification Performed | Result |
|---|---|---|---|
| **SSDF PO.3 / PW.7** | NIST SP 800-218 / Ablation FORGE | Ran `ablation.analyzers.forge.FORGE.audit_source()` across `gem_cac_verifier.py`, `gem_defense_security.py`, `gem_cac_view.py`, `gem_profiles_app.py` | **PASSED** (`0 CRITICAL, 0 HIGH, 0 MEDIUM, 0 LOW, 0 sinks`) |
| **SSDF PW.5 / PW.9** | NIST SP 800-218 | `from __future__ import annotations`, zero `eval`/`exec`/`shell=True`, constant-time `hmac.compare_digest`, `0600` file / `0700` dir permissions + `O_NOFOLLOW`, fail-closed `cac_required` policy, Air-Gap loopback firewall | **MET** |
| **SSDF PW.8 / ISO TCL3** | NIST SP 800-218 / Ablation MQG-002 | Full pytest verification across `tests/test_gem_defense_security.py` + `tests/test_gem_cac_verifier.py` + GEM regression suite (live hardware PIN paths intentionally excluded from automated headless CI to protect smartcard 3-strike PIN counters) plus live read-only 4-slot DoD CAC verification | **MET (Hardware-Safe Scope)** |
| **SSDF RV.1** | NIST SP 800-218 / CISA Supply Chain | Upgraded `cryptography` to `51.0.1` (`>=49.0.0`); `pip-audit` reports **`0` CVEs** across `cryptography==51.0.1`, `asn1crypto==1.5.1`, `cffi==2.1.1`, `pycparser==3.0`, `pycryptodome==3.23.0`, `pycryptodomex==3.23.0`; CycloneDX 1.5 SBOM generated with SHA-384 module digests | **MET (`0` CVEs)** |
| **CISA-SBD2** | CISA Secure by Design | Radical transparency: all residual risks and known anomalies documented openly in Section 5 below | **MET** |

---

## 5. SAFE CODE 10-Section Summary & Known Anomalies (Radical Transparency)

1. **Scope & Trust Boundaries:** Local desktop application layer (`~/.local/share/caustic/` and `~/.config/caustic/` hardened to `0700`/`0600` with `O_NOFOLLOW`). Untrusted inputs: external PDFs, `.signature.json` records, `.cac.sig.json` attestations, external X.509 PEMs/CRLs, and `.nuclide.seal` files.
2. **Known Anomaly `CAC-KA-001` (Offline Revocation Boundary):** In default air-gapped operation without local CRL files imported into `~/.local/share/caustic/trusted_crls/`, GEM cannot determine whether an unexpired certificate was revoked after issuance. **Mitigation:** GEM explicitly reports `revocation_status="NOT_CHECKED_OFFLINE"`, includes a built-in Offline DoD/CERN CRL Manager with live `nextUpdate` expiry warnings, and provides an explicit opt-in online OCSP check button (automatically blocked when Air-Gap Mode is active).
3. **Known Anomaly `CAC-KA-002` (Application-Layer vs Kernel/Disk Boundary):** `GemCacLockOverlay` locks the GEM GTK window, wipes sensitive RAM caches, and can optionally trigger `loginctl lock-session` on CAC removal. It is **not** a Linux PAM/kernel login replacement or full-disk encryption (LUKS) substitute; an attacker with physical root/disk access on an unencrypted host can inspect unsealed files. **Mitigation:** Seal sensitive exports with GEM's AES-256-GCM `.nuclide.seal` vault (passphrase or CAC Slot 9D) and pair GEM with OS-level LUKS/BitLocker/FileVault disk encryption.
4. **Known Anomaly `CAC-KA-003` (CLOSED - Crypto Supply Chain Upgrade):** Previously flagged 6 CVEs in host `cryptography==43.0.3`. **Resolution:** Upgraded host `cryptography` to `51.0.1` (`>=49.0.0`); `pip-audit` now confirms **`0` CVEs** across the entire crypto stack (`cryptography`, `asn1crypto`, `cffi`, `pycparser`, `pycryptodome`, `pycryptodomex`), and the 12-control self-audit (`SC-13`) actively enforces `cryptography >= 49.0.0`.
5. **Known Anomaly `CAC-KA-004` (USB CCID Reader Power-Cycle Window):** USB CCID readers such as `Alcor Micro AU9540` take ~1.3s to re-enumerate immediately after a prior PC/SC process closes. **Mitigation:** GEM uses single-session in-process `ctypes` PKCS#11 reads (`_pkcs11_read_certs_direct`) with automatic 1.5s settle retry when a reader is present, and avoids opening redundant `pkcs11-tool` sessions during UI scans.
6. **Known Anomaly `CAC-KA-005` (Embedded PDF CAC Signing via Poppler `pdfsig`):** Poppler's `pdfsig` CLI only accepts smartcard key passwords on process `argv` (`-kpw`), which would momentarily expose a user's CAC PIN in `/proc/<pid>/cmdline`. **Mitigation:** GEM refuses `sign_pdf_document(mode="cac")` under our zero-argv PIN policy and provides `sign_file_detached_cac()` (pure in-process `ctypes` PKCS#11 `C_Login` + immediate `ctypes.memset` wipe) emitting verifiable `.cac.sig.json` attestations bound to the PDF's exact SHA-256 and SHA-384 digests.
