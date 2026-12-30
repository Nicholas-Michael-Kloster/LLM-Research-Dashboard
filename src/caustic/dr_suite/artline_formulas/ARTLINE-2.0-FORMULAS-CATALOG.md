# Digital Research Artline 2.0 (1990-1991): Complete Formulas, Equations, and Quantitative Specifications

This catalog extracts, visually verifies, deduplicates, and symbolically audits every mathematical equation, verbal calculation rule, geometric construction, and quantitative specification across all **5** official Digital Research Artline 2.0 manuals (**740 / 740 pages** visually inspected via rendered page imagery, **350** pages verified at high resolution, **198** raw page-indexed occurrences deduplicated into **93** canonical entries).

Preliminary inspection showed that the embedded Bitsavers OCR layer in these 1990-1991 monochrome scans corrupts displayed equations (for example, turning `lpi = dpi / sqrt(grays)` and `grays = (dpi / lpi)^2` on `URG` pp. 3-18 and 12-17 into `lPl- - -Vgrays` and `grays = (dP~J2 / lpl`). Every single page in the 740-page corpus was therefore audited visually across 7 non-overlapping partitions, with coordinator high-resolution cross-checks and `SymPy` symbolic verification.

## Extraction & Verification Pipeline

```text
5 Read-Only Artline 2.0 PDFs (740 pages, SHA-256/SHA-384 anchored)
  |
  +-> [Stage 1] 0-Token Structural Scan + Ink-Density Blank Check (38 blanks)
  +-> [Stage 2] 7-Shard Full Visual Audit (740/740 pages, 350 high-res)
  +-> [Stage 3] Lossless Deduplication (198 raw -> 93 canonical entries)
  +-> [Stage 4] SymPy Proof Suite + Swellmark Lint + SHA-384 Receipt Seal
```

## Corpus Coverage Summary

| Code | Official Manual | Part Number | Pages | Visually Audited | High-Res | Blank | SHA-256 (prefix) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `RN3` | Artline Release Note #3 (Jan 1991) | `5161-1001-003` | 56 | 56/56 | 18 | 6 | `29d7452e13989269...` |
| `GUG` | Artline Graphics Utilities Guide (Aug 1990) | `5161-2042-002` | 82 | 82/82 | 51 | 9 | `5039bc44b63c24d0...` |
| `IST` | Artline Installation/Startup & Tutorial (Nov 1990) | `5161-2052-002` | 218 | 218/218 | 106 | 6 | `c319b593164217c8...` |
| `URG` | Artline User Reference Guide (Nov 1990) | `5161-2062-002` | 320 | 320/320 | 152 | 9 | `c206e679a5e5acd4...` |
| `SUP2` | Artline Supplement #2 (Jan 1991) | `5161-2375-002` | 64 | 64/64 | 23 | 8 | `787887cdf2227ea0...` |
| **Total** | **5 Official Digital Research Artline 2.0 Manuals** | - | **740** | **740/740** | **350** | **38** | **100% read-only** |

### Canonical Entry Counts by Tier

| Tier | Description | Canonical Entries | Raw Occurrences |
| :--- | :--- | ---: | ---: |
| **Tier A** (`EXPLICIT_EQUATION`) | Explicitly typeset displayed equations | **2** | 4 |
| **Tier B** (`VERBAL_FORMULA`) | Prose arithmetic, color, Bezier, affine, & geometric rules | **63** | 96 |
| **Tier C** (`QUANTITATIVE_SPEC`) | Bitmasks, screen presets, paper/metric tables, & hard bounds | **28** | 98 |
| **Total** | **All deduplicated mathematical & quantitative items** | **93** | **198** |

---

## 1. Tier A: Explicitly Typeset Displayed Equations

Across all 740 scanned pages, exactly **2** distinct mathematical equations appear in typeset displayed-equation layout (printed verbatim twice inside the User Reference Guide: Ch. 3 PostScript Command p. 3-18 and Ch. 12 Color Manager p. 12-17).

#### `ART2-EQ-001`: Halftone Screen Frequency from Device Resolution and Gray Levels

- **Citations:** `URG` p. 129 (manual `3-18`), `URG` p. 260 (manual `12-17`)
- **LaTeX:** `$$\mathrm{lpi} = \frac{\mathrm{dpi}}{\sqrt{\mathrm{grays}}}$$`
- **Unicode:** `lpi = dpi / √(grays)`
- **Plain ASCII:** `lpi = dpi / sqrt(grays)`
- **Rule:** Displayed explicit formula relating achievable halftone line frequency (lpi) to output device resolution (dpi) and desired number of distinct gray levels (grays).
- **Manual Worked Examples:** Reference device resolutions given: 300 dpi (typical laser printer) and 2540 dpi (phototypesetter).; Device benchmarks cited: 300 dpi (laser printer) and 2540 dpi (phototypesetter).; Inverse relationship: for fixed dpi = 300, targeting 36 grays yields lpi = 300 / sqrt(36) = 50 lpi; targeting 9 grays yields lpi = 300 / sqrt(9) = 100 lpi.
- **Audit / Discrepancy Note:** Embedded Bitsavers OCR mangled this displayed equation on both URG p. 3-18 and p. 12-17 into 'lPl- - -Vgrays'; recovered and verified visually at high resolution.

#### `ART2-EQ-002`: Reproducible Halftone Gray Levels (Inverse-Square Law)

- **Citations:** `URG` p. 129 (manual `3-18`), `URG` p. 260 (manual `12-17`)
- **LaTeX:** `$$\mathrm{grays} = \left(\frac{\mathrm{dpi}}{\mathrm{lpi}}\right)^2$$`
- **Unicode:** `grays = (dpi / lpi)²`
- **Plain ASCII:** `grays = (dpi / lpi)^2`
- **Rule:** Displayed inverse halftone formula giving the number of reproducible gray levels as the square of the ratio between device dpi and screen lpi. Doubling screen frequency quarters the gray-level count while leaving solid-color resolution unchanged.
- **Manual Worked Examples:** 300 dpi printer at 50 lpi: grays = (300 / 50)^2 = 36 gray levels.; 300 dpi printer at 100 lpi: grays = (300 / 100)^2 = 9 gray levels (2x lpi reduces gray count to 1/4).; 300 dpi laser printer at 50 lpi: grays = (300 / 50)^2 = 36 gray levels.; 300 dpi laser printer at 100 lpi: grays = (300 / 100)^2 = 9 gray levels (doubling lpi from 50 to 100 reduces gray levels to one-fourth).
- **Audit / Discrepancy Note:** Artline prints grays = (dpi / lpi)^2 without the PostScript +1 term for all-white/all-black cell states (yielding 36 and 9 grays at 300 dpi / 50 and 100 lpi rather than 37 and 10). Doubling lpi cuts grays to 1/4.

---

## 2. Tier B: Verbal and Algorithmic Mathematical Formulas

### 2.1 Halftone Screening & Color Separation (1)

#### `ART2-VF-001`: CMYK Undercolor Removal (UCR) Ink-Impurity Subtraction

- **Citations:** `URG` p. 130 (manual `3-19`)
- **LaTeX:** `$Y' = \max(0,\, Y - 0.50\,M), \qquad M' = \max(0,\, M - 0.30\,C)$`
- **Unicode:** `Y' = max(0, Y - 0.50·M);  M' = max(0, M - 0.30·C)`
- **Plain ASCII:** `Y' = max(0, Y - 0.50*M); M' = max(0, M - 0.30*C)`
- **Rule:** To compensate for process ink impurities (cyan ink containing 30% magenta and magenta ink containing 50% yellow), Undercolor Removal reduces the yellow separation by 50% of overlapping magenta and reduces the magenta separation by 30% of overlapping cyan. Color Correction also introduces black (K) ink to raise intensity and contrast.
- **Manual Worked Examples:** Cyan ink impurity model: 30% magenta; magenta ink impurity model: 50% yellow.; Overlap reduction coefficients: -0.50 * M on yellow separation; -0.30 * C on magenta separation.

### 2.2 Color Models, Fountains & Palettes (11)

#### `ART2-VF-002`: CMYK-to-CMY Clamped Additive Conversion

- **Citations:** `URG` p. 251 (manual `12-8`)
- **LaTeX:** `$C_{\mathrm{CMY}} = \min(100,\, C + K),\quad M_{\mathrm{CMY}} = \min(100,\, M + K),\quad Y_{\mathrm{CMY}} = \min(100,\, Y + K)$`
- **Unicode:** `C_CMY = min(100, C + K);  M_CMY = min(100, M + K);  Y_CMY = min(100, Y + K)`
- **Plain ASCII:** `C_CMY = min(100, C + K); M_CMY = min(100, M + K); Y_CMY = min(100, Y + K)`
- **Rule:** To duplicate a four-channel CMYK color in Artline's three-channel CMY model, add the black (K) percentage to each of Cyan, Magenta, and Yellow, clamping any resulting channel that exceeds 100% at 100%.
- **Manual Worked Examples:** Printed table on p. 251 (12-8): CMYK (C=20, M=85, Y=20, K=20) -> CMY (C=40, M=100 [clamped from 105], Y=40).
- **Audit / Discrepancy Note:** URG Index p. 309 misprints this entry as 'converting to CMYK, 12-8'; p. 12-8 converts CMYK to CMY.

#### `ART2-VF-003`: CMY-RGB Complementary Duality and Neutral Gray Locus

- **Citations:** `URG` p. 248 (manual `12-5`)
- **LaTeX:** `$C = 100 - R,\quad M = 100 - G,\quad Y = 100 - B;\qquad \text{gray} \iff C=M=Y \iff R=G=B$`
- **Unicode:** `C = 100 - R, M = 100 - G, Y = 100 - B;  gray <=> C = M = Y <=> R = G = B`
- **Plain ASCII:** `C = 100 - R; M = 100 - G; Y = 100 - B; gray <=> C=M=Y <=> R=G=B`
- **Rule:** Artline stores all color models in a single underlying representation over [0, 100]% per channel with exact subtractive/additive complementarity between CMY and RGB. Equal percentages across all three channels yield neutral gray: in CMY, 0% is white, 100% is black, and higher percentages yield darker grays; in RGB, 0% is black, 100% is white, and higher percentages yield lighter grays.
- **Manual Worked Examples:** All 8 primary/secondary/achromatic entries in the p. 251 (12-8) Color Model Comparison Table satisfy C+R=100, M+G=100, Y+B=100 exactly.

#### `ART2-VF-004`: HSB Periodic Hue Scale, Keypad Step, and Brightness/Saturation Overrides

- **Citations:** `URG` p. 249 (manual `12-6`)
- **LaTeX:** `$H \in [0, 100]\%\;(\bmod\,100),\;\Delta H_{+} = +5\%;\quad B=0\% \Rightarrow \text{black};\quad S=0\% \Rightarrow \text{gray}(B)$`
- **Unicode:** `H ∈ [0, 100]% (mod 100), ΔH_+ = +5%;  B = 0% => black;  S = 0% => gray(B)`
- **Plain ASCII:** `H in [0,100]% (mod 100), dH_+ = +5%; B=0% => black; S=0% => gray(B)`
- **Rule:** Hue wraps around a [0%, 100%] spectrum circle starting and ending at red (0% and 100% = red, 33.3% = green, 66.6% = blue at S=100%, B=100%), with numeric keypad '+' advancing a value in 5% increments. At B = 0%, color is solid black regardless of S and H. At S = 0%, H has no effect and B sweeps neutral grays from pure white (B = 100%) to solid black (B = 0%), demonstrating that Brightness overrides Saturation.
- **Manual Worked Examples:** Grayscale locus in HSB (p. 250 / 12-7): set S = 0%, vary B from 100% (white) to 0% (black); H has no effect.; Pure black (p. 250 / 12-7): B = 0% produces black for any H and S (even S = 0%).
- **Audit / Discrepancy Note:** Primary hues on URG p. 12-8 print yellow=16.7%, green=33.3%, cyan=50%, blue=66.6% (vs exact 66.667%), and magenta=83.2% (vs exact 83.333%, delta = -0.133%).

#### `ART2-VF-005`: Fountain Gradation Modes (Even vs Log), Linear/Radial Geometry, and +180-Degree Reversal

- **Citations:** `IST` p. 106 (manual `2-19`), `URG` p. 257 (manual `12-14`)
- **LaTeX:** `$\theta_{\mathrm{rev}} = (\theta + 180^\circ) \bmod 360^\circ,\quad \theta_{\mathrm{default}} = 270^\circ;\quad \text{Gradation} \in \{\mathrm{Even},\, \mathrm{Log}\}$`
- **Unicode:** `θ_rev = (θ + 180°) mod 360°, θ_default = 270°;  Gradation ∈ {Even, Log}`
- **Plain ASCII:** `theta_rev = (theta + 180 deg) mod 360 deg; theta_default = 270 deg; Gradation in {Even, Log}`
- **Rule:** Dragging the fountain direction arrow dynamically updates Angle in degrees; pointing the arrow to the opposite corner (+180 degrees) reverses the color blend order in the sample while keeping the top and bottom color swatch boxes unchanged. Radial geometry can be paired with Logarithmic (Log) gradation.
- **Manual Worked Examples:** Dragging arrow from one corner of the sample box to the opposite corner reverses Cyan Light -1 and Magenta visually without changing the swatch boxes.; Selecting Type = Radial and Gradation = Log produces a logarithmic radial fountain saved as Fill # 10.; Add Fill dialog (p. 255 / 12-12): Angle = 270 deg, Gradation = Even (radio vs Log), Type = Linear (radio vs Radial).

#### `ART2-VF-006`: RGB.COL Degenerate Fountain Identity for Unified Solid/Gradient Palettes

- **Citations:** `RN3` p. 49 (manual `B-3`), `SUP2` p. 57 (manual `B-3`)
- **LaTeX:** `$\mathrm{Solid}(C) \equiv \mathrm{Fountain}(C_{\mathrm{start}},\, C_{\mathrm{end}})\ \text{with}\ C_{\mathrm{start}} = C_{\mathrm{end}} = C$`
- **Unicode:** `Solid(C) ≡ Fountain(C_start, C_end) with C_start = C_end = C`
- **Plain ASCII:** `Solid(C) == Fountain(C_start, C_end) with C_start = C_end = C`
- **Rule:** In \ARTLINE\COLORS\RGB.COL, solid colors and gradient fountains coexist in the Fountain tool's palette display mode by encoding every solid color as a constant (degenerate) fountain from a color C to itself. These entries remain accessible both from the Fill Color tool as true solid colors and from the Fountain tool.
- **Manual Worked Examples:** Solid color Fill # 15 (Red60 Green40 Blue20) is stored in RGB.COL as a fountain from (60%, 40%, 20%) to (60%, 40%, 20%)

#### `ART2-VF-007`: RGB.COL Additive Percentage Color Naming Encoding

- **Citations:** `RN3` p. 49 (manual `B-3`), `SUP2` p. 57 (manual `B-3`)
- **LaTeX:** `$\text{Name}(R,G,B) = \texttt{Red}R\,\texttt{Green}G\,\texttt{Blue}B \leftrightarrow \texttt{R}R\,\texttt{G}G\,\texttt{B}B,\quad R,G,B \in [0,100]\%$`
- **Unicode:** `Name(R,G,B) = 'Red<R> Green<G> Blue<B>' <-> 'R<R> G<G> B<B>', R,G,B ∈ [0,100]%`
- **Plain ASCII:** `Name(R,G,B) = 'Red<R> Green<G> Blue<B>' <-> 'R<R> G<G> B<B>', R,G,B in [0,100]%`
- **Rule:** Solid colors in RGB.COL are named differently in the Fill Color tool versus the Fountain tool (where they appear as indexed entries like 'Fill # k'). Fill Color names encode the integer percentages of each additive RGB component directly into the string 'Red<R> Green<G> Blue<B>', with recommended Color Manager shorthand 'R<R> G<G> B<B>'.
- **Manual Worked Examples:** Fountain 'Fill # 15' <-> Solid color 'Red60 Green40 Blue20' (R=60%, G=40%, B=20%) -> suggested shorthand 'R60 G40 B20'

#### `ART2-VF-008`: Color and Fountain Value-Based Equivalence and Uniqueness Invariants

- **Citations:** `URG` p. 267 (manual `12-24`)
- **LaTeX:** `$\mathrm{Key}_{\mathrm{color}} = (c_1, c_2, c_3),\qquad \mathrm{Key}_{\mathrm{fountain}} = (C_{\mathrm{start}},\, C_{\mathrm{end}})$`
- **Unicode:** `Key_color = (c₁, c₂, c₃);  Key_fountain = (C_start, C_end)`
- **Plain ASCII:** `Key_color = (c1, c2, c3); Key_fountain = (C_start, C_end)`
- **Rule:** Within a Color Manager list, colors are uniquely identified by their numeric percentage values rather than by name: merging two files with identical color values under different names retains the current file's name without duplicating the color, and duplicating a color requires unique percentage values. Fountains are uniquely identified by their (start color, end color) pair.
- **Manual Worked Examples:** Duplicate in Colors mode (p. 268 / 12-25) alerts if numeric percentages match an existing color.; Duplicate in Fills mode (p. 269 / 12-26) alerts if start and end colors match an existing fountain.

#### `ART2-VF-009`: Color Manager Lexicographic Multi-Key Sorting (Sort by Hue & Sort by Bright)

- **Citations:** `URG` p. 271 (manual `12-28`)
- **LaTeX:** `$\mathrm{Sort}_{\mathrm{Hue}}(c) = (+H,\,-B,\,+S),\qquad \mathrm{Sort}_{\mathrm{Bright}}(c) = B$`
- **Unicode:** `Sort_Hue(c) = (+H asc, -B desc, +S asc);  Sort_Bright(c) = B`
- **Plain ASCII:** `Sort_Hue(c) = (+Hue asc, -Brightness desc, +Saturation asc); Sort_Bright(c) = Brightness`
- **Rule:** In Colors mode, Sort by Hue orders colors by a three-level lexicographic HSB key: primary sort by Hue percentage ascending (lowest to highest), secondary tie-breaker for equal Hue by Brightness percentage descending, and tertiary tie-breaker for equal Hue and Brightness by Saturation percentage ascending. Sort by Bright orders colors by their HSB Brightness value.
- **Manual Worked Examples:** For two colors sharing H = 33.3%, the brighter color (higher B) precedes the darker color; if both H and B match, the less saturated color (lower S) precedes the more saturated color.

#### `ART2-VF-010`: Camera 16-Color Index Palette and Inverse-Monotonic 10-Step Intensity Scale

