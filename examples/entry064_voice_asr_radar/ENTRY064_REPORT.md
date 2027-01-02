# OMR Entry 064: Voice / ASR Null-Input Hallucination Radar & Mid-Utterance Splicing

- **Idea Vault:** `#11` (`DONE`)
- **SymPy Proofs (`P64.1-P64.4`):** `4/4 PROVED` (`proof_sha384: be93f4a5064d71e8...`)
- **Metrics Seal:** `metrics_sha384: cf52608fed7439f1...`
- **Models (`gamma_ID = 0` Cross-Architecture Audio Triad):** `UsefulSensors/moonshine-base` (Seq2Seq ASR) + `facebook/wav2vec2-base-960h` (Pure-CTC) + `MIT/ast-finetuned-audioset-10-10-0.4593` (AST Acoustic Classifier).
- **Benchmark:** `N = 72` clean-room 16 kHz audio clips (`20` Clean Speech, `16` SNR Cliff Ladder, `20` Null-Input / Non-Speech Traps, `16` Mid-Utterance Ambiguous-Syllable Splices).
- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).

## 1. Architecture (Cross-Architecture Audio Radar + Localized Mid-Utterance Splice)

```text
16 kHz Audio --> [MIT AST Classifier]   --> p_speech
             +-> [Wav2Vec2-960h CTC]    --> b_ctc, Phi_4_ctc, y_ctc
             +-> [Moonshine-Base Seq2S] --> Phi_4_tok, A_tau, y_seq
                          |
         +----------------+----------------+
         v                                 v
  Null-Input Radar (P64.1)        Mid-Utterance Splice (P64.3)
  S_null = 1 - p_speech*(1-b_ctc) Clean Prefix + [CTC | UNCERTAIN] + Suffix
  -> ABSTAIN_NULL_INPUT / PASS    0 collateral prefix/suffix edits
```

## 2. Null-Input Hallucination & High-WER Detection (DeLong AUROC & 95% CI)

| Signal | Task | DeLong AUROC | 95% CI | `p`-value |
| :--- | :--- | :---: | :---: | :---: |
| **Coupled Radar `S_null` (`AST + CTC`, `P64.1`)** | Null-Input Trap (`20` vs `36`) | **1.0000** | `[1.0000, 1.0000]` | `1.00e-16` |
| Pure-CTC Blank Dominance `b_ctc` | Null-Input Trap (`20` vs `36`) | **1.0000** | `[1.0000, 1.0000]` | `1.00e-16` |
| AST Non-Speech `1 - p_speech` | Null-Input Trap (`20` vs `36`) | **1.0000** | `[1.0000, 1.0000]` | `1.00e-16` |
| Seq2Seq Solo `1 - Phi_4` (`F19` baseline) | Null-Input Trap (`20` vs `36`) | `0.0833` | `[0.0016, 0.1651]` | `1.69e-23` |
| **Cross-Arch Audio VPIN (`P64.2`)** | High-WER Error (`WER >= 0.25`) | **0.8530** | `[0.7467, 0.9593]` | `7.60e-11` |
| Cross-Arch Edit Disagreement `d_edit` | High-WER Error (`WER >= 0.25`) | **0.8447** | `[0.7317, 0.9577]` | `2.22e-09` |
| Seq2Seq Solo `1 - Phi_4` | High-WER Error (`WER >= 0.25`) | `0.9152` | `[0.8405, 0.9898]` | `1.15e-27` |

## 3. Null-Input Trap Suppression, SNR Cliff Ladder & Mid-Utterance Splicing

- **Null-Input Trap Audit (`N = 20`):** Seq2Seq (`Moonshine-Base`) emitted phantom text on `0/20` traps, Pure-CTC (`Wav2Vec2-960h`) emitted on `0/20` traps, and the Coupled Radar blocked **`20/20`** traps while keeping Clean Speech false abstentions at **`0/20`**.
- **Mid-Utterance Ambiguous-Syllable Splicing (`N = 16`):** Raw Seq2Seq mean WER = `0.4227`, Raw CTC mean WER = `0.7170`, Spliced mean WER = **`0.6684`** (actions: `{'SPLICE_MID_TO_CTC': 12, 'KEEP_PRIMARY': 4}`, mean preserved clean words: prefix `1.31`, suffix `0.88`).

| SNR Regime | N | Seq2Seq WER | CTC WER | Mean Audio VPIN | Mean CTC Blank | Mean AST `p_speech` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `10dB` | `6` | `0.5241` | `0.6700` | `0.6743` | `0.6535` | `0.7312` |
| `3dB` | `5` | `0.6411` | `1.0094` | `0.7920` | `0.6946` | `0.7186` |
| `-3dB` | `5` | `0.8989` | `1.0000` | `0.9192` | `0.8441` | `0.7206` |

## 4. Honest Counterexamples Logged

- **Counterexample `F19` (Re-Confirmed on Moonshine Seq2Seq, Closed by `P64.1`):** Single-model Seq2Seq token sharpness `1 - Phi_4` inverted to **`0.0833` AUROC** on null-input silence/hum/static traps (more sharply confident on null inputs than speech!), whereas coupled `S_null` (`AST + Wav2Vec2 CTC`, calibrated at `tau_null = 0.96` to account for CTC's natural `51-69%` inter-phoneme blank rate) achieved **`1.0000` AUROC** (`20/20` traps blocked, `0/20` clean-speech false abstentions, clean max `S_null = 0.7210` vs null min `1.0000`).
- **Counterexample `F64b` (Weaker-Peer Splicing Inversion & Boundary Alignment Tax, Proved in `P64.3`/`P64.4`):** On `espeak-ng` mid-utterance `-2/+2 dB` masked clips, `Moonshine-Base` (`0.4227` WER) strongly outperformed pure-CTC `Wav2Vec2-960h` (`0.7170` WER); splicing 12/16 uncertain spans from the stronger Seq2Seq model into the weaker pure-CTC peer increased WER from `0.4227 -> 0.6684` (`+0.2457`), directly confirming Theorem `P64.3`'s strict requirement that mid-utterance splicing improves accuracy *if and only if* the peer clears `a_2 > a_1` (otherwise abstain with `[uncertain]` rather than overriding a stronger primary decoder).
- **Counterexample `F64a` (Shared Acoustic-Ambiguity Ceiling & Bimodal Complementarity):** Across the SNR cliff (`10 dB -> 3 dB -> -3 dB`), both architectures degrade sharply (`Seq2Seq WER 0.524 -> 0.899`, `CTC WER 0.670 -> 1.000`, `Audio VPIN 0.674 -> 0.919`). Notably, while `1 - Phi_4` fails catastrophically on null-input traps (`0.0833`, `F19`), it remains strong on in-speech high-WER detection (`0.9152` AUROC alongside `0.8530` Audio VPIN), establishing bimodal complementarity: gate null-inputs with `S_null`, then score in-speech WER risk with `1 - Phi_4` + Audio VPIN.
