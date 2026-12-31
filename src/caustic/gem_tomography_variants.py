"""100-Variant Live Telemetry & Model Tomography Catalog + Grounded Local Explainer.

Provides:
  - Exactly 100 distinct live telemetry visualization variants (`v001`..`v100`)
    organized into 10 families x 10 variants spanning Clarity Levels 1..5
    (from zero-jargon plain-English beginner views up to 3D neural/math/CAD
    observatories and scientific instruments).
  - Deterministic 0-token local explanation resolver for right-click "What is this?"
    across every 3D assembly, 2D variant element, control, slice, chart, and model.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from .whitebox_shadow_witness import CONSTITUTIONAL_INVARIANTS

VARIANTS_CONTRACT: str = "gem-tomography-variants-100/v1.0"

CLARITY_LABELS: dict[int, str] = {
    1: "Level 1: Plain English (Beginner)",
    2: "Level 2: Familiar Charts & Metaphors",
    3: "Level 3: Interactive 3D & Systems",
    4: "Level 4: Technical Interpretability",
    5: "Level 5: Frontier Math & Formal Safety",
}

VARIANT_FAMILIES: tuple[dict[str, Any], ...] = (
    {
        "id": "beginner",
        "name": "Plain English & Beginner",
        "short": "Plain English",
        "badge": "Zero Jargon",
        "accent": "#34D399",
        "description": "Zero-jargon everyday summaries for anyone who finds 3D neural views confusing.",
    },
    {
        "id": "charts",
        "name": "Charts & Analytics",
        "short": "Charts",
        "badge": "2D Data Viz",
        "accent": "#60A5FA",
        "description": "Familiar histograms, leaderboards, scatter plots, heatmaps, and Sankey flows.",
    },
    {
        "id": "metaphor",
        "name": "Everyday Visual Metaphors",
        "short": "Metaphors",
        "badge": "Real-World",
        "accent": "#F59E0B",
        "description": "Translate live AI telemetry into subway maps, ATC radar, skylines, ECGs, and weather.",
    },
    {
        "id": "brain3d",
        "name": "3D Neural Brain Atlas",
        "short": "3D Brain",
        "badge": "WebGL2 Brain",
        "accent": "#EC4899",
        "description": "Sculpted dual-hemisphere 3D neural manifolds with GLSL Fresnel X-Ray, dissection, and MRI slices.",
    },
    {
        "id": "geo3d",
        "name": "3D Non-Brain Geometry",
        "short": "3D Geometry",
        "badge": "WebGL2 3D",
        "accent": "#38BDF8",
        "description": "Interactive 3D scenes without a brain silhouette: layer towers, DNA helix, prisms, cities, and terrain.",
    },
    {
        "id": "math",
        "name": "Frontier Math & Proofs",
        "short": "Math & Proofs",
        "badge": "Kloster + Hal",
        "accent": "#A78BFA",
        "description": "Exact Kloster A_tau(p) filtrations, barycentric simplices, Halbwachs automata, and SHA-384 chains.",
    },
    {
        "id": "retro",
        "name": "Retro GEM & Terminal",
        "short": "Retro OS",
        "badge": "1985-1990",
        "accent": "#22D3EE",
        "description": "Homages to 1985 Digital Research GEM, Atari SM124 monochrome, amber CRTs, and Nixie counters.",
    },
    {
        "id": "editorial",
        "name": "Print, Light & Accessible",
        "short": "Accessible",
        "badge": "WCAG / Light",
        "accent": "#E9E3D3",
        "description": "Daylight archival bone, Nature-style plates, WCAG AAA high-contrast, colorblind-safe, and large print.",
    },
    {
        "id": "instruments",
        "name": "Lab & Flight Instruments",
        "short": "Instruments",
        "badge": "CERN / Lab",
        "accent": "#F43F5E",
        "description": "CERN calorimeter sectors, RF waterfalls, logic analyzers, flight PFD, and seismographs.",
    },
    {
        "id": "organic",
        "name": "Generative & Creative",
        "short": "Creative Art",
        "badge": "Swellmark",
        "accent": "#F472B6",
        "description": "Expressive data art: cymatics, Zen sand garden, stained glass, kintsugi, and Swellmark optical prism.",
    },
)

_FAMILY_LOOKUP: dict[str, dict[str, Any]] = {f["id"]: f for f in VARIANT_FAMILIES}


def _v(
    num: int,
    family_id: str,
    name: str,
    clarity: int,
    engine: str,
    renderer: str,
    tagline: str,
    plain_english: str,
    best_for: str,
    accent: str,
    **config: Any,
) -> dict[str, Any]:
    fam = _FAMILY_LOOKUP[family_id]
    return {
        "id": f"v{num:03d}",
        "number": num,
        "name": name,
        "family_id": family_id,
        "family_name": fam["name"],
        "family_short": fam["short"],
        "clarity_level": clarity,
        "clarity_label": CLARITY_LABELS[clarity],
        "engine": engine,  # "2d_canvas" | "3d_brain" | "3d_scene"
        "renderer": renderer,
        "tagline": tagline,
        "plain_english": plain_english,
        "best_for": best_for,
        "accent": accent,
        "config": dict(config),
    }


TOMOGRAPHY_VARIANTS: tuple[dict[str, Any], ...] = (
    # ---- Family 1: Plain English & Beginner (v001..v010) ----
    _v(
        1, "beginner", "Traffic-Light Health Board", 1, "2d_canvas", "traffic_light",
        "Green / Amber / Red confidence & safety stoplight with one clear English sentence.",
        "Shows at a single glance whether the AI model is clear and steady (green), split between multiple answers (amber), or stopped by a safety check (red).",
        "First-time visitors and quick executive checks", "#34D399",
    ),
    _v(
        2, "beginner", "Big-Number Scorecard", 1, "2d_canvas", "big_scorecard",
        "Four oversized plain-English cards for Accuracy, Focus, Active Options, and Safety.",
        "Replaces all 3D geometry with four giant labeled score tiles so you can read the session health in two seconds.",
        "High-level status without technical symbols", "#60A5FA",
    ),
    _v(
        3, "beginner", "Plain-English Story Feed", 1, "2d_canvas", "story_feed",
        "Translates live telemetry into readable everyday sentences.",
        "Explains what the active model is doing right now in plain prose cards, step by step.",
        "Reading live runs like a human status briefing", "#38BDF8",
    ),
    _v(
        4, "beginner", "Confidence Speedometer", 1, "2d_canvas", "speedometer",
        "Twin automotive dials for Answer Focus and Competing Choices plus warning lights.",
        "Works just like a car dashboard: the left dial shows how strongly the AI backs its top answer, and the right dial shows how many runner-ups are still close behind.",
        "Intuitive mechanical intuition", "#F59E0B",
    ),
    _v(
        5, "beginner", "Choice Race Track", 1, "2d_canvas", "race_track",
        "Candidate answers race horizontally past the dotted threshold finish line.",
        "Every answer the AI is considering runs in its own lane. Answers past the pink finish line count as serious contenders.",
        "Understanding why an AI hesitates between choices", "#EC4899",
    ),
    _v(
        6, "beginner", "Weather & Forecast Lens", 1, "2d_canvas", "weather_lens",
        "Clear Sky, Partly Cloudy, or Storm Alert mapped from live model certainty.",
        "Turns calibration numbers into an instant weather forecast: clear sky means one crisp answer, clouds mean ambiguity, storm means safety or error alert.",
        "Zero-math ambient monitoring", "#60A5FA",
    ),
    _v(
        7, "beginner", "Balance Scale & Tug-of-War", 1, "2d_canvas", "balance_scale",
        "Visual beam balance weighing the Top Answer against the closest Runner-Up.",
        "When the beam tips sharply left, the model has a clear winner; when it sits nearly level, the model is torn between two options.",
        "Seeing decision margins immediately", "#F5D078",
    ),
    _v(
        8, "beginner", "Battery & Fuel Gauges", 1, "2d_canvas", "battery_gauges",
        "Five glowing vertical charge cells for Accuracy, Sharpness, Clarity, Safety, and Sync.",
        "Reads like phone battery bars so you immediately spot which health indicator is full and which is running low.",
        "At-a-glance system health bars", "#34D399",
    ),
    _v(
        9, "beginner", "Step-by-Step Pipeline Checklist", 1, "2d_canvas", "pipeline_checklist",
        "Five plain-language stations from Input Prompt to Final Verified Output.",
        "Shows the exact journey of an answer through five simple checkmarks so nothing feels like a black box.",
        "Explaining how GEM monitors an AI to newcomers", "#22D3EE",
    ),
    _v(
        10, "beginner", "Calm Minimalist One-Sentence Focus", 1, "2d_canvas", "zen_minimal",
        "One serene focal ring, one clear English sentence, and zero visual clutter.",
        "Hides noisy charts and surfaces only the single most important takeaway for the active model right now.",
        "Low-stimulation focused monitoring", "#87BCCA",
    ),
    # ---- Family 2: Charts & Analytics (v011..v020) ----
    _v(
        11, "charts", "Probability Bar Histogram", 2, "2d_canvas", "prob_histogram",
        "Sorted vertical bars for top token probabilities with a live dashed tau cutoff.",
        "Every bar above the dashed pink threshold counts toward Accessible Volume A_tau(p).",
        "Seeing exact top-k probabilities cleanly", "#60A5FA",
    ),
    _v(
        12, "charts", "Model Leaderboard Matrix", 2, "2d_canvas", "model_leaderboard",
        "Horizontal ranked comparison bars across every active model in this session.",
        "Ranks every tested local and hosted model side by side on verified accuracy, trace count, and mean sharpness.",
        "Comparing multiple models at once", "#34D399",
    ),
    _v(
        13, "charts", "Calibration Quadrant Scatter", 2, "2d_canvas", "calib_scatter",
        "Live Sharpness (Phi_4) vs Options (A_tau) scatter with safe/danger quadrants.",
        "Plots every session probe so Overconfident Errors stand out immediately in the high-sharpness miss zone.",
        "Spotting calibration failures fast", "#EC4899",
    ),
    _v(
        14, "charts", "Donut & Concentric Share Rings", 2, "2d_canvas", "donut_rings",
        "Three proportional donut gauges for Outcome Split, Top-Token Share, and Safety State.",
        "Compact radial breakdowns showing what fraction of traces passed, failed, preempted, or triggered security rules.",
        "Executive reporting snapshots", "#38BDF8",
    ),
    _v(
        15, "charts", "Live Sparkline Time-Series", 2, "2d_canvas", "sparklines",
        "Three synchronized timeline ribbons tracking A_tau, Phi_4, and Entropy H over sequence.",
        "Reveals whether model certainty is stabilizing, oscillating, or drifting across the session.",
        "Tracking drift across sequential turns", "#F59E0B",
    ),
    _v(
        16, "charts", "Model x Case Heatmap Grid", 2, "2d_canvas", "heatmap_grid",
        "Color-coded matrix of active models against benchmark items with flip highlights.",
        "Makes McNemar cross-family discordant cases jump off the screen as contrasting columns.",
        "Auditing per-item agreement across models", "#F472B6",
    ),
    _v(
        17, "charts", "Stephen Few Bullet Gauges", 2, "2d_canvas", "bullet_gauges",
        "Compact quantitative bullet bars comparing live metrics against calibration targets.",
        "High data-ink precision bars showing poor, acceptable, and optimal zones behind each live marker.",
        "Dense quantitative engineering dashboards", "#87BCCA",
    ),
    _v(
        18, "charts", "Stacked Probability Stream", 2, "2d_canvas", "stacked_stream",
        "Layered streamgraph of top candidate shares across recent session turns.",
        "Shows when a single dominant answer narrows the stream versus when rival options widen it.",
        "Visualizing probability flow over time", "#A78BFA",
    ),
    _v(
        19, "charts", "Sankey Outcome Flow", 2, "2d_canvas", "sankey_flow",
        "Curved flow ribbons routing Models -> Verdicts -> Halbwachs Gate Actions.",
        "Traces how many runs from each model end in Verified Correct, Incorrect, Preempted, or Contained.",
        "Auditing end-to-end session routing", "#22D3EE",
    ),
    _v(
        20, "charts", "Proportional Treemap Tiles", 2, "2d_canvas", "treemap_tiles",
        "Nested area-proportional tiles sized by trace share and colored by model status.",
        "Larger blocks mean more session traces; border glow flags models with active preemptions or security alerts.",
        "Seeing where compute and errors concentrate", "#60A5FA",
    ),
    # ---- Family 3: Everyday Visual Metaphors (v021..v030) ----
    _v(
        21, "metaphor", "Subway / Metro Transit Map", 2, "2d_canvas", "subway_map",
        "Color-coded transit lines (Attention, MLP, Safety) with animated token trains.",
        "Treats model layers like metro stations on a clean schematic map so you can follow where information transfers.",
        "Making neural layers feel as readable as a city map", "#60A5FA",
    ),
    _v(
        22, "metaphor", "Air Traffic Control Radar", 2, "2d_canvas", "atc_radar",
        "Rotating radar sweep tracking active models as aircraft blips and discordant conflicts.",
        "Models close to the center ring have crisp confidence; blips outside the tau ring show high uncertainty or conflict.",
        "Live operations monitoring feel", "#34D399",
    ),
    _v(
        23, "metaphor", "City Skyline & Power Grid", 2, "2d_canvas", "city_skyline",
        "Glowing skyline towers scaled by model traces with rooftop safety beacons.",
        "Each building is an active model or top choice; lit floors reflect layer sharpness and rooftop colors show gate health.",
        "Engaging live wallboard display", "#F59E0B",
    ),
    _v(
        24, "metaphor", "Solar System Orrery", 2, "2d_canvas", "solar_orrery",
        "Active model sun with candidate answers orbiting around a habitable tau ring.",
        "The strongest answer orbits closest to the golden core; weak unlikely options drift out into the dark outer belt.",
        "Spatial intuition for probability mass", "#F5D078",
    ),
    _v(
        25, "metaphor", "Studio Audio Equalizer & VU Mixer", 2, "2d_canvas", "audio_mixer",
        "16-band studio equalizer bars for layer profile plus Attn/MLP stereo VU meters.",
        "Reads like a recording studio mixing console with a clear clip-limiter light for overconfident errors.",
        "Musicians, audio engineers, and Lume users", "#EC4899",
    ),
    _v(
        26, "metaphor", "ECG / Heartbeat Telemetry Monitor", 2, "2d_canvas", "ecg_monitor",
        "Phosphor waveform trace pulsing with confidence sharpness and safety rhythm.",
        "Steady clean peaks mean stable calibrated inference; jagged spikes indicate hesitation, preemption, or taint events.",
        "Continuous live-heartbeat monitoring", "#34D399",
    ),
    _v(
        27, "metaphor", "Submarine Sonar & Depth Gauge", 2, "2d_canvas", "sonar_depth",
        "Polar sonar pings locating viable answers alongside a vertical layer depth gauge.",
        "Each bright sonar echo inside the range ring is an option crossing the tau detection threshold.",
        "Tracking multi-modal support cleanly", "#22D3EE",
    ),
    _v(
        28, "metaphor", "Doppler Weather Radar Map", 2, "2d_canvas", "doppler_radar",
        "Layered storm-cell density contours mapping ambiguity and error pressure.",
        "Blue/green zones are calm verified territory; amber and magenta storm cells show overconfident errors or security hits.",
        "Spotting hot zones across models and cases", "#F43F5E",
    ),
    _v(
        29, "metaphor", "Pachinko Probability Cascade", 2, "2d_canvas", "pachinko_board",
        "Animated probability particles cascading through layer pegs into bottom answer bins.",
        "Shows how raw probability mass settles across layers into the winning output buckets below.",
        "Playful intuitive probability demos", "#A78BFA",
    ),
    _v(
        30, "metaphor", "Assembly Line Conveyor", 2, "2d_canvas", "factory_line",
        "Animated packets moving across Input, Attn, MLP, Tau Filter, and Safety Inspector.",
        "Depicts AI inference as a transparent five-stage workshop with clear pass/hold counters at each station.",
        "Non-technical product and team walkthroughs", "#60A5FA",
    ),
    # ---- Family 4: 3D Neural Brain Atlas (v031..v040) ----
    _v(
        31, "brain3d", "Classic Sculpted Residual Brain", 3, "3d_brain", "brain_tissue",
        "Signature dual-hemisphere 3D neural manifold (Attention left, SwiGLU MLP right).",
        "The flagship 3D tomography view mapping Transformer components onto an inspectable dual-hemisphere form.",
        "Full 3D anatomical Transformer exploration", "#EC4899",
        shader_mode="tissue", preset="hero", opacity=1.0, explode=0.0, clip=False,
    ),
    _v(
        32, "brain3d", "GLSL Fresnel Glass X-Ray Brain", 3, "3d_brain", "brain_xray",
        "Translucent holographic glass shell revealing layer rings, KV-cache, and circuits.",
        "Makes the outer shell clear glass so you can see every inner layer ring, memory arch, and glowing token pulse.",
        "Seeing internal structures cleanly in 3D", "#38BDF8",
        shader_mode="xray", preset="hero", opacity=0.42, explode=0.08, clip=False,
    ),
    _v(
        33, "brain3d", "Layer Depth Atlas Brain", 3, "3d_brain", "brain_lobe",
        "Four-band depth color map from early syntax blue up to output crown pink.",
        "Color-codes early, middle, deep, and final layers vertically so depth progression is unmistakable.",
        "Understanding shallow vs deep Transformer layers", "#60A5FA",
        shader_mode="lobe", preset="hero", opacity=1.0, explode=0.0, clip=False,
    ),
    _v(
        34, "brain3d", "Attention Head Parcellation Brain", 4, "3d_brain", "brain_aal",
        "Functional mosaic parcellating attention heads and MLP feature clusters.",
        "Divides each hemisphere into distinct color tiles representing parallel attention heads and feature banks.",
        "Visualizing multi-head parallelism", "#A78BFA",
        shader_mode="aal", preset="left", opacity=1.0, explode=0.0, clip=False,
    ),
    _v(
        35, "brain3d", "Circuit Neon Connectome Brain", 3, "3d_brain", "brain_connectome",
        "Dark obsidian glass shell letting glowing neon routing pathways blaze inside.",
        "Dims the shell so animated token pulses and induction/preemption circuits take center stage.",
        "Watching live circuit traffic", "#22D3EE",
        shader_mode="connectome", preset="deep", opacity=0.35, explode=0.0, clip=False,
    ),
    _v(
        36, "brain3d", "Kloster A_tau(p) Superlevel Brain", 4, "3d_brain", "brain_continuum",
        "Live superlevel contour shader highlighting active mass above threshold tau.",
        "Drag the tau slider to watch glowing gold peaks above threshold expand or contract in real time.",
        "Interactive Kloster superlevel exploration", "#F5D078",
        shader_mode="continuum", preset="dorsal", opacity=1.0, explode=0.0, clip=False,
    ),
    _v(
        37, "brain3d", "Preemption & Taint Thermal Brain", 4, "3d_brain", "brain_biomech",
        "Living emerald-amber-magenta thermal stress field for Halbwachs preemptions.",
        "Pulses calm emerald when nominal and heats to amber/magenta when preemptions or taint alerts occur.",
        "Security and mid-thought preemption review", "#F43F5E",
        shader_mode="biomech", preset="hero", opacity=1.0, explode=0.0, clip=False,
    ),
    _v(
        38, "brain3d", "Exploded Anatomical Dissection", 3, "3d_brain", "brain_exploded",
        "Separates hemispheres, residual spine, KV-cache, RoPE helix, and simplex crown.",
        "Pulls the 3D model apart like an exploded engineering diagram so you can click and inspect every inner part.",
        "Learning what each Transformer module does", "#87BCCA",
        shader_mode="lobe", preset="hero", opacity=0.92, explode=0.68, clip=False,
    ),
    _v(
        39, "brain3d", "Sagittal MRI Cross-Section Brain", 4, "3d_brain", "brain_sagittal",
        "Half-cut hemisphere exposing the live synced 3-plane textured slicing core.",
        "Slices straight down the midline so the 2D tomography heatmaps sit directly inside the 3D volume.",
        "Pairing 3D structure with exact 2D slices", "#34D399",
        shader_mode="tissue", preset="sagittal", opacity=1.0, explode=0.0, clip=True,
    ),
    _v(
        40, "brain3d", "Tensor Wireframe CAD Brain", 4, "3d_brain", "brain_cad",
        "Precision cyan/pink CAD grid highlighting quantization noise and geometry.",
        "Renders the manifold as an architectural wireframe lattice that visibly ripples under Q4_0 quantization.",
        "Quantization and tensor precision inspection", "#38BDF8",
        shader_mode="cad", preset="hero", opacity=0.88, explode=0.0, clip=False,
    ),
    # ---- Family 5: 3D Non-Brain Geometry (v041..v050) ----
    _v(
        41, "geo3d", "3D Stacked Transformer Layer Tower", 2, "3d_scene", "scene_layer_tower",
        "Clean architectural stack of glowing glass Transformer layers (no brain shape).",
        "Represents the AI literally as a neat vertical stack of numbered floors from Token Input at the bottom to Output Choices at the top.",
        "Clear literal 3D Transformer architecture", "#60A5FA",
    ),
    _v(
        42, "geo3d", "3D DNA Double-Helix Token Stream", 2, "3d_scene", "scene_dna_helix",
        "Twin cyan/pink rotating helices linked by probability-weighted base rungs.",
        "Left strand tracks Attention flow, right strand tracks MLP mixing, and glowing rungs scale with confidence sharpness.",
        "Clean memorable 3D flow visual", "#EC4899",
    ),
    _v(
        43, "geo3d", "3D Probability Cityscape", 2, "3d_scene", "scene_city_3d",
        "Orbitable 3D bar towers for active models and top candidate tokens on a dark grid.",
        "A true 3D bar chart city where tower height equals probability or accuracy and gold tops mark threshold winners.",
        "3D analytics without biological metaphors", "#F5D078",
    ),
    _v(
        44, "geo3d", "3D Orbital Constellation Arena", 2, "3d_scene", "scene_constellation_3d",
        "Pure deep-space star map of active models orbiting a golden simplex core.",
        "Each glowing planet is a model in your session; bright bridges highlight cross-family agreements or discordant flips.",
        "Multi-model comparison in 3D space", "#A78BFA",
    ),
    _v(
        45, "geo3d", "3D Crystal Prism & Simplex Core", 3, "3d_scene", "scene_crystal_prism",
        "Faceted glass polyhedron whose vertices hold top token orbs around a Phi_4 core.",
        "Sharp answers concentrate glow into one bright crystal vertex; ambiguous answers illuminate multiple vertices.",
        "Geometric simplex intuition in 3D", "#38BDF8",
    ),
    _v(
        46, "geo3d", "3D Concentric Gyroscope Rings", 3, "3d_scene", "scene_gyroscope",
        "Nested gimbaled rings orbiting a central Halbwachs safety core sphere.",
        "Each rotating ring encodes a layer depth tier; the core turns emerald, amber, or rose with the safety state.",
        "Clean kinetic sci-fi instrument look", "#34D399",
    ),
    _v(
        47, "geo3d", "3D Residual Highway Tunnel", 2, "3d_scene", "scene_highway_3d",
        "Multi-lane 3D token highway with animated traffic pulses and exit decision arches.",
        "Watch information flow down a clean glowing corridor from prompt entry to the output decision gate.",
        "Explaining the residual stream as a highway", "#22D3EE",
    ),
    _v(
        48, "geo3d", "3D Neural Tensor Voxel Cube", 3, "3d_scene", "scene_voxel_cube",
        "Crisp 3D cubic lattice of glowing tensor voxels across Layer x Head x Step.",
        "Turns the live tomography slices into a rotatable 3D data cube you can inspect from any angle.",
        "Engineers who think in 3D tensors", "#60A5FA",
    ),
    _v(
        49, "geo3d", "3D Waterfall Peak & Tau Lake", 2, "3d_scene", "scene_tau_terrain",
        "3D probability mountain terrain cut by a glowing translucent horizontal tau plane.",
        "Any mountain peak rising above the glowing pink water plane counts toward A_tau(p). Drag tau to raise or lower the water.",
        "Instant visual proof of superlevel sets A_tau(p)", "#EC4899",
    ),
    _v(
        50, "geo3d", "3D Holographic Command Dome", 3, "3d_scene", "scene_radar_dome",
        "Hemispheric tactical dome projecting live model beams and top-choice pillars.",
        "A clean architectural telemetry dome showing every model sector and safety shield around a glowing floor grid.",
        "Command-center presentations", "#87BCCA",
    ),
    # ---- Family 6: Frontier Math & Proofs (v051..v060) ----
    _v(
        51, "math", "Kloster Superlevel Filtration Plot", 5, "2d_canvas", "math_kloster",
        "Exact step curve A_tau(p), smooth surrogate A_tilde, and shaded Lebesgue area K_phi(p).",
        "Shows how many options stay viable as threshold tau sweeps from 0 to 1, marking your current tau with a vertical cursor.",
        "Exact Kloster calculus verification", "#EC4899",
    ),
    _v(
        52, "math", "Barycentric 3-Simplex Triangle", 5, "2d_canvas", "math_simplex",
        "Equilateral probability triangle (Top-1, Top-2, Tail) with tau cuts and Phi_4 contours.",
        "Plots the live probability distribution as a single point inside the mathematical simplex triangle.",
        "Distributional geometry analysis", "#60A5FA",
    ),
    _v(
        53, "math", "Quartic Sharpness Moment Rose", 4, "2d_canvas", "math_moment_rose",
        "Polar comparison of L2, L3, Phi_4 = M_4^(1/4), Top-1 Margin, and Normalized Neg-Entropy.",
        "Contrasts quartic sharpness against Shannon entropy and top-1 margin on one unified polar plot.",
        "Comparing sharpness functionals", "#A78BFA",
    ),
    _v(
        54, "math", "Halbwachs Synchronous Automaton", 5, "2d_canvas", "math_halbwachs",
        "Book-style Halbwachs (1993) C0_READY / C1_ESCALATED / C2_CONTAINED state machine.",
        "Displays the exact loop-free safety controller with INPUT? / OUTPUT! edge guards and pre(state) feedback memory.",
        "Formal methods and safety auditing", "#34D399",
    ),
    _v(
        55, "math", "Logit-Lens Depth Convergence", 4, "2d_canvas", "math_logit_lens",
        "Dual-axis layer curve plotting Phi_4 sharpness and A_tau narrowing from L0 to L_max.",
        "Shows at which layer depth the model crystallizes onto its final answer token.",
        "Mechanistic interpretability depth studies", "#38BDF8",
    ),
    _v(
        56, "math", "McNemar Discordance Matrix", 4, "2d_canvas", "math_mcnemar",
        "Exact paired 2x2 discordance grid and cross-family disagreement links.",
        "Highlights cases where one model family passed while another failed, exposing systematic blind spots.",
        "Cross-family statistical verification", "#F472B6",
    ),
    _v(
        57, "math", "Entropy vs Sharpness Phase Plane", 4, "2d_canvas", "math_phase_plane",
        "2D (H(p), Phi_4(p)) phase portrait mapping safe, deliberative, and overconfident regimes.",
        "Every session trace lands in a labeled physical regime so calibration boundaries are immediately visible.",
        "Diagnosing sharpness vs uncertainty tradeoffs", "#F59E0B",
    ),
    _v(
        58, "math", "Counterexample F14 Quantization Cliff", 5, "2d_canvas", "math_f14_cliff",
        "Retention curve from F32 to Q4_0 proving selective F16 promotion for rank-8 LoRA deltas.",
        "Visualizes why 4-bit Q4_0 collapses small LoRA updates (~0.091 cosine) while mixed F16 preserves >0.999.",
        "Quantization and weight-surgery proofs", "#F43F5E",
    ),
    _v(
        59, "math", "Epistemic Tier Boundary Map", 4, "2d_canvas", "math_epistemic_tiers",
        "Formal 3-tier access separation: gamma_ID=0 Cloud/Ollama vs gamma_ID=1 PyTorch :8080.",
        "Explicitly places every active session model in its honest observability tier so nothing is ever misrepresented.",
        "Epistemic honesty audits (Theorem 1)", "#87BCCA",
    ),
    _v(
        60, "math", "SHA-384 Cryptographic Chain View", 4, "2d_canvas", "math_sha384_chain",
        "Linked hash-chain blocks displaying event sequence, phase, and live SHA-384 seal.",
        "Shows the tamper-evident cryptographic anchor binding live telemetry metrics to disk records.",
        "Provenance and audit-trail inspection", "#22D3EE",
    ),
    # ---- Family 7: Retro GEM & Terminal (v061..v070) ----
    _v(
        61, "retro", "1985 Digital Research GEM (Teal)", 2, "2d_canvas", "retro_gem_teal",
        "Classic 1985 GEM teal desktop with crisp white window chrome and 1-bit bar charts.",
        "A loving tribute to Gary and Dorothy McEwen Kildall's original Digital Research GEM desktop displaying live AI stats.",
        "Classic GEM ergonomics and nostalgia", "#14B8A6",
    ),
    _v(
        62, "retro", "Atari ST SM124 High-Res Mono", 2, "2d_canvas", "retro_sm124",
        "Razor-sharp 1-bit pure black ink on crisp SM124 monochrome paper white.",
        "Zero color distractions: pure crisp 1-bit black-and-white lines, boxes, and dithered telemetry bars.",
        "Ultra-clean zero-color distraction-free focus", "#E5E7EB",
    ),
    _v(
        63, "retro", "Amber Phosphor VT220 Terminal", 2, "2d_canvas", "retro_amber_crt",
        "Warm P3 amber monospace terminal screen with clean ASCII progress gauges.",
        "Classic warm amber terminal readability with zero harsh blue light.",
        "Late-night warm terminal monitoring", "#F59E0B",
    ),
    _v(
        64, "retro", "Green Phosphor Oscilloscope CRT", 3, "2d_canvas", "retro_green_scope",
        "P31 emerald CRT graticule with glowing live sharpness and entropy waveforms.",
        "Displays live model telemetry like a vintage Tektronix lab oscilloscope.",
        "Hardware lab aesthetic", "#34D399",
    ),
    _v(
        65, "retro", "Cyanotype Engineering Blueprint", 3, "2d_canvas", "retro_blueprint",
        "Crisp white schematic drafting lines on classic Prussian blue blueprint grid.",
        "Presents the active model architecture and telemetry metrics as an annotated mechanical blueprint.",
        "Architectural and CAD clarity", "#38BDF8",
    ),
    _v(
        66, "retro", "IBM 3270 Mainframe Status Panel", 2, "2d_canvas", "retro_3270",
        "High-contrast structured mainframe status fields in green, cyan, and yellow.",
        "Zero ambiguity structured status table styled after classic mission-critical operator terminals.",
        "Operators who love crisp tabular consoles", "#22D3EE",
    ),
    _v(
        67, "retro", "1990 Presentation Team Slide", 2, "2d_canvas", "retro_pt1990",
        "Authentic framed 1990 Digital Research Presentation Team bullet + chart plate.",
        "Turns live session telemetry into a clean boardroom-ready retro presentation slide.",
        "Executive slide screenshots", "#60A5FA",
    ),
    _v(
        68, "retro", "8-Bit Pixel HUD Arcade", 1, "2d_canvas", "retro_pixel_hud",
        "Chunky high-contrast pixel hearts, shields, and power bars for live model health.",
        "Fun, instantly readable retro game HUD showing model health, confidence meter, and safety shield.",
        "Lighthearted approachable demos", "#EC4899",
    ),
    _v(
        69, "retro", "Nixie Tube Glow Counters", 2, "2d_canvas", "retro_nixie",
        "Warm glowing glass Nixie digit tubes reading live A_tau, Phi_4, Score, and Traces.",
        "Big tactile luminous vacuum-tube readouts for the four headline numbers.",
        "Clean numeric benchtop instrument look", "#FB923C",
    ),
    _v(
        70, "retro", "80-Column Punch-Card Ledger", 3, "2d_canvas", "retro_punchcard",
        "Classic manila punch card with live rectangular perforations encoding token probabilities.",
        "Each column punches out active probability bins and safety flags in vintage computing style.",
        "Computing history homage", "#E9E3D3",
    ),
    # ---- Family 8: Print, Light & Accessible (v071..v080) ----
    _v(
        71, "editorial", "Archival Bone Light Paper", 2, "2d_canvas", "ed_archival_bone",
        "Warm Archival Bone (#E9E3D3) canvas with deep obsidian ink and mineral-blue bars.",
        "Daylight-friendly warm light theme matching Zoe Unified Desktop's Archival Bone aesthetic.",
        "Bright rooms and daytime viewing", "#E9E3D3",
    ),
    _v(
        72, "editorial", "Nature / Scientific Reports Plate", 3, "2d_canvas", "ed_nature_plate",
        "Crisp white-background multi-panel journal figure (Panels a, b, c) ready for publication.",
        "Formats live telemetry in clean academic print style with labeled subfigures and hairline axes.",
        "Paper figures and technical reports", "#1E293B",
    ),
    _v(
        73, "editorial", "Swiss International Grid", 2, "2d_canvas", "ed_swiss_grid",
        "Asymmetric modernist Swiss typographic grid with surgical crimson and obsidian accents.",
        "Ultra-crisp editorial hierarchy making headline telemetry direct to scan.",
        "Design-forward clean dashboards", "#EF4444",
    ),
    _v(
        74, "editorial", "WCAG AAA High-Contrast Mode", 1, "2d_canvas", "ed_wcag_aaa",
        "Maximum-contrast pure yellow/white on jet black with bold borders and clear labels.",
        "Engineered for >15:1 luminance contrast with zero faint text or low-contrast grays.",
        "Low-vision and high-glare accessibility", "#FACC15",
    ),
    _v(
        75, "editorial", "Okabe-Ito Colorblind-Safe View", 1, "2d_canvas", "ed_colorblind_safe",
        "Colorblind-verified palette paired with distinct shapes (circle, square, triangle, diamond).",
        "Never relies on red vs green alone: every state uses both Okabe-Ito hues and unmistakable geometric icons.",
        "Full deuteranopia, protanopia, and tritanopia safety", "#0072B2",
    ),
    _v(
        76, "editorial", "Large-Print Living-Room View", 1, "2d_canvas", "ed_large_print",
        "Oversized bold typography and giant progress bars readable from across the room.",
        "Shows only the biggest vital numbers and plain-English verdict in extra-large print.",
        "Comfort viewing on large screens or projectors", "#34D399",
    ),
    _v(
        77, "editorial", "Broadsheet News Front Page", 1, "2d_canvas", "ed_broadsheet",
        "Editorial newspaper front page turning session telemetry into clear headline briefs.",
        "Reads like a morning paper headline ('MODEL STEADY AT 84% ACCURACY') with short structured columns.",
        "Story-first human summaries", "#E9E3D3",
    ),
    _v(
        78, "editorial", "Tufte Minimalist Sparktable", 2, "2d_canvas", "ed_tufte_table",
        "Maximum data-ink ratio: crisp typography, tiny inline sparklines, zero decorative boxes.",
        "Follows Edward Tufte's principles so every single pixel conveys verified session data.",
        "Clean minimalist statistical reading", "#94A3B8",
    ),
    _v(
        79, "editorial", "Study Flashcard Deck", 1, "2d_canvas", "ed_flashcards",
        "Four tactile rounded study cards explaining Model, Certainty, Safety, and Next Step.",
        "Breaks complex telemetry into bite-sized plain-English Q&A cards anyone can read.",
        "Teaching and onboarding new users", "#60A5FA",
    ),
    _v(
        80, "editorial", "Nordic Calm Low-Fatigue Canvas", 1, "2d_canvas", "ed_nordic_calm",
        "Soft muted slate, sage, and warm sand tones tuned for hours of glare-free viewing.",
        "Gentle low-saturation presentation that keeps alerts clear without harsh neon flicker.",
        "Long research monitoring sessions", "#94D2BD",
    ),
    # ---- Family 9: Lab & Flight Instruments (v081..v090) ----
    _v(
        81, "instruments", "CERN Calorimeter Barrel Detector", 3, "2d_canvas", "inst_cern_calo",
        "ATLAS-style concentric barrel sectors lighting up with token probability energy deposits.",
        "Inner tracker rings show early layers, electromagnetic calorimeter wedges show top choices, and outer muon ring shows Halbwachs safety.",
        "Physics and CERN detector fans", "#38BDF8",
    ),
    _v(
        82, "instruments", "RF Spectrum Analyzer Waterfall", 3, "2d_canvas", "inst_rf_waterfall",
        "Live spectrum peaks above a pink tau squelch line with scrolling waterfall history below.",
        "Treats candidate tokens like radio carrier signals so you see dominant peaks vs background noise floor.",
        "Signal-processing intuition", "#EC4899",
    ),
    _v(
        83, "instruments", "Digital Logic Analyzer Traces", 3, "2d_canvas", "inst_logic_analyzer",
        "Six synchronized square-wave timing channels (CLK, A_tau>=2, SHARP, PREEMPT, TAINT, OK).",
        "Reads like a Saleae logic analyzer showing exact high/low binary trigger states across recent events.",
        "Embedded, FPGA, and hardware engineers", "#34D399",
    ),
    _v(
        84, "instruments", "Cockpit Flight Horizon (PFD)", 2, "2d_canvas", "inst_flight_pfd",
        "Aviation Primary Flight Display with certainty pitch ladder, balance bank, and safety annunciator.",
        "Level green horizon means calibrated flight; pitch/bank alerts signal overconfidence or model disagreement.",
        "High-clarity situational awareness", "#60A5FA",
    ),
    _v(
        85, "instruments", "Seismograph Drum Recorder", 2, "2d_canvas", "inst_seismograph",
        "Three continuous seismic needles recording Calm, Hesitation, and Anomaly shockwaves.",
        "Smooth flat trace means steady inference; sudden needle spikes pinpoint preemptions and overconfident errors.",
        "Spotting sudden bursts of instability", "#F59E0B",
    ),
    _v(
        86, "instruments", "RF Polar Smith / Constellation", 4, "2d_canvas", "inst_smith_polar",
        "Polar amplitude-and-phase constellation mapping candidate tokens and model vectors.",
        "Radial distance from center shows probability dominance; angular separation maps competing modes.",
        "RF and control-theory specialists", "#22D3EE",
    ),
    _v(
        87, "instruments", "Thermal FLIR Ironbow Matrix", 3, "2d_canvas", "inst_flir_thermal",
        "High-contrast Ironbow thermal camera view of layer x head activation heat.",
        "Deep purple/black = cool low activity; bright orange/white = peak attention or sharpness hotspots.",
        "Spotting layer hotspots immediately", "#FB923C",
    ),
    _v(
        88, "instruments", "Network Packet Flow Bus", 3, "2d_canvas", "inst_packet_bus",
        "Directional live packet lanes between Prompt, Models, PyTorch :8080, and Safety Firewall.",
        "Visualizes GEM telemetry as clean loopback network streams with live packet counters and firewall locks.",
        "Security and network engineers", "#38BDF8",
    ),
    _v(
        89, "instruments", "Log-Log Zipf Rank Decay Scope", 4, "2d_canvas", "inst_zipf_bode",
        "Log-scale rank-vs-probability decay curve separating sharp collapse from heavy tails.",
        "Steep drop means crisp certainty; flat tail reveals spread-out uncertainty across many tokens.",
        "Statistical tail diagnostics", "#A78BFA",
    ),
    _v(
        90, "instruments", "Mission Control Telemetry Wall", 2, "2d_canvas", "inst_mission_control",
        "Six GO / CAUTION / HOLD flight-director status consoles (ATTN, MLP, SIMPLEX, GATE, PEER, SHA384).",
        "Instantly answers 'Are we GO for launch?' across every subsystem with crisp color-coded station tiles.",
        "Operational readiness reviews", "#34D399",
    ),
    # ---- Family 10: Generative & Creative Art (v091..v100) ----
    _v(
        91, "organic", "Botanical Tree Growth Rings", 2, "2d_canvas", "art_tree_rings",
        "Concentric organic tree rings encoding session history, sharpness, and anomaly knots.",
        "Each ring marks a slice of session history; smooth circular rings show steady certainty and amber knots mark anomalies.",
        "Warm organic ambient visualization", "#D4A373",
    ),
    _v(
        92, "organic", "Stained Glass Rose Window", 2, "2d_canvas", "art_rose_window",
        "Luminous radial mosaic whose colored glass petals glow with candidate probabilities.",
        "Symmetric glowing petals highlight active choices above tau in rich jewel tones.",
        "Beautiful showcase and ambient displays", "#EC4899",
    ),
    _v(
        93, "organic", "Pond Ripples & Wave Interference", 2, "2d_canvas", "art_pond_ripples",
        "Expanding water ripples emitted by each active competing answer above tau.",
        "One calm concentric center means one clear answer; overlapping waves show multiple competing hypotheses.",
        "Gentle visual intuition for multi-modal support", "#38BDF8",
    ),
    _v(
        94, "organic", "Deep-Space Nebula Constellation", 2, "2d_canvas", "art_starfield",
        "Glowing stars sized by candidate probability with constellation lines linking agreeing models.",
        "Turns live multi-model telemetry into a calm labeled night sky.",
        "Ambient full-screen monitoring", "#A78BFA",
    ),
    _v(
        95, "organic", "Origami Geometric Facets", 2, "2d_canvas", "art_origami",
        "Folded crystalline paper planes angled by entropy in Nuclide Blue / Black / Pink.",
        "Crisp geometric harmony that sharpens into tight symmetry as Phi_4 rises.",
        "Modern editorial design aesthetic", "#60A5FA",
    ),
    _v(
        96, "organic", "Acoustic Cymatics Resonance Plate", 3, "2d_canvas", "art_cymatics",
        "Symmetric Chladni sand-resonance geometry morphing with A_tau mode count and Phi_4.",
        "Low A_tau produces simple clean harmonic rings; multi-modal ambiguity forms richer nodal symmetries.",
        "Connecting mathematics, sound, and geometry", "#F5D078",
    ),
    _v(
        97, "organic", "Kintsugi Obsidian & Liquid Gold", 2, "2d_canvas", "art_kintsugi",
        "Dark obsidian ceramic plates with luminous gold seams tracing discordant flips and fixes.",
        "Celebrates error detection and cross-family repair by illuminating discrepancies in warm gold.",
        "Highlighting where verification caught errors", "#F59E0B",
    ),
    _v(
        98, "organic", "Bioluminescent Deep-Sea Jellyfish", 2, "2d_canvas", "art_jellyfish",
        "Glowing pulsing dome with trailing layer tentacles and illuminated probability orbs.",
        "A living organic pulse where bell brightness tracks certainty and tentacles trace active model streams.",
        "Calm mesmerizing live showcase", "#22D3EE",
    ),
    _v(
        99, "organic", "Zen Sand Garden (Karesansui)", 1, "2d_canvas", "art_zen_garden",
        "Raked sand contours circling exactly A_tau(p) tranquil river stones above threshold.",
        "Count the stones in the sand: that is literally how many serious answers the AI is considering right now.",
        "The calmest, simplest metaphor for A_tau(p)", "#E9E3D3",
    ),
    _v(
        100, "organic", "Swellmark Optical Prism Bandpass", 2, "2d_canvas", "art_swellmark_prism",
        "Nuclide Blue | Black | Pink light beam dispersing through a crystal prism into [tau_min, tau_max].",
        "Signature Nuclide Research ||| visual mapping the exact Swellmark creative bandpass and live probability spectrum.",
        "Brand-signature showcase and Swellmark demos", "#EC4899",
    ),
)

assert len(TOMOGRAPHY_VARIANTS) == 100, f"Expected exactly 100 variants, got {len(TOMOGRAPHY_VARIANTS)}"

VARIANTS_BY_ID: dict[str, dict[str, Any]] = {v["id"]: v for v in TOMOGRAPHY_VARIANTS}
DEFAULT_VARIANT_ID: str = "v031"  # Classic Sculpted Residual Brain
SIMPLEST_VARIANT_ID: str = "v001"  # Traffic-Light Health Board


def get_variants_catalog() -> dict[str, Any]:
    """Return the complete 100-variant catalog, families, and clarity levels."""
    return {
        "ok": True,
        "contract": VARIANTS_CONTRACT,
        "count": len(TOMOGRAPHY_VARIANTS),
        "default_variant_id": DEFAULT_VARIANT_ID,
        "simplest_variant_id": SIMPLEST_VARIANT_ID,
        "clarity_levels": [
            {"level": k, "label": v} for k, v in sorted(CLARITY_LABELS.items())
        ],
        "families": [dict(f) for f in VARIANT_FAMILIES],
        "variants": [dict(v) for v in TOMOGRAPHY_VARIANTS],
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }


def find_variant(identifier: str | int | None) -> dict[str, Any] | None:
    """Resolve a variant by ID (`v001`), number (`1`..`100`), renderer key, or name substring."""
    if identifier is None:
        return None
    if isinstance(identifier, int):
        return VARIANTS_BY_ID.get(f"v{identifier:03d}")
    raw = str(identifier).strip()
    if not raw:
        return None
    low = raw.lower()
    if low in VARIANTS_BY_ID:
        return VARIANTS_BY_ID[low]
    if low.isdigit():
        return VARIANTS_BY_ID.get(f"v{int(low):03d}")
    m_num = re.fullmatch(r"(?:v|#|variant\s*#?)(\d{1,3})", low)
    if m_num:
        return VARIANTS_BY_ID.get(f"v{int(m_num.group(1)):03d}")
    for v in TOMOGRAPHY_VARIANTS:
        if v["renderer"].lower() == low or v["name"].lower() == low:
            return v
    for v in TOMOGRAPHY_VARIANTS:
        if low in v["name"].lower() or low in v["tagline"].lower():
            return v
    return None


def match_variant_from_question(question: str) -> dict[str, Any] | None:
    """Detect if a natural-language Co-Pilot query requests a specific visual variant or simpler view."""
    low = str(question or "").strip().lower()
    if not low:
        return None

    # Explicit variant number (e.g., "variant 42", "view #1", "switch to v081")
    m = re.search(r"\b(?:variant|view|style|mode)\s*#?\s*(\d{1,3})\b|\b(v\d{3})\b", low)
    if m:
        token = m.group(2) or m.group(1)
        hit = find_variant(token)
        if hit is not None:
            return hit

    # Plain-English / confusion rescue triggers
    if any(k in low for k in (
        "confusing", "confused", "simpler", "simple view", "plain english", "beginner",
        "too complex", "easy view", "traffic light", "stoplight", "explain visually",
    )):
        return VARIANTS_BY_ID["v001"]

    # Direct memorable keyword shortcuts across all 10 families
    keyword_map: tuple[tuple[tuple[str, ...], str], ...] = (
        (("scorecard", "big number"), "v002"),
        (("story feed", "story"), "v003"),
        (("speedometer", "car dial"), "v004"),
        (("race track", "racetrack"), "v005"),
        (("weather", "forecast"), "v006"),
        (("balance scale", "tug of war", "tug-of-war"), "v007"),
        (("battery", "fuel gauge"), "v008"),
        (("checklist", "pipeline"), "v009"),
        (("minimalist", "calm focus"), "v010"),
        (("histogram", "bar chart"), "v011"),
        (("leaderboard",), "v012"),
        (("scatter", "quadrant"), "v013"),
        (("donut",), "v014"),
        (("sparkline", "time series"), "v015"),
        (("heatmap",), "v016"),
        (("bullet chart", "bullet gauge"), "v017"),
        (("streamgraph", "stacked stream"), "v018"),
        (("sankey",), "v019"),
        (("treemap",), "v020"),
        (("subway", "metro"), "v021"),
        (("air traffic", "atc", "radar"), "v022"),
        (("skyline",), "v023"),
        (("solar system", "orrery", "planet"), "v024"),
        (("equalizer", "mixer", "audio vu"), "v025"),
        (("ecg", "heartbeat", "hospital"), "v026"),
        (("sonar", "submarine"), "v027"),
        (("doppler",), "v028"),
        (("pachinko", "pinball"), "v029"),
        (("conveyor", "factory"), "v030"),
        (("layer tower", "3d tower", "stack of layers"), "v041"),
        (("dna", "double helix", "3d helix"), "v042"),
        (("cityscape", "3d city", "3d bars"), "v043"),
        (("constellation arena", "star map"), "v044"),
        (("crystal prism", "3d prism"), "v045"),
        (("gyroscope",), "v046"),
        (("highway", "tunnel"), "v047"),
        (("voxel", "data cube", "tensor cube"), "v048"),
        (("waterfall", "tau lake", "terrain", "mountain"), "v049"),
        (("command dome", "radar dome"), "v050"),
        (("barycentric", "triangle simplex"), "v052"),
        (("moment rose", "polar rose"), "v053"),
        (("sha-384 chain", "hash chain"), "v060"),
        (("1985", "gem teal", "digital research"), "v061"),
        (("sm124", "atari", "monochrome"), "v062"),
        (("amber", "vt220"), "v063"),
        (("oscilloscope", "tektronix"), "v064"),
        (("blueprint", "cyanotype"), "v065"),
        (("3270", "mainframe"), "v066"),
        (("presentation team",), "v067"),
        (("8-bit", "pixel", "arcade"), "v068"),
        (("nixie",), "v069"),
        (("punch card", "punch-card"), "v070"),
        (("archival bone", "light paper"), "v071"),
        (("nature", "scientific reports"), "v072"),
        (("swiss",), "v073"),
        (("high contrast", "high-contrast", "wcag"), "v074"),
        (("colorblind", "okabe"), "v075"),
        (("large print", "large-print"), "v076"),
        (("newspaper", "broadsheet"), "v077"),
        (("tufte",), "v078"),
        (("flashcard",), "v079"),
        (("nordic",), "v080"),
        (("cern", "calorimeter", "atlas detector"), "v081"),
        (("spectrum analyzer", "rf waterfall"), "v082"),
        (("logic analyzer",), "v083"),
        (("cockpit", "horizon", "pfd"), "v084"),
        (("seismograph",), "v085"),
        (("smith chart",), "v086"),
        (("flir", "ironbow"), "v087"),
        (("packet", "network bus"), "v088"),
        (("zipf", "bode"), "v089"),
        (("mission control", "nasa"), "v090"),
        (("tree ring", "botanical"), "v091"),
        (("stained glass", "rose window"), "v092"),
        (("pond", "ripple"), "v093"),
        (("nebula", "starfield"), "v094"),
        (("origami",), "v095"),
        (("cymatic", "chladni"), "v096"),
        (("kintsugi",), "v097"),
        (("jellyfish", "bioluminescent"), "v098"),
        (("zen", "sand garden", "karesansui"), "v099"),
        (("swellmark", "optical prism"), "v100"),
    )
    for keys, vid in keyword_map:
        if any(k in low for k in keys):
            return VARIANTS_BY_ID[vid]
    return None


# Grounded 0-token glossary for every control, 3D assembly, circuit, slice, and tab inside the Observatory.
TOMOGRAPHY_ELEMENT_GLOSSARY: dict[str, dict[str, str]] = {
    "attn_hemi": {
        "title": "Multi-Head Attention Hemisphere (Q / K / V / O)",
        "plain": (
            "The left half of the 3D neural view represents Self-Attention: the part of an AI model that looks back "
            "across your prompt to decide which earlier words matter most right now."
        ),
        "why": (
            "Attention heads power context retrieval, copying facts from your prompt, and spotting contradictions. "
            "When attention loses track of key clues, models make context errors."
        ),
        "technical": "Tensors: self_attn.{q_proj, k_proj, v_proj, o_proj} across all decoder layers.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.attnHemi)",
    },
    "mlp_hemi": {
        "title": "SwiGLU MLP / Feed-Forward Hemisphere",
        "plain": (
            "The right half of the 3D neural view represents the MLP (Feed-Forward) network: the part of the model "
            "that mixes patterns and looks up stored factual associations learned during training."
        ),
        "why": (
            "Roughly two-thirds of a Transformer's weights live here. Quantization cliffs (like Counterexample F14 "
            "in Q4_0) often degrade MLP weight precision first."
        ),
        "technical": "Tensors: mlp.{gate_proj, up_proj, down_proj} with SwiGLU activation.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.mlpHemi)",
    },
    "residual_spine": {
        "title": "Central Residual Stream & RMSNorm Spine",
        "plain": (
            "The white central column is the model's main information highway. Every layer reads from this spine "
            "and adds a small update back onto it without erasing earlier thoughts."
        ),
        "why": (
            "Because updates are additive (x_{l+1} = x_l + Attn + MLP), early evidence can travel cleanly all the "
            "way to the final answer."
        ),
        "technical": "x_{l+1} = x_l + Attn(RMSNorm(x_l)) + MLP(RMSNorm(x_l)); midline X = 0.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.spine)",
    },
    "layers": {
        "title": "Transformer Layer Rings & Subcortical Head Clusters",
        "plain": (
            "Each colored horizontal ring represents a processing floor (layer) of the neural network, stacked from "
            "early word grammar at the bottom up to complex reasoning near the top."
        ),
        "why": (
            "Watching how sharpness Phi_4 climbs from bottom layers to top layers (the Logit Lens) reveals when "
            "the model actually locks onto its answer."
        ),
        "technical": "Stacked decoder blocks L0..L_{N-1}; blue nodes = attention heads, pink nodes = MLP feature banks.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.layers)",
    },
    "kv_cache": {
        "title": "KV-Cache Memory Reservoir",
        "plain": (
            "The glowing sapphire arches inside the center represent the model's short-term working memory: "
            "previously processed prompt tokens saved so the model does not have to recompute them."
        ),
        "why": (
            "Long conversations fill up this memory reservoir. Reusing cached prompt prefixes makes local AI "
            "replies dramatically faster."
        ),
        "technical": "Tensor state: past_key_values[0..L-1] per KV-head (Grouped-Query Attention).",
        "source": "src/caustic/tomography_assets/tomography.js (groups.kvCache)",
    },
    "embed_rope": {
        "title": "Token Embedding Base & RoPE Phase Helix",
        "plain": (
            "The violet base and double-helix stem at the bottom represent how raw words enter the model and get "
            "stamped with their exact position order in the sentence."
        ),
        "why": (
            "Without positional phase tags (RoPE), a model could not tell 'dog bites man' from 'man bites dog'."
        ),
        "technical": "model.embed_tokens.weight + Rotary Positional Embedding (RoPE) complex rotation.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.ropeBase)",
    },
    "lm_head": {
        "title": "lm_head Unembedding Crown & Output Probability Simplex",
        "plain": (
            "The golden crown at the top is where the model converts its internal state into concrete next-word "
            "probabilities. Floating orbs above the crown show the top candidate answers."
        ),
        "why": (
            "Gold/blue orbs rise above your threshold tau and count toward A_tau(p). If 2+ bright orbs compete, "
            "the model has Multi-Modal Support (genuine uncertainty) and should gather more evidence."
        ),
        "technical": "lm_head.weight -> softmax(logits); exposes A_tau(p), Phi_4(p) = M_4^(1/4), and entropy H.",
        "source": "src/caustic/tomography_assets/tomography.js (groups.simplexCrown)",
    },
    "halbwachs_collar": {
        "title": "Halbwachs Safety Interlock Collar (C0 / C1 / C2)",
        "plain": (
            "The glowing ring around the upper crown is GEM's real-time safety brake: green (C0_READY) means normal "
            "verified operation, amber (C1_ESCALATED) means elevated uncertainty, and red (C2_CONTAINED) means a "
            "safety boundary stopped or contained the run."
        ),
        "why": (
            "Modeled on Halbwachs (1993) synchronous safety observers, this controller runs in bounded time with "
            "a pre-delay so feedback loops can never spin out of control."
        ),
        "technical": "Deterministic 3-state automaton (C0_READY -> C1_ESCALATED -> C2_CONTAINED) with past-time observers.",
        "source": "src/caustic/cot_preempt.py / tomography.js (interlockMesh)",
    },
    "circuit": {
        "title": "Functional Inference Circuit Pathway",
        "plain": (
            "Glowing tubes trace live signal paths through the model, and moving white sparks visualize token "
            "information traveling along the active pathway."
        ),
        "why": (
            "Toggle individual circuits on the left dock (Residual Forward, Induction Heads, Preemption Gate, "
            "McNemar Flips, or Security & Taint Firewall) to isolate specific behaviors."
        ),
        "technical": "5 selectable Bezier/CatmullRom functional circuit overlays.",
        "source": "src/caustic/tomography_assets/tomography.js (circuitGroups)",
    },
    "model_beacon": {
        "title": "Active Session Model Orbital Beacon",
        "plain": (
            "Each glowing sphere orbiting the floor represents a real AI model observed in your current GEM session. "
            "Click any sphere to inspect that model's exact stats and geometry."
        ),
        "why": (
            "GEM tracks multiple model families side by side (for example Qwen, Gemma, Nemotron, DeepSeek, and "
            "hosted agents) so cross-family disagreements stand out immediately."
        ),
        "technical": "Orbital constellation scaled by trace count; strictly labels gamma_ID=1 vs gamma_ID=0.",
        "source": "src/caustic/tomography_assets/tomography.js (rebuildModelConstellation)",
    },
    "slice_axial": {
        "title": "Axial Slice (Z): Layer x Head Activation Map",
        "plain": (
            "A flat 2D top-down cross-section showing activity across layers (rows) and heads (columns). "
            "Click anywhere on this square to slide the 3D cutting plane to that exact slice."
        ),
        "why": (
            "When PyTorch :8080 white-box probing is active (gamma_ID=1), this displays real 24x24 weight/attention "
            "matrices; otherwise it displays the session structural telemetry profile (gamma_ID=0)."
        ),
        "technical": "Synchronized 16x16 / 24x24 Axial Z plane projected onto frameAx.",
        "source": "src/caustic/gem_tomography_engine.py (_build_three_plane_slices)",
    },
    "slice_coronal": {
        "title": "Coronal Slice (Y): Step x Output Simplex",
        "plain": (
            "A front-facing 2D heatmap where each row is a recent AI step and each column is a ranked answer choice. "
            "The pink dashed line shows your tau threshold."
        ),
        "why": (
            "Click left or right on this square to adjust threshold tau directly and see which candidate probabilities "
            "stay bright above the cutoff."
        ),
        "technical": "Synchronized Step x Top-K Simplex matrix with live tau cutoff cursor.",
        "source": "src/caustic/gem_tomography_engine.py (_build_three_plane_slices)",
    },
    "slice_sagittal": {
        "title": "Sagittal Slice (X): Model x Case Outcome Matrix",
        "plain": (
            "A side-view 2D grid comparing every active model (rows) against test cases (columns). Bright spots "
            "highlight errors, preemptions, or security alerts."
        ),
        "why": (
            "Lets you spot cross-family discordant cases (where one model gets a question right and another misses) "
            "without opening the raw table."
        ),
        "technical": "Synchronized Model x Case outcome matrix projected onto frameSag.",
        "source": "src/caustic/gem_tomography_engine.py (_build_three_plane_slices)",
    },
    "slider_tau": {
        "title": "Metacognition Threshold Slider (tau)",
        "plain": (
            "Sets the minimum probability bar (for example 12%) an answer must beat to count as a serious contender. "
            "Lower tau includes more long-shot options; higher tau keeps only strong favorites."
        ),
        "why": (
            "Accessible Volume A_tau(p) counts how many options beat tau. When A_tau >= 2, the AI is genuinely "
            "uncertain between multiple viable choices and should gather more evidence."
        ),
        "technical": "A_tau(p) = |{x : p(x) > tau}|; default tau = 0.12.",
        "source": "src/caustic/gem_tomography_engine.py (compute_simplex_metrics)",
    },
    "raw_drawer": {
        "title": "Collapsible Raw Rows Drawer",
        "plain": (
            "Opens or hides the full spreadsheet-style table of every raw trace event directly underneath the visual "
            "observatory."
        ),
        "why": (
            "Gives you instant drill-down from high-level visuals right into exact SHA-384 signed trace rows, "
            "Repeater replay, Fuzzer scans, and Merge synthesis."
        ),
        "technical": "Controls CausticWindow.toggle_bp_raw_drawer() via /api/ui-action.",
        "source": "src/caustic/gtk_app.py (toggle_bp_raw_drawer)",
    },
    "copilot": {
        "title": "Zoe 3D Telemetry Co-Pilot (0 Cloud Tokens)",
        "plain": (
            "A local, instant assistant built right into the Observatory. Type plain requests like 'make it simpler', "
            "'subway map', 'glass x-ray', 'explode layers', or 'show preemptions' and Zoe steers the view for you."
        ),
        "why": (
            "Runs 100% locally at 0 cloud tokens using verified session telemetry, never inventing numbers."
        ),
        "technical": "POST /api/ask -> gem_tomography_engine.answer_tomography_question().",
        "source": "src/caustic/gem_tomography_engine.py (answer_tomography_question)",
    },
    "variant_picker": {
        "title": "100 Visual Telemetry Variants Switcher",
        "plain": (
            "Lets you switch the Live Telemetry view between 100 completely different visual styles: from Level-1 "
            "plain-English traffic lights and scorecards to subway maps, radar scopes, 3D towers, CERN detectors, "
            "retro 1985 GEM screens, and the sculpted 3D brain."
        ),
        "why": (
            "Every person understands live AI data differently. All 100 views read the exact same live SHA-384 "
            "telemetry stream, so you can pick whichever visual feels clearest to you."
        ),
        "technical": "10 families x 10 variants (v001..v100) across 2D Canvas, 3D Brain, and 3D Geometry engines.",
        "source": "src/caustic/gem_tomography_variants.py",
    },
}


def explain_tomography_target(
    target: Mapping[str, Any],
    snapshot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a crisp, 0-token, plain-English + live-data explanation for any right-clicked target."""
    kind = str(target.get("kind") or "element").strip().lower()
    key = str(target.get("key") or "").strip().lower()
    label = str(target.get("label") or "").strip()
    variant_id = str(target.get("variant_id") or "").strip().lower()
    selected_text = str(target.get("selected_text") or "").strip()
    custom_plain = str(target.get("plain") or "").strip()
    custom_detail = str(target.get("detail") or "").strip()
    model_id = str(target.get("model_id") or "").strip()

    snap = snapshot or {}
    active_model = snap.get("active_model") or {}
    simplex = snap.get("active_simplex") or {}
    counts = snap.get("counts") or {}
    halb = snap.get("halbwachs") or {}
    tau = float(snap.get("tau") or 0.12)

    title = label or "Model Tomography Element"
    plain = custom_plain
    why = ""
    technical = custom_detail
    source = "src/caustic/tomography_assets/tomography.js"

    # 1. Exact glossary match on key
    if key in TOMOGRAPHY_ELEMENT_GLOSSARY:
        g = TOMOGRAPHY_ELEMENT_GLOSSARY[key]
        title = label or g["title"]
        plain = plain or g["plain"]
        why = g["why"]
        technical = technical or g["technical"]
        source = g["source"]
    elif kind == "variant" or (variant_id and kind in ("stage", "variant_card", "canvas")):
        v = find_variant(variant_id or key)
        if v is not None:
            title = f"View #{v['number']:02d}: {v['name']}"
            plain = plain or f"{v['plain_english']} ({v['clarity_label']}.)"
            why = f"Best for: {v['best_for']}. Right-click any gauge or element inside this view to inspect its live numbers, or switch among all 100 views anytime."
            technical = f"Variant {v['id']} | Family: {v['family_name']} | Engine: {v['engine']} | Renderer: {v['renderer']}"
            source = "src/caustic/gem_tomography_variants.py"
    elif kind == "model" and model_id:
        m = next((x for x in (snap.get("models") or []) if x.get("id") == model_id), None)
        title = f"Active Model: {model_id}"
        if m:
            score_s = f"{m.get('accuracy_pct', 0)}% verified ({m.get('correct', 0)}/{m.get('scored', 0)})" if m.get("has_score") else f"{m.get('events', 0)} live events recorded"
            plain = (
                f"{model_id} ({m.get('family', 'AI Model')}) is an active model tracked in this GEM session. "
                f"Status: {score_s}, mean A_tau={m.get('mean_a_tau', 0)}, mean Phi_4={m.get('mean_phi4', 0)}."
            )
            why = (
                f"Epistemic honesty tier: {m.get('tier', 'gamma_ID=0')} (gamma_ID={m.get('gamma_id_weights', 0)}). "
                "Hosted or GGUF models report output probabilities/telemetry, while local PyTorch :8080 exposes live internal weights."
            )
            technical = f"L={m.get('num_layers')} H={m.get('num_heads')} KV={m.get('kv_heads')} d={m.get('hidden_dim')} quant={m.get('quant')}"
        else:
            plain = f"Model beacon for {model_id}. Click it to switch the active telemetry lens onto this model."
            why = "Lets you compare calibration and errors across multiple model families."
        source = "src/caustic/gem_tomography_engine.py (build_tomography_snapshot)"
    elif kind == "token":
        title = label or "Output Probability Candidate Token"
        plain = (
            f"{label or 'This floating orb'} represents one candidate answer the model considered at the output head. "
            f"Bigger, brighter orbs carry higher probability mass; options above tau={tau:.2f} count toward A_tau(p)."
        )
        why = (
            "If only 1 orb is large (A_tau=1), the model is decisive. If 2+ orbs beat tau (A_tau>=2), the model has "
            "Multi-Modal Support and is genuinely split between answers."
        )
        technical = f"Current active simplex: A_tau={simplex.get('a_tau', 0)}, Phi_4={simplex.get('phi4', 0)}, H={simplex.get('entropy_bits', 0)} bits."
        source = "src/caustic/gem_tomography_engine.py (compute_simplex_metrics)"
    elif kind == "hit_region" and custom_plain:
        title = label or "Telemetry Gauge"
        why = (
            "This live readout updates directly from GEM's SHA-384 session ledger with zero fabricated metrics. "
            "Click 'Ask AI Agent' below if you want a deeper walkthrough of this exact run."
        )
        source = "src/caustic/tomography_assets/tomography_variants.js"
    else:
        # Keyword fallback on label / selected text
        probe = f"{label} {selected_text} {key}".lower()
        if any(w in probe for w in ("a_tau", "atau", "tau", "accessible volume", "superlevel")):
            g = TOMOGRAPHY_ELEMENT_GLOSSARY["slider_tau"]
            title = label or "Accessible Volume A_tau(p)"
            plain = plain or g["plain"]
            why = g["why"]
            technical = technical or g["technical"]
        elif any(w in probe for w in ("phi_4", "phi4", "sharpness", "m_4")):
            title = label or "Quartic Sharpness Phi_4(p) = M_4^(1/4)"
            plain = (
                "Measures how tightly concentrated the model's probability mass is on a single answer (from 0 = totally "
                "flat uncertainty up to 1.0 = 100% locked onto one choice)."
            )
            why = (
                "High Phi_4 on a wrong answer is an Overconfident Error (calibration failure) -- the exact hazard GEM "
                "is built to catch before acting on bad outputs."
            )
            technical = "Phi_4(p) = (sum_x p(x)^4)^(1/4) in [0, 1]; immune to the Shannon tau -> 0+ noise pole."
        elif any(w in probe for w in ("halbwachs", "preempt", "c0_ready", "c1_escalated", "c2_contained", "safety")):
            g = TOMOGRAPHY_ELEMENT_GLOSSARY["halbwachs_collar"]
            title = label or g["title"]
            plain = plain or g["plain"]
            why = g["why"]
            technical = technical or g["technical"]
        elif any(w in probe for w in ("mcnemar", "discord", "flip")):
            title = label or "Cross-Family Discordance (McNemar Pairs)"
            plain = (
                "Counts test questions where two different AI models disagreed -- one got it right while the other "
                "missed."
            )
            why = "Cross-family disagreement is one of the strongest real-time signals to trigger Selective Abstention."
            technical = f"Current session discordant pairs: {counts.get('discordant', 0)}."
        elif any(w in probe for w in ("8080", "white-box", "whitebox", "gamma_id", "gguf", "q4_0", "f14")):
            title = label or "Epistemic White-Box Tier & Quantization"
            plain = (
                "GEM strictly separates black-box/logprob telemetry (gamma_ID=0) from genuine local PyTorch :8080 "
                "internal weight probing (gamma_ID=1), and tracks quantization accuracy cliffs like Counterexample F14."
            )
            why = "Ensures you always know whether a readout comes from real internal weights or output behavior alone."
            technical = "Theorem 1 (gamma_ID=0 non-identifiability through APIs) | F14 (Q4_0 ~0.091 vs F16 >0.999 LoRA cosine)."
        elif any(w in probe for w in ("raw rows", "drawer", "ledger", "table")):
            g = TOMOGRAPHY_ELEMENT_GLOSSARY["raw_drawer"]
            title = label or g["title"]
            plain = plain or g["plain"]
            why = g["why"]
            technical = technical or g["technical"]
        elif any(w in probe for w in ("variant", "100 ", "simple view", "gallery")):
            g = TOMOGRAPHY_ELEMENT_GLOSSARY["variant_picker"]
            title = label or g["title"]
            plain = plain or g["plain"]
            why = g["why"]
            technical = technical or g["technical"]
        else:
            title = label or selected_text[:64] or "Model Tomography Control"
            plain = plain or (
                f"Interactive control inside GEM's Live Model Tomography Observatory ({title}). "
                "Use it to slice, re-render, or inspect live session telemetry."
            )
            why = (
                "If this view feels dense, click 'Switch to Simple View (#01)' below or browse all 100 visual variants "
                "for a plain-English layout, or click 'Ask AI Agent' for a tailored walkthrough."
            )
            technical = technical or f"Active model: {active_model.get('id', 'standby')} | Active view: {variant_id or DEFAULT_VARIANT_ID}"

    # Live numbers block grounded in current snapshot
    live_readout = (
        f"Live right now: Model={active_model.get('id', 'standby')} | "
        f"A_tau={simplex.get('a_tau', 0)} (at tau={tau:.2f}) | "
        f"Phi_4={float(simplex.get('phi4') or 0.0):.3f} | "
        f"Safety={halb.get('state', 'C0_READY')} | "
        f"Events={counts.get('all', 0)}"
    )

    # Guarantee zero U+2014 em dashes across every output string
    def _clean(s: str) -> str:
        return str(s or "").replace("\u2014", " - ").replace("--", " - ").strip()

    return {
        "ok": True,
        "title": _clean(title),
        "kind": kind,
        "key": key,
        "variant_id": variant_id or DEFAULT_VARIANT_ID,
        "plain_english": _clean(plain),
        "live_readout": _clean(live_readout),
        "why_it_matters": _clean(why),
        "technical": _clean(technical),
        "source": _clean(source),
        "selected_text": _clean(selected_text[:240]),
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }


__all__ = [
    "CLARITY_LABELS",
    "DEFAULT_VARIANT_ID",
    "SIMPLEST_VARIANT_ID",
    "TOMOGRAPHY_ELEMENT_GLOSSARY",
    "TOMOGRAPHY_VARIANTS",
    "VARIANTS_BY_ID",
    "VARIANTS_CONTRACT",
    "VARIANT_FAMILIES",
    "explain_tomography_target",
    "find_variant",
    "get_variants_catalog",
    "match_variant_from_question",
]
