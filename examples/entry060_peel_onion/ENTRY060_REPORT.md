# OMR Entry 060 (Vault #1): Black-Box Peel-the-Onion Softmax Reconstruction

- **Contract:** `gem-blackbox-peel-onion/v1.0`
- **Axiom:** `measurement != evidence != belief update != action`
- **Proof Packet:** `4/4 PROVED` (`SHA-384 b897598586868935`)
- **Metrics SHA-384:** `8a0451efc80cec33291b6b65`
- **Constitutional Guardrails:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`

## 1. Problem & Formal Invariants

Closed cloud APIs frequently withhold output logprobs (`gamma_ID = 0`). Entry 060 proves and verifies two orthogonal zero-logprob black-box tomography regimes:

1. **Regime A (Logit-Bias Peel-the-Onion):** Using ONLY a 1-integer argmax oracle `y*(b) = argmax_v (z_v + b_v)`, peel the exact ordered top-K vocabulary tokens in `K` knockout queries and bisect each gap `Delta_r = z_{i_1} - z_{i_r}` in `m` steps (`|Delta_hat - Delta| <= B / 2^(m+1)`, Theorem `P60.1`, `P60.2`). Theorem `P60.4` certifies an exact full-vocabulary Zero-Miss `A_tau` stopping rule: once `p_K^(K) * exp(2*eps_m) <= tau`, ZERO unpeeled tokens anywhere in the V-token vocabulary can exceed `tau`.
2. **Regime B (Zero-Logit-Bias Cyclic Permutation + Iterative Knockout):** For text-only APIs exposing neither logprobs nor `logit_bias`, run all `m` cyclic rotations across peel layers `m = K..2` (`K*(K+1)/2 - 1` queries, `9` for `K=4`). Theorem `P60.3` proves exact cancellation of arbitrary first-order additive slot biases (`residual = 0`).

## 2. Live 2-Vendor White-Box-Audited Black-Box Results (`N = 64` Regime A + `N = 48` Regime B)

### Regime A: Zero-Logprob Logit-Bias Peel-the-Onion (`K = 10, m = 12, B_max = 20, tau = 0.12`)

| Metric | SmolLM2-135M (V=49,152) | Qwen2.5-0.5B (V=151,936) |
| :--- | ---: | ---: |
| Exact Top-10 Rank Match | 100.00% | 100.00% |
| Mean Conditional TV Error | 0.000277 | 0.000338 |
| P60.2 Conditional & Full TV Bounds Held | 100.0% / 100.0% | 100.0% / 100.0% |
| P60.4 Zero-Miss A_tau Certificate Held | 100.0% | 100.0% |
| Exact A_0.12 Match (All / Low-Tail M<=0.15) | 71.9% / 100.0% (n=14) | 53.1% / 92.3% (n=13) |
| Phi_4 Spearman rho (p-value) | 0.9813 (4.984e-23) | 0.9696 (6.861e-20) |
| Phi_4 MAE (All / Low-Tail M<=0.15) | 0.0984 / 0.0330 | 0.0782 / 0.0227 |
| K_band Spearman rho (MAE) | 0.3894 (0.1054) | 0.2003 (0.1662) |
| Adaptive Early-Stop Query Savings (Zero-Miss Held) | -74.4% (32.5 vs 127.0 q; 100.0%) | -66.1% (43.0 vs 127.0 q; 100.0%) |
| F60b Tail-Mass vs Phi_4 Bias rho | 0.9465 (high-tail bias +0.1493) | 0.9197 (high-tail bias +0.1162) |
| F60b Bias-Cap Censored Prompts (B_max=5.0) | 6/32 | 8/32 |

### Regime B: Zero-Logit-Bias Cyclic Permutation + Knockout (`N = 24` 4-Option Items per Model, `9` Queries/Item)

| Metric | SmolLM2-135M | Qwen2.5-0.5B |
| :--- | ---: | ---: |
| Full 4-Option Ranking Kendall tau (All / Factual / Ambig) | -0.0417 / 0.0833 / -0.1667 | 0.0833 / -0.0278 / 0.1944 |
| Top-1 Match vs Debiased GT (Cyclic vs Unpermuted) | 33.3% vs 29.2% | 37.5% vs 41.7% |
| Factual Gold Accuracy (Cyclic vs Unpermuted) | 16.7% vs 16.7% | 16.7% vs 25.0% |
| Layer-0 Position-Bias Instability PBI (Factual / Ambig) | 0.7083 / 0.7083 | 0.7292 / 0.7500 |
| F60a Measured Prompt-Knockout IIA Drift eta_ctx (Mean / Max) | 0.0570 / 0.1250 | 0.2095 / 0.5424 |
| F60a Real IIA Rank Inversions (Layer 0 -> Layer 1) | 16/24 (66.7%) | 15/24 (62.5%) |

### Live HTTP Zero-Logprob Black-Box Ollama Verification (`216` Live Queries, `gamma_ID = 0`)

| Vendor Endpoint | Status | Live Queries | Invalid Replies | Factual Acc (Cyclic vs Unperm) | Mean PBI (Fact / Ambig) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `gemma3:270m` (google_gemma) | OK | 108 | 0 | 16.7% vs 16.7% | 0.7083 / 0.7500 |
| `qwen2.5:0.5b` (alibaba_qwen25) | OK | 108 | 0 | 16.7% vs 16.7% | 0.7500 / 0.7500 |

- Cross-family Top-1 agreement (`gamma_ID = 0`): factual `6/6`, ambiguous `6/6`.

## 3. Honest Counterexamples & Structural Failure Boundaries

- **Counterexample `F60a` (Prompt-Knockout IIA Context Drift):** Physically removing the Layer-0 winner from a text-only prompt alters attention/KV context, shifting surviving option logits by `eta_ctx > 0` (`SmolLM2` mean `eta_ctx = 0.0570`, `Qwen2.5` mean `eta_ctx = 0.2095`) and causing real Layer-1 rank inversions (`16/24` and `15/24` items) whenever `eta_ctx > Delta_23 / 2` (Theorem `P60.3`).
- **Counterexample `F60b` (Tail-Mass Blindness & Bias-Cap Censoring):** When `M_tail(K) > 0.15` on high-entropy prompts, conditional top-K renormalization systematically inflates `Phi_4` by factor `1 / (1 - M_tail)` (Theorem `P60.4`), flagged automatically by `F60b_TAIL_MASS_BLINDNESS_RISK`. Under capped API biases (`B_max = 5.0`), deep sharp gaps censor (`6/32` SmolLM2, `8/32` Qwen2.5).
- **Counterexample `F60c` (Hard-Argmax Slot-Locking Saturation on Sub-1B Text-Only Oracles):** While Theorem `P60.3` proves cyclic averaging cancels additive slot bias over continuous scores, 1-bit hard-argmax voting collapses whenever slot bias exceeds intrinsic option margin (`max_s beta_s - min_s beta_s > max_i u_i - min_i u_i`): the model outputs a fixed slot letter across all `m` shifts, yielding an exact `1/m` uniform vote tie (`PBI = (m-1)/m = 0.750` for `K=4`, observed empirically across `SmolLM2-135M` `PBI=0.708`, `Qwen2.5-0.5B` `PBI=0.729-0.750`, and live Ollama `gemma3:270m` / `qwen2.5:0.5b` `PBI=0.708-0.750`, driving Kendall `tau` to `-0.04..+0.08`). Consequently, `PBI >= (K-1)/K - 0.05` acts as a zero-logprob non-identifiability detector requiring an explicit `F60c_SLOT_LOCKED_ABSTAIN` gate rather than trusting tie-broken rankings.
