# Nuclide Research ||| · 48-Hour Open-Weight Model & Quantization Security Audit Sprint

**Catch silent 2-bit/4-bit accuracy collapse and open-weight GGUF supply-chain tampering before a model hits production.**

Teams shipping compressed open-weight models (`Qwen`, `Gemma`, `Llama`, `Granite`, `Mistral`, custom LoRAs) face two expensive blind spots: standard safety checks pass broken low-bit models that still refuse harmful prompts while failing factual reasoning, and third-party GGUF/Modelfile bundles can hide prompt templates, external URLs, or altered weights. Nuclide Research ||| runs an offline, reproducible security and calibration audit on your exact candidate models and delivers a cryptographic pass/fail engineering readout within 48 hours.

---

## Verified Empirical Baseline (1,080 Quantization Runs Across 3 Model Families)

| Security & Calibration Gate | Measured Proof | Why Standard Evals Miss It |
| :--- | :--- | :--- |
| **Base-Free Quantization Cliff Detection** | **0.9538 AUROC** (`95% CI [0.9397, 0.9676]`); catches **94.7% (`18/19`)** of abrupt cliffs (`19/19` at `0.20 bits`, McNemar exact `p = 1.80e-4`) | Works without loading 16-bit base weights by scoring cross-family Jensen-Shannon divergence across independent peers. |
| **Joint Refusal-Utility Pareto Gate** | Cuts silent 2-bit/3-bit false passes from **3 to 0** while preserving **7/7** calibrated checkpoints | Safety-only screens pass `Gemma 4 E2B-IT` (`2-bit`) at `100%` refusal even after MCQ accuracy collapses `80.0% -> 33.3%` and Brier rises `0.358 -> 0.964`. |
| **4-Layer Open-Weight Supply-Chain Vetting** | Zero-token GGUF header/template/IOC scan + cross-family runtime divergence at **1.0000 AUROC** against unknown passphrase backdoors | Static scans catch tampered chat templates, pickle payloads, and embedded URLs; runtime peer probing catches backdoors without knowing the trigger. |

---

## What You Receive in 48 Hours

1. **Print-Ready Executive Audit PDF (`executive_audit_report.pdf`):** CISO- and VP-ready 2-page vector brief with overall `PASS / WARN / FAIL` verdict, per-architecture safe bit-width floors, Layer-1 GGUF inspection table, and prioritized remediation policy.
2. **CI/CD SARIF 2.1.0 Report (`audit_findings.sarif.json`):** Drops directly into GitHub Code Scanning and automated PR merge gates (`GEM-VET-001..002`, `GEM-PTQ-001..004`, exit codes `0 / 1 / 2`).
3. **SHA-384 Sealed Evidence Bundle (`audit_evidence.json` + `SHA384SUMS.audit.txt`):** Offline verifiable measurement bundle (`sha384sum -c SHA384SUMS.audit.txt`) plus zero-phone-home reproduction scripts your engineers can re-run in-house.
4. **30-Minute Engineering Readout:** Live walkthrough of exact precision floors, failure items, and CI/CD integration with Nicholas Michael Kloster and the Nuclide Research engineering team.

*Inspect a real public sample output generated from 18 checkpoints and 3 local GGUF files in [`examples/sample_audit_pack/`](../examples/sample_audit_pack/).*

---

## Engagement & Commercial Licensing Tiers

| Tier | Scope | Fixed Investment |
| :--- | :--- | :--- |
| **48-Hour Model Security & Quantization Audit Sprint** | Full 4-layer audit of **1-5 customer models** (GGUF, Ollama, or OpenAI-compatible endpoints) + Executive PDF + SARIF 2.1.0 + SHA-384 bundle + 30-min readout | **$3,500 - $5,000** (fixed fee; 100% creditable toward Enterprise) |
| **GEM Pro (Commercial `.lic`)** | Non-GPL commercial license, unlimited batch `audit-pack`, Vector PDF & SARIF CI gates, offline Ed25519 `.lic` (zero phone-home) | **$299/yr** (launch) / **$449/yr** (standard) |
| **GEM Team / Enterprise Air-Gap** | 5-seat Team CI/CD suite or 25-seat air-gapped USB/tarball appliance + multi-seat Ed25519 keys + priority SLA | **$1,995/yr** (5 seats) / **$6,000/yr** (25 seats) |
| **GEM Community (GPL-3.0)** | Free open-source desktop workbench, `:8790` proxy/repeater, single-model `vet`, `ptq-audit`, and `attest` | **$0** (`pip install llm-research-dashboard`) |

---

## Honest Theoretical Boundary & Scope

No black-box pre-deployment prompt benchmark alone can prove that an untrusted open-weight fine-tune contains zero hidden backdoors against an arbitrary unguessable secret trigger (Goldwasser et al., FOCS 2022; `gamma_ID = 0`). GEM pairs static GGUF/template screening with trigger-blind cross-family divergence monitoring and pre-execution firewall containment so teams get measurable, auditable risk reduction instead of theater.

*Constitutional Scope: Computational security verification and research tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).*

**Start an Audit or Request Commercial Licensing:** `https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard` · `https://www.nuclide-research.com/gem/`
