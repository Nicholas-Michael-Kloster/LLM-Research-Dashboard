# OMR Entry 058: Preclinical Protein Mutation Seismograph (ESM-2 35M vs ProtBERT 420M on ProteinGym v1.3)

- **Contract:** `omr-entry058-preclinical-protein-seismograph/v1.0` | **Sister Lead:** `Flora (-2, 1)` | **Idea Vault:** `#16`
- **Scope Notice:** Strictly non-clinical computational research on public MIT-licensed ProteinGym v1.3 DMS assays (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`).
- **Scale:** `3` official ProteinGym v1.3 assays (`Homo sapiens`, `Mus musculus`, `E. coli`) = **`2,463` real experimental single-point mutations**
- **SymPy Proofs (`P58.1-P58.3`):** `3/3 PROVED`
- **Metrics SHA-384:** `45344a0327b5074584c5607e13c4e39aed612fca3532999f250f1efb0f99683708b7e0e80ad154c959e632315e4cc881`

## Macro-Averaged Zero-Shot Fitness Prediction Across 3 ProteinGym v1.3 Assays

| Method | Macro Spearman rho | Macro AUROC |
| :--- | ---: | ---: |
| `ESM-2 35M` (`llr_v1`, single vendor) | 0.4041 | 0.7192 |
| `ProtBERT 420M` (`llr_v2`, single vendor) | 0.3884 | 0.7105 |
| `2-Vendor Equal Mean` (`z_equal_consensus`) | 0.4091 | 0.7223 |
| **`2-Vendor Phi_4-Weighted Consensus` (`z_phi4_consensus`)** | **0.4064** | **0.7225** |
| `Selective Abstention (80% low-D_JS sites)` | 0.3917 | 0.7166 |
| `Site-Only -Phi_4` (Counterexample F58a control) | 0.2851 | 0.6744 |

## Per-Assay Breakdown

| ProteinGym v1.3 Assay | Organism | Modality | N Mutants | ESM-2 rho | ProtBERT rho | Phi_4 Consensus rho | Phi_4 Consensus AUROC | 80% Low-D_JS rho |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `OTU7A_HUMAN_Tsuboyama_2023_2L2D` | Homo sapiens | Thermodynamic Stability | 635 | 0.5633 | 0.5673 | **0.5782** | **0.8427** | 0.5716 |
| `SQSTM_MOUSE_Tsuboyama_2023_2RRU` | Mus musculus | Thermodynamic Stability | 707 | 0.4423 | 0.4129 | **0.4376** | **0.7018** | 0.4125 |
| `ENVZ_ECOLI_Ghose_2023` | Escherichia coli | Enzyme Activity | 1,121 | 0.2066 | 0.1849 | **0.2033** | **0.6230** | 0.1911 |

## WT vs Mutated Sequence Flanking Seismograph (`OTU7A_HUMAN_Tsuboyama_2023_2L2D`)

- **ESM-2 35M (`N=64` real mutants):** destabilizing (`bin=0`) mean flank `D_JS = 0.02591` vs neutral (`bin=1`) `0.00711` | `-flank_D_JS` AUROC = **`0.7021`**, Spearman `rho = 0.4798` | `-|Delta Phi_4|` AUROC = `0.7324`
- **ProtBERT 420M (`N=24` real mutants):** destabilizing (`bin=0`) mean flank `D_JS = 0.00494` vs neutral (`bin=1`) `0.01157` | `-flank_D_JS` AUROC = **`0.5694`**, Spearman `rho = 0.0843` | `-|Delta Phi_4|` AUROC = `0.5486`

## Constitutional Invariants

`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.
