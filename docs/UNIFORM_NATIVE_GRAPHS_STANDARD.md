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

## 2. Visual Standard (Nuclide Research Obsidian Optical Studio)

All default dark-mode charts and plates rendered by Native Graphs enforce 1:1 parity with `https://www.nuclide-research.com/`:

1. **Obsidian Canvas & Spectrum Header:** `#030509` deep obsidian canvas, 3px Blue/Silver/Pink top optical spectrum bar, canonical `Nuclide Research |||` lockup + 3-bar emblem, and up to 3 semantic pill chips.
2. **Frosted Smoked-Glass Plot Stage:** `#080B12` rounded stage panel with subtle white sheen and top specular rim edge.
3. **Calibrated Optical Marks:** luminous vertical/horizontal gradient bars with 2px specular leading caps, recessed beam tracks, glowing lines with white-ringed data nodes, frosted-glass callout pills, and zero overlapping labels.
4. **Provenance Footer:** grounded `Source:` string on left; `SHA-384 <prefix> · advisory_only=True · GEM Native Graphs` on right.
5. **Archival Print Preservation:** `palette_mode="litho_87"` preserves Litho Hatch '87 monochrome/print output for formal paper figures without affecting default Obsidian Optical surfaces.

## 3. Automated Verification Gates

Run the uniformity enforcement gate before every release:

```bash
python3 -m pytest tests/test_uniform_native_graphs.py tests/test_gem_graph_gallery.py tests/test_gem_tomography_observatory.py -q
```
