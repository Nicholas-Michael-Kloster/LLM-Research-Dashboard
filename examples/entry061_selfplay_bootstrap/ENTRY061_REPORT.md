# OMR Entry 061 (Vault #7): Zero-Label Cross-Family Self-Play Bootstrapping

- **Contract:** `gem-zero-label-selfplay-bootstrap/v1.0`
- **Axiom:** `measurement != evidence != belief update != action`
- **Proof Packet:** `4/4 PROVED` (`SHA-384 bcd23e2f686a4f8b`)
- **Metrics SHA-384:** `1c7f5a1a67972f1f7fa702dd`
- **Models (`gamma_ID = 0`):** Student `HuggingFaceTB/SmolLM2-135M-Instruct` (HuggingFace SmolLM2) <-> Cross-Family Peer `Qwen/Qwen2.5-1.5B-Instruct` (Alibaba Qwen2.5)
- **Oracle Gold Labels Used in Discovery/Training:** `0` (strictly zero; deterministic L4 SymPy certificate verification only)
- **Train / Holdout Firewall:** `40` Train / `40` Strictly Disjoint Unseen Holdout (`overlap = 0`)
- **Constitutional Guardrails:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`

## 1. Zero-Label Cross-Family VPIN Discovery & Echo-Chamber Control (`N_train = 40`)

| Discovery Signal | Cross-Family Peer (`Qwen2.5-1.5B`, `gamma_ID = 0`) | Same-Lineage Control (`SmolLM2-135M` rephrased, `F61b`) |
| :--- | ---: | ---: |
| Student Gen 0 Train Pass (`D_rep` Replay Anchors) | 10/40 (25.0%) | 10/40 (25.0%) |
| Peer Train Pass (L4 SymPy Certified) | 14/40 (35.0%) | 10/40 (25.0%) |
| Zero-Label Discordant Rescues (`D_fix`: S fail, P pass) | **14/40** | **0/40** |
| Error Correlation `rho(E_S, E_P)` | `-0.4237` | `1.0000` |
| Mean Cross-Family VPIN `D_JS` (Discordant vs Concordant) | `0.3140` vs `0.0630` bits | n/a (same weights) |
| Mutual Failures (`ABSTAIN_DEFER`, never fabricated) | 16/40 | 30/40 |

## 2. Controlled LoRA Ablation on Strictly Disjoint Unseen Holdout (`N_holdout = 40`)

| Metric (Unseen Holdout `N = 40`, `overlap = 0`) | Gen 0 Base (`SmolLM2-135M`) | Arm A: Unanchored `F61a` (`D_fix` only, `lambda_KL=0`) | Arm B: Replay-Anchored (`D_fix + D_rep`, `lambda_KL=0.50`) |
| :--- | ---: | ---: | ---: |
| Unseen Holdout L4 SymPy Accuracy | 10/40 (25.0%) | 10/40 (25.0%) | 10/40 (25.0%) |
| Lift vs Gen 0 (`b01` wins : `b10` losses, McNemar `p`) | baseline | +0.0 pp (`0:0`, `p=1.0000`) | +0.0 pp (`0:0`, `p=1.0000`) |
| Retained Stability (`Gen 0`-Correct Holdout Retained) | 10/10 (100.0%) | 10/10 (100.0%) | 10/10 (100.0%) |
| Full-Vocab Held-Out Drift `mean / max D_JS` (bits) | `0.0000 / 0.0000` | `0.0418 / 0.0529` | `0.0028 / 0.0041` |
| Retained-Set Mean `D_JS` Drift (bits) | `0.0000` | `0.0399` | `0.0027` |
| Counterexample `F14` Retention (`Q4_0` vs `F16` cos) | n/a | `0.0698` vs `0.988119` | `0.0445` vs `0.932301` |
| Halbwachs Lyapunov Gate (`V_deployed <= V_gen0`) | `V = 0.7500` | **`PROMOTE`** (`V_dep = 0.7500`) | **`PROMOTE`** (`V_dep = 0.7500`) |

## 3. Honest Counterexamples & Structural Boundaries

- **Counterexample `F61a` (Unanchored Discordance-Only Drift):** Removing self-verified replay anchors (`alpha_rep = 0`) and KL trust-region anchoring (`lambda_KL = 0`) caused `0.0418` mean / `0.0529` max full-vocab `D_JS` drift and `0` holdout regressions vs `0.0028` mean / `0.0041` max `D_JS` and `0` regressions under Replay-Anchored LoRA (Theorem `P61.2`).
- **Counterexample `F61b` (Same-Lineage Echo Chamber):** Rephrasing the same model (`SmolLM2-135M`) yielded error correlation `rho = 1.0000` and only `0/40` rescues vs `14/40` rescues from the strictly independent `gamma_ID = 0` peer `Qwen2.5-1.5B` (Theorem `P61.1`).
- **Counterexample `F14` (4-Bit LoRA Erasure Confirmed on Real Trained Weights):** Across all 24 trained LoRA attention matrices, `Q4_0` quantization degraded update cosine retention to `0.0445`, whereas exact `F16` preserved `0.932301`.
- **Scope Limit (`135M` Capacity & Single-Step Choice Horizon):** Single-step letter LoRA updates on a 135M base model cannot invent multi-step symbolic arithmetic algorithms from scratch without chain-of-thought scratchpads; whenever a candidate LoRA fails to clear the unseen holdout Lyapunov + `D_JS < 0.25` gate, the Halbwachs Promotion Gate blocks deployment cleanly (`V_deployed <= V_gen0`).
- **Counterexample `F61c` (135M Single-Token Capacity & Slot-Locking Floor):** Although cross-family `gamma_ID = 0` discovery isolated `14/40` L4 SymPy-verified rescues (with `4.99x` VPIN `D_JS` contrast `0.3140` vs `0.0630` bits and `rho = -0.4237` vs same-lineage `rho = 1.0000`, `0/40` rescues) and Replay-Anchored KL LoRA contracted full-vocab drift by `14.89x` (`mean D_JS = 0.0028` vs `0.0418` bits, `b10 = 0`), single-token 4-choice LoRA updates on a `135M` slot-locked student yielded `0.0 pp` unseen holdout accuracy lift (`10/40 -> 10/40`, McNemar `p = 1.0000`). Bootstrapping actual symbolic accuracy requires executable multi-step traces (Program-of-Thought) or higher-capacity base models (`>= 1.5B-4B`) rather than single-token letter targets.