- **Citations:** `GUG` p. 40 (manual `2-21 to 2-22`)
- **LaTeX:** `$c \in \{0,\dots,15\}\;(c_0=6),\qquad I \in \{1,\dots,10\}:\ I_2 > I_1 \implies \mathrm{Luminance}(I_2) < \mathrm{Luminance}(I_1)$`
- **Unicode:** `c ∈ {0..15} (default 6 = Yellow);  I ∈ {1..10}: higher I => darker / lower luminance`
- **Plain ASCII:** `c in {0..15} (default 6=Yellow); I in {1..10}: I2 > I1 => Luminance(I2) < Luminance(I1)`
- **Rule:** Maps 16 Artline color indices (0..15) to 12 Basic colors (White, Black, Red, Green, Blue, Cyan, Yellow, Magenta, Brown, Orange, Grey, Purple) and a 10-step Intensity scale from Light (1) to Dark (10). Higher intensity numbers decrease color intensity (darker), while lower numbers increase intensity (lighter).
- **Manual Worked Examples:** Default color index 6 maps to Yellow (p. 2-21); Dialog p. 2-21 (pdf p. 40): Color index 1 = Basic color Red, Intensity 4, displaying Red: 100%, Green: 031%, Blue: 031%

#### `ART2-VF-011`: MAGICorp Gradated Background Vertical Blend Profiles (Style #1 and Style #2)

- **Citations:** `GUG` p. 53 (manual `3-10`)
- **LaTeX:** `$\text{Style 1: } C(t)=(1-t)C_1 + tC_2;\qquad \text{Style 2: } C(t) = (1-|2t-1|)C_2 + |2t-1|C_1,\ t \in [0,1]$`
- **Unicode:** `Style #1: C(t) = (1-t)C₁ + tC₂;  Style #2: C(t) = (1-|2t-1|)C₂ + |2t-1|C₁, t ∈ [0,1]`
- **Plain ASCII:** `Style #1: C(t) = (1-t)*C1 + t*C2; Style #2: C(t) = (1-|2t-1|)*C2 + |2t-1|*C1, t in [0,1]`
- **Rule:** Specifies two vertical background color-gradation profiles between RGB vectors C1 (Color One) and C2 (Color Two). Style #1 (default, Top-bottom gradated) blends smoothly from Color One at the top edge to Color Two at the bottom edge. Style #2 (Center-gradated) places Color Two at the horizontal midline and blends symmetrically outward to Color One at both the top and bottom edges.
- **Manual Worked Examples:** Style #1 endpoints: C(0) = C_1 (top), C(1) = C_2 (bottom); Style #2 endpoints & center: C(0) = C(1) = C_1 (top & bottom), C(0.5) = C_2 (center horizontal line)

#### `ART2-VF-063`: Showstopper Drop-Shadow Discrete Parametric Scales and Default Tuple

- **Citations:** `GUG` p. 59 (manual `3-16 to 3-17`)
- **LaTeX:** `$(d, r, k, s) \in \{1..4\} \times \{1..5\} \times \{1..5\} \times \{1..5\}, \qquad \text{default} = (2, 1, 5, 5)$`
- **Unicode:** `(Direction, Distance, Darkness, Sharpness) ∈ {1..4}×{1..5}×{1..5}×{1..5}, default = (2, 1, 5, 5)`
- **Plain ASCII:** `Direction 1..4 (2*), Distance 1..5 (1*), Darkness 1..5 (5*), Sharpness 1..5 (5*)`
- **Rule:** Controls drop-shadow geometry and compositing via four discrete parameters: quadrant Direction d (1=Top right, 2=Bottom right [default], 3=Bottom left, 4=Top left), offset Distance r in 1..5 (Min=1 [default] to Max=5, monotonically increasing offset), Darkness k in 1..5 (1=nearly transparent to 5=opaque [default]), and edge Sharpness s in 1..5 (1=fuzzy/diffused to 5=sharp/crisp [default]).
- **Manual Worked Examples:** Default shadow tuple marked with asterisks on p. 3-16: (d, r, k, s) = (2, 1, 5, 5)

### 2.3 Cubic Bezier Curves, Blending & Boolean Topology (12)

#### `ART2-VF-022`: Exact Element Point-Counting Formula and 13-Point Circle Identity

- **Citations:** `URG` p. 66 (manual `2-21`)
- **LaTeX:** `$N_{\mathrm{total}} = 3\,n_{T,\mathrm{int}} + 2\,n_{T,\mathrm{end}} + 2\,n_J + 1\,n_C \le 255$`
- **Unicode:** `N_total = 3·n_T_int + 2·n_T_end + 2·n_J + 1·n_C ≤ 255  (circle: 3·3 + 2·2 = 13)`
- **Plain ASCII:** `N_total = 3*n_T_int + 2*n_T_end + 2*n_J + 1*n_C <= 255 (circle = 3*3 + 2*2 = 13)`
- **Rule:** An element's point count sums 3 points per interior tangent point (1 anchor + 2 direction points), 2 points per first/last endpoint tangent point (1 anchor + 1 direction point), 2 points per junction point (1 anchor + 1 direction point), and 1 point per corner point. On closed shapes, the coinciding first and last points are counted separately. Non-hollow elements are closed automatically by a straight segment from last to first point.
- **Manual Worked Examples:** Why a circle has 13 points: 4 quadrant cubic Bezier curves use 3 interior tangent points (3*3 = 9 pts) plus 2 separate coinciding endpoint tangent points at start/end (2*2 = 4 pts) = 13 total points (5 anchors + 8 direction points, confirmed in exploded diagram).

#### `ART2-VF-023`: Cubic Bezier Tangent Symmetry, Depth Monotonicity, and Simple (U) vs Compound (S) Drag Rules

- **Citations:** `IST` p. 149 (manual `4-4`), `IST` p. 150 (manual `4-5`), `IST` p. 154 (manual `4-9`), `URG` p. 69 (manual `2-24`)
- **LaTeX:** `$C_{\mathrm{out}} = P + \mathbf{v},\quad C_{\mathrm{in}} = P - \mathbf{v};\qquad \text{opposite drags} \Rightarrow \text{U-curve},\ \text{same-dir drags} \Rightarrow \text{S-curve}$`
- **Unicode:** `C_out = P + v, C_in = P - v;  longer ||v|| => deeper curve;  opposite drags => U-curve, same => S-curve`
- **Plain ASCII:** `C_out = P + v, C_in = P - v; ||P1-P0||_2 straight length; opposite drags => U-curve; same-dir => S-curve`
- **Rule:** Straight segment length is determined solely by the distance between its start and end anchor points (corner points). Curves are partitioned into simple curves (curving in one direction, U-shaped) and compound curves (curving in two directions, S-shaped), with curve span governed by distance between tangent points.
- **Manual Worked Examples:** Chapter 4 exercises use a 1 in x 1 in grid with Snap to Grid ON (p. 147 / 4-2; p. 149 / 4-4).; Anchor (x=2, y=4) dragged down 1 in to (2,5), then anchor (x=3, y=4) dragged up 1 in to (3,3) -> symmetric downward U-curve (pp. 150-151 / 4-5 to 4-6).; Anchor (x=2, y=4) dragged down 1 in to (2,5), then anchor (x=3, y=4) dragged down 1 in to (3,5) -> incoming handle at (3,3), producing an S-curve (pp. 153-154 / 4-8 to 4-9).

#### `ART2-VF-024`: Anchor-Point Degree Taxonomy and Non-Hollow Auto-Closure Rule

- **Citations:** `IST` p. 157 (manual `4-12`)
- **LaTeX:** `$\deg_{\mathrm{dir}}(\text{Corner})=0,\ \deg_{\mathrm{dir}}(\text{Junction})=1,\ \deg_{\mathrm{dir}}(\text{Tangent})=2;\quad \text{Filled} \Rightarrow \overline{P_n P_0}\text{ auto-closed}$`
- **Unicode:** `dir_points(Corner)=0, dir_points(Junction)=1, dir_points(Tangent)=2;  non-hollow => auto-close P_n -> P_0`
- **Plain ASCII:** `dir_points: Corner=0, Junction=1, Tangent=2; non-hollow fill auto-closes P_last -> P_first with straight segment`
- **Rule:** Artline defines three anchor-point classes by handle degree: corner points (line meets line, 0 direction points), junction points (line meets curve, 1 direction point on the curve side, created via Alt-drag from a line endpoint), and tangent points (curve meets curve, 2 direction points). When a non-hollow Fill Color is active, Quill and Sketch elements close and fill automatically (p. 166).
- **Manual Worked Examples:** U-curve from (2,4) to (3,4), straight line to (4,4), Alt-drag down 1 in to (4,5) creating junction point, then U-curve to (5,4) (pp. 157-158 / 4-12 to 4-13).

#### `ART2-VF-025`: Cubic Bezier 4-Fold Quatrefoil Lobe Depth Identity (3/4 Handle Rule)

- **Citations:** `IST` p. 160 (manual `4-15`)
- **LaTeX:** `$B_y(0.5) = 3(0.5)^2(0.5) h + 3(0.5)(0.5)^2 h = \frac{3}{4} h \quad (h=1\,\text{in} \Rightarrow 0.75\,\text{in},\ \text{total } 2.5 \times 2.5\,\text{in})$`
- **Unicode:** `B_y(0.5) = (3/4)·h  (for h = 1 in on unit square => lobe depth = 0.75 in, total 2.5 × 2.5 in)`
- **Plain ASCII:** `B_y(0.5) = (3/4)*h = 0.75 in for h=1 in perpendicular handles on 1x1 square => total 2.5 x 2.5 in`
- **Rule:** Holding Alt while dragging rotates a single direction point independently of the opposite arm to introduce a sharp change in tangent direction (C0 cusp). Rotating each outgoing 1-inch handle 90 degrees clockwise around the four corners of a 1 in x 1 in square produces four identical orthogonal cubic-Bezier lobes forming a symmetric quatrefoil.
- **Manual Worked Examples:** Anchors (2,4)->(3,4)->(3,3)->(2,3)->(2,4) with unit 1 in handles rotated 90 deg CW via Alt-drag at (3,4), (3,3), (2,3) (pp. 159-162 / 4-14 to 4-17); visual bounding box on p. 162 confirms lobe depth 0.75 in beyond each square edge.

#### `ART2-VF-026`: 4-Quadrant Cardinal Cubic Bezier Ellipse Representation and Closed Anchor Count

- **Citations:** `IST` p. 163 (manual `4-18`)
- **LaTeX:** `$M = 4\text{ cubic quadrants},\quad N_{\mathrm{anchors,closed}} = M + 1 = 5\quad (\text{coincident } P_0 = P_4)$`
- **Unicode:** `4 cardinal cubic Bezier quadrants (H tangents top/bottom, V tangents left/right); closed anchors N_p = M + 1 = 5`
- **Plain ASCII:** `M=4 cubic quadrants (H tangents top/bottom, V tangents left/right); closed N_anchors = M + 1 = 5`
- **Rule:** Artline represents an ellipse with four cubic Bezier segments joining four cardinal tangent points (top, right, bottom, left) with horizontal tangents at the top/bottom extrema and vertical tangents at the left/right extrema. Even when closed, the start point and endpoint remain two distinct overlapping tangent points at the top extremum (yielding M + 1 = 5 anchor points).
- **Manual Worked Examples:** Tracing a 7 in wide x 3 in high ellipse using 4 cardinal points + closing click at top (pp. 163-165 / 4-18 to 4-20).; 6 in x 3 in ellipse created with Circle tool + Shift inspected in Plane tool showing 4 segments and overlapping start/end points at top (pp. 169-170 / 5-2 to 5-3).

#### `ART2-VF-027`: Local Support and Rigid Tangent-Vector Invariant Under Bezier Anchor Translation

- **Citations:** `IST` p. 172 (manual `5-5`), `URG` p. 100 (manual `2-55`)
- **LaTeX:** `$P_i' = P_i + \boldsymbol{\delta} \implies H_{\mathrm{in}}' - P_i' = H_{\mathrm{in}} - P_i,\quad H_{\mathrm{out}}' - P_i' = H_{\mathrm{out}} - P_i$`
- **Unicode:** `P_i' = P_i + δ  =>  H_in' - P_i' = H_in - P_i,  H_out' - P_i' = H_out - P_i (only 2 incident segments change)`
- **Plain ASCII:** `P_i' = P_i + delta => H_in' - P_i' = H_in - P_i and H_out' - P_i' = H_out - P_i (local 2-segment support)`
- **Rule:** Selecting and dragging an anchor point alters only the two curve segments immediately incident to that anchor (carrying its attached direction points rigidly), while all non-adjacent segments remain completely stationary. Selecting a single anchor displays its tangent line plus the nearest adjacent direction point on each neighboring anchor.
- **Manual Worked Examples:** Dragging top anchor of 4-segment ellipse alters top two quadrants while bottom two remain stationary; selecting both top and bottom anchors alters all four quadrants (pp. 172-174 / 5-5 to 5-7).

#### `ART2-VF-028`: Bezier Tangent Continuity Hierarchy: Symmetric (C1), Smooth (G1), and Broken (C0)

- **Citations:** `IST` p. 175 (manual `5-8`), `URG` p. 101 (manual `2-56`), `URG` p. 105 (manual `2-60`)
- **LaTeX:** `$\text{Symmetric (}C^1\text{): }\mathbf{v}_{\mathrm{out}}' = -\mathbf{v}_{\mathrm{in}};\quad \text{Smooth (}G^1\text{): }\mathbf{v}_{\mathrm{out}}' = -\|\mathbf{v}_{\mathrm{out}}\|\frac{\mathbf{v}_{\mathrm{in}}}{\|\mathbf{v}_{\mathrm{in}}\|};\quad \text{Broken (}C^0\text{): independent}$`
- **Unicode:** `Symmetric (C¹): v_out' = -v_in;  Smooth (G¹): v_out' = -||v_out||·v_in/||v_in||;  Broken (C⁰): independent`
- **Plain ASCII:** `Symmetric (C1): v_out' = -v_in; Smooth (G1): v_out' = -|v_out|*v_in/|v_in|; Broken (C0): independent (Alt-drag)`
- **Rule:** Artline enforces three tangent-continuity regimes at curve anchors: Symmetric (default) maintains a straight line with equal handle lengths so dragging one side mirrors the other; Alt-drag breaks the tangent into two independent vectors (C0 corner/cusp); Smooth removes angular discontinuity at a broken tangent or line-curve junction to restore collinearity (G1) while keeping arm lengths unequal and independently resizable.
- **Manual Worked Examples:** Breaking top-left tangent with Alt-drag, then restoring collinear equal arms with Symmetric (pp. 175-176 / 5-8 to 5-9; p. 183 / 5-16).; Smoothing a broken curve junction via Smooth without equalizing handle lengths (p. 187 / 5-20).

#### `ART2-VF-029`: Path Orientation, Midpoint Subdivision (Add Point at t = 0.5), and Stack-Ordered Join Points

- **Citations:** `IST` p. 184 (manual `5-17`), `URG` p. 103 (manual `2-58`)
- **LaTeX:** `$\mathrm{AddPoint}(P_i, P_{i+1}) = B(t=0.5);\qquad \mathrm{JoinPoints}: P_{\mathrm{last}} \to P_{\mathrm{first}}\ \text{or}\ E_{\mathrm{bottom}} \to E_{\mathrm{top}}$`
- **Unicode:** `Add Point inserts at t = 0.5 midpoint;  Join Points snaps last->first (same element) or bottom->top (different)`
- **Plain ASCII:** `Add Point: midpoint subdivision at t = 0.5; Join Points: last->first (same) or bottom-stack->top-stack (diff)`
- **Rule:** Every curve has an intrinsic start-to-end orientation (highlighting segment P_i -> P_{i+1} as dotted). Add Point inserts a new symmetric tangent point at the midpoint of the highlighted segment; Delete Point bridges across neighbors and converts neighbor tangents to independent lengths; Split Point divides an interior anchor into two separate elements; Join Points aligns start/end coincidently on one element (remaining two points) or merges two distinct elements' endpoints into a single broken anchor; to Line replaces a curve with a straight segment (junction points) and to Curve converts a straight line into a curve with two collinear direction points along the segment.
- **Manual Worked Examples:** Join Points duality demonstrated on closed ellipse vs two split halves (pp. 180-183 / 5-13 to 5-16).; Delete Point, Add Point at segment midpoint, to Line, and to Curve demonstrated sequentially on ellipse (pp. 184-186 / 5-17 to 5-19).

#### `ART2-VF-030`: Plane Tool Anchor Projection Reference Rule (Align Vert / Align Horiz)

- **Citations:** `IST` p. 187 (manual `5-20`), `URG` p. 107 (manual `2-62`)
- **LaTeX:** `$i_0 = \min(S);\qquad \text{Align Vert: } x_i' = x_{i_0};\qquad \text{Align Horiz: } y_i' = y_{i_0}$`
- **Unicode:** `i₀ = min(S) in path order;  Align Vert: x_i' = x_{i₀};  Align Horiz: y_i' = y_{i₀}`
- **Plain ASCII:** `i_0 = min(S) along element path; Align Vert: x_i' = x_{i0}; Align Horiz: y_i' = y_{i0}`
- **Rule:** Align Vert. and Align Horiz. align all selected anchor points to the vertical or horizontal coordinate of the single selected point that lies nearest to the element's starting point along the path.
- **Manual Worked Examples:** Selecting two anchor points on the modified ellipse and applying Align Vert. snaps the later anchor horizontally to the x-coordinate of the earlier anchor (pp. 187-188 / 5-20 to 5-21).

#### `ART2-VF-031`: Boolean Set Semantics: Mask (Intersection) vs Merge Elements (Even-Odd Parity / XOR)

- **Citations:** `IST` p. 129 (manual `3-16`), `URG` p. 180 (manual `8-5`)
- **LaTeX:** `$\mathrm{Mask}(M, B) = M \cap B; \qquad \mathrm{Merge}_{\mathrm{fill}}(x, y) = \mathbf{1}\!\left[\mathrm{overlap\_count}(x, y) \bmod 2 = 1\right]$`
- **Unicode:** `Mask(M, B) = M ∩ B;  Merge(A, B) = Even-Odd parity: Solid iff overlap_count(x, y) mod 2 == 1`
- **Plain ASCII:** `Mask(M, B) = M intersect B; Merge(x,y) = Solid iff overlap_count(x,y) mod 2 == 1 (symmetric diff for 2)`
- **Rule:** When overlapping elements are merged via Merge, regions covered by an odd number of original overlapping layers become solid, whereas regions covered by an even number of overlapping layers become hollow (standard even-odd / XOR parity fill rule).
- **Manual Worked Examples:** Rectangle + concentric large and small circles partially overlapping the rectangle (pp. 129-130 / 3-16 to 3-17): 1 layer = solid, 2 layers = hollow, 3 layers = solid.; Merging a square inside a circle yields a circle with a hollow square hole cut out (p. 180 / 8-5).

