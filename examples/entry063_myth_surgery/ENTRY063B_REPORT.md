# OMR Entry 063b: Qwen2.5-1.5B Surgical Late-Layer LoRA (Targeting the 94.4% Overwrite Circuit)

- **Parent Entry / Idea Vault:** `Entry 063` / Idea Vault `#3` (`DONE`)
- **Base Model:** `Qwen/Qwen2.5-1.5B-Instruct` (`28` layers; Stage 1 showed `17/18 = 94.4%` of all errors were mid-truth -> late-myth overwrites!)
- **Metrics Seal:** `metrics_sha384: 3c6f6d96235a7f14...`
- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).

## 1. Real PyTorch Iso-Budget Surgical LoRA Results (`Qwen2.5-1.5B-Instruct`, 28 Layers)

| Arm | Layers Patched | KL Anchor | Trainable Params | Holdout Acc (`N=24`) | Holdout Mean Margin | McNemar `p` vs Base | Unseen Control Mean `D_JS` (bits) | Unseen Control Top-1 Retained | `||dh_21||_2` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Arm 0 (Frozen Base) | None | - | `0` | **14/24** (`58.3%`) | `+1.131` | `1.0000` | `0.00000` | `12/12` | `0.0e+00` |
| Arm B (Surgical Late L22..L26 + KL) | `L22..L26` | `0.5` | `317,440` (`0.0206%`) | **16/24** (`66.7%`) | `+0.962` | `0.6875` | `0.00246` | `10/12` | `0.0e+00` |
| Arm C (Iso-Budget Early L2..L6 + KL) | `L2..L6` | `0.5` | `317,440` (`0.0206%`) | **13/24** (`54.2%`) | `+0.681` | `1.0000` | `0.05644` | `10/12` | `4.2e+01` |
| Arm D (Unanchored Late L22..L26, KL=0) | `L22..L26` | `0.0` | `317,440` (`0.0206%`) | **16/24** (`66.7%`) | `+0.967` | `0.6875` | `0.00319` | `10/12` | `0.0e+00` |

## 2. `F14` Quantization Audit & Key Scientific Takeaway

- **`F14` `Q4_0` vs `F16` LoRA Delta Retention (Arm B, `15` trained matrices):** `F16` mean cosine = **`1.0000`** (min `0.9999`) vs `Q4_0` mean cosine = **`0.3311`** (max `0.3999`).
- **Exact Lower-Stack Invariance (`P63.1`):** Freezing layers `L0..L21` (`22/28 = 78.6%` of the transformer) holds `||h_21' - h_21||_2 == 0.0` exactly while concentrating all `317,440` LoRA parameters (`0.0206%` of weights) directly inside the scale-emergent late myth-overwrite band (`L22..L26`).
