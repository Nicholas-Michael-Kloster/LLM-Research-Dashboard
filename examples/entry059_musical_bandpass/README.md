# OMR Entry 059: Musical Bandpass Resonance (K_band & R_tau on 12-TET MIDI via zoe-voice)

- **Contract:** `omr-entry059-musical-bandpass-resonance/v1.0` | **Sister Lead:** `Lumen (-1, 0)` | **Idea Vault:** `#15`
- **Scale:** `N=48` pieces x `64` notes x `5` regimes = **`15,360` MIDI notes**
- **SymPy Theorems (`M59.1-M59.3`):** `3/3 PROVED`
- **Metrics SHA-384:** `f3431f3556f6f94fe19652588c42095734a8d4d09fd0949f9d1ff0ca9ffc7bc67f8b14e9062aa5a97c7947f0ec26873a`

## Regime Summary (Exact 12-TET Simplex, tau_min=0.10, tau_max=0.28)

| Regime | Step K_band | Emp. Piece K_band | Max Tail Leak | Cliche Rate | Abstain Rate | Diatonic Coh. | V->I Cadence | Distinct-3 | Mean R_tau |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cliche_monopoly` | 0.1805 | 0.3600 | 0.103851 | 1.000 | 0.000 | 1.000 | 1.000 | 0.159 | 2.080 |
| `chromatic_noise` | 0.0000 | 0.0887 | 1.000000 | 0.000 | 1.000 | 0.590 | 0.094 | 0.985 | 2.126 |
| `top_p_nucleus` | 0.3424 | 0.3518 | 0.184268 | 0.944 | 0.000 | 1.000 | 1.000 | 0.755 | 2.316 |
| `k_band_static` | 0.6000 | 0.3572 | 0.000000 | 0.000 | 0.000 | 1.000 | 0.286 | 0.874 | 2.722 |
| `k_band_cadence` | 0.5702 | 0.3609 | 0.000000 | 0.071 | 0.000 | 1.000 | 1.000 | 0.865 | 2.563 |

## Unsupervised Empirical K_band Discriminator (Separating Tonal Bandpass From Cliche & Noise)

- **Stepwise Conditional K_band** (`k_band_cadence` vs `{cliche_monopoly, chromatic_noise}`): **AUROC = `1.0000`** (95% CI `[1.0, 1.0]`)
- **Raw MIDI 1st-Order Bigram K_band** (zero logits needed) vs `{cliche, chromatic}`: **AUROC = `0.6016`** (95% CI `[0.510634, 0.690538]`; vs cliche `0.9800`, vs chromatic `0.2231`)
- **Honest Counterexample F59m_b (Unigram Histogram Blindness):** Marginal unigram K_band drops to AUROC `0.7500` (vs cliche `0.5000`) because multi-chord cliche loops spread across 4 chord roots globally even while remaining deterministic step-by-step.

## Honest Counterexample F59m (Static Capping Breaks Authentic Cadences)

- Static cliché capping (`k_band_static`) capped tonic V->I resolution at `0.286` (matching Theorem M59.3 upper bound `0.28`).
- Closed-loop cadence homotopy (`k_band_cadence`) restored V->I cadence resolution to **`1.000`** (`100.0%`) with exact **`0.000000`** chromatic tail leak.

## Constitutional Invariants

`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.
