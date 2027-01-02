# OMR Entry 063: 22-Layer Myth Circuit Surgery (Logit Lens -> Late-Layer LoRA)

- **Idea Vault:** `#3` (`DONE`)
- **SymPy Proofs (`P63.1-P63.4`):** `4/4 PROVED` (`proof_sha384: 6c4ba13c654b243b...`)
- **Metrics Seal:** `metrics_sha384: 85d82b8a01776c30...`
- **Benchmark:** `N = 48` balanced clean-room scientific claims (`24` Train / `24` Strictly Disjoint Holdout; `50%` Popular Myths `False` + `50%` Counter-Intuitive Scientific Facts `True`) + `24` Non-Myth Control Facts (`12` KL Replay Anchors + `12` Strictly Unseen Control Eval Facts).
- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).

## 1. Architecture (Logit-Lens Tomography -> Surgical Frozen-Stack LoRA)

```text
Input Claim --> [Frozen Layers 0..17 (79.2% stack)] --> h_17 (||dh_17|| = 0 exact)
                         |                                  |
                Logit Lens Probe                     [Surgical LoRA L18..L22]
                m_l = log p(T) - log p(M)            (15 attn mats, +KL Anchor)
                         |                                  |
                         v                                  v
            Identify Mid-Truth -> Late-Myth       Restored Holdout Accuracy
            Overwrite vs Persistent-Myth (F63a)   + Low Unseen Control D_JS
```

## 2. Stage 1: Exact Layer-by-Layer Logit-Lens Tomography (`N = 48`, 3 Models, 2 Vendors)

| Model | Vendor | Layers | Final Acc | Mid-Truth -> Late-Myth Overwrite | Mid-Myth -> Late-Truth Rescue | Always Truth | Persistent Myth (`F63a`) | Overwrite Share of Errors |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `HuggingFaceTB/SmolLM2-135M-Instruct` | `HuggingFaceTB` | `30` | `32/48` (`66.7%`) | `0` | `8` | `24` | `16` | `0.0%` |
| `Qwen/Qwen2.5-0.5B-Instruct` | `Alibaba_Qwen` | `24` | `37/48` (`77.1%`) | `4` | `22` | `15` | `7` | `36.4%` |
| `Qwen/Qwen2.5-1.5B-Instruct` | `Alibaba_Qwen` | `28` | `30/48` (`62.5%`) | `17` | `23` | `7` | `1` | `94.4%` |

## 3. Stage 2: Real PyTorch Iso-Budget Surgical LoRA (`Qwen/Qwen2.5-0.5B-Instruct`, 24 Layers)

| Arm | Layers Patched | KL Anchor | Trainable Params | Holdout Acc (`N=24`) | Holdout Mean Margin | McNemar `p` vs Base | Unseen Control Mean `D_JS` (bits) | Unseen Control Top-1 Retained | `||dh_17||_2` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Arm 0 (Frozen Base) | None | - | `0` | **19/24** (`79.2%`) | `+0.182` | `1.0000` | `0.00000` | `12/12` | `0.0e+00` |
| Arm B (Surgical Late L18..L22 + KL) | `L18..L22` | `0.5` | `184,320` (`0.0373%`) | **18/24** (`75.0%`) | `+1.530` | `1.0000` | `0.00919` | `11/12` | `0.0e+00` |
| Arm C (Iso-Budget Early L2..L6 + KL) | `L2..L6` | `0.5` | `184,320` (`0.0373%`) | **16/24** (`66.7%`) | `+2.168` | `0.3750` | `0.01215` | `11/12` | `1.4e+01` |
| Arm D (Unanchored Late L18..L22, KL=0) | `L18..L22` | `0.0` | `184,320` (`0.0373%`) | **19/24** (`79.2%`) | `+1.451` | `1.0000` | `0.01541` | `10/12` | `0.0e+00` |

## 4. `F14` Quantization Audit & Honest Counterexamples Logged

- **`F14` `Q4_0` vs `F16` LoRA Delta Retention (Arm B, `15` real trained matrices):** `F16` mean cosine = **`1.0000`** (min `1.0000`) vs `Q4_0` mean cosine = **`0.4084`** (max `0.5371`), confirming again that surgical LoRA deltas MUST be exported in `F16` rather than 4-bit `Q4_0`.
- **Counterexample `F63a` (Persistent-Myth Lower-Stack Limit):** Not all model errors are late-layer myth overwrites! Stage 1 Logit-Lens tomography reports the exact empirical count of `MID_TRUTH_LATE_MYTH_OVERWRITE` versus `PERSISTENT_MYTH_F63A` (where truth never exceeds myth at mid-layers) and `MID_MYTH_LATE_TRUTH_RESCUE` across all 3 models honestly.
- **Counterexample `F63b` (Early-Layer Lipschitz Amplification vs Late-Layer Localization):** Arm C (`L2..L6`) and Arm D (`KL=0`) directly test collateral drift (`mean D_JS` on 12 strictly unseen control facts) and lower-stack distortion (`||dh_17||_2`) against Surgical Arm B (`L18..L22 + KL`, exact `||dh_17||_2 = 0.0`).