#### `ART2-VF-032`: Blend Linear Point-Mapping Interpolation (1..99 Steps) and Point-Count Equalization

- **Citations:** `IST` p. 116 (manual `3-3`), `URG` p. 184 (manual `8-9`)
- **LaTeX:** `$P_i(j) = \left(1 - \frac{j}{k+1}\right) P_i^{(0)} + \frac{j}{k+1} P_i^{(1)},\qquad j=1,\dots,k,\quad 1 \le k \le 99$`
- **Unicode:** `P_i(j) = (1 - j/(k+1))·P_i⁰ + (j/(k+1))·P_i¹,  j = 1..k,  1 ≤ k ≤ 99 (default k = 10)`
- **Plain ASCII:** `P_i(j) = (1 - j/(k+1))*P_i^(0) + (j/(k+1))*P_i^(1) for j=1..k, 1 <= k <= 99 (default 10; auto equalizes point counts)`
- **Rule:** Artline blends both contour shape and color in N discrete steps strictly from the bottom element on the drawing stack to the top element, with an optional Reverse Curve Direction flag. Elements containing fountain fills cannot be blended.
- **Manual Worked Examples:** 1.5 in x 1 in Magenta rectangle (bottom) blended into 1 in diameter Cyan circle (top) in N = 25 steps (pp. 116-117 / 3-3 to 3-4).; Blend dialog default on p. 184 (8-9): # of Steps = 10.; Point-count matching example on pp. 186-187 (8-11 to 8-12): adding 1 point to top, 1 to bottom, and 4 to right edge of a 4-point square gives 4 + 1 + 1 + 4 = 10 points to match a 10-point letter C.; Rainbow construction on p. 188 (8-13): 6 chained blends of 25 intermediate steps each (150 intermediate steps).

#### `ART2-VF-033`: Convert to Curves Cardinality on a k-Step Blend

- **Citations:** `URG` p. 194 (manual `8-19`)
- **LaTeX:** `$N_{\mathrm{group}} = k + 2 \qquad (\text{start element} + k\text{ intermediate steps} + \text{end element})$`
- **Unicode:** `N_group = k + 2 elements (e.g., 5-step blend => 7 independent curve elements)`
- **Plain ASCII:** `N_group = k + 2 elements (example: 5-step blend -> 7 elements)`
- **Rule:** Converting a k-step blend to curves yields a group of k + 2 independent curve elements (start element, end element, and k intermediate shapes), with all k intermediate shapes reset to the start element's color and line attributes to avoid exhausting the color palette.
- **Manual Worked Examples:** Converting a 5-step blend ('five-step blend', p. 194 / 8-19) produces a group of 5 + 2 = 7 curve elements.

### 2.4 Coordinate Geometry, Affine Transforms & Constructions (20)

#### `ART2-VF-034`: Page Coordinate System (+X Right, +Y Down) and Element Info AABB Formulas

- **Citations:** `URG` p. 143 (manual `5-4`), `URG` p. 161 (manual `6-12`)
- **LaTeX:** `$\mathrm{Horiz}=x_{\min},\ \mathrm{Vert}=y_{\min},\ W=x_{\max}-x_{\min},\ H=y_{\max}-y_{\min},\ \Delta x = x_2 - x_1,\ \Delta y = y_2 - y_1$`
- **Unicode:** `Origin (0,0) upper-left (+X right, +Y down); Horiz=x_min, Vert=y_min, W=x_max-x_min, H=y_max-y_min`
- **Plain ASCII:** `Origin (0,0) upper-left (+X right, +Y down); Horiz=x_min, Vert=y_min, W=x_max-x_min, H=y_max-y_min`
- **Rule:** Artline measures all X and Y coordinates from the upper-left corner of the drawing surface with +X rightward and +Y downward; positions left of or above the page take negative coordinates. Moving an element displays signed deltas (+ right/down, - left/up); Rectangle displays upper-left (X,Y) and (W,H); Circle displays center (X,Y) and horizontal/vertical radii (H,V) (p. 144 / 5-5).
- **Manual Worked Examples:** Rectangle status line readout (p. 143 / 5-4): X = 7.03, Y = 2.06, W = 2.54, H = 1.21.; Circle status line readout and diagram (p. 144 / 5-5): X = 3.00, Y = 0.78, Radius H = 0.90, V = 0.40.; Single element dialog (p. 161 / 6-12): Vertical = 0.73, Horizontal = 0.49, Width = 5.00, Height = 2.04, Counter = 59 points.; Group dialog (p. 162 / 6-13): Vertical = 6.78, Horizontal = 5.74, Width = 4.55, Height = 1.50, Counter = 25 child elements.

#### `ART2-VF-035`: Dual Grid-Snapping Rule (Absolute Node Snap vs Relative Increment Snap)

- **Citations:** `URG` p. 145 (manual `5-6`)
- **LaTeX:** `$\text{Draw: } (x,y) \mapsto \text{nearest }(m g_x, n g_y);\qquad \text{Move/Edit: } (\Delta x, \Delta y) = (k_x g_x,\, k_y g_y)$`
- **Unicode:** `Draw snaps to nearest grid node (m·g_x, n·g_y); Move/Scale/Edit snaps by relative increments (k_x·g_x, k_y·g_y)`
- **Plain ASCII:** `Draw: nearest grid node (m*g_x, n*g_y); Move/Scale/Edit: dx = k_x*g_x, dy = k_y*g_y (Sketch ignores snap)`
- **Rule:** When drawing new elements, Snap to Grid snaps vertices to the nearest grid point. When moving, scaling, or moving anchor/direction points, Snap to Grid operates by grid increments (displacements are exact integer multiples of horizontal and vertical grid spacing), so moved objects land on grid points only if they started on one. The Sketch tool never snaps.

#### `ART2-VF-036`: Set Grid 1/16-Inch Quantum and Floor-Quantization Rule

- **Citations:** `URG` p. 146 (manual `5-7`)
- **LaTeX:** `$g_{\mathrm{eff}} = \left\lfloor \frac{g_{\mathrm{in}}}{q} \right\rfloor q, \qquad q = \frac{1}{16}\,\text{in} = 0.0625\,\text{in}$`
- **Unicode:** `g_eff = floor(g_in / q) · q,  q = 1/16 in = 0.0625 in  (0 disables grid)`
- **Plain ASCII:** `g_eff = floor(g_in / 0.0625) * 0.0625 in (multiples of 1/16 inch; 0 disables grid)`
- **Rule:** Under Inches, valid grid spacing values are integer multiples of 1/16 inch (0.0625 in); any invalid entry is automatically floored to the nearest valid multiple strictly lower than the entered number. Default spacing is 1 current unit; entering 0 disables Grid and Snap to Grid; exceeding the maximum clamps to the maximum; horizontal and vertical spacings may differ.
- **Manual Worked Examples:** Set Grid dialog displays Vertical = 0.125 inch (2/16 in) and Horizontal = 0.1875 inch (3/16 in).

#### `ART2-VF-037`: Guide Line Page-Center Initial Intersection Formula

- **Citations:** `URG` p. 148 (manual `5-9`)
- **LaTeX:** `$x_{\mathrm{guide}} = \frac{W_{\mathrm{page}}}{2}, \qquad y_{\mathrm{guide}} = \frac{H_{\mathrm{page}}}{2}$`
- **Unicode:** `x_guide = W_page / 2;  y_guide = H_page / 2  (Letter 8.5×11 => 4.25", 5.50")`
- **Plain ASCII:** `x_guide = W_page / 2; y_guide = H_page / 2 (Letter 8.5x11 -> 4.25 in, 5.50 in)`
- **Rule:** Guide line positions are measured from the upper-left corner of the drawing surface (Vert. Line = x from left edge, Horiz. Line = y from top edge). When initially displayed, the two guide lines intersect at the exact center of the current page size.
- **Manual Worked Examples:** Guide Lines dialog on 8.50 x 11.00 inch Letter page shows Vert. Line = 4.25 inch (= 8.50 / 2) and Horiz. Line = 5.50 inch (= 11.00 / 2).

#### `ART2-VF-038`: Align to Grid Upper-Left Bounding-Box Floor Snap

- **Citations:** `URG` p. 156 (manual `6-7`)
- **LaTeX:** `$x_{\min}' = \left\lfloor \frac{x_{\min}}{g_x} \right\rfloor g_x,\qquad y_{\min}' = \left\lfloor \frac{y_{\min}}{g_y} \right\rfloor g_y$`
- **Unicode:** `x_min' = floor(x_min / g_x)·g_x;  y_min' = floor(y_min / g_y)·g_y (rigid union translation)`
- **Plain ASCII:** `x_min' = floor(x_min / g_x)*g_x; y_min' = floor(y_min / g_y)*g_y`
- **Rule:** Align to Grid snaps the upper-left corner of a single element's selection frame (or a multi-selection's imaginary union bounding frame) to the nearest grid point above and to the left, translating all selected elements rigidly by the same offset while preserving relative positions. An element already on a grid point does not move; command is disabled when grid spacing is 0.

#### `ART2-VF-039`: Cartesian Translation (Move), Repeated Copy-Translation, Duplicate Offset, and Clone

- **Citations:** `IST` p. 126 (manual `3-13`), `URG` p. 54 (manual `2-9`), `URG` p. 168 (manual `7-5`), `URG` p. 169 (manual `7-6`)
- **LaTeX:** `$\text{Move: } (x_k, y_k) = (x_0 + k\,\Delta x,\, y_0 + k\,\Delta y);\quad \text{Duplicate: } (x+g_x, y+g_y);\quad \text{Clone: } (x,y)$`
- **Unicode:** `Move: (x_k, y_k) = (x₀ + k·Δx, y₀ + k·Δy);  Duplicate: (x + g_x, y + g_y);  Clone: (x, y)`
- **Plain ASCII:** `Move: (x_k, y_k) = (x_0 + k*dx, y_0 + k*dy); Duplicate: (x + g_x, y + g_y); Clone: (x, y)`
- **Rule:** Move Elements with Make Copy translates a duplicate by (Horizontal, Vertical) offsets where positive Vertical moves downward on the page. Repeating the command K-1 additional times produces K+1 evenly tiled copies.
- **Manual Worked Examples:** 5.00 in x 0.50 in rectangle copied with Horizontal = 0.00 in, Vertical = 0.50 in, then Repeat (Alt-F1) 3 times -> 5 flush stacked bands spanning 2.50 in total height.; Text example cites moving an element by 1.6 inches in the Move Elements dialog.

#### `ART2-VF-040`: Anchor-Relative Uniform and Non-Uniform Percentage Affine Scaling

