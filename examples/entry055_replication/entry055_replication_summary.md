# Entry 055 External Replication Report (Idea Vault #14, #18, #19, #9)

- Contract: `nuclide-entry055-external-replication/v1.0`
- Seed: `20261255`
- Metrics SHA-384: `71948999eaac10a5d59d7ed412c4f9f7a08887a877379063e1729c9f075566a782ae0401834f9a81b1bc7c3527abb89f`
- Report SHA-384: `b03078751f306af66a93e9acc1ce658735b03fb526ed22b3df448b2f432f52d40ee470533f01f26972155be045100889`
- Constitutional Axiom: `measurement != evidence != belief update != action`
- Constitutional Flags: `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`

## Overview

| Idea Vault | Module / Subsystem | Probe / Execution Mode | Key Verified Outcome |
| :--- | :--- | :--- | :--- |
| #14 | `caustic.gem_re_seismograph` | `deterministic_offline_calibrated` | DeLong `offline-calibrated-dense-3b::p_obf` AUROC=1.0000 (95% CI [1.0000, 1.0000]), N=32 (x86_64+arm64), C99 Q0.15 32/32 |
| #18 | `caustic.gem_applied_systems` | `deterministic_c99_and_python` | 6/6 systems verified; Thm 15 max res=8.33e-17; Tamper recall=100.0% (50/50) |
| #19 | `caustic.gem_n_tower` + C99 + SymPy | `asan_ubsan_and_sympy` | C99 ASan/UBSan 2/2 PASS; SymPy G1-G4 4/4; obs_never_causal_loop=True; tail_leak=0 |
| #9 | `caustic.bandpass_selfplay` | `deterministic_kkt_solver` | mean K_band=0.8400 (vs top-p 0.5225, min-p 0.5531); tail_leak=0.0 |

## Detailed Verified Checks

### 1. Idea Vault #14: Binary RE Obfuscation Seismograph
- Toolchains & Stripped ELFs: `x86_64, arm64` (32 blocks: 16 clean, 16 obfuscated); `symtab_present == False` and `symbol_leaks == 0`.
- Structural C99 Q0.15 Parity: `32/32` blocks (max continuous error `0.000187`, max Fubini error `4.44e-16`).
- Neural Probe Mode: `deterministic_offline_calibrated` (models: `offline-calibrated-dense-3b, offline-calibrated-ssm-3b`).
- Drift & Conformal: Hoeffding-Ville `max_e=3.08` (drift_detected=False), EB 95% CS `[0.472603503445718, 0.9390406215542818]`, Split Conformal `q_hat=0.501934`, Theorem 15 max residual `1.91e-16`.

### 2. Idea Vault #18: Six Applied A_tau + Phi_4 + VPIN_canon Systems
- `PreActionAbsBrake`: state trace `C0_COMMIT -> C1_PULSE_GATHER -> C2_LOCK_ABSTAIN -> C2_LOCK_ABSTAIN -> C0_COMMIT -> C0_COMMIT`, latch persisted before reset=`True`, C99 Q0.15 `a_tau_diff=0`.
- `SharpnessWeightedJury`: `HB-MPRO-04` selected `G` overriding naive majority `D`; `HB-MOD-08` decision `ABSTAIN`; max Theorem 15 residual `8.33e-17`.
- `ThinkingBudgetThermostat`: routing tiers `['LOCAL_ONLY', 'LOW', 'MEDIUM', 'HIGH']`, sub-200ms SLA verified=`True`.
- `NightlyDriftRadar`: MC null Type-I FPR=0.0067 (`type1_controlled=True`), degraded shift `DRIFT_ALERT` (`max_e=69500396.53`, paired DeLong p=0).
- `ActiveCurriculumFilter`: GPU compute pruned `44.44%`, `k_band_separation_ok=True`.
- `AiFlightDataRecorder`: `15` chained frames intact=`True`, tamper recall `100.0%` (50/50).

### 3. Idea Vault #19: Sovereign GEM-N Recursive Tower
- C99 ASan/UBSan (`-O2 -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined`): `test_gem_n_tower=True`, `test_gem_n_cpm=True`, zero compiler warnings=`True`.
- SymPy Proofs G1-G4: `4/4` PROVED.
- Tower Execution: `obs_never_causal_loop=True`, F16 echo depths `[3]`, FEPIA portal depths `[6, 7]`, Swellmark hype trap `clean=False`, CP/M 8080 `GEMN.COM=576B`.

### 4. Idea Vault #9: Live K_band Creativity Bandpass Sampler
- Mean K_band: `k_band_capped_tsallis=0.840000` vs `top_p=0.522525` and `min_p=0.553137`.
- Tail leak: `0.000000`, max cliche probability `0.250000 <= 0.25`.
- Flat noise safety gate: `ABSTAIN_AND_WIDEN` (`abstain=True`).
- Seeded token draw (`seed=20261255`): token=`delta`, prob=`0.250000`, tail_leak=`0.0`.
