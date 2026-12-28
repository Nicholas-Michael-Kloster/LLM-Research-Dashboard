# Dual Licensing: GEM Community (GPL-3.0) & Commercial Pro / Enterprise

**GEM (`LLM-Research-Dashboard`)** is copyright (c) 2026 Nicholas Michael Kloster / Nuclide Research and is available under a **dual-licensing model**:

## 1. GEM Community Edition (Open Source, GPL-3.0-or-later)

You may download, run, study, modify, and redistribute GEM free of charge under the terms of the **GNU General Public License v3.0 or later** (see [LICENSE](LICENSE)).

GEM Community includes:
- Native Linux GTK3, macOS, and Windows desktop workbench (`gem-dashboard gui`)
- Local `:8790` LLM Intercept Proxy & Repeater (`gem-dashboard proxy`)
- Single-model 4-layer static & behavioral backdoor vetting (`gem-dashboard vet`)
- Local quantization-cliff & safety attestation (`gem-dashboard ptq-audit`, `gem-dashboard attest`)
- 10-Type Graph Gallery, Wordchart Studio, SYSTAT, and full reproducibility suites

## 2. Commercial Licenses (`GEM Pro`, `GEM Team`, `GEM Enterprise`)

Organizations that wish to integrate GEM into proprietary internal security pipelines, distribute closed-source derivatives without GPL-3.0 copyleft obligations, or run automated multi-model CI/CD compliance gates may purchase an offline-verified commercial license from **Nuclide Research**:

| Tier | Licensing Scope | Included Commercial Capabilities |
| :--- | :--- | :--- |
| **GEM Pro** (Individual Seat) | Non-GPL commercial seat license (offline Ed25519 `.lic`) | Executive Vector Audit PDFs (`gem-dashboard audit-pack`), SARIF 2.1.0 CI/CD outputs, full base-free Entry 038 quantization suites, batch model vetting |
| **GEM Team** (5 Seats) | Commercial multi-seat team license | Everything in Pro + GitHub Actions PR gating templates, custom allowlist/threshold policy packs, shared compliance receipts |
| **GEM Enterprise** (25-Seat Air-Gap Site) | Site-wide air-gapped commercial license | Everything in Team + custom air-gapped Ed25519 verification keys, deterministic offline release tarballs, priority engineering SLA |
| **48-Hour Model Security & Quantization Audit Sprint** | Fixed-fee engineering service (1-5 candidate models) | Turnkey execution of `vet` + base-free `ptq-audit` + `attest` + `garak`, signed Executive PDF + SARIF + SHA-384 bundle + engineering readout |

## 3. Offline Zero-Telemetry Verification

Commercial `.lic` files verify strictly offline using Ed25519 (`gem-dashboard license install /path/to/license.lic` and `gem-dashboard license status`). GEM performs zero license phone-home calls and sends zero telemetry.

## 4. Commercial Inquiries & Scope Notice

For commercial licensing or 48-Hour Model Security & Quantization Audit Sprints, contact `ablation@nuclide-research.com`.

GEM provides computational security auditing, calibration diagnostics, and reproducible verification artifacts (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).