- **Citations:** `IST` p. 94 (manual `2-7`), `URG` p. 174 (manual `7-11`)
- **LaTeX:** `$x' = x_0 + \frac{s_x}{100}(x - x_0),\qquad y' = y_0 + \frac{s_y}{100}(y - y_0),\qquad W'=\frac{s_x}{100}W,\ H'=\frac{s_y}{100}H$`
- **Unicode:** `x' = x₀ + (s_x/100)·(x - x₀);  y' = y₀ + (s_y/100)·(y - y₀)  (scales both size and distance from anchor)`
- **Plain ASCII:** `x' = x_0 + (s_x/100)*(x - x_0); y' = y_0 + (s_y/100)*(y - y_0); W'=(s_x/100)*W, H'=(s_y/100)*H`
- **Rule:** The Scale Elements dialog with Uniform selected scales an element's dimensions by percentage s relative to the chosen reference pivot (Selection Center, Thumbtack, or Guide Lines), optionally creating a concentric copy when Make Copy is checked.
- **Manual Worked Examples:** Scaling the 4" x 4" square to s = 75% around Selection Center (4", 4") produces a concentric 3" x 3" square spanning [2.5", 5.5"] x [2.5", 5.5"] (inset by 0.5" = 2 grid dots per side).; Uniform 130% relative to Guide Lines (p. 174 / 7-11): element width, height, and distance from the guide-line intersection all become 130% (1.30x) of original.; Non-uniform s_x = 50%, s_y = 200% (p. 174 / 7-11): width and horizontal distance from scaling point halve (0.5x); height and vertical distance double (2.0x).

#### `ART2-VF-041`: Selector 8-Handle Scaling Degrees of Freedom (Corner 2D vs Midpoint 1D)

- **Citations:** `IST` p. 128 (manual `3-15`), `URG` p. 52 (manual `2-7`)
- **LaTeX:** `$\text{Corner: } (s_x, s_y)\text{ anchored at opposite corner};\qquad \text{Midpoint: } 1\text{D }(s_x, 1)\text{ or }(1, s_y)\text{ anchored at opposite edge}$`
- **Unicode:** `Corner handle: 2D (s_x, s_y) about opposite corner;  Midpoint handle: 1D about opposite edge`
- **Plain ASCII:** `Corner handle: 2D (s_x, s_y) about opposite corner; Midpoint handle: 1D scale about opposite edge`
- **Rule:** Dragging a middle handle of a selection frame scales only one dimension (height or width), whereas dragging a corner handle scales both height and width simultaneously. Mask backgrounds cannot contain a fountain fill, but may contain a blend (p. 127).
- **Manual Worked Examples:** Resizing converted 'MASK' text element over 5-band background via corner and middle handles (pp. 127-128 / 3-14 to 3-15).

#### `ART2-VF-042`: Clockwise 2D Rotation Matrix (+Y Down), Polar Compass, and Angular Quantization

- **Citations:** `IST` p. 134 (manual `3-21`), `URG` p. 97 (manual `2-52`), `URG` p. 171 (manual `7-8`)
- **LaTeX:** `$\begin{pmatrix}x'\\y'\end{pmatrix} = \begin{pmatrix}x_0\\y_0\end{pmatrix} + \begin{pmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{pmatrix}\begin{pmatrix}x-x_0\\y-y_0\end{pmatrix},\quad \theta = k\alpha\ (\alpha>0)$`
- **Unicode:** `x' = x₀ + (x-x₀)cos θ - (y-y₀)sin θ;  y' = y₀ + (x-x₀)sin θ + (y-y₀)cos θ (CW in +Y-down; 0°=E,90°=S,180°=W,270°=N)`
- **Plain ASCII:** `x' = x_0 + (x-x_0)*cos(theta) - (y-y_0)*sin(theta); y' = y_0 + (x-x_0)*sin(theta) + (y-y_0)*cos(theta); theta=k*alpha`
- **Rule:** In Rotator Options, setting Rotation Angle to a non-zero value dtheta restricts rotation strictly to integer multiples of dtheta, and the preview frame or outline appears only after dragging clockwise or counter-clockwise by at least dtheta. Setting Rotation Angle to 0 degrees enables unconstrained free rotation. Pivot modes are Selection Center, Thumbtack, and Guide Lines intersection.
- **Manual Worked Examples:** Rotation Angle set to 36 degrees around Selection Center (pp. 133-134 / 3-20 to 3-21); preview appears only after dragging >= 36 degrees.; Rotation Angle = 25 deg -> elements rotate strictly in increments of 25 deg, 50 deg, 75 deg, etc.; Rotator Options dialog illustration displays Rotation Angle: 0 deg.; Cardinal angle diagram on p. 171 (7-8): 0 deg (right), 90 deg (down), 180 deg (left), 270 deg (up), clockwise rotation arrow.

#### `ART2-VF-043`: Centered Ellipse Half-Turn Symmetry (180 deg) and Off-Center Full-Circle Period (360 / dtheta)

- **Citations:** `IST` p. 135 (manual `3-22`), `IST` p. 138 (manual `3-25`)
- **LaTeX:** `$N_{\mathrm{centered,ellipse}} = \frac{180^\circ}{\Delta\theta} = 5,\qquad N_{\mathrm{off\text{-}center}} = \frac{360^\circ}{\Delta\theta} = 10 \quad (\Delta\theta = 36^\circ)$`
- **Unicode:** `N_centered_ellipse = 180° / Δθ = 5 (10 spokes);  N_off_center = 360° / Δθ = 10  (for Δθ = 36°)`
- **Plain ASCII:** `N_centered_ellipse = 180 / dtheta = 5; N_off_center = 360 / dtheta = 10 (for dtheta = 36 deg)`
- **Rule:** Rotating a centered ellipse in 36-degree steps requires only 5 copies (0, 36, 72, 108, 144 degrees) to produce a full 10-pointed rosette because an ellipse is symmetric under 180-degree rotation. Because complementary rotation pairs (36 & 144 deg; 72 & 108 deg) yield identical axis-aligned selection frames, their XOR-drawn selection frames cancel each other out visually under Select All, leaving only the 0-degree frame visible.
- **Manual Worked Examples:** 4.5 in x 0.5 in horizontal ellipse rotated around Selection Center in 36-degree steps: 1 original + 1 copy + 3 repeats = 5 ellipses; two pairs of selection frames coincide and cancel out (pp. 133, 135-136 / 3-20, 3-22 to 3-23).; 2.5 in x 1 in ellipse rotated 36 degrees around an off-center Thumbtack, copied once and repeated 8 times -> 10 ellipses forming a complete circle (pp. 137-138 / 3-24 to 3-25).

#### `ART2-VF-044`: Flipper Arbitrary-Axis Householder Reflection and 45-Degree Ctrl Constraint

- **Citations:** `IST` p. 140 (manual `3-27`), `URG` p. 109 (manual `2-64`)
- **LaTeX:** `$P' = A + 2\big((P - A)\cdot\hat{\mathbf{u}}\big)\hat{\mathbf{u}} - (P - A),\qquad \text{Ctrl: }\theta_{\mathrm{axis}} = 45^\circ k,\quad \|B-A\| \ge L_{\min}$`
- **Unicode:** `P' = A + 2·((P-A)·u)·u - (P-A);  Ctrl constrains axis to 45°·k; requires ||B-A|| ≥ L_min`
- **Plain ASCII:** `P' = A + 2*((P-A).u)*u - (P-A); Ctrl: theta = 45 deg * k; min flip-line length threshold`
- **Rule:** Dragging the Flipper defines a reflection axis extending symmetrically in both directions from the pointer; once drag length exceeds Artline's minimum flip-line threshold, a mirrored selection frame previews the reflection across that axis (holding Shift keeps a mirrored copy; releasing below threshold raises a 'flip line is too short' alert).
- **Manual Worked Examples:** Mirroring 5-ellipse star across a diagonal flip line with Shift held to create a mirrored duplicate (pp. 139-140 / 3-26 to 3-27).

#### `ART2-VF-045`: Rolling Pin 1D Midpoint Affine Shear vs Fixed-3-Corner 2D Quadrilateral Warp

- **Citations:** `IST` p. 132 (manual `3-19`), `URG` p. 110 (manual `2-65`)
- **LaTeX:** `$\text{Midpoint: } \begin{pmatrix}x'\\y'\end{pmatrix}=\begin{pmatrix}1 & \lambda_x\\0 & 1\end{pmatrix}\begin{pmatrix}x\\y\end{pmatrix}\text{ (parallelogram)};\quad \text{Corner: 2D warp fixing 3 other corners}$`
- **Unicode:** `Midpoint handle: 1D affine shear (opposite edge fixed -> parallelogram);  Corner handle: 2D warp fixing 3 corners`
- **Plain ASCII:** `Midpoint: 1D planar affine shear (parallelogram); Corner: 2D quadrilateral warp holding other 3 corners fixed`
- **Rule:** The Rolling Pin tool skews curve elements (text must first undergo Convert to Curves). Corner handles may be dragged horizontally, vertically, or diagonally to skew in two directions simultaneously; midpoint handles may be dragged only horizontally or vertically, never diagonally.
- **Manual Worked Examples:** Diagonal top-right and horizontal/vertical skews applied to converted text 'TEXT' (pp. 131-132 / 3-18 to 3-19).

#### `ART2-VF-046`: Iterative Affine Transform Composition (Repeat) and CUSTOM.TLS Rotate-Grow Sequence

- **Citations:** `URG` p. 175 (manual `7-12`), `URG` p. 306 (manual `C-7`)
- **LaTeX:** `$E_k = T^k(E_0);\qquad \text{Rotate Grow }(k=1..6):\ \theta_k = 30^\circ k,\ s_k = 1.10^k,\ (\Delta x_k, \Delta y_k) = (0.20k,\, 0.20k)\,\text{in}$`
- **Unicode:** `E_k = T^k(E₀);  CUSTOM.TLS Rotate Grow (k=1..6): θ_k = 30°·k, s_k = 1.10^k, (Δx_k, Δy_k) = (0.20k, 0.20k) in`
- **Plain ASCII:** `E_k = T^k(E_0); Rotate Grow (k=1..6): theta_k=30*k deg, s_k=1.10^k, (dx_k,dy_k)=(0.20*k,0.20*k) in (7 total elements)`
- **Rule:** Repeat reapplies the exact last executed transformation T from the 5 repeatable transformation operations, enabling iterative k-fold composition T^k of translations, rotations, or scalings.
- **Manual Worked Examples:** After all 6 iterations: cumulative rotation = 180 deg, cumulative uniform scale = 1.10^6 ~= 1.771561 (177.16%), cumulative translation = (1.20 in right, 1.20 in down).

#### `ART2-VF-047`: Line Midpoint-Handle Half-Distance Translation Rule

- **Citations:** `IST` p. 77 (manual `1-14`)
- **LaTeX:** `$\Delta \mathbf{p}_{\mathrm{line}} = \frac{1}{2}\,\Delta \mathbf{p}_{\mathrm{drag}}$`
- **Unicode:** `Δp_line = 0.5 · Δp_drag`
- **Plain ASCII:** `Delta p_line = 0.5 * Delta p_drag`
- **Rule:** Dragging the pointing-finger cursor from a selected line's middle handle translates the line by exactly half the pointer drag displacement.

#### `ART2-VF-048`: Line Tool 45-Degree Ctrl Constraint, Snap Angle Multiples, and Coarse/Fine Increments

- **Citations:** `IST` p. 80 (manual `1-17`), `URG` p. 86 (manual `2-41`)
- **LaTeX:** `$\text{Ctrl: }\theta = 45^\circ k;\qquad \text{Snap: }\theta = k\,\theta_{\mathrm{snap}};\qquad \Delta_{\mathrm{coarse}} = \pm 10^\circ,\ \Delta_{\mathrm{fine}} = \pm 1^\circ$`
- **Unicode:** `Ctrl: θ = 45°·k;  Snap Angle: θ = k·θ_snap;  numpad ± = ±10°, Shift+± = ±1°`
- **Plain ASCII:** `Ctrl: theta = 45*k deg; Snap: theta = k*theta_snap (default 0 deg); coarse=+-10 deg, fine=+-1 deg`
- **Rule:** Setting a nonzero Snap Angle constrains newly drawn lines to integer multiples of that angle (default 0 degrees). In the Line Options dialog, pressing numeric keypad + or - adjusts the angle in 10-degree increments, while holding Shift with + / - or while dragging the pop-up slider adjusts in 1-degree increments.
- **Manual Worked Examples:** Snap Angle = 30 degrees constrains lines to 30-degree multiples (0, 30, 60, 90, ... degrees).; Default Snap Angle = 0 degrees; pressing numeric keypad + three times increments by 3 * 10 = 30 degrees.; Snap Angle = 15 deg -> permitted line angles are 15 deg, 30 deg, 45 deg, 60 deg, etc.; Line Options dialog illustration shows Snap Angle: 90 deg.

#### `ART2-VF-049`: True Square (w = h), True Circle (a = b), Shift Center Symmetry, and Monitor Pixel Aspect Ratio

- **Citations:** `IST` p. 93 (manual `2-6`), `IST` p. 96 (manual `2-9`), `URG` p. 82 (manual `2-37`), `URG` p. 85 (manual `2-40`)
- **LaTeX:** `$\text{Ctrl: } w=h \text{ or } r_x=r_y;\qquad \text{Shift: centered at }(x_c, y_c);\qquad \text{non-square CRT pixels distort screen only}$`
- **Unicode:** `Ctrl: w = h (square) or r_x = r_y (circle);  Shift: center-anchored (x_c, y_c);  EGA/VGA pixel aspect ratio distorts display only`
- **Plain ASCII:** `Ctrl: w=h (square) or r_x=r_y (circle); Shift: center-anchored (x_c,y_c); screen aspect distortion does not affect print`
- **Rule:** Holding Ctrl while dragging with the Rectangle tool (or enabling Draw Squared in Rectangle Options) enforces equal width and height to construct a true square, while Snap to Grid snaps vertices to the nearest grid point.
- **Manual Worked Examples:** Dragging with Ctrl from (2", 2") to (6", 6") creates a 4" wide by 4" tall square (6 - 2 = 4 inch).; Midpoint of the [2", 6"] x [2", 6"] concentric polygons is (4", 4").; Diamond side s_3 = 2.10" has inradius r_in = 1.05"; on a g = 0.25" grid, largest inscribed snapped radius is r_snap = 1.00" (4 grid steps, leaving a small gap before the diamond edges, confirmed in diagram and text).

#### `ART2-VF-050`: Inscribed Diamond Construction (70% Uniform Scale + 45-Degree Rotation)

- **Citations:** `IST` p. 95 (manual `2-8`)
- **LaTeX:** `$s_3 = 0.70\,s_2,\quad \theta = 45^\circ \implies d_{\mathrm{bbox}} = s_3\sqrt{2} = 0.70\sqrt{2}\,s_2 \approx 0.9899\,s_2$`
- **Unicode:** `s₃ = 0.70·s₂, θ = 45°  =>  bbox = 0.70·√2·s₂ ≈ 0.9899·s₂  (3" -> 2.10" diamond, bbox ≈ 2.97" inside 3" square)`
- **Plain ASCII:** `s_3 = 0.70*s_2, rotate 45 deg => bbox = 0.70*sqrt(2)*s_2 ~= 0.9899*s_2 (inradius 1.05" encloses 1.00" snapped circle)`
- **Rule:** Scaling the inner square uniformly to 70% and rotating the copy by 45 degrees about Selection Center produces an inscribed diamond whose axis-aligned selection frame coincides with the second square's selection frame because 0.70 approximates 1/sqrt(2) (~0.7071).
- **Manual Worked Examples:** Starting from s_2 = 3.00": s_3 = 0.70 * 3.00" = 2.10"; rotating by 45 degrees gives diagonal = 2.10" * sqrt(2) ~= 2.97", closely matching the 3.00" selection frame of square 2.

#### `ART2-VF-051`: 90-Degree Quadrant Circular Arc Extraction and Arbitrary-Angle Orthogonal-Tangent Arc

- **Citations:** `IST` p. 189 (manual `5-22`)
- **LaTeX:** `$\text{Quadrant arc: } \Delta\theta = 90^\circ;\qquad \text{Arbitrary arc: } \mathbf{t}_k \perp \mathbf{r}_k\text{ at both radial endpoints}$`
- **Unicode:** `Quadrant arc = 90° (2 adjacent circle anchors);  Arbitrary arc = Quill tangents perpendicular to rotated radii`
- **Plain ASCII:** `90 deg quadrant arc from 2 adjacent Circle anchors; arbitrary-angle arc via rotated radii + perpendicular Quill tangents`
- **Rule:** Drawing a true circle from center (Circle tool + Shift + Ctrl) yields four symmetric 90-degree quadrant curves; selecting two adjacent quadrant anchor points with the Plane tool and invoking Duplicate copies an exact 90-degree circular arc. To construct a circular arc of any arbitrary angle, build the bounding radii using the Line and Rotate tools and set Quill tangent lines perpendicular to each radius at the arc endpoints.
- **Manual Worked Examples:** Draw true circle (Circle + Shift + Ctrl), select right and bottom quadrant points in Plane tool, Duplicate -> isolated 90-degree lower-right arc (p. 189 / 5-22).

#### `ART2-VF-052`: Equilateral Triangle Construction via 60-Degree Endpoint Rotations

- **Citations:** `IST` p. 190 (manual `5-23`)
- **LaTeX:** `$a = b = c = L,\quad \alpha=\beta=\gamma=60^\circ,\quad h = \frac{\sqrt{3}}{2}L \quad (L=4\,\text{in} \Rightarrow h = 2\sqrt{3} \approx 3.464\,\text{in})$`
- **Unicode:** `a = b = c = L, angles = 60°, altitude h = (√3/2)·L  (L = 4 in => h = 2√3 ≈ 3.464 in)`
- **Plain ASCII:** `a=b=c=L, angles=60 deg (60 CW at right end + 60 CCW at left end), altitude h=(sqrt(3)/2)*L = 2*sqrt(3) ~= 3.464 in`
- **Rule:** Defines an equilateral triangle as having all sides equal length L and every interior angle equal to 60 degrees. Constructed by drawing a horizontal base segment AB of length L (Line + Shift + Ctrl on 1-inch grid), placing the Thumbtack at right endpoint B with Rotation Angle = 60 degrees and Shift-rotating clockwise to copy side BC, then moving the Thumbtack to left endpoint A and Shift-rotating counter-clockwise 60 degrees to copy side AC so both copies meet at apex C. Joining the bottom-left and bottom-right corner points (which have no tangent lines) via Plane tool Join Points converts the three line elements into one closed fillable polygon.
- **Manual Worked Examples:** L = 4 inches on 1-inch grid (pp. 190-193 / 5-23 to 5-26): horizontal base spans 4 grid intervals; 60 deg CW about right end and 60 deg CCW about left end meet at horizontal midpoint and visual altitude ~3.46 grid intervals (matching 2*sqrt(3) = 3.464 in).

#### `ART2-VF-053`: Rounded and Long-Squared End-Cap Length Extension Rule

- **Citations:** `URG` p. 94 (manual `2-49`)
- **LaTeX:** `$L_{\mathrm{actual}} \approx L_{\mathrm{drawn}} + n_{\mathrm{ext}}\,\frac{w}{2}, \qquad n_{\mathrm{ext}} \in \{0, 1, 2\}$`
- **Unicode:** `L_actual ≈ L_drawn + n_ext · (w / 2),  n_ext ∈ {0, 1, 2}  (4" line, 0.2" wide, 1 rounded cap => 4.1")`
- **Plain ASCII:** `L_actual ~= L_drawn + n_ext * (w / 2), n_ext in {0, 1, 2} (worked: 4.0 + 1*(0.2/2) = 4.1 in)`
- **Rule:** Rounded end caps and long squared end caps extend past each drawn line endpoint by approximately half the current line width. Start and end caps are chosen independently from 4 cap styles (rounded, short/butt square, long/projecting square, arrowhead; p. 2-48), and corner joins offer 3 styles (miter, bevel, round).
- **Manual Worked Examples:** w = 0.2 in, L_drawn = 4 in, n_ext = 1 (single rounded end cap) -> L_actual = 4 + 1 * (0.2 / 2) = 4.1 in.

### 2.5 Page Layout, Margins, Scaling & Output Conversion (6)

#### `ART2-VF-012`: Trimmed Page Size from Paper Dimensions and Symmetric Mark Offsets

- **Citations:** `URG` p. 123 (manual `3-12`)
- **LaTeX:** `$W_{\mathrm{trim}} = W_{\mathrm{paper}} - 2\,O_h, \qquad H_{\mathrm{trim}} = H_{\mathrm{paper}} - 2\,O_v$`
- **Unicode:** `W_trim = W_paper - 2·O_h;  H_trim = H_paper - 2·O_v`
- **Plain ASCII:** `W_trim = W_paper - 2*O_h; H_trim = H_paper - 2*O_v`
- **Rule:** Offsets apply symmetrically to both opposing edges of the sheet, so trimmed width and height equal the paper dimensions minus twice the respective horizontal and vertical offsets. Zero offsets place trim marks at exact page boundaries for phototypesetters.
- **Manual Worked Examples:** 8.5 x 11 in paper with O_h = 1.0 in and O_v = 1.5 in yields W_trim = 8.5 - 2(1.0) = 6.5 in and H_trim = 11 - 2(1.5) = 8.0 in (labeled on accompanying diagram).

#### `ART2-VF-013`: PostScript .CNF MARGINS Device-Unit Scale Conversion (300 DPI)

- **Citations:** `GUG` p. 70 (manual `B-5`)
- **LaTeX:** `$u_{\mathrm{dev}} = 300 \cdot d_{\mathrm{in}}\quad (\text{PSMONO: }(75,75,75,75),\ \text{PSCOLOR: }(75,75,300,300))$`
- **Unicode:** `u_dev = 300 · d_in  (0.25" = 75 units; 1.00" = 300 units)`
- **Plain ASCII:** `u_dev = 300 * d_in; PSMONO=(75,75,75,75); PSCOLOR=(75,75,300,300)`
- **Rule:** Sets the printable-area clipping margins XL (left), XR (right), YT (top), and YB (bottom) in PostScript driver device units. Because the default XL and XR of 0.25 inch equal 75 device units, the conversion factor is 75 / 0.25 = 300 device units per inch (300 dpi). Accordingly, PSMONO.CNF uses 0.25" on all four sides (75, 75, 75, 75), while PSCOLOR.CNF uses 0.25" left/right and 1.00" top/bottom (75, 75, 300, 300).
- **Manual Worked Examples:** 0.25 in -> 300 * 0.25 = 75 device units (explicitly stated for XL and XR on p. B-5); 1.00 in -> 300 * 1.00 = 300 device units (PSCOLOR.CNF YT and YB)

#### `ART2-VF-014`: PostScript Aspect-Ratio-Preserving Uniform Output Scaling

- **Citations:** `URG` p. 126 (manual `3-15`)
- **LaTeX:** `$W_{\mathrm{out}} = \frac{s}{100} W_{\mathrm{file}},\quad H_{\mathrm{out}} = \frac{s}{100} H_{\mathrm{file}},\quad 10\% \le s \le 500\%$`
- **Unicode:** `W_out = (s/100)·W_file;  H_out = (s/100)·H_file;  10% ≤ s ≤ 500%`
- **Plain ASCII:** `W_out = (s/100)*W_file; H_out = (s/100)*H_file; 10 <= s <= 500 (%)`
- **Rule:** PostScript output percentage scaling accepts values from 10% to 500% (100% = original size) while preserving exact aspect ratio; output larger than selected paper size is cropped to paper bounds. Fit to Paper auto-scales to paper bounds; Slide enforces 35mm slide aspect ratio.
- **Manual Worked Examples:** 100% outputs the file at its original unscaled size; 10% is the minimum scale and 500% is the maximum scale.

#### `ART2-VF-015`: Output Utility Page Scale Modes and 4-to-a-Page Quarter-Page Scaling

- **Citations:** `GUG` p. 30 (manual `2-11 to 2-12`)
- **LaTeX:** `$\text{4-to-a-page: } A_{\mathrm{pic}} = \frac{1}{4} A_{\mathrm{page}}\ \left(s_{\mathrm{linear}} = \frac{1}{2}\text{ on } 2 \times 2\text{ grid}\right)$`
- **Unicode:** `4-to-a-page: A_pic = (1/4)·A_page (linear scale = 1/2 on 2×2 grid); Crop/Mosaic = 1:1`
- **Plain ASCII:** `4-to-a-page: A_pic = (1/4)*A_page (linear scale 1/2 on 2x2 grid); Crop/Mosaic = 1:1`
- **Rule:** Defines four output scaling transformations: Crop to page prints at actual size centered on one page and clips overflow; Mosaic prints at actual size tiled across multiple pages; Scale to page enlarges or reduces to fill one full page; 4 to a page prints four picture files on a single sheet, scaling each picture to occupy one-quarter (1/4) of the page in a 2x2 layout.
- **Manual Worked Examples:** 4 to a page icon on p. 2-11 (pdf p. 30) depicts a 2x2 array of 4 scaled pictures; prose on p. 2-12 (pdf p. 31) specifies one-quarter of the page per picture

#### `ART2-VF-016`: Output Custom Paper Size Bounds and Scroll-Control Step Arithmetic

- **Citations:** `GUG` p. 36 (manual `2-17`)
- **LaTeX:** `$2\,\text{in} \le W,H \le 25\,\text{in}\ \ (5\,\text{cm} \le W,H \le 63.5\,\text{cm});\quad \Delta_{\mathrm{bar}}=\pm 0.5,\ \Delta_{\mathrm{arrow}}=\pm 0.01$`
- **Unicode:** `2 in ≤ W,H ≤ 25 in (5 cm ≤ W,H ≤ 63.5 cm);  bar click ±0.5, arrow click ±0.01`
- **Plain ASCII:** `2 in <= W,H <= 25 in (5 cm <= W,H <= 63.5 cm); bar=+-0.5, arrow=+-0.01`
- **Rule:** Custom page width and height are clamped between 2 inches (5 cm) minimum and 25 inches (63.5 cm, exact 25*2.54) maximum. Clicking inside a scroll bar track steps the dimension by 0.5 inch or 0.5 cm; clicking a scroll arrow steps by 0.01 inch or 0.01 cm.
- **Manual Worked Examples:** Maximum check: 25 in * 2.54 cm/in = 63.5 cm (exact); minimum 2 in = 5.08 cm is specified as 5 cm
- **Audit / Discrepancy Note:** 25 in * 2.54 = 63.5 cm exact, while 2 in * 2.54 = 5.08 cm is rounded down to 5 cm in GUG p. 2-17.

#### `ART2-VF-062`: MAGICorp Work Order Turnaround Thresholds and +1 Day Media Offset

- **Citations:** `GUG` p. 55 (manual `3-11 to 3-13`)
- **LaTeX:** `$\text{Super Rush: } N < 25\text{ slides};\quad \text{Rush: } N < 50\text{ slides};\quad T_{\mathrm{print/trans}} = T_{\mathrm{slide}} + 1\,\text{day}$`
- **Unicode:** `Super Rush: N < 25 slides;  Rush: N < 50 slides;  Prints/Transparencies add +1 day`
- **Plain ASCII:** `Super Rush <25 slides; Rush <50 slides; Prints/Transparencies = T_slide + 1 day; Name <= 15 chars; Comments <= 3 lines`
- **Rule:** Defines slide-count and cutoff rules across four turnaround tiers (Super Rush <25 slides, Rush <50 slides, Normal same-day ship before noon, Economy next-day ship before noon), adds a +1 business day offset for photographic prints or transparencies relative to slides, and bounds Presentation name to 15 characters and Comments to 3 lines (default job file MAGICORP.JOB).
- **Manual Worked Examples:** Weekend/holiday orders are treated as received before 12:00 noon on the next business day (p. 3-12); Photo print or transparency order takes T_slides + 1 day (pp. 3-12 to 3-13)

### 2.6 Typography, Leading, Font Filters & Character Sets (5)

#### `ART2-VF-017`: Typographic Baseline-to-Baseline Line Spacing and Lead Formula

- **Citations:** `URG` p. 77 (manual `2-32`)
- **LaTeX:** `$\mathrm{lead} = L - s \qquad (\text{notation: } s \text{ on } L)$`
- **Unicode:** `lead = L - s  (notation: 's on L')`
- **Plain ASCII:** `lead = L - s (notation: 's on L')`
- **Rule:** Line spacing is expressed as 's on L', denoting s-point type with L points measured from baseline to baseline; the inter-line lead equals L minus s.
- **Manual Worked Examples:** '10 on 12': 10-point type with 12 points between baselines gives 12 - 10 = 2 points of lead.

#### `ART2-VF-018`: Piecewise Auto Line Spacing Formula (Solid, Auto, and Custom Rules)

- **Citations:** `URG` p. 78 (manual `2-33`)
- **LaTeX:** `$L_{\mathrm{Auto}}(s) = \begin{cases} s + 1, & 2 \le s \le 7 \\ s + 2, & 8 \le s \le 11 \\ \mathrm{round}(1.2\,s), & s \in \{12,14,18,24,36,48,72\} \\ 1.2\,s, & s > 72 \end{cases}, \quad L_{\mathrm{Solid}} = s$`
- **Unicode:** `L_Auto(s) = s+1 (2..7 pt), s+2 (8..11 pt), round(1.2·s) (12..72 presets), 1.2·s (>72 pt); Solid: L = s`
- **Plain ASCII:** `L_Auto(s) = s+1 (2..7), s+2 (8..11), round(1.2*s) ({12:14,14:17,18:22,24:29,36:43,48:58,72:86}), 1.2*s (>72); Solid L=s`
- **Rule:** Solid sets baseline spacing equal to type size (0 lead). Auto uses a piecewise rule: +1 pt for 2-7 pt, +2 pt for 8-11 pt, an explicit lookup table for preset sizes 12 through 72 pt (every entry matches round(1.2*s)), and 20% above type size (1.2*s) for sizes above 72 pt. Custom allows any baseline spacing including L < s for overlapping lines.
- **Manual Worked Examples:** Solid: 12 on 12 (0 points of lead).; Auto 2-7 pt: 5 on 6 (5 + 1 = 6).; Auto 8-11 pt: 9 on 11 (9 + 2 = 11).; Auto preset table: 12->14, 14->17, 18->22, 24->29, 36->43, 48->58, 72->86.

#### `ART2-VF-019`: Text Along a Path Fitting Modes, Tangent Rotation, and Canonical Circle Path

- **Citations:** `IST` p. 121 (manual `3-8`), `URG` p. 190 (manual `8-15`)
- **LaTeX:** `$\text{Change Size: } s' = s \cdot \frac{L_{\mathrm{path}}}{L_{\mathrm{text}}};\quad \text{Change Spacing: adjust inter-glyph kerning at fixed } s$`
- **Unicode:** `Change Size: s' = s · (L_path / L_text);  Change Spacing: adjust spacing at fixed s;  Circle starts at 12 o'clock CW`
- **Plain ASCII:** `Change Size: s' = s * (L_path / L_text); Change Spacing: adjust spacing at fixed s; None: truncate if L_text > L_path`
- **Rule:** Text Along a Path provides three fitting rules: None (unmodified), Change Spacing to Fit (adds or removes inter-character space while keeping point size fixed), and Change Size to Fit (scales point size to span path length). Rotate Text around Path (default ON) rotates each character to match the local path curve or angle; when OFF, characters follow the path positionally while staying upright.
- **Manual Worked Examples:** 72 pt 'TEXT ALONG A PATH' fitted with Change Size to Fit, Show Path ON, Rotate Text around Path ON (pp. 121-122 / 3-8 to 3-9).; Diagram on p. 191 (8-16) illustrates 4-point Circle starting at top-center (12 o'clock) clockwise ('Circle Around the Sun') and horizontal/vertical flip moving text inside the perimeter ('Circle Inside the Sun').

#### `ART2-VF-020`: Font Weight 3-Bit Bitmask Encoding (TP12AF4, FGF2AF4, BLDAF4, HP .CNF)

- **Citations:** `GUG` p. 15 (manual `1-6`), `GUG` p. 17 (manual `1-8`)
- **LaTeX:** `$w = 1 \cdot b_{\mathrm{bold}} + 4 \cdot b_{\mathrm{italic}} \in \{0:\text{Roman},\, 1:\text{Bold},\, 4:\text{Italic},\, 5:\text{Bold Italic}\}$`
- **Unicode:** `w = 1·b_bold + 4·b_italic ∈ {0: Roman, 1: Bold, 4: Italic, 5: Bold Italic}`
- **Plain ASCII:** `w = 1*b_bold + 4*b_italic in {0: Roman, 1: Bold, 4: Italic, 5: Bold Italic} (default 0)`
- **Rule:** The /W=x switch assigns a 2-flag bitmask weight attribute: 0 = Roman (default), 1 = Bold (bit 0), 4 = Italic (bit 2), and 5 = Bold Italic (1 + 4). Matches the GEM/HP FONTSPEC ATTR attribute encoding.
- **Manual Worked Examples:** TP12AF4 BDB_____ BDNIBOLD /I=36 /W=1 (converts Bodoni Bold .PFB to BDNIBOLD.AF4 with Font ID 36 and Bold weight 1); FGF2AF4 BDB0024 BDNIBOLD /I=36 /W=1 (converts BDB0024.PFA for Bodoni Bold to BDNIBOLD.AF4 with Font ID 36 and Bold weight 1)

#### `ART2-VF-021`: Descending Fallback Font ID Recurrence for Unlisted Typefaces

- **Citations:** `GUG` p. 18 (manual `1-9`)
- **LaTeX:** `$\mathrm{ID}_0 = 255, \qquad \mathrm{ID}_k = \mathrm{ID}_{k-1} - 1 = 255 - k \quad (255, 254, 253, \dots)$`
- **Unicode:** `ID₀ = 255;  ID_k = 255 - k  (sequence: 255, 254, 253, ...)`
- **Plain ASCII:** `ID_0 = 255; ID_k = 255 - k (255, 254, 253, ...)`
- **Rule:** Both TP12AF4 and FGF2AF4 default to Font ID 255, which causes Artline to reject duplicate IDs when multiple fonts are converted without /I. When no official Appendix C Font ID exists, assign each subsequent font an ID one less than the previous font (255, 254, 253, ...).
- **Manual Worked Examples:** First uncataloged font: ID_0 = 255; second: ID_1 = 254; third: ID_2 = 253

### 2.7 Image Autotracing & Raster Quantization (2)

#### `ART2-VF-054`: Autotrace Right-Hand Foreground Contour Winding Rule (CW Exterior / CCW Interior)

- **Citations:** `IST` p. 199 (manual `6-6`), `URG` p. 234 (manual `11-9`)
- **LaTeX:** `$\text{Foreground right of trace tangent} \implies \text{Exterior} = \mathrm{CW},\quad \text{Interior hole} = \mathrm{CCW}$`
- **Unicode:** `Foreground always to right of trace tangent => Exterior boundary = CW, Interior hole = CCW`
- **Plain ASCII:** `Foreground to right of trace tangent => Exterior boundary = CW; Interior hole = CCW`
- **Rule:** Autotrace enforces deterministic contour winding orientation: tracing the outside boundary of an image region advances clockwise, whereas tracing an interior boundary inside an image advances counter-clockwise.
- **Manual Worked Examples:** Tracing exterior of eagle silhouette and outer rounded border moves clockwise; tracing inner oval between legs (p. 201) and inside edge of border (p. 203) moves counter-clockwise (pp. 199, 201, 203 / 6-6, 6-8, 6-10).; Illustrated on p. 234 (11-9): outer contour arrow moves clockwise around the dark ring; inner hole arrow moves counterclockwise around the white interior.

#### `ART2-VF-055`: Grayscale Autotrace Contrast Binary Threshold Monotonicity

- **Citations:** `URG` p. 240 (manual `11-15`)
- **LaTeX:** `$\text{Contrast}_1 < \text{Contrast}_2 \implies \mathrm{Area}_{\mathrm{traced}}(\text{Contrast}_1) \ge \mathrm{Area}_{\mathrm{traced}}(\text{Contrast}_2)$`
- **Unicode:** `Lower Contrast => lighter grays included as black (larger traced area); higher Contrast => darker grays only`
- **Plain ASCII:** `Lower Contrast -> lighter threshold (larger traced contour); higher Contrast -> darker grays only`
- **Rule:** Autotracing converts grayscale images to a binary black/white boundary using Contrast as the luminance cutoff threshold. Lowering the Contrast setting shifts the threshold toward lighter grays so lighter gray values are treated as black and traced; raising Contrast restricts black classification to darker grays.
- **Manual Worked Examples:** Radial shaded sphere illustration (p. 240 / 11-15): lower Contrast traces a larger contour capturing lighter outer gray bands; higher Contrast traces a smaller contour confined to the darker core.

### 2.8 System Memory, UI Controls, Hardware I/O & Limits (6)

#### `ART2-VF-056`: Scrollbar Slider Proportional Viewport Ratio

- **Citations:** `URG` p. 28 (manual `1-7`)
- **LaTeX:** `$\frac{L_{\mathrm{slider}}}{L_{\mathrm{bar}}} = \frac{V_{\mathrm{visible}}}{D_{\mathrm{surface}}}$`
- **Unicode:** `L_slider / L_bar = V_visible / D_surface  (100% visible => full bar; 50% visible => half bar)`
- **Plain ASCII:** `L_slider / L_bar = V_visible / D_surface`
- **Rule:** The fraction of the scroll bar filled by the slider equals the fraction of the drawing surface currently visible along that axis.
- **Manual Worked Examples:** Slider fills 100% of scroll bar -> 100% of drawing surface visible in that direction (ratio = 1).; Slider fills 50% of scroll bar -> 50% of drawing surface visible in that direction (ratio = 1/2).

#### `ART2-VF-057`: Magnifier Inverse Selector-Box Magnification and Center vs Corner-Anchored Zoom Frame

- **Citations:** `IST` p. 82 (manual `1-19`), `URG` p. 62 (manual `2-17`)
- **LaTeX:** `$M \propto \frac{1}{\max(W_{\mathrm{box}}, H_{\mathrm{box}})};\quad \text{Std: } [x_0 \pm |\Delta x|] \times [y_0 \pm |\Delta y|];\quad \text{Shift: } [x_0, x_1] \times [y_0, y_1]$`
- **Unicode:** `M decreases as box size increases; Std drag centered on (x₀,y₀); Shift drag anchors upper-left at (x₀,y₀)`
- **Plain ASCII:** `M strictly decreases as box size increases; Std: [x0-|dx|, x0+|dx|] x [y0-|dy|, y0+|dy|]; Shift: corner-anchored`
- **Rule:** The Magnifier lens defines a selector box expanding outward from the initial click point as center; a larger selector box yields a lower magnification level, and a smaller box yields a higher magnification level.

#### `ART2-VF-058`: Coincident Selection Frame XOR Parity Cancellation Rule

- **Citations:** `URG` p. 48 (manual `2-3`)
- **LaTeX:** `$\mathrm{Visible}(N) = \mathbf{1}\!\left[N \bmod 2 = 1\right]$`
- **Unicode:** `Visible(N) = True iff N mod 2 == 1  (2 coincident frames cancel to invisible via XOR)`
- **Plain ASCII:** `Visible(N) = (N mod 2 == 1) (even count of coincident frames XOR-cancels to invisible)`
- **Rule:** When N selected elements have exactly coincident selection frames, XOR drawing causes their frames to visually cancel for every even N and remain visible for every odd N, without affecting actual selection state.
- **Manual Worked Examples:** A circle inscribed inside a square (N = 2 coincident frames): both frames visually cancel out even though both elements remain selected.

#### `ART2-VF-059`: Numerical Direct-Entry Interval Clamping and Coarse/Fine Stepping

- **Citations:** `URG` p. 37 (manual `1-16`)
- **LaTeX:** `$v_{\mathrm{eff}} = \min\!\big(v_{\max},\, \max(v_{\min},\, v_{\mathrm{in}})\big), \qquad \Delta_{\mathrm{fine}} < \Delta_{\mathrm{coarse}}$`
- **Unicode:** `v_eff = min(v_max, max(v_min, v_in));  Shift+± applies Δ_fine < Δ_coarse;  PgUp/PgDn jumps to bounds`
- **Plain ASCII:** `v_eff = min(v_max, max(v_min, v_in)); delta_fine < delta_coarse`
- **Rule:** Out-of-range numeric entries trigger an alert and clamp to the field's allowed minimum or maximum. Plus/minus keys step by a range-dependent coarse amount, Shift+plus/minus steps by a smaller fine amount, and PgUp/PgDn jump to v_max/v_min (clearing the field if already at that bound).

#### `ART2-VF-060`: Container Tool Row-Major Execution Order and Copy-Count Formula

- **Citations:** `URG` p. 292 (manual `13-21`)
- **LaTeX:** `$N_{\mathrm{total}} = 1 + N_{\mathrm{cmd}} \qquad (\text{executed left-to-right, row-by-row})$`
- **Unicode:** `N_total = 1 + N_cmd  (e.g., 1 original + 11 Rotate-with-Copy commands => 12 elements)`
- **Plain ASCII:** `N_total = 1 + N_cmd (left-to-right, row-by-row; example: 1 + 11 = 12 elements)`
- **Rule:** Commands inside a Container Tool execute sequentially from left to right, row by row (p. 279 / 13-8). When repeating a Make-Copy transformation command inside a container, achieving N_total elements (including the original) requires N_total - 1 copies of the command tool (p. 292 / 13-21).
- **Manual Worked Examples:** Manual example (p. 292 / 13-21): to produce a dozen (12) rotated elements, place 11 copies of a Rotate command tool in the container (1 original + 11 copies = 12).

#### `ART2-VF-061`: Virtual Expanded Memory Disk Paging Fallback and CONFIG.SYS BUFFERS-RAM Trade-off

- **Citations:** `URG` p. 298 (manual `B-3`)
- **LaTeX:** `$\text{EMS} = 0 \lor \text{EMS}_{\mathrm{free}} < \text{need} \implies \text{Disk paging in } \texttt{ARTLINE.APP}\text{ dir};\quad \downarrow\text{BUFFERS} \implies \uparrow\text{RAM}_{\mathrm{free}}$`
- **Unicode:** `Insufficient EMS => temporary disk paging file in ARTLINE.APP dir; reducing BUFFERS increases free conventional RAM`
- **Plain ASCII:** `No/low EMS => disk paging file in ARTLINE.APP dir (CHKDSK /F clears lost clusters); lower BUFFERS => more free RAM`
- **Rule:** When EMS is unavailable (below the 512 Kb usable threshold) or exhausted during operation, Artline opens a temporary disk paging file in the directory containing ARTLINE.APP to serve as virtual expanded memory (crashes may leave lost clusters recoverable via CHKDSK [d:] /F). If free conventional RAM falls short of 510/540 Kb, reducing the BUFFERS count in CONFIG.SYS reclaims conventional RAM.
- **Manual Worked Examples:** Recovery command (p. 298 / B-3): CHKDSK [d:] /F.; Memory telemetry dialog (p. 298 / B-3): ARTLINE -> Artline Info reports whether EMS is active and how much EMS is in use.

---

## 3. Tier C: Quantitative Specifications, Bitmasks, Tables, and Limits

### 3.1 Halftone Screening & Color Separation (2)

#### `ART2-QS-001`: PostScript Halftone Screen Options, Defaults, and 4-Color Angle Override

- **Citations:** `URG` p. 128 (manual `3-17`), `URG` p. 258 (manual `12-15`)
- **LaTeX:** `$\text{Func} \in \{\text{Default, Round Dot, Line}\},\ \theta_0 = 0^\circ,\ \text{lpi}_0 = 60\text{ (Fill)} / 96\text{ (Output dialog)}$`
- **Unicode:** `Screen Function ∈ {Default, Round Dot, Line}; Fill default 60 lpi / 0°; 4-Color Separation auto-overrides angles`
- **Plain ASCII:** `Screen Function in {Default, Round Dot, Line}; Fill default 60 lpi / 0 deg (Output dialog shows 96 lpi / 0 deg); 4-Color overrides angles`
- **Rule:** Screen Options exposes screen dot shape (Default, Round Dot, Line), halftone line frequency in lpi, and screen angle in degrees. During 4-Color CMYK separation (pp. 127, 129), automatic anti-moire screen angles override the user Screen Angle.
- **Manual Worked Examples:** PostScript Screen Options dialog example displays Resolution = 96 lpi and Screen Angle = 0.; Dialog defaults (p. 258 / 12-15): Standard, Default, 0 deg, 60 lpi.; Visual comparison figure (p. 259 / 12-16): 30 lpi line screen vs 30 lpi round dot screen.

#### `ART2-QS-002`: PANTONE Device Color File Screen Angles and Screen Frequency Presets

- **Citations:** `URG` p. 265 (manual `12-22`)
- **LaTeX:** `$\text{CMYK-150: } 150\,\text{lpi}\,(105^\circ, 75^\circ, 90^\circ, 45^\circ);\quad \text{NEC/OCE/QMS: } 50\,\text{lpi}\,(42^\circ, 85^\circ, 36^\circ, 24^\circ)$`
- **Unicode:** `CMYK-150.COL: 150 lpi, C=105° M=75° Y=90° K=45°;  NEC/OCE/QMS: 50 lpi, C=42° M=85° Y=36° K=24°`
- **Plain ASCII:** `CMYK-150.COL: 150 lpi, C=105 M=75 Y=90 K=45 deg; NEC-CMYK/OCE-CMYK/QMS-10/QMS-30: 50 lpi, C=42 M=85 Y=36 K=24 deg`
- **Rule:** Official table of PANTONE .COL calibration files prescribing device-specific CMYK halftone screen angles and rulings to suppress moire patterns. Phototypesetter four-color separations use CMYK-150.COL (150 lpi; C=105, M=75, Y=90, K=45 deg). Four desktop thermal-transfer color PostScript printers (NEC Colormate, Oce Graphics G5232, QMS ColorScript 100 Model 10, QMS ColorScript 100 Model 20/30) use 50 lpi with C=42, M=85, Y=36, K=24 deg. Additional device profiles without tabulated angles/LPI: OCECOLOR.COL, TEK-CQS.COL, TEK-PX.COL, PNTMITSU.COL, PNTSONY.COL.
- **Manual Worked Examples:** CMYK-150.COL separates C (105 deg), M (75 deg), and K (45 deg) by exact 30 deg increments with Y (90 deg) centered 15 deg between C and M.; Desktop 300 dpi color PostScript printers (NEC-CMYK, OCE-CMYK, QMS-10, QMS-30) use 50 lpi (consistent with 36 gray levels per channel at 300 dpi from p. 260) and non-standard screen angles (42, 85, 36, 24 deg).

### 3.2 Color Models, Fountains & Palettes (5)

#### `ART2-QS-003`: 8-Color CMY / RGB / HSB Reference Comparison Table (with Artline Rounding)

- **Citations:** `URG` p. 251 (manual `12-8`)
- **LaTeX:** `$\text{HSB Hues: Red }0/100,\ \text{Yellow }16.7,\ \text{Green }33.3,\ \text{Cyan }50,\ \text{Blue }66.6,\ \text{Magenta }83.2$`
- **Unicode:** `8 canonical colors across CMY, RGB, and HSB (noting printed Blue H=66.6%, Magenta H=83.2%)`
- **Plain ASCII:** `White CMY(0,0,0) RGB(100,100,100) HSB(x,0,100); Red 0/100; Yellow 16.7; Green 33.3; Cyan 50; Blue 66.6; Magenta 83.2`
- **Rule:** Official 8-row calibration table mapping white, black, red, yellow, green, cyan, blue, and magenta across CMY, RGB, and HSB percentage coordinates (where 'x' denotes a channel with no effect). Preserves Artline's exact printed Hue values: 0/100, 16.7, 33.3, 50, 66.6, and 83.2.
- **Manual Worked Examples:** Note Artline's exact quantization in the printed table: blue H = 66.6 (not 66.7) and magenta H = 83.2 (not 83.3), reflecting internal integer fixed-point conversion.
- **Audit / Discrepancy Note:** Blue prints H=66.6 (exact 200/3 = 66.667, err -0.067) and Magenta prints H=83.2 (exact 500/6 = 83.333, err -0.133).

#### `ART2-QS-004`: Color File Minimum Cardinality, 0.1% Channel Precision, and Spot-Color Exact Equality

- **Citations:** `URG` p. 119 (manual `3-8`), `URG` p. 252 (manual `12-9`)
- **LaTeX:** `$|\text{.COL}| \ge 2\ (\text{black, white}),\quad \Delta c = 0.1\%,\quad C_1 \ne C_2 \Rightarrow \text{separate spot plate}$`
- **Unicode:** `Min .COL cardinality = 2 (black, white); precision = 0.1%; 66.6% vs 66.7% red splits spot-color plates`
- **Plain ASCII:** `min .COL = 2 colors; channel precision = 0.1%; exact color equality required for shared spot plate (66.6% != 66.7%)`
- **Rule:** Spot color export partitions drawing elements by exact color equivalence without tolerance merging; any fractional channel difference creates a distinct separation file.
- **Manual Worked Examples:** A 66.6% red color is exported separately from a 66.7% red color even when all other channels match.; Add Color dialog (p. 252 / 12-9) shows % Red = 100.0, % Green = 100.0, % Blue = 100.0.; Minimum color file spec (p. 246 / 12-3): 2 colors (black and white).

#### `ART2-QS-005`: Camera RGB Percentage Reference Table (0..100%) and Film Lightness Scale (-3..+3)

- **Citations:** `GUG` p. 39 (manual `2-20 to 2-21`), `GUG` p. 41 (manual `2-22`)
- **LaTeX:** `$(R,G,B) \in [0,100]\%^3;\qquad L_{\mathrm{film}} \in \{-3,-2,-1,0,+1,+2,+3\}$`
- **Unicode:** `Camera RGB ∈ [0%, 100%]³ (Red 100/0/0, Blue 0/0/100, Black 0/0/0, White 100/100/100); Film Lightness ∈ {-3..+3}`
- **Plain ASCII:** `Camera RGB in [0%,100%]^3; Film Lightness in {-3,-2,-1,0,+1,+2,+3} (0 = average)`
- **Rule:** The Camera Preferences: Film dialog controls film exposure across 7 discrete integer steps from -3 to +3, with 0 representing average exposure for most film types.
- **Manual Worked Examples:** Dialog p. 2-20 shows Polaroid 669/691 selected with Lightness = 0; Red 100%, Green 0%, Blue 0% -> Pure Red; Red 0%, Green 0%, Blue 100% -> Pure Blue; Red 0%, Green 0%, Blue 0% -> Black

#### `ART2-QS-006`: MAGICorp Global Background RGB Range Contradiction (UI 0..255 vs Prose 0..999)

- **Citations:** `GUG` p. 52 (manual `3-9 to 3-11`)
- **LaTeX:** `$\text{Dialog UI: } \mathrm{RGB} \in [0, 255];\qquad \text{Prose p. 3-10: } \mathrm{RGB} \in [0, 999];\qquad \text{Showstopper: 4-char }\texttt{\_\_-\_\_}$`
- **Unicode:** `GUG p. 3-9 UI screenshot labels RGB Values (0 - 255) while p. 3-10 prose specifies 0 to 999`
- **Plain ASCII:** `UI screenshot p. 3-9: RGB Values (0 - 255) vs Prose p. 3-10: 0 to 999; Showstopper code __-__ ('C' prefix tintable)`
- **Rule:** Defines RGB input ranges for MAGICorp Solid/Color One and Color Two backgrounds plus 4-character Showstopper background codes (codes beginning with 'C' support color tinting). Notable manual discrepancy: the Global Background dialog screenshot on p. 3-9 explicitly labels 'RGB Values (0 - 255)', whereas the accompanying text on p. 3-10 states 'Type a number from 0 to 999'.
- **Manual Worked Examples:** Dialog p. 3-9 (pdf p. 52): 'Solid or Color One RGB Values (0 - 255)' and 'Color Two RGB Values (0 - 255)', 3-character input underlines; Prose p. 3-10 (pdf p. 53): 'Type a number from 0 to 999 for Color One and/or Color Two'; Prose p. 3-11 (pdf p. 54): 4-character Showstopper code; prefix 'C' enables Tint box
- **Audit / Discrepancy Note:** Confirmed visually at high res on GUG pp. 52-53 (3-9..3-10): 8-bit 0..255 UI label conflicts with 0..999 prose (GEM VDI per-mille range).

#### `ART2-QS-007`: Signed Color Palette Tint/Shade Step Nomenclature and Default Custom Fountain

- **Citations:** `IST` p. 104 (manual `2-17`), `IST` p. 105 (manual `2-18`)
- **LaTeX:** `$\text{Light }-k,\ \text{Dark }+k;\qquad \text{Default Add Fill: }\texttt{Fill \# 10},\ \theta=270^\circ,\ \{\text{Even, Log}\},\ \{\text{Linear, Radial}\}$`
- **Unicode:** `Palette signed offsets Light -k / Dark +k; Default Add Fill # 10, Angle = 270°`
- **Plain ASCII:** `Palette signed tint/shade: Light -k, Dark +k; Default Add Fill: Fill # 10, Angle=270 deg, Even/Log, Linear/Radial`
- **Rule:** Artline's standard fill color palette indexes tints and shades relative to a base hue using signed integer offsets: negative indices denote lighter tints (Light -1, Light -3) and positive indices denote darker shades (Dark +1).
- **Manual Worked Examples:** Circle: Cyan Light -1; Diamond: Yellow Light -1; Smaller square: Cyan Dark +1; Larger square: Magenta (or Magenta Light -3 on monochrome monitor)

### 3.3 Cubic Bezier Curves, Blending & Boolean Topology (1)

#### `ART2-QS-008`: Hard 255-Point Per-Element Ceiling (Single, Merged, and Autotraced Elements)

- **Citations:** `URG` p. 65 (manual `2-20`), `URG` p. 180 (manual `8-5`), `URG` p. 242 (manual `11-17`)
- **LaTeX:** `$N_{\mathrm{points}}(\text{element}) = N_{\mathrm{anchor}} + N_{\mathrm{direction}} \le 255 = 2^8 - 1$`
- **Unicode:** `N_points(element) = N_anchor + N_direction ≤ 255 (= 2⁸ - 1) across drawn, merged, and traced elements`
- **Plain ASCII:** `N_points(element) = N_anchor + N_direction <= 255 (2^8 - 1)`
- **Rule:** Each vector element is capped at 255 total points, counting both anchor points and Bezier direction (control) points. Anchor points fall into 3 types: Tangent points (curve-to-curve, 2 direction points), Junction points (curve-to-line, 1 direction point), and Corner points (line-to-line, 0 direction points).
- **Manual Worked Examples:** Manual advises splitting complex illustrations into smaller elements during hand tracing (p. 242 / 11-17) or switching to Trace Segments / lower Precision during autotracing (p. 235 / 11-10).

### 3.4 Coordinate Geometry, Affine Transforms & Constructions (3)

#### `ART2-QS-009`: Line Width Menu Presets (Metric Millimeter Truncation Law), Phototypesetter Min, and VGA Threshold

- **Citations:** `IST` p. 101 (manual `2-14`), `IST` p. 102 (manual `2-15`), `IST` p. 119 (manual `3-6`), `URG` p. 92 (manual `2-47`), `URG` p. 94 (manual `2-49`)
- **LaTeX:** `$w_{\mathrm{in}} = \frac{\lfloor 1000 \cdot d_{\mathrm{mm}} / 25.4 \rfloor}{1000};\quad w_{\mathrm{default}}=0.003'',\ w_{\mathrm{photo,min}}=0.019'',\ w_{\mathrm{VGA,FullView}}=0.07''$`
- **Unicode:** `w_in = floor(1000·d_mm / 25.4) / 1000;  IST = {0.1..1.4 mm}, URG = {0.1..5.0 mm};  patterned > 1 px renders solid on screen`
- **Plain ASCII:** `w_in = floor(1000*d_mm/25.4)/1000; IST {0.003..0.055} (0.1..1.4mm); URG {0.003..0.196} (0.1..5.0mm); photo min 0.019"; VGA min 0.07"; patterned >1px solid`
- **Rule:** The Line Width pop-up menu offers No Outline plus 8 preset inch widths from 0.003 to 0.055 inch, stepping uniformly by +0.008 inch from 0.007 to 0.055 inch, plus an Attributes option for arbitrary custom widths.
- **Manual Worked Examples:** Arithmetic progression from 2nd preset onward: 0.007 + 0.008*(k-1) for k = 1..7 yields 0.007, 0.015, 0.023, 0.031, 0.039, 0.047, 0.055 inch.; Setting Width = 0.07 inch in Line Attributes makes the grouped square/diamond/circle outlines visibly thick in Full View on VGA.; Path stroke width set to 0.078 inch on p. 119 (3-6); rotated ellipse stroke width set to 0.078 inch on p. 137 (3-24).
- **Audit / Discrepancy Note:** IST p. 2-14 lists {0.003, 0.007, 0.015, 0.023, 0.031, 0.039, 0.047, 0.055}" while URG p. 2-47 lists {0.003, 0.009, 0.019, 0.039, 0.078, 0.118, 0.157, 0.196}". Both sets match exact 3-decimal floor truncation of metric mm presets ({0.1,0.2,0.4,0.6,0.8,1.0,1.2,1.4} mm vs {0.1,0.25,0.5,1.0,2.0,3.0,4.0,5.0} mm).

#### `ART2-QS-010`: Grid Spacing Defaults, Major Crossing Interval, Ruler Ticks, and Corner Radius

- **Citations:** `IST` p. 91 (manual `2-4`), `IST` p. 125 (manual `3-12`), `URG` p. 83 (manual `2-38`)
- **LaTeX:** `$g_x=g_y=0.25''\text{ (4/in major dots)},\ \text{ruler ticks }1/8'';\quad r_{\mathrm{corner}}=0.00'' \Rightarrow 90^\circ;\quad \text{Rect} = 5\text{ pts}$`
- **Unicode:** `Grid 0.25" (major dots every 1" = 4 intervals), ruler 1/8" ticks; Corner Radius 0.00" => 90°; closed rect = 5 pts`
- **Plain ASCII:** `Grid 0.25" (4 intervals/in), ruler 1/8" minor ticks; Corner Radius default 0.00" (90 deg); closed rectangle = 5 points`
- **Rule:** Configuring Set Grid to 0.25 inch vertical and 0.25 inch horizontal displays grid dots at 0.25-inch intervals whose vertical and horizontal rows cross at 1-inch intervals; workspace rulers display 1-inch major increments along the top and left borders.
- **Manual Worked Examples:** Set Grid Vertical = 0.25 inch, Horizontal = 0.25 inch -> 4 dot intervals per 1-inch major crossing.; Rectangle in Element Settings: Vertical = 4.89 in, Horizontal = 0.27 in, Width = 5.00 in, Height = 0.50 in, 'This element has 5 points.'; Rectangle Options dialog displays Corner Radius: 0.00 inch.

#### `ART2-QS-011`: Alignment Reference Modes (3 Anchors x 3x3 Matrix) and Max Group Nesting Depth (10 Levels)

- **Citations:** `URG` p. 155 (manual `6-6`), `URG` p. 159 (manual `6-10`)
- **LaTeX:** `$N_{\mathrm{align}} = 3 \text{ anchors} \times (3 \times 3\text{ two-axis} + 6\text{ single-axis});\qquad \text{max\_group\_depth} = 10$`
- **Unicode:** `Align: 3 anchors × (9 two-axis + 6 single-axis = 15 non-empty modes);  Max nested Group depth = 10 levels`
- **Plain ASCII:** `Align: 3 reference anchors x 15 non-empty H/V combinations; Max nested Group depth = 10 levels (n Group <-> n Ungroup)`
- **Rule:** Groups can be nested inside parent groups up to a hard maximum of 10 nesting levels. Unwinding n nested Group operations requires exactly n Ungroup operations. Assigning a fountain gradient before grouping maps the full gradient per element, whereas assigning it after grouping spans the full gradient across the group's union bounding box.
- **Manual Worked Examples:** 5 nested Group commands require 5 Ungroup commands to completely break apart all elements.; 3x3 visual diagram matrix on p. 159 (6-10) illustrates all 9 two-axis combinations (Top/Middle/Bottom x Left/Center/Right) relative to Selection Frame Center.

### 3.5 Page Layout, Margins, Scaling & Output Conversion (6)

#### `ART2-QS-012`: Standard Paper Size Preset Dimensions Table, Measurement Units, and 35mm Slide Aspect Ratio

- **Citations:** `GUG` p. 35 (manual `2-16`), `IST` p. 89 (manual `2-2`), `IST` p. 110 (manual `2-23`), `URG` p. 121 (manual `3-10`)
- **LaTeX:** `$\text{Letter }8.50\times11.00,\ \text{Legal }8.50\times14.00,\ \text{A4 }8.27\times11.69,\ \text{B5 }7.17\times9.84,\ \text{Ledger }11\times17,\ \text{Broad }18\times24\,\text{in}$`
- **Unicode:** `9 Artline presets (incl. 35mm Slide aspect ratio, 5 units); Output presets Letter/Legal/Half/Ledger/Broad/Wide/A4/B5`
- **Plain ASCII:** `Paper presets (in): Letter 8.50x11.00, Legal 8.50x14.00, Half 8.50x5.50, Ledger 11x17, Broad 18x24, Wide 14x11, A4 8.27x11.69, B5 7.17x9.84; Slide=35mm aspect`
- **Rule:** Lists the 8 built-in printer paper presets plus Custom in the Printer Preferences: Paper Size dialog, switchable between Inches and Centimeters units.
- **Manual Worked Examples:** A4: 8.27 x 11.69 in (210 x 297 mm converted to inches); B5: 7.17 x 9.84 in (182 x 250 mm JIS B5 converted to inches); Page Layout dialog shows Letter as 11.00 x 8.50 inch with Portrait orientation and 0.00 inch offsets.; Custom Page Size dialog example shows Width = 6.75 inch, Height = 9.25 inch.

#### `ART2-QS-013`: PostScript Output Copy Limit (1..99), Port Channels, and EPSF TIFF Preview Overhead (5..25 Kb)

- **Citations:** `IST` p. 111 (manual `2-24`), `URG` p. 124 (manual `3-13`), `URG` p. 125 (manual `3-14`)
- **LaTeX:** `$1 \le N_{\mathrm{copies}} \le 99;\quad \text{LPT1..3, COM1..3};\quad 5\,\text{Kb} \le \Delta_{\mathrm{EPSF,TIFF}} \le 25\,\text{Kb}$`
- **Unicode:** `PostScript copies 1..99, LPT1-3 / COM1-3, .C00/EPSF; TIFF preview adds 5..25 Kb; Scaling Fit to Paper or 100%`
- **Plain ASCII:** `1 <= N_copies <= 99; LPT1..3, COM1..3; EPSF TIFF preview overhead 5..25 Kb; Letter 11.00x8.50`
- **Rule:** The PostScript Output dialog specifies Letter Portrait dimensions as 11.00 x 8.50 inches, scaling either as Fit to Paper or an explicit percentage (default 100%), copy count (default 1), and color separation mode (default None).
- **Manual Worked Examples:** PostScript Output dialog: LPT 1, 1 copy, Letter Portrait (11.00 x 8.50 inch), Fit to Paper selected alongside 100% numeric option, Separation None.; Dialog displays Letter 11.00 x 8.50 inch, Portrait, Copies = 1, scaling 100 %.

#### `ART2-QS-014`: Multiple .GEM Export & Slide Layer-Pair Naming Sequence (<=5-Char Stem + 000..999)

- **Citations:** `URG` p. 120 (manual `3-9`), `URG` p. 216 (manual `10-11`)
- **LaTeX:** `$\mathrm{len}(\text{base}) \le 5,\quad \text{suffix} \in \{000,\dots,999\}\ (\max 1000\text{ files});\quad \text{Slide} = (\text{bg}, \text{fg})$`
- **Unicode:** `Multiple .GEM / Slide export: ≤5-char base + 000..999 (max 1000 files, 8-char DOS stem); many-to-one (bg, fg) slides`
- **Plain ASCII:** `len(base) <= 5 + 000..999 (max 1000 files, 8-char DOS stem); Slide = (background_layer, foreground_layer)`
- **Rule:** Exporting multiple .GEM files caps the user base name at 5 characters and appends a 3-digit zero-padded index starting at 000 to stay within the 8-character DOS filename limit.
- **Manual Worked Examples:** Base name SLIDE produces SLIDE000.GEM, SLIDE001.GEM, SLIDE002.GEM (also referenced on p. 216 / 10-11).; Base filename SLIDE generates SLIDE000.GEM, SLIDE001.GEM, SLIDE002.GEM (p. 216 / 10-11).

#### `ART2-QS-015`: HiJaak Vector vs Raster Conversion Closure Matrix and 42 Application Flavors

- **Citations:** `RN3` p. 20 (manual `3-2`), `SUP2` p. 28 (manual `4-2`)
- **LaTeX:** `$5\text{ vector in} \to \{4\text{ vec}, 2\text{ PS}, 3\text{ ras}\};\quad 3\text{ raster in} \to 3\text{ ras only};\quad 42\text{ flavors (5 GEM, 4 WMF, 11 CGM, 22 TIFF)}$`
- **Unicode:** `5 vector inputs -> 9 outputs; 3 raster inputs -> 3 raster outputs only; 42 flavors (5+4+11+22)`
- **Plain ASCII:** `Vector {GEM,CGM,PIC,WMF,DXF} -> 4 vec + 2 PS + 3 ras; Raster {IMG,PCX,TIFF} -> 3 ras only; 42 flavors (5+4+11+22)`
- **Rule:** Defines vector format as mathematical descriptions of lines and curves (including PostScript PDL) and raster (bit image / bit-mapped) format as patterns of dots. Conversion closure is asymmetric: 5 vector source formats convert to 4 vector, 2 PostScript, or 3 raster destination formats, whereas 3 raster source formats convert only to 3 raster destination formats (no raster-to-vector tracing; DXF is input-only; EPS/viewable EPS are output-only).

#### `ART2-QS-016`: HiJaak Output Geometric Transform Fields, Advanced GEM Controls, and EPS Boolean Matrix

- **Citations:** `RN3` p. 33 (manual `3-15`), `RN3` p. 34 (manual `3-16`), `RN3` p. 39 (manual `3-21`), `SUP2` p. 41 (manual `4-15`), `SUP2` p. 42 (manual `4-16`), `SUP2` p. 47 (manual `4-21`)
- **LaTeX:** `$(\text{Height, Width, Aspect, Rot})\ [8\text{ chars each}];\quad \text{Curve Quality}\in\{\text{Ultra, Fine*, Med}\};\quad \text{ForceRaster}=\text{NO}$`
- **Unicode:** `HiJaak 4 geometric 8-char fields (H, W, Aspect, Rot); 3 Color modes, 3 Curve tiers; EPS (Ext, Viewable, FormFeed) truth table`
- **Plain ASCII:** `4 geometric 8-char fields (Height, Width, Aspect Ratio, Rotation); 3 Color modes; 3 Curve Quality tiers; EPS ForceRaster=NO + (Ext, Viewable, FormFeed) matrix`
- **Rule:** In both GEM OUTPUT OPTIONS (p. 3-15) and EPS DESTINATION OPTIONS (p. 3-20), HiJaak exposes four numeric geometric output parameters: Height, Width, Aspect Ratio, and Rotation (each shown as an 8-character dotted field; step 4 on p. 3-10 explicitly highlights height, width, and aspect ratio). Specific numeric defaults/bounds are deferred to the on-disk HiJaak Help system.
- **Manual Worked Examples:** Illustrator .EPS: Ext=*.EPS, Viewable=ON; Illustrator .AI: Ext=*.AI (alias for EPS), Viewable=OFF; Direct PostScript Printer via DOS Copy: FormFeed=ON, Viewable=OFF

#### `ART2-QS-017`: MAGICorp Media Dimensions, Carousel Capacities, Customer Field Lengths, and Modem Specs

- **Citations:** `GUG` p. 48 (manual `3-5 to 3-6`), `GUG` p. 50 (manual `3-7 to 3-8`), `GUG` p. 57 (manual `3-14 to 3-15`)
- **LaTeX:** `$\text{35mm: }80/140\text{ Carousel, }8\text{ frames/ft};\ \text{Photo }8.5\times11.75'',\ \text{Transp }8.5\times10'';\ \text{Baud}\in\{1200,2400\}$`
- **Unicode:** `35mm 80/140 carousels (Wess 80 only, unmounted 8 fr/ft); Photo 8.5×11.75", Laser 8.5×11", Transp 8.5×10"; 5-digit site, 30-char fields; 1200/2400 Baud`
- **Plain ASCII:** `35mm 80/140 Carousel, 8 frames/ft; Photo 8.5x11.75"; Laser 8.5x11"; Transp 8.5x10"; 5-digit site, 30-char fields; 1200/2400 Baud COM1/COM2`
- **Rule:** Specifies exact fixed and maximum character limits for MAGICorp Customer Information fields: 5-digit site code and 30 character spaces each for Name, Department, Company, and Shipping Address.
- **Manual Worked Examples:** P.O. boxes are disallowed in the 30-character shipping address field (p. 3-6); 16 unmounted 35mm slides produce a 2-foot continuous film strip at 8 frames/ft; Dialog p. 3-14 (pdf p. 57) shows Auto, Tone, 2400 Baud, COM1, Drive A

### 3.6 Typography, Leading, Font Filters & Character Sets (4)

#### `ART2-QS-018`: Text Tool Point Size Presets, Custom Bounds (2..500 pt), and Text Window Capacity

- **Citations:** `IST` p. 120 (manual `3-7`), `URG` p. 77 (manual `2-32`), `URG` p. 79 (manual `2-34`)
- **LaTeX:** `$s_{\mathrm{preset}} \in \{12,14,18,24,36,48,72\}\,\text{pt},\quad 2 \le s_{\mathrm{custom}} \le 500\,\text{pt};\quad N_{\mathrm{lines}}=4,\ \text{PgUp/Dn}=\pm 4$`
- **Unicode:** `Presets {12,14,18,24,36,48,72} pt; Custom integer 2..500 pt; Text Entry Window = 4 lines (±4 stride)`
- **Plain ASCII:** `s_preset in {12,14,18,24,36,48,72} pt; 2 <= s_custom <= 500 pt; Text Entry Window = 4 lines (PgUp/PgDn +-4)`
- **Rule:** Text elements specify glyph height (point size S) and baseline-to-baseline leading (L) in typographic points, together with alignment (e.g., Left) and an Auto Kerning toggle.
- **Manual Worked Examples:** Scholar Normal at 72 pts on 72 (p. 120 / 3-7).; Advantage Bold at 140 pts on 140 (p. 123 / 3-10 and p. 141 / 3-28).; Custom Size dialog illustration shows New Size: 17 pts.

#### `ART2-QS-019`: Font Filter CLI Schemas (BLDAF4, TP12AF4, FGF2AF4), FWARE.JOB Parsing, and PC-Native Constraint

- **Citations:** `GUG` p. 13 (manual `1-4`), `GUG` p. 14 (manual `1-5`), `GUG` p. 16 (manual `1-7`), `RN3` p. 16 (manual `2-4`), `RN3` p. 17 (manual `2-5`), `RN3` p. 53 (manual `B-7`), `SUP2` p. 24 (manual `3-4`), `SUP2` p. 25 (manual `3-5`), `SUP2` p. 61 (manual `B-7`)
- **LaTeX:** `$\texttt{vp=/F=<Face>/N=<ID>/W=<N|B|I|T>} \mapsto \{0,1,4,5\};\quad \text{default ID}=255;\quad \text{Fontware}\in\{1.2,2.0\}$`
- **Unicode:** `FWARE.JOB N/B/I/T -> BLDAF4 /W=0/1/4/5; TP12AF4/FGF2AF4 default ID=255; FGF2AF4 accepts PC-native only`
- **Plain ASCII:** `BLDAF4 /N=id /W={0,1,4,5} from FWARE.JOB {N,B,I,T}; TP12AF4/FGF2AF4 [/I=x] [/W=w] [/A=OFF] default ID=255; FGF2AF4 PC-native only`
- **Rule:** Non-Digital Research Bitstream Fontware records font metadata in FWARE.JOB lines of the form vp=/F=<FaceName>/N=<FontID>/W=<Code>. BLDAF4 requires translating the alphabetic FWARE.JOB weight code into a numeric weight code: Roman N=0, Bold B=1, Italic I=4, Bold Italic T=5 (bit 0 = Bold, bit 2 = Italic, bit 1 unused).
- **Manual Worked Examples:** vp=/F=ITC Galliard/N=32/W=N -> Font ID N=32 (ITC Galliard), Weight W=N (Roman) -> BLDAF4 weight code 0; BLDAF4 CUPQ GALLIARD /N=32 /W=0 -> compiles CUPQ.PFA to GALLIARD.AF4 with Font ID 32 (ITC Galliard) and weight 0 (Roman); BLDAF4 CUPQ GALLIARD (converts CUPQ.PFA for ITC Galliard to GALLIARD.AF4); Command Line dialog example on p. 1-3 (pdf p. 12): \OUTLINES\DFGQ \ARTLINE\FONTS\WINDSOR

#### `ART2-QS-020`: GEM 4.0 .CNF Grammar, HP Soft Font Directives, and PostScript Font Directives (35 Resident Fonts)

- **Citations:** `GUG` p. 66 (manual `B-1 to B-2`), `GUG` p. 68 (manual `B-3 to B-4`), `GUG` p. 71 (manual `B-5 to B-7`)
- **LaTeX:** `$\texttt{PDddd9.fff}\to\texttt{ddd.CNF};\ \texttt{FONTSPEC(FILE ID SIZE ATTR MAP)},\ \texttt{FONT(NAME ID ATTR MAP RESFLAG)},\ \texttt{PFI(0|1)}$`
- **Unicode:** `PDddd9.fff -> ddd.CNF; HP ATTR ∈ {0,1,4,5}, MAP ∈ {0,1}; PS 35 resident fonts, ATTR ∈ {M,B,I,BI}, MAP ∈ {TEXT,PI}, PFI ∈ {0,1}`
- **Plain ASCII:** `PDddd9.fff -> ddd.CNF; HP DOWNPATH/PERMFONT/FONTSPEC(ID,SIZE,ATTR in {0,1,4,5},MAP in {0,1}); PS PFI(0|1)/PSFONTS/FONT(ATTR in {M,B,I,BI}, 35 resident)`
- **Rule:** Defines GEM 4.0 ASCII printer driver configuration files (.CNF) for HP soft-font printers, HP PaintJet XL, and PostScript printers. The 3-character driver ID ddd in PDddd9.fff determines the config filename ddd.CNF (fff is the font extension such as ELQ or B30). Entries follow KEYWORD (PARM1,PARM2,...) separated by commas, and p. B-2 forbids placing any extra spaces inside the .CNF file.
- **Manual Worked Examples:** Monochrome PostScript config: PSMONO.CNF (p. B-2, B-5); Color PostScript config: PSCOLOR.CNF (p. B-5); FONTSPEC FILENAME requires no extension because the driver resolves .SFP and .SFL automatically (p. B-4); font(Galliard-Bold,32,B,TEXT,DOWN:GLB.PFB) (explicitly given on p. B-6, matching Galliard ID 32 in Appendix C)
- **Audit / Discrepancy Note:** GUG p. 71 (B-6) misprints letter 'O' for digit '0' in PFI (O) example.

#### `ART2-QS-021`: Complete Artline/GEM/Ventura Font ID Catalog (86 Typefaces), Resident PS 11-Family Table, and Character Set (32..255)

- **Citations:** `GUG` p. 63 (manual `A-1 to A-3`), `GUG` p. 74 (manual `C-1 to C-3`), `URG` p. 294 (manual `A-1`)
- **LaTeX:** `$\text{Font IDs: }86\text{ typefaces in }[1..131];\quad \text{Resident PS: }11\text{ families};\quad \text{Chars: }32\dots 255\ (\texttt{Alt+dec})$`
- **Unicode:** `86 Font IDs across 6 blocks (1..10, 14..15, 20..49, 50..86, 100..106, 128..131); 11 PS->Artline families; Char codes 32..255`
- **Plain ASCII:** `86 Font IDs across 6 blocks (1..131); 11 Resident PS->Artline families (URG A-1); Char Set 32..255 Intl/Symbol/Wombats (GUG A-1..A-3)`
- **Rule:** Maps 224 decimal code points (32..255, entered via Alt+decimal on the numeric keypad) across three Artline fonts: International (ASCII 32..126 plus extended Latin/typographic glyphs 128..218; 127 and 219..255 blank), Symbol (Greek/ASCII 33..126 plus mathematical, set-theoretic, logic, arrow, and extensible bracket/summation/integral glyphs 161..239 and 241..254), and Wombats (dingbats 33..126, heavy delimiters 129..142, card suits/florals/four sets of circled numerals 1..10 across 172..211, and arrows 212..254 excluding 240).
- **Manual Worked Examples:** Alt-188 -> paragraph symbol (pilcrow) in International (explicitly given on p. A-1, pdf p. 62); Symbol math anchors: 34=forall, 36=exists, 163=<=, 165=infinity, 177=+-, 179=>=, 180=times, 181=propto, 182=partial, 185=!=, 186=equiv, 187=approx, 199=cap, 200=cup, 204=subset, 205=subseteq, 206=in, 207=notin, 209=nabla, 213=prod, 214=sqrt, 229=sum; Wombats circled numerals 1..10: 172..181 (white serif), 182..191 (black serif), 192..201 (white sans), 202..211 (black sans); Bodoni (Medium/Bold) -> ID 36 (used in TP12AF4 p. 1-6 and FGF2AF4 p. 1-8)

### 3.7 Image Autotracing & Raster Quantization (2)

#### `ART2-QS-022`: Tracing Image Format/Depth Limits and Image Options Scaling Range (1%..999%)

- **Citations:** `IST` p. 196 (manual `6-3`), `URG` p. 137 (manual `4-2`), `URG` p. 230 (manual `11-5`)
- **LaTeX:** `$\max\text{ loaded images}=1\ (\texttt{IMG/PCX/TIF});\ \text{color}\le 16;\ \text{gray}\in\{16,256\};\ s\in[1\%,999\%]\ (s_0=100\%)$`
- **Unicode:** `Max 1 tracing image (IMG/PCX/TIF); color ≤ 16 colors; grayscale 16 or 256 levels; scaling 1%..999% (default 100%)`
- **Plain ASCII:** `Max 1 loaded image (IMG/PCX/TIF); color <= 16; grayscale 16 or 256 (uncompressed TIFF); scaling 1..999% (default 100%), offsets (0,0)`
- **Rule:** Artline loads IMG, PCX, and TIF raster images as non-embedded trace templates. Image Options scales the underlay uniformly or non-uniformly by a percentage Size and shifts it by Horizontal and Vertical inch offsets from the top-left workspace borders. Scaling and Offset values must be identical on every reload to preserve trace registration.
- **Manual Worked Examples:** EAGLE.IMG configured with Uniform Scaling = 200%, Horizontal Offset = 0.50 inch, Vertical Offset = 0.50 inch (pp. 195-197 / 6-2 to 6-4).; Dialog defaults (p. 229 / 11-4): Uniform Horizontal = 100 %, Offsets Horizontal = 0.00 inch, Vertical = 0.00 inch, Image = black, Background = white, Pattern = solid.; Non-Uniform dialog (p. 230 / 11-5): independent Horizontal and Vertical percentage fields.

#### `ART2-QS-023`: Autotrace Parameters (Gap Size 0..3 px, Timing ms, Precision 0..100%) and 4^k Grayscale Quantization

- **Citations:** `IST` p. 198 (manual `6-5`), `URG` p. 233 (manual `11-8`), `URG` p. 240 (manual `11-15`)
- **LaTeX:** `$\text{Gap}\in\{0,1,2,3\}\,\text{px};\ \text{Timing}\ge 0\,\text{ms};\ \text{Prec}\in[0,100]\%\ (50\%^*);\ \text{Gray Levels}\in\{4^k: k=0..3\}=\{1,4,16,64\}$`
- **Unicode:** `Gap Size ∈ {0,1,2,3} px; Timing ≥ 0 ms (0* ms); Precision ∈ [0%,100%] (50%*); Gray Levels ∈ {1,4,16,64} (= 4^k); Contrast default 50`
- **Plain ASCII:** `Gap Size in {0,1,2,3} px; Timing >= 0 ms (0*); Precision in [0,100]% (50%*); Gray Levels in {1,4,16,64} (=4^k); Contrast=50`
- **Rule:** Tracing Options configures Image Type (Line Art for solid black-and-white vs Grayscale for multiple gray levels), four discrete Gap Size presets starting at 0 pixels (following every pixel without skipping irregularities), Timing delay in milliseconds between traced curve segments, and Precision percentage controlling curve-fitting fidelity. Increasing Precision adds more curves and anchor points, and overly high Precision causes autotrace to exceed its internal anchor-point limit before completing the contour.
- **Manual Worked Examples:** Eagle silhouette: Line Art, Gap Size = 0 pixels, Timing = 0 ms, Precision = 30% (pp. 198-199 / 6-5 to 6-6).; Straight rounded border: Timing = 500 ms (for manual spacebar pause and Tab/Backspace point stepping), Precision = 0% (p. 201 / 6-8).; Tracing Options defaults (p. 232 / 11-7): Image Type = Line Art, Gap Size = 0 px (leftmost of 4 icons), Timing = 0 ms, Precision = 50.; Preview Curve retrace examples (pp. 237-238 / 11-12 to 11-13): 50%, 80%, 40%, and boundary limits 0% and 100%.

### 3.8 System Memory, UI Controls, Hardware I/O & Limits (5)

#### `ART2-QS-024`: System Memory (RAM/EMS), Disk Space, CPU/DOS, CONFIG.SYS, and Everex EMM.SYS /O Requirements

- **Citations:** `IST` p. 11 (manual `1-2`), `IST` p. 39 (manual `3-6`), `RN3` p. 51 (manual `B-5`), `SUP2` p. 59 (manual `B-5`), `URG` p. 296 (manual `B-1`)
- **LaTeX:** `$\text{RAM}_{\text{IST}}\ge 430\,\text{Kb}\ \text{vs}\ \text{RAM}_{\text{URG}}\ge 510/540\,\text{Kb};\ \text{EMS}\ge 512\,\text{Kb};\ \text{FILES}=20,\ \text{BUFFERS}=20$`
- **Unicode:** `IST: ≥430 Kb RAM, ≥3.5 Mb HD, DOS 3.1+/DR DOS 3.41+, spool 1..4 Mb; URG: ≥510 Kb (EMS≥512 Kb) or ≥540 Kb; Everex EMM.SYS /O (letter O)`
- **Plain ASCII:** `RAM: IST >=430 Kb vs URG >=510 Kb (with EMS>=512 Kb) or >=540 Kb (no EMS); Disk >=3.5 Mb (IST) / >=512 Kb (URG) / 1..4 Mb spool; FILES=20 BUFFERS=20; EMM.SYS /O; ARTLINE.INI >=1 char`
- **Rule:** Documents two Everex expanded memory board workarounds (pp. B-4 to B-5): (1) to overcome ARTLINE.INI creation failure, pre-create a dummy \ARTLINE\ARTLINE.INI containing at least 1 character so Artline triggers 'Wrong version of ARTLINE.INI', reinitializes fonts, and writes a valid file; (2) to fix expanded memory tool malfunctions, append the /O switch (explicitly uppercase ASCII letter O, not zero 0) to the Everex EMM.SYS DEVICE line in CONFIG.SYS.
- **Manual Worked Examples:** DEVICE=C:\DRIVERS\EMM.SYS /O; Enabling >= 512 Kb EMS lowers the conventional RAM floor by 30 Kb (from 540 Kb down to 510 Kb).; Extended memory conversion example (p. 297 / B-2): DEVICE=C:\DRDOS\EMM386.SYS under DR DOS 5.0.
- **Audit / Discrepancy Note:** IST p. 1-2 states >=430 Kb free conventional RAM whereas URG p. B-1 requires >=510 Kb (with >=512 Kb EMS) or >=540 Kb (without EMS).

#### `ART2-QS-025`: Supplement #2 Disk Space Breakdown, Sample Clip Art Vendor Sizes, and SYF2GEM Path Discrepancy

- **Citations:** `IST` p. 30 (manual `2-13`), `SUP2` p. 9 (manual `1-1`), `SUP2` p. 11 (manual `1-3`), `SUP2` p. 13 (manual `1-5`)
- **LaTeX:** `$S_{\text{SUP2}} > 1\,\text{Mb}\ (\text{SYF2GEM}>26\,\text{Kb},\ \text{HiJaak}\approx 880\,\text{Kb});\quad \sum S_{\text{clipart}} = 4,675\,\text{Kb}\ (4,699\,\text{Kb binary})$`
- **Unicode:** `SUP2 > 1 Mb total (SYF2GEM > 26 Kb + HiJaak ~880 Kb = ~906 Kb); 8 Clip Art vendors sum to 4,675 Kb (4,699 Kb at 1 Mb = 1024 Kb)`
- **Plain ASCII:** `SUP2 >1 Mb (SYF2GEM >26 Kb, HiJaak ~880 Kb, sum ~906 Kb); 8 clip-art vendors (200..1000 Kb, sum 4675 Kb dec / 4699 Kb bin); SYF2GEM path mismatch C:\ARTLINE\ vs \ARTLINE\CONVERT`
- **Rule:** Installing all Artline Supplement #2 components requires slightly more than 1 Mb of free hard disk space, with default Artline application directory C:\ARTLINE.
- **Manual Worked Examples:** Partial sum of listed optional utilities: 26 Kb + 880 Kb = 906 Kb (< 1024 Kb = 1 Mb); 3G Graphics: 800 Kb; Acebo: 200 Kb; ArtRight: 400 Kb
- **Audit / Discrepancy Note:** SUP2 Setup p. 1-3 defaults SYF2GEM to C:\ARTLINE\, contradicting SUP2 p. 2-2 and RN3 p. 1-2 (\ARTLINE\CONVERT).

#### `ART2-QS-026`: Tools Manager Capacity (63 Tools), 1-Pixel Arrow Nudge, 32x28 Icon Editor Grid, and Custom Toolboxes

- **Citations:** `URG` p. 277 (manual `13-6`), `URG` p. 284 (manual `13-13`), `URG` p. 307 (manual `C-8`)
- **LaTeX:** `$N_{\mathrm{tools}} \le 63 = 2^6 - 1;\quad \text{Icon Grid} = 32 \times 28\text{ 1-bit px} = 896\text{ bits} = 112\text{ B}\ (4\text{ B/row})$`
- **Unicode:** `Max 63 tools/toolbox (2⁶ - 1); arrow nudge = 1 px; Icon Editor = 32×28 1-bit px (896 bits = 112 bytes); 5 shipped .TLS toolboxes`
- **Plain ASCII:** `max_tools = 63 (2^6-1); arrow nudge = 1 px; Icon Editor = 32x28 1-bit px (896 bits = 112 B, 4 B/row); TRACE.TLS = {0,25,50,75,100}%`
- **Rule:** A single Artline toolbox (.TLS file) can hold a maximum of 63 tools (p. 277 / 13-6). In Tools Manager arrangement mode, pressing a numeric keypad arrow key nudges the selected tool by exactly 1 pixel per keypress (p. 275 / 13-4).
- **Manual Worked Examples:** Explicit NOTE on p. 277 (13-6): maximum number of tools in a toolbox is sixty-three (63).; 300-dpi grid line verification of p. 284 (13-13): 33 evenly spaced vertical grid lines (spacing ~18 px at 300 dpi) => 32 columns; 29 evenly spaced horizontal grid lines (y=41..539 in dialog crop, spacing ~18 px) => 28 rows; 32 * 28 / 8 = 112 bytes per 1-bit icon.; 1_COLUMN.TLS (p. 301 / C-2): 13 tools in 1 column.; 4_COLUMN.TLS (p. 302 / C-3): 20 tools in 4 columns x 5 rows.

#### `ART2-QS-027`: UI Controls, Selector Handle Range (2..8 px), Preset Views, Direct-Entry 62-Char Domain, and History Limits

- **Citations:** `IST` p. 83 (manual `1-20`), `IST` p. 143 (manual `3-30`), `RN3` p. 52 (manual `B-6`), `SUP2` p. 60 (manual `B-6`), `URG` p. 38 (manual `1-17`), `URG` p. 42 (manual `1-21`), `URG` p. 56 (manual `2-11`), `URG` p. 59 (manual `2-14`), `URG` p. 165 (manual `7-2`), `URG` p. 197 (manual `9-2`), `URG` p. 207 (manual `10-2`)
- **LaTeX:** `$2 \le h_{\mathrm{handle}} \le 8\,\text{px}\ (4^*);\ |\Sigma_{\mathrm{direct}}|=62\ (\text{A-Z,a-z,0-9});\ \text{Undo}=1,\ \text{Paste}=1,\ \text{Backup}=1,\ \text{Layers}=\infty_{\mathrm{RAM}}$`
- **Unicode:** `Handle 2..8 px (4* px); Normal View ≈ 1/4 letter; Slider 10% steps; Direct-entry 62 ASCII chars (erratum); Undo/Paste/Backup = 1; Layers RAM-bounded`
- **Plain ASCII:** `Handle 2..8 px (4*); Normal View ~= 1/4 Letter; Slider 10% step; Item Selector 9 files; Direct Entry 62 ASCII chars; Undo=1 (11 ops), Paste=1, Backup=1, Layers unbounded`
- **Rule:** Documentation update to page 1-15 of the Artline User Reference Guide specifying that direct entry fields in Artline dialogs accept strictly ASCII alphanumeric characters A-Z, a-z, and 0-9 (62 valid characters; non-alphanumeric characters excluded).
- **Manual Worked Examples:** Selector Options dialog with Outlines selected and Handle Size = 4 pixels (p. 143 / 3-30).; Typical slider steps: 10%, 20%, 30%, ...; entering 18% requires direct keyboard entry.; Illustration shows slider field reading 85.0.; Minimum handle size: 2 pixels; dialog default shown: 4 pixels; maximum handle size: 8 pixels.

#### `ART2-QS-028`: Output Utility & Setup Hardware I/O, Copies, Page Range (001..999), and Timing Bounds

- **Citations:** `GUG` p. 22 (manual `2-3`), `GUG` p. 25 (manual `2-6`), `GUG` p. 29 (manual `2-10`), `GUG` p. 34 (manual `2-14 to 2-15`), `GUG` p. 37 (manual `2-17 to 2-19`), `IST` p. 27 (manual `2-10`), `IST` p. 28 (manual `2-11`)
- **LaTeX:** `$\text{LPT1..5, COM1..5};\ \text{Label}\le 12;\ \text{.LIS}\le 8;\ \text{Copies }1..99\ (2\text{ min reset});\ \text{Pages }001..999;\ \text{Pause }0..99\,\text{s}$`
- **Unicode:** `Ports LPT1-5 / COM1-5 + Device Controller; Label ≤ 12 chars; .LIS stem ≤ 8; Copies 1..99 (2-min idle reset); Pages 001..999; Screen Pause 0..99 s`
- **Plain ASCII:** `LPT1..5, COM1..5; Icon label <= 12 chars; .LIS <= 8 chars; Copies 1..99 (2-min reset); Pages 001..999; Pause 0..99 s; Tray #1; PRINTSPL.&&&`
- **Rule:** The Output Copies control accepts integer copy counts from 1 up to 99 (displayed zero-padded as 01 on p. 2-2). Two minutes after processing the last document, Output automatically resets Copies back to 1.
- **Manual Worked Examples:** Output screen on p. 2-2 (pdf p. 21) shows default Copies: 01; GROUP1.LIS, GROUP2.LIS (shown in Item Selector dialog on p. 2-6); Default dialog state on p. 2-10: Print pages 001 through 999; Screen Preferences dialog on p. 2-14 (pdf p. 33) shows Time to pause: 03 seconds

---

## 4. Key Reference Tables Extracted Visually

### 4.1 Color Model Comparison Table (`URG` p. 251 / manual `12-8`)

| Color | C | M | Y | R | G | B | H (%) | S (%) | B (%) | Exact H (deg/3.6) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| White | 0 | 0 | 0 | 100 | 100 | 100 | x | 0 | 100 | - |
| Black | 100 | 100 | 100 | 0 | 0 | 0 | x | x | 0 | - |
| Red | 0 | 100 | 100 | 100 | 0 | 0 | 0 / 100 | 100 | 100 | 0.000 |
| Yellow | 0 | 0 | 100 | 100 | 100 | 0 | 16.7 | 100 | 100 | 16.667 |
| Green | 100 | 0 | 100 | 0 | 100 | 0 | 33.3 | 100 | 100 | 33.333 |
| Cyan | 100 | 0 | 0 | 0 | 100 | 100 | 50 | 100 | 100 | 50.000 |
| Blue | 100 | 100 | 0 | 0 | 0 | 100 | **66.6** | 100 | 100 | 66.667 |
| Magenta | 0 | 100 | 0 | 100 | 0 | 100 | **83.2** | 100 | 100 | 83.333 |

### 4.2 Metric-to-Inch Floor-Truncated Line Width Presets (`IST` p. 2-14 vs `URG` p. 2-47)

| Menu Slot | `IST` Printed (in) | Exact Metric `d_mm` | `floor(1000*d/25.4)/1000` | `URG` Printed (in) | Exact Metric `d_mm` | `floor(1000*d/25.4)/1000` |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `0.003` | 0.10 mm | `0.003` | `0.003` | 0.10 mm | `0.003` |
| 2 | `0.007` | 0.20 mm | `0.007` | `0.009` | 0.25 mm | `0.009` |
| 3 | `0.015` | 0.40 mm | `0.015` | `0.019` | 0.50 mm | `0.019` |
| 4 | `0.023` | 0.60 mm | `0.023` | `0.039` | 1.00 mm | `0.039` |
| 5 | `0.031` | 0.80 mm | `0.031` | `0.078` | 2.00 mm | `0.078` |
| 6 | `0.039` | 1.00 mm | `0.039` | `0.118` | 3.00 mm | `0.118` |
| 7 | `0.047` | 1.20 mm | `0.047` | `0.157` | 4.00 mm | `0.157` |
| 8 | `0.055` | 1.40 mm | `0.055` | `0.196` | 5.00 mm | `0.196` |

### 4.3 `RN3` vs `SUP2` Structural Delta Matrix

- `SUP2` (`5161-2375-002`, 64 pages) prepends **Chapter 1: Installation** (PDF pp. 9-13, manual pp. 1-1 to 1-5, plus blank p. 14), shifting all shared chapters by `+1` (`RN3` Ch. 1-3 = `SUP2` Ch. 2-4) and shifting PDF page indices from `SYF2GEM` onward by exactly `+8`.
- **SUP2-only quantitative specs (3):** Total free disk space `> 1 Mb` (`1-1`), Setup default paths + enhanced `TP12AF4` notice (`1-2..1-3`), and per-component disk breakdown (`SYF2GEM > 26 Kb`, `HiJaak ~880 Kb` on `1-5`).
- **Shared identical specs (11):** `BLDAF4` Font ID / 3-bit weight bitmask, HiJaak format matrix (42 flavors), geometric transform fields, advanced GEM options, EPS compatibility truth table, `RGB.COL` degenerate fountain & percentage naming, Everex `EMM.SYS /O` & dummy `ARTLINE.INI`, Direct Entry 62-character alphanumeric erratum, and `FGF2AF4` PC-native constraint. Appendices A and B are identical except running footers.

---

## 5. Verified Historical Discrepancies, Rounding Quirks, and Errata

| ID | Formula / Spec | Verified Finding in 1990-1991 Manuals |
| :--- | :--- | :--- |
| `ART2-EQ-001` | Halftone Screen Frequency from Device Resolution and Gray Levels | Embedded Bitsavers OCR mangled this displayed equation on both URG p. 3-18 and p. 12-17 into 'lPl- - -Vgrays'; recovered and verified visually at high resolution. |
| `ART2-EQ-002` | Reproducible Halftone Gray Levels (Inverse-Square Law) | Artline prints grays = (dpi / lpi)^2 without the PostScript +1 term for all-white/all-black cell states (yielding 36 and 9 grays at 300 dpi / 50 and 100 lpi rather than 37 and 10). Doubling lpi cuts grays to 1/4. |
| `ART2-VF-002` | CMYK-to-CMY Clamped Additive Conversion | URG Index p. 309 misprints this entry as 'converting to CMYK, 12-8'; p. 12-8 converts CMYK to CMY. |
| `ART2-VF-004` | HSB Periodic Hue Scale, Keypad Step, and Brightness/Saturation Overrides | Primary hues on URG p. 12-8 print yellow=16.7%, green=33.3%, cyan=50%, blue=66.6% (vs exact 66.667%), and magenta=83.2% (vs exact 83.333%, delta = -0.133%). |
| `ART2-VF-016` | Output Custom Paper Size Bounds and Scroll-Control Step Arithmetic | 25 in * 2.54 = 63.5 cm exact, while 2 in * 2.54 = 5.08 cm is rounded down to 5 cm in GUG p. 2-17. |
| `ART2-QS-003` | 8-Color CMY / RGB / HSB Reference Comparison Table (with Artline Rounding) | Blue prints H=66.6 (exact 200/3 = 66.667, err -0.067) and Magenta prints H=83.2 (exact 500/6 = 83.333, err -0.133). |
| `ART2-QS-006` | MAGICorp Global Background RGB Range Contradiction (UI 0..255 vs Prose 0..999) | Confirmed visually at high res on GUG pp. 52-53 (3-9..3-10): 8-bit 0..255 UI label conflicts with 0..999 prose (GEM VDI per-mille range). |
| `ART2-QS-009` | Line Width Menu Presets (Metric Millimeter Truncation Law), Phototypesetter Min, and VGA Threshold | IST p. 2-14 lists {0.003, 0.007, 0.015, 0.023, 0.031, 0.039, 0.047, 0.055}" while URG p. 2-47 lists {0.003, 0.009, 0.019, 0.039, 0.078, 0.118, 0.157, 0.196}". Both sets match exact 3-decimal floor truncation of metric mm presets ({0.1,0.2,0.4,0.6,0.8,1.0,1.2,1.4} mm vs {0.1,0.25,0.5,1.0,2.0,3.0,4.0,5.0} mm). |
| `ART2-QS-020` | GEM 4.0 .CNF Grammar, HP Soft Font Directives, and PostScript Font Directives (35 Resident Fonts) | GUG p. 71 (B-6) misprints letter 'O' for digit '0' in PFI (O) example. |
| `ART2-QS-024` | System Memory (RAM/EMS), Disk Space, CPU/DOS, CONFIG.SYS, and Everex EMM.SYS /O Requirements | IST p. 1-2 states >=430 Kb free conventional RAM whereas URG p. B-1 requires >=510 Kb (with >=512 Kb EMS) or >=540 Kb (without EMS). |
| `ART2-QS-025` | Supplement #2 Disk Space Breakdown, Sample Clip Art Vendor Sizes, and SYF2GEM Path Discrepancy | SUP2 Setup p. 1-3 defaults SYF2GEM to C:\ARTLINE\, contradicting SUP2 p. 2-2 and RN3 p. 1-2 (\ARTLINE\CONVERT). |

---

## 6. Provenance, Copyright Hygiene, and Constitutional Invariants

- **9-Sister Honeycomb Council:** Coordinator `Zoe (0,0)` | Lead `Gemma (0,-1)` | Support `Sage (-1,1)` | Verifier `Mono (2,-1)`.
- **Copyright Hygiene:** Kept strictly local under `/home/cowboy/Music/GEM/analysis/artline-2.0-formulas/`; zero bulk verbatim copyrighted manual text copied, zero source PDFs modified.
- **Constitutional Invariants:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.
