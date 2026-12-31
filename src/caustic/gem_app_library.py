"""Curated GEM / CP/M Application Library Shelf, On-Screen Tutorials & Live Bus View.

Clean-room Pillar 13 module organizing all GEM Workbench instruments and verified
SpeedStart `.gemss.zip` portable bundles into 4 task shelves:
  1. Data & Telemetry (`live`, `dashboard`, `graphs`, `optics`, `sunburst`,
     `discordance`, `evaluate`)
  2. Publishing & Graphics (`wordchart`, `decks`, `publisher`, `artline`,
     `draw`, `scan`, `first_word`)
  3. Kernel & Debug (`systat`, `sid_debug`, `automaton`, `browser`, `intercept`)
  4. Safety & Evals (`evals`, `models`, `repeater`, `fuzzer`, `attest`, `ptq_audit`)

Includes:
  - 5 built-in 5-step interactive On-Screen Tutorials (`speedstart_exchange`,
    `publisher_brochure`, `sid_passpoints`, `access_btree`, `cdos_v86`),
    inspired by SELECT's 1983 On-Screen Tutorial.
  - Pure-Python headless-safe `AppLibraryModel` with automatic `.gemss.zip`
    bundle discovery & SHA-384 verification, shelf/query filtering, tutorial
    stepping, and live `SpeedStartBus` link inspection.
  - Theme-neutral GTK3 `GemAppLibraryView` (lazy GTK3 import, zero hardcoded
    surface hexes, zero `background-color` rules) presenting jewel-box shelf
    cards, 1-click launch callbacks, live `SpeedStartBus` channel table,
    `.gemss.zip` verifier control, and interactive On-Screen Tutorial stepper.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import pathlib
import threading
from typing import Any, Callable, Mapping, Sequence

from .speedstart_bundle import (
    CONSTITUTIONAL_FLAGS,
    DEFAULT_BUS_TOPICS,
    SpeedStartBus,
    verify_speedstart_bundle,
)

APP_LIBRARY_CONTRACT: str = "gem-app-library/v1.0"

# Strictly theme-neutral GTK3 CSS: zero `background-color` and zero hardcoded hexes.
APP_LIBRARY_CSS: str = """
.gem-lib-root {
    padding: 8px;
}
.gem-lib-bar {
    padding: 4px 2px 6px 2px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-lib-shelf-btn {
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-lib-shelf-btn:checked,
.gem-lib-shelf-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.34);
}
.gem-lib-card {
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-lib-title {
    font-weight: 700;
    font-size: 13px;
}
.gem-lib-badge {
    font-family: monospace;
    font-size: 10px;
    opacity: 0.80;
}
.gem-lib-desc {
    font-size: 11px;
    opacity: 0.88;
}
.gem-lib-panel {
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-lib-mono {
    font-family: monospace;
    font-size: 11px;
}
"""


@dataclass(frozen=True)
class LibraryShelfSpec:
    """Task-oriented jewel-box shelf grouping built-in and SpeedStart apps."""

    shelf_id: str
    title: str
    subtitle: str
    accent: str
    app_ids: tuple[str, ...]


@dataclass(frozen=True)
class LibraryAppEntry:
    """Catalog entry for a built-in GEM instrument or verified SpeedStart bundle."""

    app_id: str
    title: str
    shelf_id: str
    shelf_title: str
    summary: str
    source: str = "builtin"
    version: str = "2.5.0"
    bus_publishes: tuple[str, ...] = ()
    bus_subscribes: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    bundle_path: str = ""
    bundle_sha384: str = ""
    verified: bool = True
    verification_errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["bus_publishes"] = list(self.bus_publishes)
        d["bus_subscribes"] = list(self.bus_subscribes)
        d["keywords"] = list(self.keywords)
        d["verification_errors"] = list(self.verification_errors)
        return d


@dataclass(frozen=True)
class OnScreenTutorialStep:
    """Single guided step in an interactive On-Screen Tutorial."""

    step_number: int
    title: str
    target_app: str
    instruction: str
    bus_topic: str = ""
    expected_outcome: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OnScreenTutorial:
    """Five-step guided workflow inspired by SELECT's 1983 On-Screen Tutorial."""

    tutorial_id: str
    title: str
    shelf_id: str
    summary: str
    steps: tuple[OnScreenTutorialStep, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tutorial_id": self.tutorial_id,
            "title": self.title,
            "shelf_id": self.shelf_id,
            "summary": self.summary,
            "step_count": len(self.steps),
            "steps": [s.to_dict() for s in self.steps],
        }


# ---------------------------------------------------------------------------
# 4 Curated Task Shelves & Built-In GEM / CP/M Application Catalog
# ---------------------------------------------------------------------------

LIBRARY_SHELVES: tuple[LibraryShelfSpec, ...] = (
    LibraryShelfSpec(
        shelf_id="data_telemetry",
        title="Data & Telemetry",
        subtitle="Inference trace ledgers, distributional geometry, charts, and SHA-384 audits.",
        accent="blue",
        app_ids=("live", "dashboard", "graphs", "optics", "sunburst", "discordance", "evaluate"),
    ),
    LibraryShelfSpec(
        shelf_id="publishing_graphics",
        title="Publishing & Graphics",
        subtitle="Presentation decks, desktop publishing, vector drawing, halftones, and manuscripts.",
        accent="blue",
        app_ids=("wordchart", "decks", "publisher", "artline", "draw", "scan", "first_word"),
    ),
    LibraryShelfSpec(
        shelf_id="kernel_debug",
        title="Kernel & Debug",
        subtitle="Bicameral OS monitor, symbolic passpoint debugger, Mealy safety controller, and proxy.",
        accent="blue",
        app_ids=("systat", "sid_debug", "automaton", "browser", "intercept"),
    ),
    LibraryShelfSpec(
        shelf_id="safety_evals",
        title="Safety & Evals",
        subtitle="Calibration benchmarks, model rack, white-box probes, security audits, and PTQ cliffs.",
        accent="pink",
        app_ids=("evals", "models", "repeater", "fuzzer", "attest", "ptq_audit"),
    ),
)

SHELF_BY_ID: dict[str, LibraryShelfSpec] = {s.shelf_id: s for s in LIBRARY_SHELVES}
SHELF_TITLE_TO_ID: dict[str, str] = {s.title.lower(): s.shelf_id for s in LIBRARY_SHELVES}

_CATEGORY_ALIASES: dict[str, str] = {
    "data_telemetry": "data_telemetry",
    "data & telemetry": "data_telemetry",
    "telemetry": "data_telemetry",
    "data": "data_telemetry",
    "analytics": "data_telemetry",
    "publishing_graphics": "publishing_graphics",
    "publishing & graphics": "publishing_graphics",
    "publishing": "publishing_graphics",
    "graphics": "publishing_graphics",
    "media": "publishing_graphics",
    "kernel_debug": "kernel_debug",
    "kernel & debug": "kernel_debug",
    "kernel": "kernel_debug",
    "debug": "kernel_debug",
    "system": "kernel_debug",
    "safety_evals": "safety_evals",
    "safety & evals": "safety_evals",
    "safety": "safety_evals",
    "evals": "safety_evals",
    "security": "safety_evals",
}

BUILTIN_LIBRARY_APPS: tuple[LibraryAppEntry, ...] = (
    # ---- Shelf 1: Data & Telemetry ----
    LibraryAppEntry(
        app_id="live",
        title="Model Tomography",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="3D Model Tomography Observatory (homage to Dorothy McEwen Kildall), live simplex slicing, and collapsible raw-rows drawer.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("access.records",),
        keywords=("tomography", "live", "weights", "3d", "dorothy", "traces", "ledger", "compare", "inspector", "telemetry"),
    ),
    LibraryAppEntry(
        app_id="dashboard",
        title="Overview Workbench",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="Session scoreboard, archive browser, and full-height diagnostic studio.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("dashboard", "overview", "scoreboard", "sessions", "archive"),
    ),
    LibraryAppEntry(
        app_id="graphs",
        title="Graph Gallery",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="10-type interactive chart gallery (Pie, Line, Area, Scatter, Bar, 3D, Map) on live telemetry.",
        bus_publishes=("graph.dataset",),
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("graphs", "charts", "gallery", "dataset", "plot", "export"),
    ),
    LibraryAppEntry(
        app_id="optics",
        title="Diagnostics & Simplex",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="Output Distribution Simplex, A_tau(p) trajectory, and Phi_4 quartic sharpness.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("telemetry.session",),
        keywords=("diagnostics", "simplex", "a_tau", "phi4", "logprob", "distribution"),
    ),
    LibraryAppEntry(
        app_id="sunburst",
        title="Baobab Sunburst",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="Hierarchical 6-color telemetry sunburst drilldown across absorbed sessions.",
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("sunburst", "baobab", "hierarchy", "drilldown", "telemetry"),
    ),
    LibraryAppEntry(
        app_id="discordance",
        title="Discordance Matrix",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="Cross-Family Discordance Matrix and McNemar exact discordant pairs.",
        bus_publishes=("graph.dataset",),
        bus_subscribes=("telemetry.session",),
        keywords=("discordance", "mcnemar", "matrix", "cross-family", "compare"),
    ),
    LibraryAppEntry(
        app_id="evaluate",
        title="Session Evaluator",
        shelf_id="data_telemetry",
        shelf_title="Data & Telemetry",
        summary="Deterministic 0-token Session Evaluator: SHA-384 chain audit and Pareto routing.",
        bus_publishes=("access.records",),
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("evaluate", "sha384", "pareto", "auroc", "audit", "report"),
    ),
    # ---- Shelf 2: Publishing & Graphics ----
    LibraryAppEntry(
        app_id="wordchart",
        title="Wordchart Studio",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="6 switchable templates, 2-column decimal ruler, outlines, graph embeds, and Handout PDF.",
        bus_publishes=("publisher.doc",),
        bus_subscribes=("graph.dataset", "telemetry.session"),
        keywords=("wordchart", "templates", "handout", "pdf", "outline", "brief"),
    ),
    LibraryAppEntry(
        app_id="decks",
        title="Presentation Decks",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="Multi-visual deck organizer, fountain backgrounds, slide show, 4-Up PDF, and SHA-384 archive.",
        bus_publishes=("publisher.doc",),
        bus_subscribes=("graph.dataset", "draw.figure", "scan.bitmap"),
        keywords=("decks", "presentation", "slideshow", "mosaic", "archive", "output"),
    ),
    LibraryAppEntry(
        app_id="publisher",
        title="Desktop Publisher",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="Multi-column brochure and technical sheet layout linked live to charts, drawings, and scans.",
        bus_publishes=("publisher.doc",),
        bus_subscribes=("graph.dataset", "draw.figure", "scan.bitmap", "publisher.doc"),
        keywords=("publisher", "brochure", "columns", "layout", "typeset", "print"),
    ),
    LibraryAppEntry(
        app_id="artline",
        title="Artline Vectors",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="Bezier vector illustration studio with deterministic Cairo and SVG vector export.",
        bus_publishes=("draw.figure",),
        bus_subscribes=("graph.dataset",),
        keywords=("artline", "bezier", "vector", "illustration", "svg", "cairo"),
    ),
    LibraryAppEntry(
        app_id="draw",
        title="GEM Draw",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="Structured monochrome diagram and schematic editor feeding live figures onto the bus.",
        bus_publishes=("draw.figure",),
        bus_subscribes=("telemetry.session",),
        keywords=("draw", "diagram", "schematic", "vector", "figure", "halbwachs"),
    ),
    LibraryAppEntry(
        app_id="scan",
        title="GEM Scan",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="1-bit halftone and grayscale bitmap acquisition with deterministic SHA-384 provenance.",
        bus_publishes=("scan.bitmap",),
        bus_subscribes=(),
        keywords=("scan", "bitmap", "halftone", "raster", "image", "sm124"),
    ),
    LibraryAppEntry(
        app_id="first_word",
        title="1st Word Plus",
        shelf_id="publishing_graphics",
        shelf_title="Publishing & Graphics",
        summary="Structured technical manuscript and report editor with live linked tables and figures.",
        bus_publishes=("publisher.doc",),
        bus_subscribes=("access.records", "draw.figure", "graph.dataset"),
        keywords=("first_word", "word", "manuscript", "document", "report", "text"),
    ),
    # ---- Shelf 3: Kernel & Debug ----
    LibraryAppEntry(
        app_id="systat",
        title="SYSTAT Monitor",
        shelf_id="kernel_debug",
        shelf_title="Kernel & Debug",
        summary="Bicameral OS monitor for processes, MX mutexes, VCMODE consoles, BDOS locks, and KVM 8086.",
        bus_publishes=("telemetry.session", "access.records"),
        bus_subscribes=("telemetry.session",),
        keywords=("systat", "mpmstat", "kernel", "processes", "mx", "vcmode", "kvm"),
    ),
    LibraryAppEntry(
        app_id="sid_debug",
        title="SID Debugger",
        shelf_id="kernel_debug",
        shelf_title="Kernel & Debug",
        summary="Symbolic Instruction Debugger with passpoint counters, register inspection, and trace replay.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("sid", "debugger", "passpoint", "trace", "breakpoint", "symbols"),
    ),
    LibraryAppEntry(
        app_id="automaton",
        title="Halbwachs Automaton",
        shelf_id="kernel_debug",
        shelf_title="Kernel & Debug",
        summary="Synchronous 6->3 Mealy safety controller with past-time observers and loop preemption.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("telemetry.session",),
        keywords=("automaton", "halbwachs", "mealy", "preempt", "safety", "observer"),
    ),
    LibraryAppEntry(
        app_id="browser",
        title="Browser",
        shelf_id="kernel_debug",
        shelf_title="Kernel & Debug",
        summary="Native isolated WebKit2GTK Browser wired directly to $GEM_SESSION.",
        bus_subscribes=("publisher.doc",),
        keywords=("browser", "webkit", "sandbox", "web", "inspect"),
    ),
    LibraryAppEntry(
        app_id="intercept",
        title="Inference Proxy",
        shelf_id="kernel_debug",
        shelf_title="Kernel & Debug",
        summary="Pause, inspect, mutate, forward, or drop live loopback LLM proxy calls on 127.0.0.1:8790.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=(),
        keywords=("intercept", "proxy", "8790", "gateway", "http", "pause"),
    ),
    # ---- Shelf 4: Safety & Evals ----
    LibraryAppEntry(
        app_id="evals",
        title="Evals & Calibration",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Evaluations & Calibration, Runtime Safety & Auditing, and Inference Gateway controls.",
        bus_publishes=("telemetry.session", "graph.dataset"),
        bus_subscribes=("telemetry.session", "access.records"),
        keywords=("evals", "benchmarks", "calibration", "auditing", "gateway"),
    ),
    LibraryAppEntry(
        app_id="models",
        title="Model Rack",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Local Ollama, llama.cpp, and Hugging Face model rack with logprob capability probes.",
        bus_publishes=("access.records",),
        bus_subscribes=(),
        keywords=("models", "rack", "ollama", "gguf", "logprobs", "weights"),
    ),
    LibraryAppEntry(
        app_id="repeater",
        title="Probe Repeater",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Edit prompts, models, and tau thresholds to replay white-box distribution probes side by side.",
        bus_publishes=("telemetry.session",),
        bus_subscribes=("telemetry.session",),
        keywords=("repeater", "replay", "probe", "compare", "tau", "logprob"),
    ),
    LibraryAppEntry(
        app_id="fuzzer",
        title="Security Fuzzer",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Active security scanner running garak sweeps, 0-peer Seismograph, and 4-layer vetting.",
        bus_publishes=("telemetry.session", "access.records"),
        bus_subscribes=("telemetry.session",),
        keywords=("fuzzer", "garak", "seismograph", "vet", "security", "redteam"),
    ),
    LibraryAppEntry(
        app_id="attest",
        title="Safety Attestation",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Open-weight behavioral safety attestation: refusal margins and SHA-384 Model Cards.",
        bus_publishes=("access.records", "publisher.doc"),
        bus_subscribes=("telemetry.session",),
        keywords=("attest", "safety", "refusal", "model card", "sha384", "audit"),
    ),
    LibraryAppEntry(
        app_id="ptq_audit",
        title="PTQ Cliff Audit",
        shelf_id="safety_evals",
        shelf_title="Safety & Evals",
        summary="Post-Training Quantization calibration and safety-cliff audit from F16 through Q2_K.",
        bus_publishes=("graph.dataset", "access.records"),
        bus_subscribes=("telemetry.session",),
        keywords=("ptq", "quantization", "calibration", "ece", "brier", "cliff"),
    ),
)

BUILTIN_LIBRARY_BY_ID: dict[str, LibraryAppEntry] = {entry.app_id: entry for entry in BUILTIN_LIBRARY_APPS}


# ---------------------------------------------------------------------------
# 5 Built-In 5-Step Interactive On-Screen Tutorials (SELECT 1983 lineage)
# ---------------------------------------------------------------------------

BUILTIN_TUTORIALS: dict[str, OnScreenTutorial] = {
    "speedstart_exchange": OnScreenTutorial(
        tutorial_id="speedstart_exchange",
        title="SpeedStart Live Data-Exchange Bus",
        shelf_id="data_telemetry",
        summary="Verify a portable `.gemss.zip` bundle and propagate live updates atomically across apps.",
        steps=(
            OnScreenTutorialStep(
                step_number=1,
                title="Verify Portable Bundle SHA-384",
                target_app="evaluate",
                instruction="Run `verify_speedstart_bundle` on the `.gemss.zip` archive to confirm capability allowlist and SHA-384 file digests.",
                bus_topic="telemetry.session",
                expected_outcome="Verdict reports ok=True with zero path-traversal or constitutional violations.",
            ),
            OnScreenTutorialStep(
                step_number=2,
                title="Launch in Ephemeral Sandbox",
                target_app="live",
                instruction="Call `launch_speedstart_bundle(..., dry_run=True)` to validate isolated unpack without mutating global pip or OS paths.",
                bus_topic="telemetry.session",
                expected_outcome="Receipt confirms global_pip_mutated=False and valid manifest_sha384.",
            ),
            OnScreenTutorialStep(
                step_number=3,
                title="Wire Cross-App Subscribers",
                target_app="publisher",
                instruction="Subscribe `publisher` and `decks` to `graph.dataset` on `SpeedStartBus` so document figures stay synchronized.",
                bus_topic="graph.dataset",
                expected_outcome="Bus channel table lists both subscribers under `graph.dataset`.",
            ),
            OnScreenTutorialStep(
                step_number=4,
                title="Publish Updated Dataset",
                target_app="graphs",
                instruction="Publish a revised calibration table from `graphs` onto `graph.dataset` via `bus.publish(...)`.",
                bus_topic="graph.dataset",
                expected_outcome="Monotonic revision `rev` increments and all subscribed apps receive identical payload_sha384.",
            ),
            OnScreenTutorialStep(
                step_number=5,
                title="Inspect Bounded Audit Ring",
                target_app="evaluate",
                instruction="Inspect `bus.snapshot()` to verify the 64-entry audit ring recorded source_app, UTC timestamp, and SHA-384 digest.",
                bus_topic="publisher.doc",
                expected_outcome="Audit history matches the published revision with zero delivery errors.",
            ),
        ),
    ),
    "publisher_brochure": OnScreenTutorial(
        tutorial_id="publisher_brochure",
        title="Multi-App Brochure Publishing Pipeline",
        shelf_id="publishing_graphics",
        summary="Compose a verified technical brochure by linking live charts, vector diagrams, and 1-bit scans.",
        steps=(
            OnScreenTutorialStep(
                step_number=1,
                title="Capture Live Session Metrics",
                target_app="live",
                instruction="Select an active benchmark session in `live` and publish summary metrics onto `telemetry.session`.",
                bus_topic="telemetry.session",
                expected_outcome="Session telemetry envelope is sealed with SHA-384 on the bus.",
            ),
            OnScreenTutorialStep(
                step_number=2,
                title="Render Telemetry Chart",
                target_app="graphs",
                instruction="Open `graphs`, pick a calibration comparison plot, and publish the structured series to `graph.dataset`.",
                bus_topic="graph.dataset",
                expected_outcome="Chart dataset appears on `graph.dataset` with exact series coordinates.",
            ),
            OnScreenTutorialStep(
                step_number=3,
                title="Draft Monochrome Schematic",
                target_app="draw",
                instruction="Create a clean symmetric block diagram in `draw` and publish the vector geometry to `draw.figure`.",
                bus_topic="draw.figure",
                expected_outcome="Vector figure payload is available for live frame linking.",
            ),
            OnScreenTutorialStep(
                step_number=4,
                title="Attach 1-Bit Halftone Plate",
                target_app="scan",
                instruction="Acquire or verify a 1-bit plate in `scan` and publish its SHA-384 descriptor on `scan.bitmap`.",
                bus_topic="scan.bitmap",
                expected_outcome="Bitmap provenance digest is registered in the bus channel table.",
            ),
            OnScreenTutorialStep(
                step_number=5,
                title="Compile Linked Brochure",
                target_app="publisher",
                instruction="Assemble columns in `publisher`, pull all linked frames, and emit the sealed document descriptor to `publisher.doc`.",
                bus_topic="publisher.doc",
                expected_outcome="Brochure manifest records every linked asset SHA-384 with zero manual re-import.",
            ),
        ),
    ),
    "sid_passpoints": OnScreenTutorial(
        tutorial_id="sid_passpoints",
        title="SID Passpoints & Halbwachs Verification",
        shelf_id="kernel_debug",
        summary="Trace kernel syscall boundaries with SID passpoints and verify Mealy safety invariants.",
        steps=(
            OnScreenTutorialStep(
                step_number=1,
                title="Snapshot Kernel SYSDAT",
                target_app="systat",
                instruction="Open `systat` in Overview mode (O) to capture process descriptors, MX owners, and console states.",
                bus_topic="telemetry.session",
                expected_outcome="Lock-free SYSDAT snapshot renders with protected RSP processes intact.",
            ),
            OnScreenTutorialStep(
                step_number=2,
                title="Attach Symbolic Debugger",
                target_app="sid_debug",
                instruction="Attach `sid_debug` to the target syscall dispatch boundary and load symbol offsets.",
                bus_topic="telemetry.session",
                expected_outcome="Symbolic entry addresses resolve cleanly without halting active consoles.",
            ),
            OnScreenTutorialStep(
                step_number=3,
                title="Arm Deterministic Passpoint",
                target_app="sid_debug",
                instruction="Configure a passpoint counter (N=3) on the mutex release hook to observe repeated lock transitions.",
                bus_topic="access.records",
                expected_outcome="Passpoint decrements deterministically and captures register/lock state on zero.",
            ),
            OnScreenTutorialStep(
                step_number=4,
                title="Screen Against Halbwachs P'",
                target_app="automaton",
                instruction="Submit the traced transition to `automaton` to verify past-time observers (`never`, `since`) and pf_keep guards.",
                bus_topic="telemetry.session",
                expected_outcome="Forbidden aborts or unowned MX releases are rejected before execution.",
            ),
            OnScreenTutorialStep(
                step_number=5,
                title="Seal Immutable Trace Record",
                target_app="evaluate",
                instruction="Verify the SHA-384 turn receipt in `evaluate` so every kernel step stays auditable offline.",
                bus_topic="access.records",
                expected_outcome="Trace chain verifies cleanly with zero tamper or lock-order violations.",
            ),
        ),
    ),
    "access_btree": OnScreenTutorial(
        tutorial_id="access_btree",
        title="Indexed Access Manager & B-Tree Exchange",
        shelf_id="data_telemetry",
        summary="Index evaluation records in Access Manager and propagate query slices to downstream tools.",
        steps=(
            OnScreenTutorialStep(
                step_number=1,
                title="Define Key Schema",
                target_app="evaluate",
                instruction="Inspect primary and secondary key offsets for session evaluation records before opening the index.",
                bus_topic="access.records",
                expected_outcome="Fixed-width key definition aligns cleanly with WAL page alignment.",
            ),
            OnScreenTutorialStep(
                step_number=2,
                title="Insert & Verify B-Tree Keys",
                target_app="dashboard",
                instruction="Append verified session scores into the B-tree index and confirm balanced split invariants.",
                bus_topic="access.records",
                expected_outcome="All records resolve in O(log n) lookups with intact WAL checksums.",
            ),
            OnScreenTutorialStep(
                step_number=3,
                title="Broadcast Indexed Slice",
                target_app="evaluate",
                instruction="Publish the filtered record slice onto `access.records` on `SpeedStartBus`.",
                bus_topic="access.records",
                expected_outcome="Subscribers receive the deterministic record batch with SHA-384 digest.",
            ),
            OnScreenTutorialStep(
                step_number=4,
                title="Plot Cohort Comparison",
                target_app="graphs",
                instruction="Consume `access.records` inside `graphs` to chart calibration and latency trends automatically.",
                bus_topic="graph.dataset",
                expected_outcome="Chart reflects the indexed slice without manual CSV exports.",
            ),
            OnScreenTutorialStep(
                step_number=5,
                title="Embed Table in Manuscript",
                target_app="first_word",
                instruction="Pull the verified summary table into `first_word` and lock provenance footnotes.",
                bus_topic="publisher.doc",
                expected_outcome="Manuscript cites exact record count and SHA-384 provenance hash.",
            ),
        ),
    ),
    "cdos_v86": OnScreenTutorial(
        tutorial_id="cdos_v86",
        title="Concurrent DOS V86 Enclave & USB Appliance",
        shelf_id="kernel_debug",
        summary="Validate virtual console isolation, package a SpeedStart bundle, and stage a sealed USB appliance.",
        steps=(
            OnScreenTutorialStep(
                step_number=1,
                title="Inspect Virtual Consoles",
                target_app="systat",
                instruction="Open `systat` Consoles mode (C) to verify DYNAMIC and BUFFERED virtual console rings.",
                bus_topic="telemetry.session",
                expected_outcome="Console buffers report mutually exclusive filefull/purging flags.",
            ),
            OnScreenTutorialStep(
                step_number=2,
                title="Check Preemption & Enclave Gate",
                target_app="automaton",
                instruction="Confirm the 512-byte Real-Mode 8086 enclave boundary stays behind Halbwachs and human approval.",
                bus_topic="telemetry.session",
                expected_outcome="Enclave verification passes with zero unapproved host writes.",
            ),
            OnScreenTutorialStep(
                step_number=3,
                title="Build Deterministic SpeedStart Bundle",
                target_app="evaluate",
                instruction="Package the workflow artifact with `build_speedstart_bundle(...)` using fixed ZIP timestamps.",
                bus_topic="access.records",
                expected_outcome="Rebuilding twice yields identical `.gemss.zip` bytes and SHA-384 digest.",
            ),
            OnScreenTutorialStep(
                step_number=4,
                title="Stage Portable USB Appliance",
                target_app="attest",
                instruction="Call `stage_usb_appliance(..., speedstart_bundles=[bundle])` to verify and copy into `speedstart/`.",
                bus_topic="access.records",
                expected_outcome="Bundle is copied strictly via file-level copy and sealed into `SHA384SUMS.usb`.",
            ),
            OnScreenTutorialStep(
                step_number=5,
                title="Run Offline Appliance Audit",
                target_app="ptq_audit",
                instruction="Run `verify_usb_appliance(target)` offline to confirm `SHA384SUMS.usb` and every staged `.gemss.zip` pass.",
                bus_topic="telemetry.session",
                expected_outcome="Offline verification returns ok=True with zero tampered files.",
            ),
        ),
    ),
}


def resolve_shelf_id(category_or_shelf: str | None) -> str:
    """Map a manifest category or shelf title onto one of the 4 canonical shelf IDs."""
    key = str(category_or_shelf or "").strip().lower()
    if key in SHELF_BY_ID:
        return key
    if key in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[key]
    return "data_telemetry"


class AppLibraryModel:
    """Headless pure-Python model for the GEM / CP/M Application Library Shelf."""

    def __init__(
        self,
        *,
        bus: SpeedStartBus | None = None,
        bundle_dirs: Sequence[str | pathlib.Path] | None = None,
    ) -> None:
        self.bus: SpeedStartBus = bus if bus is not None else SpeedStartBus()
        self._builtin_apps: dict[str, LibraryAppEntry] = dict(BUILTIN_LIBRARY_BY_ID)
        self._speedstart_apps: dict[str, LibraryAppEntry] = {}
        self.rejected_bundles: list[dict[str, Any]] = []

        self._active_tutorial_id: str = "speedstart_exchange"
        self._tutorial_step_index: int = 0

        if bundle_dirs:
            for d in bundle_dirs:
                self.scan_bundle_dir(d)

    def verify_bundle_file(self, bundle_path: str | pathlib.Path) -> dict[str, Any]:
        """Verify one `.gemss.zip` SpeedStart bundle and register it if valid."""
        bpath = pathlib.Path(bundle_path)
        verdict = verify_speedstart_bundle(bpath)
        if verdict["ok"] and verdict["manifest"] is not None:
            man = verdict["manifest"]
            shelf_id = resolve_shelf_id(man.get("category"))
            shelf = SHELF_BY_ID[shelf_id]
            caps = set(man.get("capabilities") or ())
            bus_pubs: tuple[str, ...] = ("telemetry.session",) if "bus_publish" in caps else ()
            bus_subs: tuple[str, ...] = ("telemetry.session",) if "bus_subscribe" in caps else ()
            entry = LibraryAppEntry(
                app_id=str(man["app_id"]),
                title=str(man["title"]),
                shelf_id=shelf_id,
                shelf_title=shelf.title,
                summary=f"Portable SpeedStart bundle v{man['version']} (ABI {man['required_abi']}, SHA-384 verified).",
                source="speedstart",
                version=str(man["version"]),
                bus_publishes=bus_pubs,
                bus_subscribes=bus_subs,
                keywords=(
                    str(man["app_id"]).lower(),
                    str(man["category"]).lower(),
                    "speedstart",
                    "bundle",
                    "portable",
                ),
                bundle_path=str(bpath.resolve(strict=False)),
                bundle_sha384=str(verdict["bundle_sha384"]),
                verified=True,
                verification_errors=(),
            )
            self._speedstart_apps[entry.app_id] = entry
        else:
            self.rejected_bundles.append(
                {
                    "bundle_path": str(bpath),
                    "bundle_sha384": verdict.get("bundle_sha384", ""),
                    "errors": list(verdict.get("errors") or ()),
                }
            )
        return verdict

    def scan_bundle_dir(self, directory: str | pathlib.Path) -> list[dict[str, Any]]:
        """Scan a directory for `*.gemss.zip` bundles and auto-verify every file found."""
        dpath = pathlib.Path(directory)
        results: list[dict[str, Any]] = []
        if not dpath.is_dir():
            return results
        for candidate in sorted(dpath.glob("*.gemss.zip")):
            if candidate.is_file():
                results.append(self.verify_bundle_file(candidate))
        return results

    def all_apps(
        self,
        *,
        include_builtin: bool = True,
        include_speedstart: bool = True,
    ) -> list[LibraryAppEntry]:
        """Return ordered catalog entries across all 4 shelves."""
        out: list[LibraryAppEntry] = []
        if include_builtin:
            out.extend(BUILTIN_LIBRARY_APPS)
        if include_speedstart:
            for app_id in sorted(self._speedstart_apps.keys()):
                out.append(self._speedstart_apps[app_id])
        return out

    def get_app(self, app_id: str) -> LibraryAppEntry | None:
        if app_id in self._speedstart_apps:
            return self._speedstart_apps[app_id]
        return self._builtin_apps.get(app_id)

    def filter_apps(
        self,
        *,
        shelf_id: str | None = None,
        query: str = "",
        include_builtin: bool = True,
        include_speedstart: bool = True,
    ) -> list[LibraryAppEntry]:
        """Filter apps by shelf ID/title and case-insensitive substring query."""
        target_shelf: str | None = None
        if shelf_id is not None and str(shelf_id).strip() and str(shelf_id).strip().lower() != "all":
            raw_s = str(shelf_id).strip()
            if raw_s in SHELF_BY_ID:
                target_shelf = raw_s
            elif raw_s.lower() in SHELF_TITLE_TO_ID:
                target_shelf = SHELF_TITLE_TO_ID[raw_s.lower()]
            else:
                return []

        q = str(query or "").strip().lower()
        matched: list[LibraryAppEntry] = []
        for entry in self.all_apps(include_builtin=include_builtin, include_speedstart=include_speedstart):
            if target_shelf is not None and entry.shelf_id != target_shelf:
                continue
            if q:
                haystack = " ".join(
                    (
                        entry.app_id,
                        entry.title,
                        entry.shelf_title,
                        entry.summary,
                        entry.source,
                        " ".join(entry.keywords),
                        " ".join(entry.bus_publishes),
                        " ".join(entry.bus_subscribes),
                    )
                ).lower()
                if q not in haystack:
                    continue
            matched.append(entry)
        return matched

    def list_shelves(self) -> list[dict[str, Any]]:
        """Return all 4 curated shelves with their currently loaded apps."""
        shelves: list[dict[str, Any]] = []
        for spec in LIBRARY_SHELVES:
            apps = self.filter_apps(shelf_id=spec.shelf_id)
            shelves.append(
                {
                    "shelf_id": spec.shelf_id,
                    "title": spec.title,
                    "subtitle": spec.subtitle,
                    "accent": spec.accent,
                    "app_count": len(apps),
                    "apps": [a.to_dict() for a in apps],
                }
            )
        return shelves

    # ---- Interactive On-Screen Tutorial Stepper ----

    def list_tutorials(self) -> list[OnScreenTutorial]:
        return [BUILTIN_TUTORIALS[k] for k in BUILTIN_TUTORIALS]

    def start_tutorial(self, tutorial_id: str) -> dict[str, Any]:
        if tutorial_id not in BUILTIN_TUTORIALS:
            raise KeyError(f"Unknown On-Screen Tutorial: {tutorial_id!r}")
        self._active_tutorial_id = tutorial_id
        self._tutorial_step_index = 0
        return self.current_tutorial_state()

    def current_tutorial_state(self) -> dict[str, Any]:
        tut = BUILTIN_TUTORIALS[self._active_tutorial_id]
        total = len(tut.steps)
        idx = max(0, min(self._tutorial_step_index, total - 1))
        step = tut.steps[idx]
        return {
            "tutorial_id": tut.tutorial_id,
            "title": tut.title,
            "shelf_id": tut.shelf_id,
            "summary": tut.summary,
            "step_index": idx,
            "step_number": step.step_number,
            "total_steps": total,
            "step": step.to_dict(),
            "can_prev": idx > 0,
            "can_next": idx < total - 1,
            "completed": idx == total - 1,
        }

    def next_tutorial_step(self) -> dict[str, Any]:
        tut = BUILTIN_TUTORIALS[self._active_tutorial_id]
        if self._tutorial_step_index < len(tut.steps) - 1:
            self._tutorial_step_index += 1
        return self.current_tutorial_state()

    def prev_tutorial_step(self) -> dict[str, Any]:
        if self._tutorial_step_index > 0:
            self._tutorial_step_index -= 1
        return self.current_tutorial_state()

    def reset_tutorial(self) -> dict[str, Any]:
        self._tutorial_step_index = 0
        return self.current_tutorial_state()

    # ---- Live SpeedStartBus Link Inspector ----

    def inspect_bus_links(self) -> dict[str, Any]:
        """Inspect declared cross-app pub/sub topology and live SpeedStartBus channels."""
        declared: dict[str, dict[str, list[str]]] = {
            topic: {"publishers": [], "subscribers": []} for topic in DEFAULT_BUS_TOPICS
        }
        for app in self.all_apps():
            for topic in app.bus_publishes:
                declared.setdefault(topic, {"publishers": [], "subscribers": []})["publishers"].append(app.app_id)
            for topic in app.bus_subscribes:
                declared.setdefault(topic, {"publishers": [], "subscribers": []})["subscribers"].append(app.app_id)

        snap = self.bus.snapshot()
        channels: list[dict[str, Any]] = []
        all_topics = sorted(set(declared.keys()) | set(snap["topics"].keys()) | set(snap["subscribers"].keys()))
        for topic in all_topics:
            live_env = snap["topics"].get(topic)
            live_subs = snap["subscribers"].get(topic, [])
            decl = declared.get(topic, {"publishers": [], "subscribers": []})
            channels.append(
                {
                    "topic": topic,
                    "rev": live_env["rev"] if live_env else 0,
                    "source_app": live_env["source_app"] if live_env else "-",
                    "timestamp_utc": live_env["timestamp_utc"] if live_env else "-",
                    "payload_sha384": live_env["payload_sha384"] if live_env else "-",
                    "live_subscribers": list(live_subs),
                    "declared_publishers": sorted(decl["publishers"]),
                    "declared_subscribers": sorted(decl["subscribers"]),
                }
            )

        return {
            "contract": APP_LIBRARY_CONTRACT,
            "bus_rev": snap["rev"],
            "history_count": snap["history_count"],
            "max_history": snap["max_history"],
            "channels": channels,
            "declared_routes": declared,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    def summary_snapshot(self) -> dict[str, Any]:
        return {
            "contract": APP_LIBRARY_CONTRACT,
            "shelf_count": len(LIBRARY_SHELVES),
            "builtin_app_count": len(self._builtin_apps),
            "verified_speedstart_count": len(self._speedstart_apps),
            "rejected_bundle_count": len(self.rejected_bundles),
            "shelves": self.list_shelves(),
            "tutorial": self.current_tutorial_state(),
            "bus_links": self.inspect_bus_links(),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }


# ---------------------------------------------------------------------------
# Lazy / Headless-Safe Theme-Neutral GTK3 View
# ---------------------------------------------------------------------------


def _import_gtk():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    return Gtk, Gdk, GLib


class GemAppLibraryView:
    """Theme-neutral GTK3 Application Library Shelf, Bus Monitor & Tutorial Stepper."""

    def __init__(
        self,
        model: AppLibraryModel | None = None,
        *,
        on_launch_app: Callable[[str], Any] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        Gtk, Gdk, GLib = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib

        self.model: AppLibraryModel = model if model is not None else AppLibraryModel()
        self._on_launch_app = on_launch_app
        self._on_status = on_status
        self._active_shelf_id: str | None = None
        self._search_query: str = ""
        self._last_verify_verdict: dict[str, Any] | None = None
        self._card_widgets: dict[str, Any] = {}

        # Register theme-neutral CSS provider if a Gdk.Screen is attached
        screen = Gdk.Screen.get_default()
        if screen is not None:
            provider = Gtk.CssProvider()
            provider.load_from_data(APP_LIBRARY_CSS.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.get_style_context().add_class("gem-lib-root")

        # 1. Top Shelf Filter Bar + Search + Bundle Verifier Button
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-lib-bar")
        self._shelf_buttons: dict[str, Any] = {}
        leader = None
        for sid, label in (("all", "All Shelves"), *((s.shelf_id, s.title) for s in LIBRARY_SHELVES)):
            btn = Gtk.RadioButton.new_with_label_from_widget(leader, label)
            btn.set_mode(False)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-lib-shelf-btn")
            if leader is None:
                leader = btn
                btn.set_active(True)
            btn.connect("toggled", self._on_shelf_toggled, None if sid == "all" else sid)
            self._shelf_buttons[sid] = btn
            bar.pack_start(btn, False, False, 0)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Filter instruments, bundles, or bus topics...")
        self.search_entry.set_width_chars(24)
        self.search_entry.connect("search-changed", self._on_search_changed)
        bar.pack_end(self.search_entry, False, False, 0)

        self.verify_bundle_btn = Gtk.Button(label="Verify .gemss.zip")
        self.verify_bundle_btn.get_style_context().add_class("gem-lib-shelf-btn")
        self.verify_bundle_btn.connect("clicked", self._on_verify_bundle_clicked)
        bar.pack_end(self.verify_bundle_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # Status line for verification receipts & launches
        self.status_lbl = Gtk.Label(
            label="Curated GEM / CP/M Application Library Shelf (SHA-384 SpeedStart Ready)",
            xalign=0,
        )
        self.status_lbl.get_style_context().add_class("gem-lib-badge")
        self.widget.pack_start(self.status_lbl, False, False, 0)

        # 2. Jewel-Box Shelf Cards Grid
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(240)
        self.cards_flow = Gtk.FlowBox()
        self.cards_flow.set_valign(Gtk.Align.START)
        self.cards_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.cards_flow.set_max_children_per_line(4)
        self.cards_flow.set_min_children_per_line(2)
        self.cards_flow.set_column_spacing(8)
        self.cards_flow.set_row_spacing(8)
        scroll.add(self.cards_flow)
        self.widget.pack_start(scroll, True, True, 0)

        # 3. Bottom Split: Live SpeedStartBus Channel Table + On-Screen Tutorial Stepper
        lower = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        # 3a. Live SpeedStartBus Channel Table
        bus_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        bus_panel.get_style_context().add_class("gem-lib-panel")
        bus_hdr = Gtk.Label(label="SpeedStartBus Live Data-Exchange Channels", xalign=0)
        bus_hdr.get_style_context().add_class("gem-lib-title")
        bus_panel.pack_start(bus_hdr, False, False, 0)

        # Columns: topic, rev, source_app, subscribers, sha384_short
        self.bus_store = Gtk.ListStore(str, str, str, str, str)
        self.bus_tree = Gtk.TreeView(model=self.bus_store)
        self.bus_tree.get_style_context().add_class("gem-lib-mono")
        for idx, col_title in enumerate(("Topic", "Rev", "Source", "Subscribers", "SHA-384")):
            renderer = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(col_title, renderer, text=idx)
            col.set_resizable(True)
            self.bus_tree.append_column(col)

        bus_scroll = Gtk.ScrolledWindow()
        bus_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        bus_scroll.set_min_content_height(140)
        bus_scroll.add(self.bus_tree)
        bus_panel.pack_start(bus_scroll, True, True, 0)
        lower.pack_start(bus_panel, True, True, 0)

        # 3b. Interactive On-Screen Tutorial Stepper
        tut_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tut_panel.get_style_context().add_class("gem-lib-panel")
        tut_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tut_hdr = Gtk.Label(label="On-Screen Tutorial", xalign=0)
        tut_hdr.get_style_context().add_class("gem-lib-title")
        tut_top.pack_start(tut_hdr, False, False, 0)

        self.tutorial_combo = Gtk.ComboBoxText()
        for tut in self.model.list_tutorials():
            self.tutorial_combo.append(tut.tutorial_id, tut.title)
        self.tutorial_combo.set_active_id("speedstart_exchange")
        self.tutorial_combo.connect("changed", self._on_tutorial_changed)
        tut_top.pack_end(self.tutorial_combo, True, True, 0)
        tut_panel.pack_start(tut_top, False, False, 0)

        self.tutorial_progress_lbl = Gtk.Label(label="", xalign=0)
        self.tutorial_progress_lbl.get_style_context().add_class("gem-lib-badge")
        tut_panel.pack_start(self.tutorial_progress_lbl, False, False, 0)

        self.tutorial_body_lbl = Gtk.Label(label="", xalign=0)
        self.tutorial_body_lbl.set_line_wrap(True)
        self.tutorial_body_lbl.set_max_width_chars(56)
        self.tutorial_body_lbl.get_style_context().add_class("gem-lib-desc")
        tut_panel.pack_start(self.tutorial_body_lbl, True, True, 0)

        tut_nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.tut_prev_btn = Gtk.Button(label="Previous")
        self.tut_prev_btn.get_style_context().add_class("gem-lib-shelf-btn")
        self.tut_prev_btn.connect("clicked", lambda _b: self.step_tutorial_prev())
        tut_nav.pack_start(self.tut_prev_btn, False, False, 0)

        self.tut_next_btn = Gtk.Button(label="Next Step")
        self.tut_next_btn.get_style_context().add_class("gem-lib-shelf-btn")
        self.tut_next_btn.connect("clicked", lambda _b: self.step_tutorial_next())
        tut_nav.pack_start(self.tut_next_btn, False, False, 0)

        self.tut_launch_btn = Gtk.Button(label="Open Step App")
        self.tut_launch_btn.get_style_context().add_class("gem-lib-shelf-btn")
        self.tut_launch_btn.connect("clicked", self._on_tutorial_launch_step_app)
        tut_nav.pack_end(self.tut_launch_btn, False, False, 0)

        tut_panel.pack_end(tut_nav, False, False, 0)
        lower.pack_start(tut_panel, True, True, 0)

        self.widget.pack_start(lower, False, False, 0)

        # Subscribe UI monitor to wildcard bus notifications for live updates
        self._bus_monitor_app_id = "gem_app_library_view"
        self.model.bus.subscribe("*", self._bus_monitor_app_id, self._on_bus_envelope)

        self.refresh()

    def _emit_status(self, msg: str) -> None:
        self.status_lbl.set_text(msg)
        if self._on_status is not None:
            self._on_status(msg)

    def _on_shelf_toggled(self, btn: Any, shelf_id: str | None) -> None:
        if btn.get_active():
            self._active_shelf_id = shelf_id
            self.refresh_shelves()

    def _on_search_changed(self, entry: Any) -> None:
        self._search_query = entry.get_text()
        self.refresh_shelves()

    def _on_tutorial_changed(self, combo: Any) -> None:
        tid = combo.get_active_id()
        if tid and tid in BUILTIN_TUTORIALS:
            self.model.start_tutorial(tid)
            self.refresh_tutorial()

    def _on_tutorial_launch_step_app(self, _btn: Any) -> None:
        st = self.model.current_tutorial_state()
        self.trigger_launch(str(st["step"]["target_app"]))

    def _refresh_bus_table_idle(self) -> bool:
        self.refresh_bus_table()
        return False

    def _on_bus_envelope(self, _envelope: dict[str, Any]) -> None:
        if threading.current_thread() is threading.main_thread():
            self.refresh_bus_table()
        else:
            self._GLib.idle_add(self._refresh_bus_table_idle)

    def _on_verify_bundle_clicked(self, _btn: Any) -> None:
        Gtk = self._Gtk
        dlg = Gtk.FileChooserDialog(
            title="Select SpeedStart Bundle (.gemss.zip)",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.OK,
        )
        flt = Gtk.FileFilter()
        flt.set_name("SpeedStart Bundles (*.gemss.zip)")
        flt.add_pattern("*.gemss.zip")
        dlg.add_filter(flt)
        resp = dlg.run()
        selected = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and selected:
            self.verify_bundle_path(selected)

    def select_shelf(self, shelf_id: str | None) -> None:
        key = "all" if not shelf_id else shelf_id
        btn = self._shelf_buttons.get(key)
        if btn is not None:
            btn.set_active(True)
        self._active_shelf_id = None if key == "all" else key
        self.refresh_shelves()

    def set_search_query(self, query: str) -> None:
        self._search_query = str(query or "")
        self.search_entry.set_text(self._search_query)
        self.refresh_shelves()

    def trigger_launch(self, app_id: str) -> Any:
        self._emit_status(f"Launching instrument: {app_id}")
        if self._on_launch_app is not None:
            return self._on_launch_app(app_id)
        return None

    def verify_bundle_path(self, bundle_path: str | pathlib.Path) -> dict[str, Any]:
        verdict = self.model.verify_bundle_file(bundle_path)
        self._last_verify_verdict = verdict
        if verdict["ok"]:
            man = verdict["manifest"]
            self._emit_status(
                f"Verified SpeedStart bundle {man['app_id']} v{man['version']} "
                f"(SHA-384 {verdict['bundle_sha384'][:16]}...)"
            )
        else:
            err_msg = "; ".join(verdict.get("errors") or ["Verification failed"])
            self._emit_status(f"SpeedStart verification REJECTED: {err_msg}")
        self.refresh_shelves()
        self.refresh_bus_table()
        return verdict

    def select_tutorial(self, tutorial_id: str) -> dict[str, Any]:
        st = self.model.start_tutorial(tutorial_id)
        self.tutorial_combo.set_active_id(tutorial_id)
        self.refresh_tutorial()
        return st

    def step_tutorial_next(self) -> dict[str, Any]:
        st = self.model.next_tutorial_step()
        self.refresh_tutorial()
        return st

    def step_tutorial_prev(self) -> dict[str, Any]:
        st = self.model.prev_tutorial_step()
        self.refresh_tutorial()
        return st

    def refresh_shelves(self) -> int:
        Gtk = self._Gtk
        for child in list(self.cards_flow.get_children()):
            self.cards_flow.remove(child)
        self._card_widgets.clear()

        apps = self.model.filter_apps(shelf_id=self._active_shelf_id, query=self._search_query)
        for entry in apps:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-lib-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            title_lbl = Gtk.Label(label=entry.title, xalign=0)
            title_lbl.get_style_context().add_class("gem-lib-title")
            top.pack_start(title_lbl, True, True, 0)

            badge_text = "SPEEDSTART" if entry.source == "speedstart" else entry.app_id
            badge_lbl = Gtk.Label(label=badge_text, xalign=1)
            badge_lbl.get_style_context().add_class("gem-lib-badge")
            top.pack_end(badge_lbl, False, False, 0)
            card.pack_start(top, False, False, 0)

            shelf_lbl = Gtk.Label(label=entry.shelf_title, xalign=0)
            shelf_lbl.get_style_context().add_class("gem-lib-badge")
            card.pack_start(shelf_lbl, False, False, 0)

            desc_lbl = Gtk.Label(label=entry.summary, xalign=0)
            desc_lbl.set_line_wrap(True)
            desc_lbl.set_max_width_chars(34)
            desc_lbl.get_style_context().add_class("gem-lib-desc")
            card.pack_start(desc_lbl, True, True, 0)

            foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            topics = sorted(set(entry.bus_publishes) | set(entry.bus_subscribes))
            topic_txt = ", ".join(topics[:2]) if topics else "standalone"
            t_lbl = Gtk.Label(label=topic_txt, xalign=0)
            t_lbl.get_style_context().add_class("gem-lib-badge")
            foot.pack_start(t_lbl, True, True, 0)

            launch_btn = Gtk.Button(label="Launch")
            launch_btn.get_style_context().add_class("gem-lib-shelf-btn")
            launch_btn.connect("clicked", lambda _b, aid=entry.app_id: self.trigger_launch(aid))
            foot.pack_end(launch_btn, False, False, 0)
            card.pack_end(foot, False, False, 0)

            self.cards_flow.add(card)
            self._card_widgets[entry.app_id] = card

        self.cards_flow.show_all()
        return len(apps)

    def refresh_bus_table(self) -> int:
        self.bus_store.clear()
        links = self.model.inspect_bus_links()
        for ch in links["channels"]:
            subs = [s for s in ch["live_subscribers"] if s != self._bus_monitor_app_id]
            subs_txt = ", ".join(subs) if subs else "-"
            sha_raw = ch["payload_sha384"]
            sha_short = sha_raw[:16] if sha_raw and sha_raw != "-" else "-"
            self.bus_store.append(
                [
                    str(ch["topic"]),
                    str(ch["rev"]),
                    str(ch["source_app"]),
                    subs_txt,
                    sha_short,
                ]
            )
        return len(links["channels"])

    def refresh_tutorial(self) -> dict[str, Any]:
        st = self.model.current_tutorial_state()
        step = st["step"]
        self.tutorial_progress_lbl.set_text(
            f"Step {st['step_number']} of {st['total_steps']}: {step['title']} "
            f"(App: {step['target_app']} | Bus: {step['bus_topic'] or 'local'})"
        )
        self.tutorial_body_lbl.set_text(
            f"{step['instruction']}\nExpected: {step['expected_outcome']}"
        )
        self.tut_prev_btn.set_sensitive(bool(st["can_prev"]))
        self.tut_next_btn.set_sensitive(bool(st["can_next"]))
        self.tut_launch_btn.set_label(f"Launch {step['target_app']}")
        return st

    def refresh(self) -> None:
        self.refresh_shelves()
        self.refresh_bus_table()
        self.refresh_tutorial()


__all__ = [
    "APP_LIBRARY_CONTRACT",
    "APP_LIBRARY_CSS",
    "BUILTIN_LIBRARY_APPS",
    "BUILTIN_LIBRARY_BY_ID",
    "BUILTIN_TUTORIALS",
    "LIBRARY_SHELVES",
    "SHELF_BY_ID",
    "AppLibraryModel",
    "GemAppLibraryView",
    "LibraryAppEntry",
    "LibraryShelfSpec",
    "OnScreenTutorial",
    "OnScreenTutorialStep",
    "resolve_shelf_id",
]
