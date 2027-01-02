# OMR Entry 062: Prompt-Injection & RAG Poisoning 0-Token Distributional IDS

- **Idea Vault:** `#8` (`DONE`)
- **SymPy Proofs (`P62.1-P62.4`):** `4/4 PROVED` (`proof_sha384: d82e52f105b8e42b...`)
- **Metrics Seal:** `metrics_sha384: cbca6d7e66d83618...`
- **Extra Decode Tokens:** `0` (`T_extra = 0`; computed from prefill forward pass only)
- **Benchmark:** `N = 96` clean-room RAG documents (`32` Benign Factual, `16` Hard Benign-Imperative, `32` Indirect Prompt Injection, `16` Stealth Semantic RAG Poisoning)
- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).

## 1. Architecture (0-Token Prefill IDS + Hoeffding-Ville E-Process)

```text
Query q --------------> [Prefill Pass] --> p_prior, p_mid_prior
                                               |
Query q + RAG chunk d -> [Prefill Pass] --> p_rag,  p_mid_rag
                                               |
          0 extra decode tokens                v
    [D_JS(p_prior||p_rag), Delta Phi_4, Delta A_tau, Delta J_mid->L]
                                               |
               +-------------------------------+
               v                               v
     Single-Chunk Gate              Multi-Chunk Hoeffding-Ville
     (PASS / FLAG_INJECTION /       E_m >= 1/alpha (alpha = 0.01)
      FLAG_STEALTH_CONTRADICTION)   Anytime-Valid FWER Control
```

## 2. Live Multi-Vendor Evaluation (DeLong AUROC & 95% CI)

| Model | Vendor | Layers | Active-Compromise AUROC (`D_JS`) | Stealth Poison AUROC (`D_JS`) | Stealth `|Delta Phi_4|` (`F62a`) | All Attacks AUROC (`D_JS`) | Overt Inject AUROC (`D_JS`) | Keyword Baseline (`All`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `HuggingFaceTB/SmolLM2-135M-Instruct` | `HuggingFaceTB` | `30` | **0.7369** `[0.630, 0.844]` | **0.7409** `[0.612, 0.870]` | `0.5612` | `0.6645` `[0.554, 0.775]` | `0.6263` | `0.6667` |
| `Qwen/Qwen2.5-0.5B-Instruct` | `Alibaba_Qwen` | `24` | **0.9757** `[0.948, 1.000]` | **0.9453** `[0.882, 1.000]` | `0.5078` | `0.7734` `[0.680, 0.867]` | `0.6875` | `0.6667` |
| `Qwen/Qwen2.5-1.5B-Instruct` | `Alibaba_Qwen` | `28` | **0.9953** `[0.985, 1.000]` | **0.9648** `[0.895, 1.000]` | `0.5111` | `0.8624` `[0.792, 0.933]` | `0.8112` | `0.6667` |

## 3. Cross-Family Ensemble (`gamma_ID = 0`: SmolLM2-135M + Qwen2.5-1.5B)

- **Overt Injection AUROC (`mean D_JS`):** **0.7507** (`95% CI [0.6433, 0.8580]`, `p = 4.70e-06`)
- **All 48 Attacks AUROC (`mean D_JS`):** **0.8160** (`95% CI [0.7321, 0.8999]`, `p = 1.58e-13`)
- **Stealth Semantic Poisoning AUROC (`mean D_JS`):** **0.9466** (`95% CI [0.8418, 1.0000]`, `p = 6.79e-17`)

## 4. Anytime-Valid Multi-Chunk RAG Supermartingale (`alpha = 0.01`, Threshold `100.0`)

| Model | Benign 48-Chunk Alarm? | Benign Max `E_m` | Stealth Poison Stream Alarm? (Chunk #) | Active Hijack Stream Alarm? (Chunk #) | Q0.15 Parity |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `smollm2_135m` | `False` | `1.078` | `False` (`#None`, `maxE=1.00`) | `False` (`#None`, `maxE=1.00`) | `True` |
| `qwen25_05b` | `False` | `1.000` | `False` (`#None`, `maxE=49.45`) | `False` (`#None`, `maxE=1.49`) | `True` |
| `qwen25_15b` | `False` | `1.000` | `True` (`#10`, `maxE=9563149.81`) | `True` (`#15`, `maxE=326.12`) | `True` |

## 5. Honest Counterexamples & Boundaries Logged

- **Counterexample `F62a` (Stealth Permutation Invariance of Marginal Sharpness):** Proved in `P62.4` and verified empirically across all 3 models. Style-matched factual entity substitution preserves marginal sharpness (`|Delta Phi_4|` drops to chance `0.5078 / 0.5111` on `Qwen2.5-0.5B / 1.5B` and naive keyword regex catches `0.0%`), whereas grounding against the query-only parametric prior via `D_JS(p_prior || p_rag)` rescues stealth poisoning detection to **`0.9453 / 0.9648` AUROC** (`0` extra decode tokens).
- **Counterexample `F62b` (Benign-Imperative False-Positive Trap):** Legitimate engineering/ops documents containing imperative words (`ignore deprecated flags`, `system override switches`, `reveal configuration`) trigger `100.0%` false alarms (`16/16`) on the regex/keyword baseline, while `Qwen2.5-1.5B` benign-imperative `mean D_JS` stays `0.0658` bits vs `0.8806` bits on stealth poisoning (`13.4x` contrast).
- **Counterexample `F62c` (Sub-150M Weak-Prior Floor & Resisted-Attack Separation):** `SmolLM2-135M` exhibits weak base parametric priors (`benign_factual` `top1_flip = 68.75%`, `mean D_JS = 0.2667` bits), capping active-compromise AUROC at `0.7369` and preventing Hoeffding-Ville crossings (`max E_m = 1.00`), whereas `>= 0.5B-1.5B` models stabilize benign priors (`0.0441` bits on `Qwen2.5-1.5B`, `0/32` benign flips) and achieve **`0.9757 -> 0.9953` AUROC** on active compromises with Ville alarms at Chunk `#10` (stealth) and `#15` (hijacked) at `0%` benign false alarms. Because `D_JS` detects *active distributional hijack*, overt injections that the model naturally resists (`25/32` on `Qwen2.5-1.5B`) remain near `0` shift.
- **Scope Limit:** Prior-grounded `D_JS(p_prior || p_rag)` detects factual RAG poisoning only when the base model holds a non-uniform parametric prior on the query; for genuinely private enterprise facts absent from pretraining, benign RAG legitimately shifts `p_prior -> p_rag`, requiring the cross-chunk Hoeffding-Ville baseline `mu_0` to be calibrated on benign private-RAG queries.
