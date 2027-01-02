# Entry 057: Live Multi-Family Real-Token `K_band` Creativity Bandpass Sampler Shootout

- **Contract:** `omr-entry057-live-kband-creativity-sampler/v1.0`
- **Core Axiom:** `measurement != evidence != belief update != action`
- **Council Triad (9-Sister Honeycomb):** Coordinator `zoe (0,0)` | Lead `sage (-1,1)` | Support `tosi (1,-1)` | Verifier `mono (2,-1)`
- **SymPy Proofs:** `3/3` PROVED (`K57.1-K57.3`)
- **Seed:** `20261257` | **Deterministic `metrics_sha384`:** `49049cc72023120093bd0c8212d45e4b6765ebbb9e5f848a18afcbba7fa1df267da90d7e2d1eb05c360be143e68c9149`
- **Constitutional Invariants:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`

## 1. Experimental Protocol (Real Frozen Full-Vocabulary Weights, Zero Cloud Tokens)

All five samplers ran over exact full-vocabulary logits across **2 distinct model vendors and vocabularies** (`40` model-prompt pairs x `5` samplers = `200` live generations):

- **HuggingFace SmolLM2:** `HuggingFaceTB/SmolLM2-135M-Instruct` (`|V| = 49,152`, Llama-family dense 135M)
- **Alibaba Qwen 0.5B:** `Qwen/Qwen2.5-0.5B-Instruct` (`|V| = 151,936`, dense transformer 0.5B)
- **Split A (Creative / Divergent):** `12` prompts x `2` models = `24` paired trajectories (`16` max new tokens)
- **Split B (Factual / Convergent Controls):** `8` prompts x `2` models = `16` paired exact-match probes (`6` max new tokens)

## 2. Split A (Creative / Divergent, N = 24 Paired Trajectories)

| Sampler | Mean `K_band` | Mean Tail Leak | Max Tail Leak | Cliche Rate (`>0.25`) | Distinct-2 | 3-Gram Rep | Mean `R_tau` | Raw NLL |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `k_band_static` | `0.8240` | `0.000000` | `0.000000` | `0.0%` | `0.9167` | `0.0000` | `5.0082` | `2.6401` |
| `k_band_annealed` | `0.6571` | `0.000000` | `0.000000` | `26.9%` | `0.9472` | `0.0030` | `2.6095` | `1.7889` |
| `top_p` | `0.3595` | `0.120409` | `0.650097` | `88.3%` | `0.9556` | `0.0000` | `2.3978` | `1.6629` |
| `min_p` | `0.3740` | `0.060163` | `0.746232` | `90.4%` | `0.9722` | `0.0179` | `1.9750` | `1.3319` |
| `greedy` | `0.2100` | `0.000000` | `0.000000` | `100.0%` | `0.9556` | `0.0268` | `1.4756` | `0.8687` |

## 3. Split B (Factual / Convergent Controls, N = 16 Pairs) & Counterexample `F57a`

| Sampler | Factual Exact Match | Accuracy | Max Tail Leak | Crystallize Step Frac | Raw NLL |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `k_band_static` | `2/16` | `12.5%` | `0.000000` | `0.0%` | `2.7261` |
| `k_band_annealed` | `10/16` | `62.5%` | `0.000000` | `38.1%` | `1.4493` |
| `top_p` | `13/16` | `81.2%` | `0.482517` | `0.0%` | `1.3388` |
| `min_p` | `14/16` | `87.5%` | `0.354119` | `0.0%` | `1.1114` |
| `greedy` | `14/16` | `87.5%` | `0.000000` | `0.0%` | `0.8926` |

### Honest Counterexample `F57a` & Closed-Loop Resolution
- **Counterexample `F57a` (Unannealed Static Bandpass on Factual Prompts):** `k_band_static` scored `2/16` (`12.5%`) vs `greedy` `14/16` (`87.5%`), proving that blindly capping `p(x) <= 0.25` on deterministic factual recall degrades accuracy by redistributing probability away from the verified factual answer.
- **Closed-Loop `Diverge -> Crystallize` Resolution (`k_band_annealed`):** Annealing `tau_max -> 1.0, lam -> 0` whenever raw evidence gap clears `0.50` (or `Phi_4 >= 0.72` with `p_(1) >= 0.70`) recovered Split B factual accuracy to `10/16` (`62.5%`, McNemar vs static `b01=8, b10=0, p=0.0078`) while maintaining exact `0.000000` full-vocab tail leak on both splits.

## 4. Pre-Registered Paired Statistics (Wilcoxon + Holm-Bonferroni FWER + 95% Bootstrap CI)

| Test ID | Mean Diff | 95% Boot CI | Pos / Neg | Raw `p` | Holm `p` | FWER `<0.05` |
| :--- | ---: | :--- | :---: | ---: | ---: | :---: |
| `H57.1a_tail_leak_k_static_vs_top_p` | `+0.120409` | `[+0.09594, +0.14661]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.1b_tail_leak_k_annealed_vs_top_p` | `+0.120409` | `[+0.09594, +0.14661]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.1c_tail_leak_k_annealed_vs_min_p` | `+0.060163` | `[+0.04484, +0.07781]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.2a_k_band_k_static_vs_top_p` | `+0.464486` | `[+0.44629, +0.48471]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.2b_k_band_k_static_vs_min_p` | `+0.449946` | `[+0.43222, +0.46793]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.2c_k_band_k_annealed_vs_top_p` | `+0.297663` | `[+0.26033, +0.34201]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.2d_k_band_k_annealed_vs_min_p` | `+0.283123` | `[+0.25328, +0.31361]` | `24/0` | `1.192e-07` | `1.073e-06` | `True` |
| `H57.3a_distinct2_k_annealed_vs_greedy` | `-0.008333` | `[-0.11111, +0.06667]` | `5/3` | `0.6094` | `0.6094` | `False` |
| `H57.3b_cliche_rate_k_static_vs_top_p` | `+0.882812` | `[+0.84635, +0.91667]` | `24/0` | `1.56e-05` | `3.12e-05` | `True` |

## 5. Honest Scope Limits
- Evaluated on 2 locally cached small models (`135M`, `500M`) across 2 distinct vendors (`HuggingFace SmolLM2` + `Alibaba Qwen2.5`) under CPU float32 inference with greedy/top-p/min-p baselines; human blind creative preference rating across 70B+ frontier models remains future work.
- All metrics are strictly measured from live full-vocabulary PyTorch forward passes on frozen cached checkpoints; zero cloud APIs or synthetic logit tables were used.
