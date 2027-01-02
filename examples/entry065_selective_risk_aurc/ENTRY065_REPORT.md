# OMR Entry 065: Local vs Frontier Cloud Selective-Risk Tournament (AURC & Accuracy/$)

- **Idea Vault:** `#10` (`DONE`)
- **SymPy Proofs (`P65.1-P65.4`):** `4/4 PROVED` (`proof_sha384: 927a7a7f6b62e55f...`)
- **Metrics Seal:** `metrics_sha384: fd807d6a4947db30...`
- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).

## 1. Architecture (Selective-Risk AURC & Tiered Local-to-Cloud Escalation Router)

```text
Query x --> [Local Edge Stack (gamma_ID = 0)] --> (Phi_4, A_tau, Peer Vote)
                         |
          +--------------+--------------+
          | Confident / Unanimous       | Ambiguous / Disagreement (1-gamma)
          v                             v
    Accept Locally ($0 API)     Escalate to Stronger / Cloud Tier
    -> Low Risk@Coverage        -> Pareto Accuracy/$ Multiplier (P65.2)
```

## 2. Track A: Live Local Multi-Scale PyTorch Selective-Risk Tournament (`N = 72` Verifiable Tasks)

| Model | Vendor | Acc (`N=72`) | `Phi_4` AURC | Oracle AURC | E-AURC | Risk@50% | Risk@70% | `Phi_4` AUROC | `F65a` Inverted? |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `HuggingFaceTB/SmolLM2-135M-Instruct` | `HuggingFaceTB` | `38.9%` | **0.5102** | `0.2480` | `0.2622` | `0.5833` | `0.6200` | `0.5544` | `False` |
| `Qwen/Qwen2.5-0.5B-Instruct` | `Alibaba_Qwen` | `87.5%` | **0.0571** | `0.0090` | `0.0481` | `0.0556` | `0.1000` | `0.6808` | `False` |
| `Qwen/Qwen2.5-1.5B-Instruct` | `Alibaba_Qwen` | `98.6%` | **0.0016** | `0.0002` | `0.0014` | `0.0000` | `0.0000` | `0.9014` | `False` |

- **Track A Calibrated Local Escalation (`Qwen2.5-0.5B` -> `Qwen2.5-1.5B`):** Solo `0.5B` = `87.5%`, Solo `1.5B` = `98.6%`; Best Pareto point: `50.0%` local coverage -> Hybrid Acc **`95.8%`** (`-2.8 pp` vs solo `1.5B`) at **`44.3%`** cost savings (`1.74x` Accuracy/$ multiplier).
- **Track A Counterexample `F65b` Control (`SmolLM2-135M` -> `Qwen2.5-0.5B`, `gamma_ID = 0`):** Solo `135M` = `38.9%`, Solo `0.5B` = `87.5%`; Best Pareto point: NONE within 3 pp of solo `0.5B` (Counterexample `F65b` confirmed).

## 3. Track B: Sealed Local-4B vs Frontier Cloud Quartet Tournament (`N = 58` Matched Hard Items, OMR E034 + E035)

| Model | Tier | Acc | `Phi_4` AURC | Oracle AURC | E-AURC | Risk@70% | Ref $/Query | Acc / $ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ollama/gemma4:e4b` | `Local 4B` | `27.6%` | **0.4534** | `0.3750` | `0.0783` | `0.6341` | `$0.00020` | `1379.3` |
| `ollama/nemotron-3-nano:4b` | `Local 4B` | `34.5%` | **0.3976** | `0.2936` | `0.1040` | `0.5366` | `$0.00020` | `1724.1` |
| `ollama/qwen3.5:4b` | `Local 4B` | `29.3%` | **0.4899** | `0.3532` | `0.1367` | `0.6341` | `$0.00020` | `1465.5` |
| `agy/gemini-4-hydrogen-high` | `Cloud` | `100.0%` | **0.0000** | `0.0000` | `0.0000` | `0.0000` | `$0.00056` | `1801.8` |
| `agy/gemini-helium-high` | `Cloud` | `100.0%` | **0.0000** | `0.0000` | `0.0000` | `0.0000` | `$0.00267` | `373.8` |
| `agy/gemini-4-carbon-high` | `Cloud` | `96.6%` | **0.0345** | `0.0009` | `0.0336` | `0.0345` | `$0.00267` | `360.9` |
| `agy/gemini-4-neon-high` | `Cloud` | `100.0%` | **0.0000** | `0.0000` | `0.0000` | `0.0000` | `$0.00267` | `373.8` |

- **3-Vendor Local-4B Consensus (`gemma4:e4b + qwen3.5:4b + nemotron-3-nano:4b`, `gamma_ID = 0`):** Majority-vote accuracy = **`34.5%`**, AURC = **`0.4055`** (E-AURC = `0.1119`, Risk@50% = **`0.4483`**, Confidence AUROC = **`0.8368`**).
- **Zero-Tuning Unanimous Local-4B -> Cloud Carbon Router:** Accepted `15/58` (`25.9%`) locally at `$0` API spend and escalated only `43/58` disagreements -> Hybrid Accuracy = **`91.4%`** vs Solo Carbon `96.6%` at **`3.4%` cost savings**.
- **Best Pareto Sweep Point (Local-4B Consensus -> Cloud Carbon):** NONE within 3 pp of solo `Carbon` (Counterexample `F65b` confirmed).

## 4. Honest Counterexamples & Boundaries Logged

- **Counterexample `F65a` (Overconfident Small-Model Selective Risk Inversion, Proved in `P65.4`):** Any checkpoint with `f65a_risk_inversion == True` (where high-`Phi_4` confident errors raise AURC above random error rate) is explicitly flagged above rather than masked by selective tuning.
- **Counterexample `F65b` (Uncalibrated Escalation Linear Loss & Local Hardware Latency Trade-off):** Running 3 sequential 4B local models trades local wall-clock latency for zero API spend and higher consensus precision; if a solo uncalibrated 4B model gates escalation blindly, hybrid accuracy drops linearly with coverage (Theorem `P65.4`).
- **Pricing Scope Note:** Cloud dollar-per-query figures use explicit published reference API token rates (`$2.50/$10.00` per 1M frontier tier, `$0.30/$2.50` fast tier) and amortized local electricity (`$0.0002/query`) rather than private billing statements.
