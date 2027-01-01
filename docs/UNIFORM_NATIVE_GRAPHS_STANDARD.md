# Uniform Native Graphs & Data Collection Standard (`nuclide-native-graphs-uniform/v1.0`)

Every analytical chart, live telemetry plot, calibration sweep, and diagnostic plate in **GEM** (`LLM-Research-Dashboard`) MUST collect data into one canonical schema and render through one engine: **GEM's Native Graphs app** (`caustic.gem_graph_gallery` + `caustic.gem_graph_optical_studio`).

Ad-hoc HTML5 `<canvas>` plots, hand-drawn JS chart snippets, unsealed metric dictionaries, and divergent palettes are prohibited.

## 1. Mandatory Data Collection Contract (`src/caustic/gem_uniform_graphs.py`)

Every dataset collected anywhere in GEM must be sealed via `seal_uniform_graph_dataset(...)` and pass `validate_uniform_graph_dataset(...)`:

- **`contract`:** exact string `"nuclide-native-graphs-uniform/v1.0"`.
- **`title` & `subtitle`:** plain-English analytical title and subtitle with zero `U+2014` em dashes.
- **`source_provenance`:** exact grounded session/source string and measured denominator (never fabricated numbers).
- **`badges`:** up to 3 semantic header chips (`tone in {"blue", "pink", "ok", "amber", "neutral"}`).
- **Data payload:** finite numeric `series` / `stacked_series` / `pie_slices` / `scatter_points` and/or declarative `diagram_spec` for structured scientific plates (`topology`, `automaton`, `epistemic_tiers`, `slice_matrix`).
- **`constitutional`:** all 7 non-clinical invariants (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).
- **`receipt_sha384`:** deterministic 96-hex-character SHA-384 digest over the canonical payload.

```
Live Telemetry / Tomography Snapshot / CSV-WKS-DIF Import
                         |
                         v
       seal_uniform_graph_dataset() + SHA-384
       validate_uniform_graph_dataset() [STRICT]
                         |
                         v
   GEM Native Graphs PyCairo Engine (2x Retina HiDPI)
   (gem_graph_gallery.py + gem_graph_optical_studio.py)
        /                |                 \
       v                 v                  v
  GTK Graphs App    Tomography API     Wordchart / Decks
  (Interactive)   (/api/plate/*.png)    (PDF / PNG / .GEM)
```

## 2. Unified Registry Across All GEM Surfaces (19 Chart Types · 23 Uniform Views)

All **19 Native Graphs PyCairo renderers** (`10` classic + `5` extended scientific + `4` structured scientific plates) share the exact Obsidian Optical Studio primitives in `src/caustic/gem_graph_optical_studio.py`:

- **Classic 2x5 Gallery (`10`):** `pie` (luminous radial donut + center readout), `line` (glowing aura + vertical under-fill + translucent confidence-sequence ribbons + frosted OLS/threshold pills), `area` (translucent optical ribbons + glowing ridges), `scatter` (overconfidence danger quadrant + radial halo nodes + OLS 95% CI ribbon + Theil-Sen robust line), `vbar`, `hbar`, `line_bar`, `bar_3d` (Obsidian Optical isometric prisms), `symbol` (recessed smoked-glass ISOTYPE tracks), and `map` (frosted obsidian territory cards on the Nuclide Optical ramp).
- **Extended Scientific Modes (`5`):** `deviation_bar` (divergent Blue/Pink optical bars + frosted baseline pill), `step` (glowing staircase + vertical under-fill), `stick` (luminous optical impulse stems + frosted `tau` pill), `text_only` (structured Executive Brief card with SHA-384 chip), and `mixed` (per-curve optical combination), plus `MultiGraphPageSpec` 1..4-Up pages.
- **Structured Scientific Plates (`4`):** `topology`, `automaton`, `epistemic_tiers`, and `slice_matrix` (16x16 perceptual ramp heatmaps).
- **Unified Data Collectors (`src/caustic/gem_uniform_graphs.py`):**
  - 4 live telemetry lenses (`extract_graph_dataset`) + CSV / WKS / DIF / PRN / SDF importers
  - 6 Model Tomography diagnostic plates (`collect_tomography_plate`) + 3 calibration sweeps (`collect_tomography_sweep_graph`)
  - 5 Dashboard Diagnostics collectors (`collect_optics_simplex_graph`, `collect_optics_trajectory_graph`, `collect_discordance_matrix_graph`, `collect_sunburst_outcomes_graph`, `collect_logic_trace_graph`)
  - 5 Canonical Mathematical Diagnostic Plates (`math_reliability`, `math_mcnemar`, `math_kloster_martingale`, `math_auroc_delong`, `math_conformal_eb`) exposed uniformly in Native Graphs, GEM Model Tomography Observatory (`Math` tab + `/api/math`, `/api/math/<id>.png`, `/api/math/certificate.json`), Wordchart Studio handouts, and 6-slide Formal Math Audit Presentation Decks (`build_math_audit_research_deck`)
  - Live Dashboard PyCairo canvases (`src/caustic/optics_canvas.py`: `render_optics`, `render_halbwachs`, `render_flip_radar`) aligned to the exact Obsidian Optical Studio grammar
  - 1-click SHA-384 bundle exporter (`export_uniform_graphs_bundle`) generating 23 2x Retina PNGs + `MATH_PROOF_CERTIFICATE.json` + verified `MANIFEST.json`.

## 2B. Formal Mathematical Core, Freestanding C99 Kernel & SymPy Theorems (`UGM-1 .. UGM-20`)

`src/caustic/gem_graph_math.py` supplies pure-stdlib mathematical precision paired with a freestanding zero-FPU zero-libc C99 fixed-point Q0.15/Q16.16 parity kernel (`native/c99/dri_uniform_graph_math.c`, `nm -u == 0`, constitutional bitmask `0x09`), verified by **20/20 SymPy machine-checked theorems** (`proofs/verify_uniform_graph_math_theorems.py`, exact 0 symbolic residual):

1. **Exact Kloster Superlevel Calculus & Lebesgue-Stieltjes Quadrature (`UGM-1 .. UGM-4`, `UGM-7`, `UGM-19`):** exact sorted-knot Fubini quadrature `K_phi(p)` across all 5 canonical Zoe profiles (`< 1e-14` parity with `zoe-metacognition`), quartic sharpness `Phi_4(p) = M_4^(1/4)` (`N^(-3/4)` uniform floor), smooth surrogate `A_tilde_{tau,T}(p)` Lipschitz bound `N/(4T)`, box-constrained Capped-Tsallis KKT projection `p*(x)` (`0.0%` tail leak, `< 1e-12` KKT residual), Theorem 15 multi-agent Kloster-Jensen Brier disagreement `D_K`, and exact symmetric Jensen-Shannon divergence `D_JS` (`<= ln 2`).
2. **Calibration, Discrimination, Uncertainty & Paired Significance (`UGM-5`, `UGM-6`, `UGM-8`, `UGM-9`, `UGM-14`, `UGM-16`):** automatic exact Wilson 95% binomial score CI whiskers rendered on `vbar`/`hbar`/`line_bar` bars, deterministic BCa bootstrap CIs (including `ece_with_bca_ci`), exact Murphy (1973) 3-way Brier decomposition (`Brier_binned = Reliability - Resolution + Uncertainty`), exact two-sided McNemar binomial tests with Holm-Bonferroni FWER adjustment, and exact Sun & Xu `O(N log N)` DeLong AUROC 95% CIs with paired structural-covariance testing.
3. **Robust Trends, Conformal Risk Control & Anytime-Valid Confidence Sequences (`UGM-10 .. UGM-13`, `UGM-15`, `UGM-20`):** exact OLS variance identity (`SST = SSR + SSE`) with translucent 95% confidence ribbons, outlier-immune Theil-Sen median-slope regression (29.3% breakdown) + Spearman rank correlation `rho`, two-sided multi-scale Hoeffding-Ville test supermartingale `e`-processes, predictable plug-in **Empirical Bernstein anytime-valid confidence sequences** (tighter than Hoeffding under low variance), and finite-sample **Split Conformal prediction** (`1 - alpha <= ceil((n+1)(1-alpha))/(n+1) < 1 - alpha + 1/(n+1)`).
4. **Freestanding Zero-FPU C99 Fixed-Point Hardware Parity (`UGM-17`, `UGM-18`):** `native/c99/dri_uniform_graph_math.c` computes Q0.15 `A_tau`, `M_2`, `M_4`, `Phi_4` (double 64-bit integer `isqrt64`), `K_band`, and Q16.16 exact integer Wilson 95% CIs and Brier scores with `0` libc imports, `0` bit difference on `A_tau`, and `< 5e-5` max continuous error against IEEE-754 float64 Python.

## 3. Visual Standard (Nuclide Research Obsidian Optical Studio)

All default dark-mode charts and plates rendered by Native Graphs enforce 1:1 parity with `https://www.nuclide-research.com/`:

1. **Obsidian Canvas & Spectrum Header:** `#030509` deep obsidian canvas, 3px Blue/Silver/Pink top optical spectrum bar, canonical `Nuclide Research |||` lockup + 3-bar emblem, and up to 3 semantic pill chips.
2. **Frosted Smoked-Glass Plot Stage:** `#080B12` rounded stage panel with subtle white sheen and top specular rim edge.
3. **Calibrated Optical Marks:** luminous vertical/horizontal gradient bars with 2px specular leading caps, recessed beam tracks, glowing lines with white-ringed data nodes, frosted-glass callout pills, and zero overlapping labels.
4. **Provenance Footer:** grounded `Source:` string on left; `SHA-384 <prefix> · advisory_only=True · GEM Native Graphs` on right.
5. **Archival Print Preservation:** `palette_mode="litho_87"` preserves Litho Hatch '87 monochrome/print output for formal paper figures without affecting default Obsidian Optical surfaces.

## 4. Automated Verification Gates

Run the uniformity enforcement gate before every release:

```bash
python3 proofs/verify_uniform_graph_math_theorems.py
python3 -m pytest tests/test_uniform_graphs_math_proofs.py tests/test_uniform_native_graphs.py tests/test_gem_graph_gallery.py tests/test_gem_tomography_observatory.py tests/test_28_caustic_gtk_ui.py tests/test_radar_autopsy_shootout.py -q
```
