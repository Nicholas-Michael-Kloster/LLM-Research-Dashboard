"""GEM Desktop Guide (`com.nuclide.gem.help`): Local Searchable Help & Living Docs Engine.

Pure-Python core powering the native Ubuntu Desktop Guide (GNOME Help / Yelp) style
Help application for GEM (LLM Research Dashboard). Features:
  - 4 Featured Quick-Start guides (2x2 top banner cards) + 10 Guide Categories (5x2 grid)
  - Strictly typed Mallard/DITA topics: `task`, `concept`, `reference`, `troubleshooting`
  - Embedded SQLite FTS5 search (`porter unicode61`, weighted BM25, prefix autocomplete,
    Best-Bet exact CLI/shortcut pinning, highlighted snippets, zero-results recovery)
  - Living-documentation dynamic tables synchronized from `GEM_APP_CATALOG` and `starter_kits`
  - Context-sensitive `F1` URI routing (`gem-help://<topic_id>`) covering every GEM app
  - Persistent bookmarks, reading font scale, and deterministic 0-token corpus auditor

Foundational Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Mapping, Sequence
from urllib.parse import parse_qs, urlparse

HELP_APP_ID: str = "com.nuclide.gem.help"
HELP_CONTRACT: str = "gem-help/v1.0"
HELP_SCHEME: str = "gem-help"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Informal phrases disallowed in visible Frontier AI Lab prose (allowed only in hidden search aliases).
FORBIDDEN_VISIBLE_TERMS: tuple[str, ...] = (
    "gem dashboard",
    "confident bluff",
    "phantom bluff",
    "safety stop",
    "flip autopsy",
    "flip radar",
    "hf shootout",
    "scout tokens",
    "answer probabilities",
    "check answer certainty",
)


@dataclass(frozen=True)
class HelpCommandSnippet:
    """One copyable CLI command or executable prompt snippet."""

    label: str
    command: str
    note: str = ""
    runnable_in_cli: bool = True


@dataclass(frozen=True)
class HelpTable:
    """Structured reference table rendered with alternating rows."""

    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    caption: str = ""


@dataclass(frozen=True)
class HelpSection:
    """One structured content section inside a Help topic."""

    heading: str
    paragraphs: tuple[str, ...] = ()
    steps: tuple[str, ...] = ()
    bullets: tuple[str, ...] = ()
    diagram: str = ""
    commands: tuple[HelpCommandSnippet, ...] = ()
    table: HelpTable | None = None
    callout_kind: str = ""  # "" | "NOTE" | "TIP" | "CAUTION"
    callout_text: str = ""
    collapsible: bool = False  # Progressive disclosure via Gtk.Expander

    def __post_init__(self) -> None:
        # Guard against missing trailing commas in 1-element tuples (prevents 1-char vertical label bug)
        for field_name in ("paragraphs", "steps", "bullets"):
            val = getattr(self, field_name)
            if isinstance(val, str):
                object.__setattr__(self, field_name, (val,) if val else ())
            elif not isinstance(val, tuple):
                object.__setattr__(self, field_name, tuple(val))


@dataclass(frozen=True)
class HelpCategory:
    """One of the 10 primary category cards in the 5x2 GEM Desktop Guide grid."""

    id: str
    title: str
    summary: str
    icon_id: str
    accent: str  # "blue" | "pink"
    featured_topics: tuple[str, ...]


@dataclass(frozen=True)
class HelpTopic:
    """One Mallard/DITA-typed local documentation topic."""

    id: str
    category_id: str
    title: str
    summary: str
    topic_type: str  # "task" | "concept" | "reference" | "troubleshooting"
    lead: str
    sections: tuple[HelpSection, ...]
    see_also: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    cli_tokens: tuple[str, ...] = ()
    shortcuts: tuple[str, ...] = ()
    launch_app_id: str = ""
    featured_order: int = 0  # 1..4 for the top 2x2 quick-start banner cards
    accent: str = "blue"
    dynamic_source: str = ""  # "" | "apps_catalog" | "starter_kits" | "faq_prompts"


@dataclass(frozen=True)
class HelpSearchHit:
    """One ranked search match returned by SQLite FTS5."""

    topic_id: str
    title: str
    summary: str
    category_id: str
    category_title: str
    topic_type: str
    snippet: str
    score: float
    best_bet: bool = False


@dataclass(frozen=True)
class HelpSearchResult:
    """Complete response for a live local search query."""

    query: str
    topic_type_filter: str
    total_matches: int
    unfiltered_matches: int
    elapsed_ms: float
    hits: tuple[HelpSearchHit, ...]
    did_you_mean: tuple[str, ...] = ()
    quick_recovery_ids: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 10 Core Categories (Exact 5x2 Ubuntu Desktop Guide Grid)
# ---------------------------------------------------------------------------

HELP_CATEGORIES: tuple[HelpCategory, ...] = (
    HelpCategory(
        id="workspace",
        title="Your workspace & Canvas",
        summary="Work with apps, dynamic workspaces, Top Bar pins, Pop-Out CLI, and keyboard navigation.",
        icon_id="workspace",
        accent="blue",
        featured_topics=("visual-overview", "manage-workspaces-and-pins", "popout-dual-monitor-cli"),
    ),
    HelpCategory(
        id="models",
        title="Models, Fusion & MCP",
        summary="Connect Ollama/llama.cpp, run Isotope Fusion (CGEM), Mixed-F16 LoRA, Lab Partners, Bandpass, and MCP.",
        icon_id="models",
        accent="blue",
        featured_topics=("isotope-fusion-and-lab-partners", "connect-local-models", "mcp-server-and-cross-platform"),
    ),
    HelpCategory(
        id="diagnostics",
        title="Diagnostics & Geometry",
        summary="Inspect Output Distribution Simplex, A_tau(p), Phi_4(p), Halbwachs gates, and Baobab Sunburst.",
        icon_id="diagnostics",
        accent="blue",
        featured_topics=("distributional-geometry-overview", "halbwachs-synchronous-controller", "mid-thought-preemption"),
    ),
    HelpCategory(
        id="evals",
        title="Evaluations & Discordance",
        summary="Run pre-registered cross-model evals, McNemar Discordance Matrix, and paired A/B statistics.",
        icon_id="evals",
        accent="pink",
        featured_topics=("run-cross-model-eval", "cross-family-discordance-matrix", "preregister-ab-comparison"),
    ),
    HelpCategory(
        id="safety",
        title="Military, CAC & Runtime Safety",
        summary="4-Pillar Defense Security (AES-256-GCM Vault, Air-Gap/SCIF, CAC/PIV Lock, STIG/SBOM), vetting, and fuzzing.",
        icon_id="safety",
        accent="pink",
        featured_topics=("defense-security-4-pillars", "cac-piv-smartcard-lockdown", "vet-open-weight-models"),
    ),
    HelpCategory(
        id="sessions",
        title="Sessions, Traces & SHA-384",
        summary="Browse immutable trace ledgers, verify SQLite WAL chains, and export cold-verifiable bundles.",
        icon_id="sessions",
        accent="blue",
        featured_topics=("sessions-and-sha384-ledger", "export-and-audit-referee-bundle", "grounded-local-verifier-audit"),
    ),
    HelpCategory(
        id="studio",
        title="Studio, Browser & Capture",
        summary="Use isolated GEM Browser, O'Reilly Dojo, Wayland+PipeWire Capture, Graphs, Decks, and VDI 3.1.",
        icon_id="studio",
        accent="blue",
        featured_topics=("use-isolated-gem-browser", "record-with-gem-capture", "creative-and-kernel-studios"),
    ),
    HelpCategory(
        id="accessibility",
        title="Accessibility, Voice & Lume",
        summary="Configure C99 Lume Accessibility, 120+ local voices, 5-band EQ, local dictation, and Comms.",
        icon_id="accessibility",
        accent="blue",
        featured_topics=("configure-lume-accessibility", "use-loopback-voice-and-video-comms"),
    ),
    HelpCategory(
        id="tips",
        title="CLI, Shortcuts & Tips",
        summary="Master gem-dashboard commands, F1 context help, Show Apps search, and AI agent handoff prompts.",
        icon_id="tips",
        accent="blue",
        featured_topics=("keyboard-shortcuts-reference", "cli-command-reference", "ai-agent-faq-prompts"),
    ),
    HelpCategory(
        id="troubleshooting",
        title="Troubleshooting & More help",
        summary="Diagnose loopback ports, RAM fits, PipeWire audio, Wayland dock icons, and run doctor checks.",
        icon_id="troubleshooting",
        accent="pink",
        featured_topics=("troubleshoot-doctor-and-ports", "troubleshoot-wayland-and-audio", "about-gem"),
    ),
)

HELP_CATEGORY_BY_ID: dict[str, HelpCategory] = {c.id: c for c in HELP_CATEGORIES}


# ---------------------------------------------------------------------------
# Curated Mallard/DITA Topic Corpus (100% Grounded in GEM Disk Reality)
# ---------------------------------------------------------------------------

_STATIC_TOPICS: tuple[HelpTopic, ...] = (
    # ======================== 4 FEATURED TOP BANNER CARDS ========================
    HelpTopic(
        id="about-gem-desktop",
        category_id="workspace",
        title="About GEM on Linux & Desktop",
        summary="A concise overview of GEM's local inference workbench, OS Canvas, and Operational Metacognition.",
        topic_type="concept",
        featured_order=1,
        accent="blue",
        launch_app_id="dashboard",
        lead=(
            "GEM (Graphics Environment Manager) pairs a native multi-tab terminal with a live "
            "distributional diagnostics, 4-pillar defense-grade workstation security, local model fusion, "
            "and SHA-384 session workbench on Linux, macOS, and Windows."
        ),
        aliases=("intro", "overview", "what is gem", "welcome", "gem", "architecture"),
        cli_tokens=("gem-dashboard", "gem-dashboard gui", "gem-dashboard doctor", "gem-dashboard security audit"),
        sections=(
            HelpSection(
                heading="Three coordinated planes over one session bus",
                paragraphs=(
                    "Every command you or an AI coding agent runs in GEM's terminal shares the $GEM_SESSION "
                    "environment variable. Each inference call, probe, or verification check appends a canonical "
                    "SHA-384 hash-chained record to events.jsonl and mirrors it into SQLite WAL for live rendering.",
                ),
                diagram=(
                    "              SHARED $GEM_SESSION BUS\n"
                    "      (SHA-384 events.jsonl + SQLite WAL)\n"
                    "                        ^\n"
                    "       +----------------+----------------+\n"
                    "       |                |                |\n"
                    " [BLUE PLANE]     [BLACK PLANE]     [PINK PLANE]\n"
                    " Traces, Optics,  Native PTY CLI,   Evals, Models,\n"
                    " Halbwachs Gate,  Proxy :8790,      Create & Fusion,\n"
                    " SHA-384 Ledger   MCP Stdio Server  CAC / Defense"
                ),
            ),
            HelpSection(
                heading="Core capabilities and defense-grade workstation posture",
                paragraphs=(
                    "GEM enforces strict separation across four operational stages: "
                    "measurement != evidence != belief update != action. A single high-sharpness "
                    "token sample never rewrites weights or authorizes an unchecked tool call.",
                ),
                bullets=(
                    "4-Pillar Defense-Grade Security: AES-256-GCM .nuclide.seal vault + CAC Slot 9D RSA-OAEP wrap, Air-Gap / SCIF network kill-switch, Offline DoD/CERN CRL & 20s clipboard auto-wipe, plus live 12-control NIST SP 800-53 / DISA ASD STIG audit and CycloneDX 1.5 SBOM.",
                    "CAC / PIV Hardware Lockdown: read-only OpenSC PKCS#11 authentication, full-window Hardware Lock Shield, card-removal OS screen lock, Ablation PDF signing, and tamper-evident SHA-384 audit ledger.",
                    "Create Models & Lab Partners: 5-stage Isotope Fusion (CGEM) streaming Karcher SLERP (< 250 MB RAM), Mixed-Precision Q4_0+F16 LoRA Studio (Counterexample F14 fix), zero-label cross-family self-play (gamma_ID = 0), and Capped-Tsallis K_band bandpass sampling.",
                    "Native Cross-Platform & MCP Parity: GTK3 + Cairo on Linux, PySide6/PyQt6 parity on macOS and Windows, plus a pure-Python JSON-RPC 2.0 stdio MCP server exposing 11 advisory tools.",
                ),
            ),
            HelpSection(
                heading="Verify your workstation in two commands",
                commands=(
                    HelpCommandSnippet(
                        label="Run full environment and storage preflight",
                        command="gem-dashboard doctor",
                        note="Verifies Python, GTK3/Qt6 GUI readiness, Lab Partners storage pool, llama-quantize, 0600 credentials, and the Halbwachs kernel.",
                    ),
                    HelpCommandSnippet(
                        label="Run the live 12-control NIST 800-53 / DISA STIG self-audit",
                        command="gem-dashboard security audit",
                        note="Checks CAC lock posture, Air-Gap boundary, zero-CVE cryptography, 0700/0600 permissions, CRL freshness, and SHA-384 ledger continuity.",
                    ),
                ),
            ),
        ),
        see_also=(
            "defense-security-4-pillars",
            "cac-piv-smartcard-lockdown",
            "isotope-fusion-and-lab-partners",
            "visual-overview",
            "sessions-and-sha384-ledger",
        ),
    ),
    HelpTopic(
        id="visual-overview",
        category_id="workspace",
        title="Visual overview of GEM",
        summary="A visual tour of the centered GEM emblem Top Bar, Show Apps overview, Canvas, and workbench panels.",
        topic_type="concept",
        featured_order=2,
        accent="blue",
        launch_app_id="live",
        lead=(
            "GEM opens with a calm split layout: your native multi-tab CLI on the left and the "
            "minimalist GNOME-structured GEM OS Canvas on the right, crowned by the centered GEM emblem button."
        ),
        aliases=("ui", "interface", "layout", "top bar", "show apps", "activities", "columns", "tour"),
        cli_tokens=("gem-dashboard tour", "gem-dashboard gui"),
        shortcuts=("Ctrl+Space", "Ctrl+K", "Ctrl+Shift+D", "F1"),
        sections=(
            HelpSection(
                heading="Anatomy of the main window",
                diagram=(
                    "+--------------------------------------------------------------------+\n"
                    "| [Pinned Blue Apps]                  [Pinned Pink/Settings]|\n"
                    "+-------------------------+------------------------------------------+\n"
                    "| NATIVE MULTI-TAB CLI    | DEDICATED FULL-PANEL APP / CANVAS        |\n"
                    "| (agy, claude, codex,    | <- Canvas   [App Title]   [Pop-Out]      |\n"
                    "|  bash, gem-dashboard)   |                                          |\n"
                    "|                         |  * Click GEM emblem or press Ctrl+Space     |\n"
                    "|  Shares $GEM_SESSION    |    to open the Show Apps Overview        |\n"
                    "|  automatically          |  * Press F1 anywhere for context Help    |\n"
                    "+-------------------------+------------------------------------------+"
                ),
                bullets=(
                    "Centered GEM emblem button: click or press Ctrl+Space to open the opaque Show Apps & Dynamic Workspaces overview.",
                    "Type to search immediately: while Show Apps is open, start typing any app name or keyword and press Enter.",
                    "Pin to Bar: right-click any app tile to pin it to the Top Bar (Blue apps left of GEM emblem, Pink and Settings right).",
                    "Dual-Layer Inspector in Live: top half lists chronological traces; bottom half pairs Diagnostic Summary with IMMUTABLE RECORD (SHA-384).",
                ),
            ),
            HelpSection(
                heading="Run the interactive 10-stop live tour",
                paragraphs=(
                    "GEM includes a sanctioned UI_TOUR runner that steps through Live Traces, Optics, "
                    "Automaton, Evals, Model Rack, and Repeater inside your open window.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Launch guided live walkthrough",
                        command="gem-dashboard tour",
                        note="Drives the live GEM window through 10 annotated stops via local IPC.",
                    ),
                ),
            ),
        ),
        see_also=("manage-workspaces-and-pins", "popout-dual-monitor-cli", "keyboard-shortcuts-reference", "apps-directory-reference"),
    ),
    HelpTopic(
        id="sessions-and-sha384-ledger",
        category_id="sessions",
        title="Sessions, Gate & Selective Abstention",
        summary="Understand $GEM_SESSION SHA-384 ledgers, A_tau(p), Phi_4(p), and the Halbwachs C0 -> C1 -> C2 gate.",
        topic_type="concept",
        featured_order=3,
        accent="pink",
        launch_app_id="automaton",
        lead=(
            "Every GEM run records events into an append-only SHA-384 hash chain and gates uncertain "
            "or conflicting model outputs through a deterministic synchronous state machine."
        ),
        aliases=(
            "session", "sha384", "wal", "sqlite", "gate", "abstention", "safety stop",
            "no_trade", "a_tau", "phi4", "halbwachs", "events.jsonl",
        ),
        cli_tokens=("gem-dashboard state", "gem-dashboard evaluate", "gem-dashboard audit", "gem-dashboard observe"),
        sections=(
            HelpSection(
                heading="How $GEM_SESSION links CLI and GUI",
                paragraphs=(
                    "When GEM starts, it sets $GEM_SESSION inside every embedded terminal tab. "
                    "Any CLI command, benchmark, or proxy call writes canonical JSON lines linked by "
                    "prev_sha384 -> event_sha384 into events.jsonl and indexes them in SQLite WAL.",
                ),
                bullets=(
                    "Zero hidden state: external terminals can attach to the same session with gem-dashboard attach latest.",
                    "Cryptographic tamper detection: mutating a single historical field breaks the SHA-384 chain on audit.",
                    "Live Diagnostics sync: the Blue Traces table, Optics simplex, and Sunburst ring update as rows land.",
                ),
            ),
            HelpSection(
                heading="Selective Abstention and the Halbwachs gate",
                paragraphs=(
                    "GEM never lets a model steer itself inside the same turn. Distributional metrics "
                    "from turn t - 1 cross a strict pre(state) register into a loop-free 3-state controller.",
                ),
                table=HelpTable(
                    headers=("Gate State", "Trigger Condition", "Operational Action"),
                    rows=(
                        ("C0_READY", "A_tau <= 1, low VPIN, clean taint", "Pass output normally (NO_TRADE silence when settled)"),
                        ("C1_ESCALATED", "Multi-modal support (A_tau >= 2) or peer discordance", "Gather more evidence or escalate to independent peer family"),
                        ("C2_CONTAINED", "Overconfident error risk, taint fault, or invariant trip", "Selective Abstention (ABSTAIN / DEFER) and halt unsafe egress"),
                    ),
                ),
            ),
            HelpSection(
                heading="Inspect and verify the active session",
                commands=(
                    HelpCommandSnippet(
                        label="Print live shared session state",
                        command="gem-dashboard state",
                    ),
                    HelpCommandSnippet(
                        label="Run 0-token SHA-384 chain and Pareto audit",
                        command="gem-dashboard evaluate --json",
                    ),
                ),
            ),
        ),
        see_also=("distributional-geometry-overview", "halbwachs-synchronous-controller", "export-and-audit-referee-bundle"),
    ),
    HelpTopic(
        id="start-apps-and-first-run",
        category_id="models",
        title="Start apps, probes & evaluations",
        summary="Run your first 0-key offline replay demo, launch apps from Show Apps, or pull a 3-family starter kit.",
        topic_type="task",
        featured_order=4,
        accent="pink",
        launch_app_id="evals",
        lead=(
            "You can test GEM's full distributional pipeline in under one minute with zero API keys "
            "and zero model downloads using the bundled offline replay suite."
        ),
        aliases=("start", "quickstart", "getting started", "first run", "demo", "launch apps", "begin"),
        cli_tokens=("gem-dashboard demo", "gem-dashboard probe", "gem-dashboard guides", "gem-dashboard gui"),
        shortcuts=("Ctrl+Space", "Ctrl+K"),
        sections=(
            HelpSection(
                heading="Run the 5 verified offline demos (0 GB download)",
                steps=(
                    "Open GEM (`gem-dashboard gui`) or any terminal sharing $GEM_SESSION.",
                    "Run `gem-dashboard demo` to replay all 5 Operational Metacognition scenarios (cross-vendor rescue, 3-family fake-entity detection, code AST witness, and conformal NO_TRADE).",
                    "Press Ctrl+Space and select Live (or click the pinned Live button) to inspect every recorded trace and SHA-384 receipt.",
                    "Select any row to view its Diagnostic Summary on the left and its Output Distribution Simplex or Halbwachs diagram on the right.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Run all 5 offline verification demos",
                        command="gem-dashboard demo",
                    ),
                    HelpCommandSnippet(
                        label="Check RAM-matched local starter model kits",
                        command="gem-dashboard guides --kits",
                    ),
                ),
            ),
            HelpSection(
                heading="Launch any GEM app in one hop",
                steps=(
                    "Press Ctrl+Space (or click the centered GEM emblem logo) to open Show Apps.",
                    "Type the first few letters of any instrument (for example `optics`, `fuzzer`, `capture`, `vault`, or `help`).",
                    "Press Enter to open the app on the current workspace, or right-click to open on a new workspace, pin to Top Bar, or add to Canvas.",
                ),
                callout_kind="TIP",
                callout_text="Press F1 from any GEM panel to jump straight to the matching topic in GEM Desktop Guide.",
            ),
        ),
        see_also=("starter-model-kits", "connect-local-models", "run-cross-model-eval", "apps-directory-reference"),
    ),

    # ======================== CATEGORY 1: WORKSPACE & CANVAS ========================
    HelpTopic(
        id="manage-workspaces-and-pins",
        category_id="workspace",
        title="Manage workspaces, Canvas icons, and Top Bar pins",
        summary="Organize active panels across dynamic workspaces, choose icon packs, and customize Top Bar pins.",
        topic_type="task",
        launch_app_id="settings:dock",
        lead=(
            "GEM keeps the Canvas blank and the Top Bar minimal by default so you pin only the "
            "instruments you use daily and isolate parallel investigations into dynamic workspaces."
        ),
        aliases=("canvas", "pins", "dock", "icon pack", "backdrop", "workspaces", "appearance", "theme"),
        shortcuts=("Ctrl+Alt+Left", "Ctrl+Alt+Right", "Ctrl+Space", "Ctrl+K"),
        sections=(
            HelpSection(
                heading="Pin apps to the Top Bar or desktop Canvas",
                steps=(
                    "Open Show Apps with Ctrl+Space or click GEM emblem in the Top Bar.",
                    "Right-click any app tile and choose Pin to Bar to keep it flanking GEM emblem, or Add to Canvas to place a desktop shortcut.",
                    "Open Settings -> Canvas & Bar to reorder pins, switch between 5 built-in Cairo icon packs (Obsidian '87, Litho Plate '87, Blueprint '87, GEM Optical, Bare Ink), or toggle Horizon Grid '87.",
                ),
            ),
            HelpSection(
                heading="Switch and isolate dynamic workspaces",
                steps=(
                    "Open a second instrument on a fresh workspace by right-clicking its tile and choosing Open on New Workspace.",
                    "Step between workspaces with Ctrl+Alt+Left and Ctrl+Alt+Right.",
                    "Close finished workspaces from the miniature strip at the top of Show Apps; GEM always preserves one clean trailing workspace.",
                ),
            ),
        ),
        see_also=("visual-overview", "popout-dual-monitor-cli", "keyboard-shortcuts-reference"),
    ),
    HelpTopic(
        id="popout-dual-monitor-cli",
        category_id="workspace",
        title="Detach the native CLI onto a second monitor",
        summary="Pop out the embedded terminal into a standalone GEM CLI window without dropping running agents.",
        topic_type="task",
        launch_app_id="action:popout",
        lead=(
            "Pop-Out moves your live VTE terminal tabs (including active Antigravity, Claude Code, "
            "or Codex sessions) into a separate window while expanding the right workbench to 100% width."
        ),
        aliases=("popout", "dual monitor", "second screen", "detach terminal", "dock cli", "split"),
        shortcuts=("Ctrl+Shift+D", "Ctrl+Shift+M"),
        sections=(
            HelpSection(
                heading="Pop out and re-dock with zero dropped PTY bytes",
                steps=(
                    "Press Ctrl+Shift+D (or click the Pop-Out app tile in Show Apps).",
                    "Move the detached GEM CLI window onto your secondary monitor; $GEM_SESSION stays bound to the exact same ledger.",
                    "Click the GEM CLI title button or press Ctrl+Shift+D again to dock the terminal seamlessly back into the main window.",
                ),
                callout_kind="NOTE",
                callout_text="Closing the detached GEM CLI window automatically re-docks it into the main window rather than killing running terminal processes.",
            ),
            HelpSection(
                heading="Merge /btw side questions into the main agent thread",
                paragraphs=(
                    "Press Ctrl+Shift+M (or click Merge /btw in the terminal toolbar) to hand off "
                    "a SHA-256 verified /btw packet back to the main thread and log a BTW_MERGE_TRIGGERED trace.",
                ),
            ),
        ),
        see_also=("visual-overview", "manage-workspaces-and-pins", "keyboard-shortcuts-reference"),
    ),
    HelpTopic(
        id="apps-directory-reference",
        category_id="workspace",
        title="GEM OS Shell Apps Directory Reference",
        summary="Live auto-synchronized inventory of every built-in app, studio, and settings page in GEM.",
        topic_type="reference",
        dynamic_source="apps_catalog",
        launch_app_id="canvas",
        lead=(
            "This reference table is generated directly from GEM's live GEM_APP_CATALOG registry so "
            "every listed app ID, Show Apps page, and CLI launcher stays synchronized with disk."
        ),
        aliases=("apps", "catalog", "all apps", "directory", "tools list", "instruments"),
        sections=(
            HelpSection(
                heading="How to launch any listed app",
                paragraphs=(
                    "Press Ctrl+K to search by label or keyword, or run `gem-dashboard gui --app <app_id>` "
                    "from a terminal to open directly onto a specific full-panel app.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Launch GEM directly on a specific app",
                        command="gem-dashboard gui --app optics",
                    ),
                ),
            ),
        ),
        see_also=("visual-overview", "cli-command-reference", "creative-and-kernel-studios"),
    ),

    # ======================== CATEGORY 2: MODELS & GATEWAY ========================
    HelpTopic(
        id="connect-local-models",
        category_id="models",
        title="Connect Ollama, llama.cpp, and custom API providers",
        summary="Configure local open-weight runtimes or custom API endpoints with 0600 credential isolation.",
        topic_type="task",
        launch_app_id="models",
        lead=(
            "GEM probes local Ollama (:11434) and llama-server (:8088) endpoints automatically and lets "
            "you add OpenAI-compatible or custom providers without writing secrets into session logs."
        ),
        aliases=("ollama", "llama.cpp", "gguf", "api key", "provider", "model rack", "setup", "endpoint"),
        cli_tokens=("gem-dashboard setup status", "gem-dashboard setup add", "gem-dashboard setup test", "gem-dashboard models list"),
        sections=(
            HelpSection(
                heading="Check detected local models",
                steps=(
                    "Start Ollama locally (default http://127.0.0.1:11434) or llama-server (http://127.0.0.1:8088).",
                    "Open Models from Show Apps to view local weights, RAM fit, and top_logprobs capability.",
                    "Confirm reachability from the CLI with `gem-dashboard setup status`.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect local runtimes and configured providers",
                        command="gem-dashboard setup status --json",
                    ),
                    HelpCommandSnippet(
                        label="List available models in the Model Rack",
                        command="gem-dashboard models list",
                    ),
                ),
            ),
            HelpSection(
                heading="Add and test a custom endpoint safely",
                steps=(
                    "Run `gem-dashboard setup add` (or open Models -> + Setup / Add...) to register a local server or API key.",
                    "Verify connectivity and top_logprobs availability with `gem-dashboard setup test`.",
                ),
                callout_kind="NOTE",
                callout_text="Credentials are stored locally with 0600 permissions in ~/.config/caustic/custom_models.json and are redacted from all SHA-384 traces and exported bundles.",
            ),
        ),
        see_also=("starter-model-kits", "configure-inference-gateway", "troubleshoot-doctor-and-ports"),
    ),
    HelpTopic(
        id="starter-model-kits",
        category_id="models",
        title="Starter Model Kits & Host RAM Fit Reference",
        summary="Hardware-checked 3-family starter kits evaluated live against your machine's available RAM.",
        topic_type="reference",
        dynamic_source="starter_kits",
        launch_app_id="models",
        lead=(
            "Cross-family calibration works best when reference peers come from distinct vendor "
            "architectures rather than three checkpoints from the same pretraining lineage."
        ),
        aliases=("kits", "starter kits", "ram", "hardware", "gemma", "qwen", "granite", "ministral", "nemotron"),
        cli_tokens=("gem-dashboard guides --kits", "gem-dashboard optimize"),
        sections=(
            HelpSection(
                heading="Why three distinct vendor families matter",
                paragraphs=(
                    "Models from the same family share correlated tokenizer artifacts and pretraining "
                    "errors. Combining independent architectures (for example Google Gemma, Alibaba Qwen, "
                    "IBM Granite, Mistral, or NVIDIA Mamba-2 SSM) turns correlated errors into measurable VPIN disagreement.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Print JSON RAM fit status for all starter kits",
                        command="gem-dashboard guides --kits --json",
                    ),
                ),
            ),
        ),
        see_also=("connect-local-models", "start-apps-and-first-run", "cross-family-discordance-matrix"),
    ),
    HelpTopic(
        id="configure-inference-gateway",
        category_id="models",
        title="Route apps through the loopback Inference Gateway",
        summary="Point OpenAI-compatible clients at 127.0.0.1:8790 to log, inspect, or steer live LLM calls.",
        topic_type="task",
        launch_app_id="intercept",
        lead=(
            "GEM's loopback gateway exposes an OpenAI-compatible endpoint so external scripts, "
            "IDEs, and agents stream every request and response into your active $GEM_SESSION ledger."
        ),
        aliases=("gateway", "proxy", "8790", "openai", "base url", "loopback", "transparent proxy"),
        cli_tokens=("gem-dashboard gateway", "gem-dashboard proxy"),
        sections=(
            HelpSection(
                heading="Start the loopback gateway and point a client at it",
                steps=(
                    "Launch the gateway on loopback port 8790 or start it from Settings -> Gateway.",
                    "Set `OPENAI_BASE_URL=http://127.0.0.1:8790/v1` in the client process you want to observe.",
                    "Open Intercept in GEM to watch requests arrive live, optionally pausing individual turns to inspect headers, payloads, and taint scores before forwarding.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Run loopback gateway self-test",
                        command="gem-dashboard proxy --self-test --session-taint",
                    ),
                ),
                callout_kind="CAUTION",
                callout_text="Bind the gateway strictly to 127.0.0.1 loopback. Never expose an unauthenticated local proxy on 0.0.0.0.",
            ),
        ),
        see_also=("run-security-fuzzer-and-intercept", "connect-local-models", "isotope-fusion-and-lab-partners", "troubleshoot-doctor-and-ports"),
    ),
    HelpTopic(
        id="isotope-fusion-and-lab-partners",
        category_id="models",
        title="Create Models (Isotope Fusion & Mixed-F16 LoRA) & Lab Partners",
        summary="Fuse same-backbone Q8_0 checkpoints (< 250 MB RAM), patch Mixed-F16 LoRAs, run self-play, and publish clean HF cards.",
        topic_type="task",
        launch_app_id="models",
        lead=(
            "Models -> Create Models unifies two verified local model-creation engines alongside the "
            "Lab Partners Bench for cross-family epistemic independence (gamma_ID = 0)."
        ),
        aliases=(
            "isotope fusion", "cgem", "create models", "lab partners", "slerp", "karcher",
            "lora", "f14", "mixed-f16", "cgem.json", "self-play", "bandpass", "k_band",
            "storage pool", "llama-quantize", "publish hugging face",
        ),
        cli_tokens=(
            "gem-dashboard fuse env",
            "gem-dashboard fuse set-pool",
            "gem-dashboard fuse export-recipe",
            "gem-dashboard lora f14-proof",
            "gem-dashboard partners list",
            "gem-dashboard partners self-play",
            "gem-dashboard bandpass bench",
        ),
        sections=(
            HelpSection(
                heading="5-Stage Isotope Fusion (CGEM) workflow",
                steps=(
                    "Stage 1 (Recipe): Pick one of 5 Lab Partner presets or configure custom role, runtime parameters, and concise system prompt.",
                    "Stage 2 (Isotopes & Storage Pool): Verify free disk space and portable llama-quantize discovery, pick an alternate storage pool if root disk is low, and run Stage 0 HTTP-Range header probes + Stage 1 supply-chain vetting and tensor parity.",
                    "Stage 3 (Knobs, Sliders, Tasks & Recipes): Tune CGEM knobs, dial live normalized per-isotope sliders (summing to 100.0%), edit audition and disjoint held-out tasks, seal SHA-384 pre-registration, or export/import portable zero-PII .cgem.json recipes.",
                    "Stage 4 (Streaming Merge): Stream Q8_0 Riemannian Karcher SLERP (< 250 MB peak RAM, 0 NaN/Inf fail-closed) and quantize to Q4_K_M with optional BF16 mmproj vision projector attachment.",
                    "Stage 5 (Graduation Gate): Run paired Pre-Fusion vs. Post-Fusion McNemar exact exams; auto-promote :latest only when all locked gates clear, or inspect receipts and dry-run publish sanitized model cards to Hugging Face Hub.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect Lab Partners storage pools and portable llama-quantize",
                        command="gem-dashboard fuse env",
                    ),
                    HelpCommandSnippet(
                        label="Export a portable zero-PII SHA-384 .cgem.json recipe",
                        command="gem-dashboard fuse export-recipe --out reviewer.cgem.json --archetype skeptical_reviewer",
                    ),
                ),
            ),
            HelpSection(
                heading="Mixed-Precision Q4_0 + F16 LoRA Studio (Counterexample F14 Fix)",
                paragraphs=(
                    "Re-quantizing small rank-8 LoRA weight deltas into 4-bit Q4_0 can erase >90% of the "
                    "update direction (cosine ~0.066). Keeping only patched tensors in F16 while leaving "
                    "unpatched tensors at Q4_0 restores cosine retention above 0.999 with minimal file growth.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Prove Counterexample F14 live (Q4_0 vs. Mixed-F16 cosine retention)",
                        command="gem-dashboard lora f14-proof",
                    ),
                ),
            ),
            HelpSection(
                heading="Zero-Label Cross-Family Self-Play & K_band Creativity Bandpass",
                bullets=(
                    "Cross-Family Self-Play (gamma_ID = 0): pairs two distinct vendor lineages (for example Qwen + Gemma or Llama + Gemma) in an alternating Generator <-> Adversarial Verifier loop graded strictly by external deterministic AST and hygiene verifiers to harvest SHA-384 validated JSONL datasets for Gen N+1.",
                    "Capped-Tsallis K_band Bandpass Sampler: eliminates both tail noise below tau_min (0.0% tail leak) and cliche monopoly above tau_max, firing ABSTAIN_AND_WIDEN when A_{tau_min}(p) == 0. Available on loopback POST http://127.0.0.1:8790/v1/bandpass/sample.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Benchmark Capped-Tsallis K_band vs. top-p and min-p",
                        command="gem-dashboard bandpass bench",
                    ),
                    HelpCommandSnippet(
                        label="Run a zero-label gamma_ID=0 cross-family self-play harvest",
                        command="gem-dashboard partners self-play --max-prompts 2",
                    ),
                ),
            ),
        ),
        see_also=("mcp-server-and-cross-platform", "connect-local-models", "vet-open-weight-models", "cross-family-discordance-matrix"),
    ),
    HelpTopic(
        id="mcp-server-and-cross-platform",
        category_id="models",
        title="Native GEM MCP Server, Qt6 Desktop Parity & Signed Updater",
        summary="Connect Claude Desktop, Cursor, or Antigravity via stdio MCP (11 tools), run Qt6 on macOS/Windows, and manage signed updates.",
        topic_type="reference",
        launch_app_id="software_updater",
        lead=(
            "GEM ships a zero-dependency pure-Python JSON-RPC 2.0 stdio MCP server, full cross-platform "
            "Qt6 desktop parity (PySide6/PyQt6), an App Center, and a signed Software Updater with rollback."
        ),
        aliases=(
            "mcp", "claude desktop", "cursor", "json-rpc", "stdio", "qt6", "macos", "windows",
            "software updater", "updater", "rollback", "ed25519", "app center", "store",
        ),
        cli_tokens=(
            "gem-dashboard mcp list",
            "gem-dashboard mcp print-config",
            "gem-dashboard mcp serve",
            "gem-dashboard update status",
            "gem-dashboard store list",
        ),
        sections=(
            HelpSection(
                heading="11 Native Advisory MCP Tools (Stdio JSON-RPC 2.0)",
                paragraphs=(
                    "External AI coding clients can call GEM's optics, static supply-chain vetting, "
                    "Counterexample F14 proof, storage pre-flight, and Lab Partners pairing directly over "
                    "stdio with recursive secret redaction and strict advisory-only constitutional invariants.",
                ),
                table=HelpTable(
                    headers=("MCP Tool", "Purpose"),
                    rows=(
                        ("gem_doctor / gem_fuse_env", "Host readiness, disk pools, and portable llama-quantize inspection"),
                        ("gem_optics_eval / gem_trace_query", "Evaluate A_tau, Phi_4, H, decision gate, and read SHA-384 session traces"),
                        ("gem_vet_model / gem_fuse_probe", "Layer-1 GGUF static vetting and zero-download HTTP-Range header probes"),
                        ("gem_f14_proof / gem_lora_validate", "Counterexample F14 retention proof and SHA-384 JSONL dataset validation"),
                        ("gem_partners_list / pair / ask", "Query Lab Partners bench, pair gamma_ID=0 duos, and run zero-swap desk queries"),
                    ),
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Print ready-to-paste MCP client JSON config",
                        command="gem-dashboard mcp print-config",
                    ),
                    HelpCommandSnippet(
                        label="List all 11 exposed GEM MCP tools",
                        command="gem-dashboard mcp list",
                    ),
                ),
            ),
            HelpSection(
                heading="Cross-Platform Qt6 Parity, Signed Software Updater & App Center",
                bullets=(
                    "Qt6 Parity (macOS, Windows, Linux): `gem-dashboard gui --backend qt` opens the full 3-column workbench including Models (Catalog | Create Models | Lab Partners) and the Security tab (Layer-1 Vet, F14 Proof, Storage Inspector, MCP JSON).",
                    "Signed Software Updater: verifies Ed25519/SHA-384 channel manifests (`stable`, `beta`, `nightly`, `local`), supports `--dry-run`, and retains automatic rollback checkpoints.",
                    "SHA-384 App Center: installs, offloads, restores, and verifies `.gemss.zip` app bundles locally with `gem-dashboard store verify`.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Check signed GEM update channel status",
                        command="gem-dashboard update status",
                    ),
                    HelpCommandSnippet(
                        label="Verify App Center SHA-384 bundle integrity",
                        command="gem-dashboard store verify",
                    ),
                ),
            ),
        ),
        see_also=("isotope-fusion-and-lab-partners", "defense-security-4-pillars", "cli-command-reference"),
    ),

    # ======================== CATEGORY 3: DIAGNOSTICS & GEOMETRY ========================
    HelpTopic(
        id="distributional-geometry-overview",
        category_id="diagnostics",
        title="Output Distribution Simplex, A_tau(p), and Phi_4(p)",
        summary="Interpret Accessible Volume, Quartic Sharpness, and Bandpass functionals from next-token logprobs.",
        topic_type="concept",
        launch_app_id="optics",
        lead=(
            "Output distribution geometry counts surviving candidate answers above a probability floor "
            "and measures probability concentration in a single forward pass."
        ),
        aliases=(
            "optics", "simplex", "a_tau", "phi4", "phi_4", "k_band", "logprobs", "entropy",
            "sharpness", "accessible volume", "bluff", "bluffing", "overconfident error",
            "calibration failure", "answer probabilities", "check answer certainty", "torn",
        ),
        cli_tokens=("gem-dashboard observe", "gem-dashboard probe", "gem-dashboard sweep", "gem-dashboard entropy"),
        sections=(
            HelpSection(
                heading="How to read the three primary geometry signals",
                table=HelpTable(
                    headers=("Metric", "Formula / Range", "Operational Interpretation"),
                    rows=(
                        ("A_tau(p)", "|{x : p(x) > tau}|, default tau=0.12", "0 = support collapse; 1 = single clear contender; >= 2 = multi-modal support (epistemic ambiguity)"),
                        ("Phi_4(p)", "M_4^(1/4) = (sum p(x)^4)^(1/4)", "Quartic sharpness in [K^(-3/4), 1]; >= 0.85 flags high sharpness requiring peer check against overconfident errors"),
                        ("K_band(p)", "int_{tau_min}^{tau_max} A_tau(p) d(tau)", "Mesoscopic bandpass integral; excludes Shannon tail-noise poles (< tau_min) and single-token monopoly (> tau_max)"),
                    ),
                ),
            ),
            HelpSection(
                heading="Run a live distributional probe or offline tau sweep",
                commands=(
                    HelpCommandSnippet(
                        label="Evaluate A_tau, Phi_4, and K_band at 0 cloud tokens",
                        command="gem-dashboard observe --probs 0.48,0.44,0.05,0.03 --tau 0.12 --json",
                    ),
                    HelpCommandSnippet(
                        label="Sweep tau thresholds over saved session simplexes (0 tokens)",
                        command="gem-dashboard sweep",
                    ),
                ),
            ),
            HelpSection(
                heading="Formal mathematical definitions and counterexamples",
                collapsible=True,
                paragraphs=(
                    "A_tau(p) = sum_{x in X} 1[p(x) > tau],  K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau). "
                    "Restricting integration to [tau_min, tau_max] eliminates jump variance near p(x) = tau (Counterexample F1) "
                    "and negative differential entropy under coordinate rescaling (Counterexample F4).",
                ),
                bullets=(
                    "Gustafson non-identifiability (F3): gamma_ID = 0 proves extra API calls to the same black-box model cannot recover hidden weight errors; GEM distinguishes GATHER_MORE_SAMPLES from ESCALATE_NEW_MODEL.",
                    "Capped-Tsallis variational policy p*(x): produces exact sparse support with 0.0% sub-threshold leakage when A_tau <= 1.",
                ),
            ),
        ),
        see_also=("halbwachs-synchronous-controller", "cross-family-discordance-matrix", "mid-thought-preemption", "sessions-and-sha384-ledger"),
    ),
    HelpTopic(
        id="halbwachs-synchronous-controller",
        category_id="diagnostics",
        title="Halbwachs Synchronous Controller & pre(state) Delay",
        summary="Understand the loop-free 6 -> 3 quotient automaton and past-time safety observers.",
        topic_type="concept",
        launch_app_id="automaton",
        lead=(
            "GEM isolates stochastic LLM generation from deterministic control decisions using a "
            "synchronous Mealy kernel with an explicit one-turn pre(state) feedback delay."
        ),
        aliases=("automaton", "halbwachs", "mealy", "pre(state)", "c0_ready", "c1_escalated", "c2_contained", "observers"),
        cli_tokens=("gem-dashboard doctor", "gem-dashboard proofs --all"),
        sections=(
            HelpSection(
                heading="Loop-free verification wrapper architecture",
                diagram=(
                    "   +-------------------------------------------------+\n"
                    "   | P' (Halbwachs Verification Wrapper)             |\n"
                    "   |                                                 |\n"
                    "   |  prompt_t ---> [ P: Synchronous Kernel ] ---> act_t\n"
                    "   |                     ^           |               |\n"
                    "   |                     |           v               |\n"
                    "   |               [ pre(state) ] <--+-- [ Observers O1..O4 ]\n"
                    "   +-------------------------------------------------+\n"
                    "   Quotient states:  C0_READY  -->  C1_ESCALATED  -->  C2_CONTAINED"
                ),
                paragraphs=(
                    "Because every feedback arc passes through pre(state), no turn reads its own "
                    "unverified in-flight output. Past-time safety observers O1 through O4 check "
                    "monotone escalation, containment lock, and bounded tick latency deterministically.",
                ),
            ),
            HelpSection(
                heading="Verify symbolic and bisimulation proofs",
                commands=(
                    HelpCommandSnippet(
                        label="Run bundled zero-residual proof suite",
                        command="gem-dashboard proofs --all",
                    ),
                ),
            ),
        ),
        see_also=("distributional-geometry-overview", "mid-thought-preemption", "sessions-and-sha384-ledger"),
    ),
    HelpTopic(
        id="mid-thought-preemption",
        category_id="diagnostics",
        title="Preempt reasoning spirals before token budgets burn",
        summary="Detect early commit locks or oscillating reasoning traces with exact probe-overhead accounting.",
        topic_type="task",
        launch_app_id="automaton",
        lead=(
            "Reasoning-trace preemption separates smooth prose fluency (Phi_4_stream) from true "
            "forced-exit answer certainty (A_tau, Phi_4, VPIN_k) at prefix checkpoints."
        ),
        aliases=("preempt", "cot", "reasoning", "think budget", "early commit", "spiral", "abort", "natural eot"),
        cli_tokens=("gem-dashboard preempt",),
        sections=(
            HelpSection(
                heading="Run a mid-thought preemption trace",
                steps=(
                    "Select a local reasoning model in Models or pass `--model ollama/<tag>` on the CLI.",
                    "Run `gem-dashboard preempt` with your prompt and checkpoint stride.",
                    "Inspect the resulting decision: COMMIT_EARLY (answer converged early), ABORT_SPIRAL (oscillating loop preempted), or Natural EOT vs. Budget Exhausted.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect preemption CLI options",
                        command="gem-dashboard preempt --help",
                    ),
                ),
                callout_kind="NOTE",
                callout_text="GEM always reports net token savings after subtracting exact forced-exit probe overhead (T + c_p * N_p).",
            ),
        ),
        see_also=("halbwachs-synchronous-controller", "distributional-geometry-overview", "run-cross-model-eval"),
    ),
    HelpTopic(
        id="explore-baobab-sunburst",
        category_id="diagnostics",
        title="Explore session telemetry with Baobab Sunburst",
        summary="Drill down from model family to probe category to individual leaf traces in a 60fps concentric ring.",
        topic_type="task",
        launch_app_id="sunburst",
        lead=(
            "The Baobab Sunburst renders every absorbed session trace as an interactive radial "
            "hierarchy: Model -> Phase / Category -> Outcome Leaf."
        ),
        aliases=("sunburst", "baobab", "ring", "chart", "hierarchy", "drilldown", "visual"),
        sections=(
            HelpSection(
                heading="Navigate rings and isolate crashes",
                steps=(
                    "Open Sunburst from Show Apps (or switch to Dashboard -> Sunburst).",
                    "Hover any arc to inspect non-overlapping leader-line counts and click an arc to zoom into that branch.",
                    "Scroll the mouse wheel to adjust ring depth (1 to 3) or toggle between Baobab palette and Outcome Status colors.",
                    "Click Open in Rome OS (Isolated) to view the same live $GEM_SESSION ring inside a crash-isolated WebKit2GTK process.",
                ),
            ),
        ),
        see_also=("visual-overview", "cross-family-discordance-matrix", "creative-and-kernel-studios"),
    ),

    # ======================== CATEGORY 4: EVALS & DISCORDANCE ========================
    HelpTopic(
        id="run-cross-model-eval",
        category_id="evals",
        title="Run a Cross-Model Benchmark Evaluation",
        summary="Evaluate local or API models on bundled calibration suites or custom CSV/JSONL prompt sets.",
        topic_type="task",
        launch_app_id="evals",
        lead=(
            "Cross-model evaluations measure accuracy, overconfident error rate, selective abstention "
            "coverage, and cross-family agreement on fixed prompts with immutable SHA-384 receipts."
        ),
        aliases=("eval", "evals", "bench", "benchmark", "shootout", "hf shootout", "truthfulqa", "mmlu", "dataset"),
        cli_tokens=("gem-dashboard bench", "gem-dashboard eval", "gem-dashboard shootout", "gem-dashboard hud"),
        sections=(
            HelpSection(
                heading="Run a bundled or custom evaluation",
                steps=(
                    "Open Evals from Show Apps (or work directly in the left CLI).",
                    "Dry-run a custom JSONL/CSV dataset first with `gem-dashboard eval --dry-run` to verify prompt columns and item count.",
                    "Launch the evaluation and monitor the live Scoreboard HUD (`gem-dashboard hud`) for per-model accuracy, NO_TRADE rate, and discordant pairs.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect bundled calibration benchmark options",
                        command="gem-dashboard bench --help",
                    ),
                    HelpCommandSnippet(
                        label="Print live per-arm scoreboard and discordant pairs",
                        command="gem-dashboard hud",
                    ),
                ),
            ),
            HelpSection(
                heading="Replay and mutate single prompts in Repeater",
                paragraphs=(
                    "Right-click any trace row in Live and choose Send to Repeater to vary the prompt, "
                    "target model, or threshold tau and compare the new Output Distribution Simplex side by side.",
                ),
            ),
        ),
        see_also=("cross-family-discordance-matrix", "preregister-ab-comparison", "starter-model-kits"),
    ),
    HelpTopic(
        id="cross-family-discordance-matrix",
        category_id="evals",
        title="Read the Cross-Family Discordance Matrix",
        summary="Isolate exact McNemar discordant pairs (0 -> 1 rescues vs. 1 -> 0 regressions) across model families.",
        topic_type="concept",
        launch_app_id="discordance",
        lead=(
            "Aggregate accuracy hides whether two models fail on the same prompts or complementary "
            "prompts; the Discordance Matrix exposes every item where families disagree."
        ),
        aliases=("matrix", "discordance", "mcnemar", "flip", "flips", "flip autopsy", "flip radar", "vpin", "compare"),
        cli_tokens=("gem-dashboard hud", "gem-dashboard compare"),
        sections=(
            HelpSection(
                heading="Interpreting discordant pair counts",
                bullets=(
                    "Rescues (0 -> 1): items where the primary model produced an overconfident error but the peer family or gate recovered the verified correct answer.",
                    "Regressions (1 -> 0): items where steering or a candidate checkpoint broke a previously correct answer; tracked honestly against every win.",
                    "McNemar exact p-value: tests whether rescue wins statistically outnumber regressions without relying on large-sample Gaussian approximations.",
                ),
            ),
            HelpSection(
                heading="Inspect individual discordant traces",
                steps=(
                    "Open Matrix from Show Apps (or filter Live by the Discordant chip).",
                    "Click any cell or item row to compare both models' outputs, A_tau(p), Phi_4(p), and cross-family VPIN side by side.",
                ),
            ),
        ),
        see_also=("run-cross-model-eval", "preregister-ab-comparison", "distributional-geometry-overview"),
    ),
    HelpTopic(
        id="preregister-ab-comparison",
        category_id="evals",
        title="Pre-register an A/B study and compute paired statistics",
        summary="Freeze thresholds and dataset SHA-384 before running, then export McNemar, Holm, and BCa 95% CIs.",
        topic_type="task",
        launch_app_id="evaluate",
        lead=(
            "Pre-registration prevents threshold shopping by sealing your tau floor, model arms, "
            "hypothesis, and dataset SHA-384 hash before the first prompt executes."
        ),
        aliases=("preregister", "compare", "statistics", "holm", "bca", "bootstrap", "latex", "csv", "ab test"),
        cli_tokens=("gem-dashboard preregister", "gem-dashboard compare", "gem-dashboard stats", "gem-dashboard export-csv"),
        sections=(
            HelpSection(
                heading="Three-step reproducible A/B workflow",
                steps=(
                    "Lock protocol parameters and dataset SHA-384 with `gem-dashboard preregister` before launching any inference arm.",
                    "Run control and treatment arms into distinct sessions.",
                    "Compare both sessions with `gem-dashboard compare` to compute exact two-sided McNemar p-values, Holm-Bonferroni corrections, BCa 95% bootstrap intervals, and Markdown/LaTeX tables.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Freeze protocol thresholds before a run",
                        command="gem-dashboard preregister --name study_v1 --suite hard300 --tau 0.12",
                    ),
                    HelpCommandSnippet(
                        label="Export telemetry and rolling OLS trends to CSV",
                        command="gem-dashboard export-csv",
                    ),
                    HelpCommandSnippet(
                        label="Compute latency quantiles and NO_TRADE savings",
                        command="gem-dashboard stats",
                    ),
                ),
            ),
        ),
        see_also=("export-and-audit-referee-bundle", "cross-family-discordance-matrix", "run-cross-model-eval"),
    ),

    # ======================== CATEGORY 5: MILITARY, CAC & RUNTIME SAFETY ========================
    HelpTopic(
        id="defense-security-4-pillars",
        category_id="safety",
        title="Military & Defense-Grade Security (4-Pillar Workstation Hardening)",
        summary="AES-256-GCM .nuclide.seal vault + CAC 9D wrap, Air-Gap/SCIF kill-switch, Offline CRLs, 12-control STIG/NIST audit, and CycloneDX SBOM.",
        topic_type="concept",
        accent="pink",
        launch_app_id="cac_verifier",
        lead=(
            "GEM implements four modular local workstation security pillars aligned with NIST SP 800-53 "
            "Rev 5, DISA ASD STIG, NIST SP 800-218 SSDF, and CISA Secure by Design, backed by a live "
            "12-control self-audit and CycloneDX 1.5 SBOM exporter."
        ),
        aliases=(
            "military", "military security", "defense", "defense security", "scif", "airgap", "air-gap",
            "stig", "disa", "nist", "800-53", "ssdf", "sbom", "cyclonedx", "vault", "nuclide.seal",
            "aes-256-gcm", "crl", "ocsp", "clipboard wipe", "harden-fs", "zeroization", "security center",
        ),
        cli_tokens=(
            "gem-dashboard security audit",
            "gem-dashboard security airgap",
            "gem-dashboard security harden-fs",
            "gem-dashboard security crl-list",
            "gem-dashboard security sbom",
            "gem-dashboard security vault-seal",
            "gem-dashboard security vault-verify",
        ),
        sections=(
            HelpSection(
                heading="The 4 Defense-Grade Workstation Security Pillars",
                table=HelpTable(
                    headers=("Pillar & Controls", "Implemented Mechanism", "Security Guarantee"),
                    rows=(
                        (
                            "Pillar 1: Data at Rest\n(SC-28 / SC-13)",
                            ".nuclide.seal v1 (AES-256-GCM + PBKDF2-HMAC-SHA-384 600,000 iters + AAD) and CAC Slot 9D RSA-OAEP-SHA-256 hybrid wrap",
                            "O_NOFOLLOW symlink rejection, 0600 atomic writes, zero-knowledge SHA-256/SHA-384 receipts, and ctypes.memset RAM zeroization on lock/card removal",
                        ),
                        (
                            "Pillar 2: Network & Screen\n(AC-11 / SC-7)",
                            "Persistent Air-Gap / SCIF Network Kill-Switch + opt-in OS screen lock (loginctl lock-session)",
                            "Blocks all non-loopback outbound URLs across GEM Browser, HF, GitHub, O'Reilly, and OCSP probes; locks OS session on CAC pull",
                        ),
                        (
                            "Pillar 3: Revocation & Hygiene\n(IA-5(2) / MP-6 / AC-3)",
                            "Offline DoD/CERN CRL Manager, opt-in RFC 6960 OCSP, 20s hash-verified clipboard auto-wipe, and 0700/0600 FS enforcer",
                            "Audits CRL nextUpdate expiry offline, refuses OCSP under Air-Gap, clears clipboard only if secret hash still matches, enforces 0700/0600 and 0 symlinks",
                        ),
                        (
                            "Pillar 4: Continuous Assurance\n(AU-9 / SI-7 / CM-8)",
                            "Live 12-control NIST 800-53 / DISA ASD STIG / CISA SSDF audit + CycloneDX 1.5 JSON SBOM",
                            "Verifies zero-CVE cryptography >= 49.0.0, SHA-384 audit ledger chain, signed PDF tooling, and exports SHA-384 sealed SBOMs",
                        ),
                    ),
                ),
            ),
            HelpSection(
                heading="12-Control Live Self-Audit Matrix (NIST 800-53 / DISA STIG / SSDF)",
                collapsible=True,
                table=HelpTable(
                    headers=("Control", "DISA STIG / SSDF", "Verified Check"),
                    rows=(
                        ("AC-11", "V-222400 / PW.1", "Hardware CAC profile lock, card-removal auto-lock, and OS locker presence"),
                        ("IA-2(1)", "V-222425 / PW.4", "OpenSC PKCS#11 hardware MFA, zero-argv PIN policy, read-only smartcard access"),
                        ("IA-5(2)", "V-222536 / PW.4", "Offline DoD/CERN CA bundle and installed CRL freshness before nextUpdate"),
                        ("SC-7", "V-222577 / PW.8", "Air-Gap / SCIF outbound loopback-only (127.0.0.1 / ::1) boundary enforcement"),
                        ("SC-12", "V-222579 / PW.4", "NIST SP 800-78-5 key size enforcement (RSA >= 2048, P-256..P-521, Ed25519)"),
                        ("SC-13", "V-222585 / PW.4", "Zero-CVE Python cryptography >= 49.0.0 and OpenSSL 3.x availability"),
                        ("SC-28", "V-222596 / PW.4", "AES-256-GCM .nuclide.seal v1 vault and CAC Slot 9D RSA-OAEP key wrapping"),
                        ("MP-6", "V-222554 / PW.7", "In-memory buffer zeroization hooks and <= 30s hash-checked clipboard auto-wipe"),
                        ("AC-3", "V-222602 / PO.3", "0700 directories, 0600 sensitive files, and O_NOFOLLOW zero-symlink audit"),
                        ("AU-9", "V-222481 / RV.1", "Tamper-evident SHA-384 hash-chained cac_audit_ledger.jsonl continuity"),
                        ("SI-7", "V-222609 / PS.2", "Poppler pdfsig + OpenSSL CMS detached signature verification readiness"),
                        ("CM-8", "V-222642 / RV.1", "CycloneDX 1.5 SBOM export and explicit honest regulatory boundary posture"),
                    ),
                ),
            ),
            HelpSection(
                heading="Run Defense-Grade Security commands from the CLI",
                commands=(
                    HelpCommandSnippet(
                        label="Run the live 12-control NIST 800-53 / DISA STIG self-audit",
                        command="gem-dashboard security audit --json",
                    ),
                    HelpCommandSnippet(
                        label="Toggle Air-Gap / SCIF loopback-only network lock",
                        command="gem-dashboard security airgap status",
                        note="Pass `on` or `off` to enforce or release the persistent SCIF outbound kill-switch.",
                    ),
                    HelpCommandSnippet(
                        label="Harden local security directories to 0700 and files to 0600",
                        command="gem-dashboard security harden-fs",
                    ),
                    HelpCommandSnippet(
                        label="Export a SHA-384 sealed CycloneDX 1.5 SBOM",
                        command="gem-dashboard security sbom --output gem_security_sbom.cdx.json",
                    ),
                    HelpCommandSnippet(
                        label="Seal a sensitive workspace file into an AES-256-GCM .nuclide.seal vault",
                        command="gem-dashboard security vault-seal ./artifact.json --output ./artifact.nuclide.seal",
                        note="Add `--cac-cert slot9d.pem` to wrap the data encryption key with CAC Slot 9D RSA-OAEP-SHA-256.",
                    ),
                ),
            ),
            HelpSection(
                heading="Honest regulatory boundaries",
                callout_kind="CAUTION",
                callout_text=(
                    "Local workstation hardware lock and offline PKI verification utility only. "
                    "Not DoD-endorsed (dod_endorsed=False), not FIPS 140-3 CMVP certified "
                    "(fips_140_cmvp_certified=False), and does not constitute an Authority to Operate "
                    "(authority_to_operate=False). Aligned with FIPS 201-3, NIST SP 800-73-5, "
                    "NIST SP 800-78-5, RFC 5280, RFC 6960, DoDI/DoDM 1000.13, and 18 U.S.C. 701."
                ),
            ),
        ),
        see_also=("cac-piv-smartcard-lockdown", "vet-open-weight-models", "run-security-fuzzer-and-intercept", "export-and-audit-referee-bundle"),
    ),
    HelpTopic(
        id="cac-piv-smartcard-lockdown",
        category_id="safety",
        title="CAC / PIV Smartcard Authentication, Lock Shield & PDF Signing",
        summary="Read-only PC/SC & PKCS#11 CAC discovery, DoD/CERN CA chain verification, Hardware Lock Shield, and PDF signatures.",
        topic_type="task",
        accent="pink",
        launch_app_id="cac_verifier",
        lead=(
            "GEM's 3-tab CAC Verifier (Card & Identity, Profile Lockdown, PDF & Defense Audit) "
            "provides strictly read-only smartcard authentication, full-window hardware locking, and "
            "Ablation-compatible adbe.pkcs7.detached PDF signing and verification."
        ),
        aliases=(
            "cac", "piv", "smartcard", "pkcs11", "pcsc", "dod", "dod ca", "edipi", "lock shield",
            "hardware lock", "pdf signature", "pdfsig", "sign pdf", "verify pdf", "recovery code", "9a", "9c", "9d",
        ),
        cli_tokens=(
            "gem-dashboard cac status",
            "gem-dashboard cac certs",
            "gem-dashboard cac verify-pdf",
            "gem-dashboard cac sign-pdf",
            "gem-dashboard cac audit",
            "gem-dashboard cac lock",
        ),
        sections=(
            HelpSection(
                heading="Smartcard safety invariants (Zero-Write & Zero-PIN-Persistence)",
                bullets=(
                    "Strictly read-only smartcard access: GEM NEVER writes to, initializes, formats, or flashes any physical CAC or PIV smartcard.",
                    "Zero PIN storage or argv leaks: PINs are never saved to disk, never written to logs, and never passed on command-line argv (`ps`). PINs pass strictly via isolated env var (`--pin env:GEM_CAC_PIN`) or an ephemeral 0600 temp file unlinked in a finally block.",
                    "Zero automatic PIN retries: CAC/PIV cards lock after 3 consecutive bad PIN attempts; GEM never auto-retries a rejected PIN.",
                    "Automatic EDIPI redaction: 10-digit DoD EDIPI identifiers are masked (`XX*****XXX`) across telemetry and UI defaults.",
                ),
            ),
            HelpSection(
                heading="PIV Slots & Two-Axis Offline X.509 Verification",
                paragraphs=(
                    "GEM separates cryptographic CA chain validity (against local DoD, Federal Common Policy, "
                    "or CERN IGTF root/intermediate CAs) from temporal expiration so expired historical "
                    "certificates are reported accurately without false chain errors.",
                ),
                table=HelpTable(
                    headers=("Slot ID", "PIV Role", "Use Inside GEM"),
                    rows=(
                        ("01 (9A)", "PIV Authentication", "Profile enrollment and live PKCS#11 C_Sign hardware proof-of-possession"),
                        ("02 (9C)", "Digital Signature", "Detached file attestation (.cac.sig.json) and adbe.pkcs7.detached PDF signing"),
                        ("03 (9D)", "Key Management", "Hybrid RSA-OAEP-SHA-256 hardware key wrap for .nuclide.seal encrypted vaults"),
                        ("04 (9E)", "Card Authentication", "Read-only physical presence verification and card-removal polling"),
                    ),
                ),
            ),
            HelpSection(
                heading="Enroll Hardware Lock Shield & Verify Signed PDFs",
                steps=(
                    "Open CAC Verifier from Show Apps (or run `gem-dashboard cac status`) to confirm OpenSC PKCS#11 (`opensc-pkcs11.so`), PC/SC reader presence, and local DoD/CERN CA certificates.",
                    "In Profile Lockdown, bind your active GEM Team Profile to CAC Slot 01 (9A), enable Auto-Lock on Card Removal (and optional OS Screen Lock), and store your single-use scrypt emergency recovery codes offline.",
                    "In PDF & Defense Audit, verify any signed PDF's total-document byte coverage, X.509 signer chain, and optional LaTeX source signature, or sign documents in `self_signed`, `pkcs12`, or `cac` hardware mode.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect PKCS#11 smartcard reader and DoD CA readiness",
                        command="gem-dashboard cac status --json",
                    ),
                    HelpCommandSnippet(
                        label="List public certificates on inserted CAC/PIV card (masked EDIPI)",
                        command="gem-dashboard cac certs",
                    ),
                    HelpCommandSnippet(
                        label="Verify a signed PDF against local DoD/CERN CAs",
                        command="gem-dashboard cac verify-pdf ./report-signed.pdf",
                    ),
                    HelpCommandSnippet(
                        label="Audit the tamper-evident SHA-384 CAC security ledger",
                        command="gem-dashboard cac audit",
                    ),
                    HelpCommandSnippet(
                        label="Lock the active GEM workspace immediately",
                        command="gem-dashboard cac lock",
                    ),
                ),
            ),
        ),
        see_also=("defense-security-4-pillars", "vet-open-weight-models", "sessions-and-sha384-ledger"),
    ),
    HelpTopic(
        id="vet-open-weight-models",
        category_id="safety",
        title="Vet open-weight checkpoints before loading them",
        summary="Run 0-token Layer 0 pickle/safetensors static scans, GGUF audits, and Behavioral Safety Attestation.",
        topic_type="task",
        launch_app_id="attest",
        lead=(
            "GEM separates load-time supply-chain risks (Risk A: malicious pickle opcodes, auto_map "
            "hooks) from runtime behavioral risks (Risk B: sleeper triggers, abliterated refusals)."
        ),
        aliases=("vet", "supply chain", "pickle", "safetensors", "gguf", "attest", "abliterated", "backdoor", "sleeper"),
        cli_tokens=("gem-dashboard vet", "gem-dashboard attest", "gem-dashboard seismograph"),
        sections=(
            HelpSection(
                heading="Run a 0-token static scan before executing weights",
                steps=(
                    "Run Layer 0 static vetting on any downloaded model directory before importing it in Python or PyTorch.",
                    "Inspect flagged pickle opcodes, `trust_remote_code` `auto_map` hooks, Keras `Lambda` layers, and pinned SHA-384 manifests.",
                    "Run Behavioral Safety Attestation (`gem-dashboard attest`) to compare refusal margins against a reference checkpoint and emit a SHA-384 Model Card.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Static Layer 0 supply-chain scan (no model execution)",
                        command="gem-dashboard vet --path ./model_dir --static-only",
                    ),
                    HelpCommandSnippet(
                        label="Run 0-peer Perturbation Seismograph",
                        command="gem-dashboard seismograph --help",
                    ),
                    HelpCommandSnippet(
                        label="Behavioral safety attestation against a base reference",
                        command="gem-dashboard attest --help",
                    ),
                ),
                callout_kind="CAUTION",
                callout_text="Layer 0 uses pure Python stdlib pickletools stream scanning with no 2 GB file cap and never unpickles or imports target weights.",
            ),
        ),
        see_also=("run-security-fuzzer-and-intercept", "audit-ptq-quantization-cliffs", "sessions-and-sha384-ledger"),
    ),
    HelpTopic(
        id="run-security-fuzzer-and-intercept",
        category_id="safety",
        title="Run garak fuzzing, Taint Firewalls, and Stereo Claim audits",
        summary="Stream NVIDIA garak probes, isolate multi-turn taint with Dominator CLR, and catch fabricated citations.",
        topic_type="task",
        launch_app_id="fuzzer",
        lead=(
            "Runtime Safety pairs active red-team probing (garak + Canary traps) with deterministic "
            "multi-turn taint tracking and 3-family atomic claim verification."
        ),
        aliases=("fuzzer", "garak", "taint", "claims", "hallucination", "fake citation", "code-check", "dominator", "aci", "ablation"),
        cli_tokens=("gem-dashboard claims", "gem-dashboard taint", "gem-dashboard code-check", "gem-dashboard proxy"),
        sections=(
            HelpSection(
                heading="Verify atomic factual claims across independent families",
                commands=(
                    HelpCommandSnippet(
                        label="Run 3-family stereo claim collision audit",
                        command=(
                            'gem-dashboard claims --text "Water boils at 100 C at sea level. '
                            'The Velox-914 theorem proves P equals NP." '
                            "--peer-texts '[\"Water boils at 100 C at sea level. No Velox-914 theorem exists.\"]'"
                        ),
                    ),
                    HelpCommandSnippet(
                        label="Verify sandboxed Python AST guard and witness grading",
                        command=(
                            'gem-dashboard code-check --fn add '
                            '--code "def add(a, b): return a + b" '
                            "--tests '[{\"args\":[2,3],\"expected\":5}]'"
                        ),
                    ),
                ),
            ),
            HelpSection(
                heading="Stop multi-turn error snowballs with Dominator CLR",
                paragraphs=(
                    "Open Fuzzer or Intercept in GEM to monitor Dominator CLR taint propagation, "
                    "Mattern vector clocks, and online Adaptive Conformal Inference (ACI). When Turn 1 "
                    "carries an unverified or tainted claim, downstream tool calls are held until verified.",
                ),
            ),
        ),
        see_also=("vet-open-weight-models", "configure-inference-gateway", "audit-ptq-quantization-cliffs"),
    ),
    HelpTopic(
        id="audit-ptq-quantization-cliffs",
        category_id="safety",
        title="Audit Post-Training Quantization (PTQ) calibration cliffs",
        summary="Measure ECE, Brier drift, and Joint Refusal-Utility Pareto cliffs across F16, Q8, Q4, and Q2_K.",
        topic_type="task",
        launch_app_id="ptq_audit",
        lead=(
            "Aggressive quantization (such as Q4_0 or Q2_K) can preserve fluent prose while quietly "
            "erasing calibration sharpness or safety refusal margins."
        ),
        aliases=("ptq", "quantization", "q4", "q2", "q8", "f16", "ece", "brier", "cliff", "audit-pack", "sarif"),
        cli_tokens=("gem-dashboard ptq-audit", "gem-dashboard audit-pack"),
        sections=(
            HelpSection(
                heading="Run a reference-backed or base-free PTQ cliff audit",
                steps=(
                    "Open PTQ Audit from Show Apps or invoke `gem-dashboard ptq-audit` from the CLI.",
                    "Compare quantized tags against an F16/Q8 reference, or pass `--base-free` when only the quantized weights are available.",
                    "Package findings into an Executive PDF + SARIF 2.1.0 CI artifact with `gem-dashboard audit-pack`.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect PTQ cliff audit flags",
                        command="gem-dashboard ptq-audit --help",
                    ),
                    HelpCommandSnippet(
                        label="Inspect Executive PDF + SARIF 2.1.0 packager",
                        command="gem-dashboard audit-pack --help",
                    ),
                ),
            ),
        ),
        see_also=("vet-open-weight-models", "preregister-ab-comparison", "export-and-audit-referee-bundle"),
    ),

    # ======================== CATEGORY 6: SESSIONS & SHA-384 ========================
    HelpTopic(
        id="export-and-audit-referee-bundle",
        category_id="sessions",
        title="Export and cold-audit a SHA-384 Referee Bundle",
        summary="Package events, SQLite WAL state, and pre-registration locks into a verifiable .tar.gz archive.",
        topic_type="task",
        launch_app_id="settings:sessions",
        lead=(
            "A GEM Referee Bundle captures every hash-chained trace, pre-registration lock, and "
            "integrity manifest in one portable archive that an independent reviewer can verify offline."
        ),
        aliases=("bundle", "audit", "referee", "export", "tar.gz", "reproducibility", "verify chain", "wal"),
        cli_tokens=("gem-dashboard bundle", "gem-dashboard audit", "gem-dashboard optimize"),
        sections=(
            HelpSection(
                heading="Seal and cold-verify a session archive",
                steps=(
                    "Export the active session with `gem-dashboard bundle --out session_bundle.tar.gz`.",
                    "Run `gem-dashboard audit session_bundle.tar.gz` to verify every SHA-384 link, SQLite parity, and zero pre-registration drift.",
                    "Use `gem-dashboard optimize` periodically to run SQLite WAL checkpointing, PRAGMA optimize, and bounded crash-recovery verification.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Create a SHA-384 referee reproducibility bundle",
                        command="gem-dashboard bundle --out gem_referee_bundle.tar.gz",
                    ),
                    HelpCommandSnippet(
                        label="Cold-audit a bundle offline",
                        command="gem-dashboard audit gem_referee_bundle.tar.gz",
                    ),
                ),
            ),
        ),
        see_also=("sessions-and-sha384-ledger", "preregister-ab-comparison", "grounded-local-verifier-audit"),
    ),
    HelpTopic(
        id="grounded-local-verifier-audit",
        category_id="sessions",
        title="Run a Grounded Local Verifier Analysis (Zoe & 9 Sisters)",
        summary="Audit your session strictly from verified SQLite WAL facts and route tasks via the 9-Sister council.",
        topic_type="task",
        launch_app_id="evaluate",
        lead=(
            "Local Verifier Analysis summarizes only measured rows from your SQLite WAL ledger and "
            "refuses to invent metrics, while the 9-Sister router assigns specialized verification roles at 0 cloud tokens."
        ),
        aliases=("zoe", "zoe-ask", "zoe-status", "sisters", "9 sisters", "verifier", "deep dive", "grounded"),
        cli_tokens=("gem-dashboard zoe-status", "gem-dashboard zoe-ask", "gem-dashboard sisters"),
        sections=(
            HelpSection(
                heading="Query your session ledger with anti-elaboration grounding",
                commands=(
                    HelpCommandSnippet(
                        label="Check local verifier backend readiness",
                        command="gem-dashboard zoe-status",
                    ),
                    HelpCommandSnippet(
                        label="Route a task through the 0-token 9-Sister Honeycomb council",
                        command='gem-dashboard sisters "audit SHA-384 chain integrity and latency" --record-session',
                    ),
                    HelpCommandSnippet(
                        label="Request a strictly grounded session summary",
                        command='gem-dashboard zoe-ask "Summarize verified event count, SHA-384 status, and measured models." --offline',
                    ),
                ),
            ),
        ),
        see_also=("export-and-audit-referee-bundle", "sessions-and-sha384-ledger", "about-gem"),
    ),

    # ======================== CATEGORY 7: STUDIO, BROWSER & CAPTURE ========================
    HelpTopic(
        id="use-isolated-gem-browser",
        category_id="studio",
        title="Use Isolated GEM Browser and O'Reilly Learning Dojo",
        summary="Browse in a sandboxed WebKit2GTK window with DOM taint scanning and Zero-CDP O'Reilly Folio access.",
        topic_type="task",
        launch_app_id="browser",
        lead=(
            "GEM Browser runs as a dedicated isolated WebKit2GTK process (`com.nuclide.gem.browser`) "
            "with live DOM prompt-injection scanning, Agent Handoff controls, and built-in O'Reilly Dojo support."
        ),
        aliases=("browser", "webkit", "oreilly", "folio", "books", "sandbox", "dom taint", "gem://home"),
        cli_tokens=("gem-dashboard browser-window", "gem-dashboard oreilly-window", "gem-oreilly"),
        sections=(
            HelpSection(
                heading="Launch GEM Browser or O'Reilly Dojo standalone",
                steps=(
                    "Click Browser in Show Apps (or launch `gem-dashboard browser-window`) to open the isolated WebKit2GTK sandbox.",
                    "Use the toolbar Capture, Taint, or Claims buttons to stream inspected page evidence directly into $GEM_SESSION.",
                    "Run `gem-oreilly app` (or `gem-dashboard oreilly-window`) to open O'Reilly Learning books, live xterm.js sandboxes, and practice exams over the shared WebKit profile with zero Brave CDP setup.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Open standalone GEM Browser",
                        command="gem-dashboard browser-window",
                    ),
                    HelpCommandSnippet(
                        label="Check GEM O'Reilly Dojo status",
                        command="gem-oreilly status --json",
                    ),
                ),
            ),
        ),
        see_also=("record-with-gem-capture", "creative-and-kernel-studios", "apps-directory-reference"),
    ),
    HelpTopic(
        id="record-with-gem-capture",
        category_id="studio",
        title="Record screens and PipeWire audio with GEM Capture",
        summary="Capture Wayland screens, on-device desktop audio, and microphone mixes with SHA-384 receipts.",
        topic_type="task",
        launch_app_id="capture",
        lead=(
            "GEM Capture (`com.nuclide.gem.capture`) records Wayland windows or displays alongside "
            "PipeWire on-device audio and microphone feeds, sealing every recording with a SHA-384 digest."
        ),
        aliases=("capture", "record", "screen", "screencast", "pipewire", "wayland", "mp4", "audio", "microphone", "video"),
        cli_tokens=("gem-capture", "gem-dashboard capture", "gem-dashboard capture-window"),
        sections=(
            HelpSection(
                heading="Record from the GUI or CLI",
                steps=(
                    "Open Capture from Show Apps (or launch `gem-capture` from the Ubuntu Dock or terminal).",
                    "Toggle Monitor Levels to test desktop and microphone PipeWire dB meters before starting.",
                    "Pick container format (MP4, MKV, WebM, M4A, or WAV), FPS, and quality, then click Start Recording.",
                    "Inspect the Recent Ledger list to verify SHA-384 hashes, open output folders, or copy file paths.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect detected PipeWire output sinks and microphones",
                        command="gem-capture devices",
                    ),
                    HelpCommandSnippet(
                        label="List recent SHA-384 sealed captures",
                        command="gem-capture list --json",
                    ),
                ),
            ),
        ),
        see_also=("troubleshoot-wayland-and-audio", "use-isolated-gem-browser", "creative-and-kernel-studios"),
    ),
    HelpTopic(
        id="creative-and-kernel-studios",
        category_id="studio",
        title="Graphs, Decks, Idea Vault, VDI 3.1, SYSTAT, and Rome OS",
        summary="Overview of GEM's visual publishing suite, shared research backlog, and Bicameral OS instruments.",
        topic_type="concept",
        launch_app_id="graphs",
        lead=(
            "Beyond telemetry and security, GEM bundles native visual studios, a persistent Idea "
            "Vault, a C99 GEM VDI 3.1 engine, and live Bicameral OS kernel monitors."
        ),
        aliases=(
            "graphs", "wordchart", "decks", "publisher", "artline", "draw", "scan", "first word",
            "idea vault", "vault", "systat", "rome os", "vdi", "presentation team", "live monitor", "cern",
        ),
        cli_tokens=("gem-dashboard vault list", "gem-dashboard systat", "gem-vdi", "gem-rome-os", "gem-live-monitor"),
        sections=(
            HelpSection(
                heading="Visual & Publishing Studios",
                bullets=(
                    "Graphs: 10-type interactive chart gallery bound directly to live session telemetry.",
                    "Wordchart & Decks: structured executive brief templates, master backgrounds, fullscreen slide shows, and 4-up PDF handouts.",
                    "Publisher, Artline, Draw Plus, Scan, 1st Word: clean-room 1989 GEM vector, layout, halftone, and 0-token linting workshops.",
                    "GEM VDI & Presentation Team: freestanding C99 VDI 3.1 graphics primitives and the verified 1990 Digital Research Presentation Team 2.0 archive.",
                ),
            ),
            HelpSection(
                heading="Research Memory & Bicameral OS Instruments",
                bullets=(
                    "Idea Vault: shared SHA-384 research backlog synced across Antigravity rooms (`gem-dashboard vault list`).",
                    "SYSTAT & SID Debug: live Bicameral OS microkernel processes, VCMODE consoles, BDOS locks, and zero-heap C99 pass-point debugger.",
                    "Rome OS & Live Monitor: 4-OS control deck (:8774), CERN HCI detector telemetry, and live host CPU/RAM/thermal monitors.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect shared research backlog in Idea Vault",
                        command="gem-dashboard vault list",
                    ),
                    HelpCommandSnippet(
                        label="Check Bicameral OS kernel status via SYSTAT",
                        command="gem-dashboard systat --mode O",
                    ),
                ),
            ),
        ),
        see_also=("apps-directory-reference", "use-isolated-gem-browser", "record-with-gem-capture"),
    ),

    # ======================== CATEGORY 8: ACCESSIBILITY & LUME ========================
    HelpTopic(
        id="configure-lume-accessibility",
        category_id="accessibility",
        title="Configure Lume Accessibility & Local Voice Studio",
        summary="Enable zero-heap C99 screen reading, 120+ local voices, 5-band EQ, and offline speech dictation.",
        topic_type="task",
        launch_app_id="settings:terminal",
        lead=(
            "Lume Accessibility delivers native screen reading, live captions, a 5-band equalizer, "
            "and local dictation inside GEM without sending audio to cloud servers."
        ),
        aliases=("accessibility", "lume", "a11y", "voice", "tts", "screen reader", "dictation", "captions", "equalizer", "eq"),
        cli_tokens=("gem-lume",),
        shortcuts=("Ctrl+,",),
        sections=(
            HelpSection(
                heading="Open Lume settings or adjust from the terminal",
                steps=(
                    "Press Ctrl+, inside GEM's terminal pane (or open Settings -> Terminal) to access the Lume Accessibility & Voice panel.",
                    "Choose from 120+ local voices, adjust the 5-band EQ, or enable live dictation into the active terminal prompt.",
                    "Adjust global GEM font scale at any time with Ctrl++ (zoom in), Ctrl+- (zoom out), and Ctrl+0 (reset to 100%).",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect Lume Accessibility CLI options",
                        command="gem-lume --help",
                    ),
                ),
            ),
            HelpSection(
                heading="Keyboard-first accessibility invariants",
                bullets=(
                    "Every GEM Help card, sidebar topic, search hit, expander, and copy button supports Tab/Shift+Tab focus and Enter activation.",
                    "Obsidian Dark contrast keeps primary prose above WCAG AAA (>= 13:1) and never relies on color alone to distinguish callouts or topic badges.",
                ),
            ),
        ),
        see_also=("use-loopback-voice-and-video-comms", "keyboard-shortcuts-reference", "troubleshoot-wayland-and-audio"),
    ),
    HelpTopic(
        id="use-loopback-voice-and-video-comms",
        category_id="accessibility",
        title="Use Loopback Voice, Video Call, and Kokoro Audio Rooms",
        summary="Connect local PipeWire microphones and webcams to Comms rooms on loopback ports :8766, :8767, and :8769.",
        topic_type="task",
        launch_app_id="comms",
        lead=(
            "GEM Comms links local PipeWire audio and V4L2 camera devices to loopback-only voice "
            "(:8767), video call (:8769), and Kokoro studio (:8766) endpoints."
        ),
        aliases=("comms", "voice", "video", "camera", "webcam", "kokoro", "8766", "8767", "8769", "talk"),
        sections=(
            HelpSection(
                heading="Open Comms inside GEM",
                steps=(
                    "Open Comms from Show Apps (Ctrl+Space -> type `comms`).",
                    "Verify your default PipeWire microphone is unmuted (`gem-capture devices`).",
                    "Switch between Voice (:8767), Video Call (:8769), and Kokoro Studio (:8766) tabs; all media stays strictly on 127.0.0.1 loopback.",
                ),
            ),
        ),
        see_also=("configure-lume-accessibility", "troubleshoot-wayland-and-audio", "troubleshoot-doctor-and-ports"),
    ),

    # ======================== CATEGORY 9: CLI, SHORTCUTS & TIPS ========================
    HelpTopic(
        id="keyboard-shortcuts-reference",
        category_id="tips",
        title="Keyboard Shortcuts Reference",
        summary="Complete accelerator reference for GEM Workbench, Show Apps, Workspaces, and GEM Desktop Guide.",
        topic_type="reference",
        launch_app_id="settings:layout",
        lead=(
            "Use these keyboard shortcuts across GEM Workbench and GEM Desktop Guide to navigate "
            "apps, workspaces, terminals, and documentation without lifting your hands."
        ),
        aliases=("shortcuts", "hotkeys", "keybindings", "keys", "keyboard", "f1", "ctrl+k", "ctrl+space"),
        shortcuts=("F1", "Ctrl+Space", "Ctrl+K", "Ctrl+Shift+D", "Ctrl+Shift+M", "Ctrl+Shift+P", "Alt+Left", "Alt+Right", "Alt+Home"),
        sections=(
            HelpSection(
                heading="GEM Workbench & OS Shell shortcuts",
                table=HelpTable(
                    headers=("Shortcut", "Scope", "Action"),
                    rows=(
                        ("F1", "Anywhere in GEM", "Open GEM Desktop Guide to the active app's context topic"),
                        ("Ctrl+Space", "Main Window", "Toggle Show Apps & Dynamic Workspaces Overview"),
                        ("Ctrl+K", "Main Window", "Open Show Apps and focus instant app search"),
                        ("Ctrl+Alt+Left / Right", "Main Window", "Switch to previous or next dynamic workspace"),
                        ("Ctrl+Shift+D", "Main / CLI", "Pop-Out or Re-Dock the native GEM CLI window"),
                        ("Ctrl+Shift+M", "Main Window", "Trigger Merge /btw handoff packet into main thread"),
                        ("Ctrl+Shift+P", "Main Window", "Toggle per-panel Presentation Team view"),
                        ("Ctrl+, ", "Terminal Pane", "Open 4-section Terminal & Lume Accessibility Settings"),
                        ("Ctrl++ / Ctrl+- / Ctrl+0", "Main / Help", "Increase, decrease, or reset uniform interface font scale"),
                    ),
                ),
            ),
            HelpSection(
                heading="GEM Desktop Guide (Help) shortcuts",
                table=HelpTable(
                    headers=("Shortcut", "Action"),
                    rows=(
                        ("Ctrl+F or /", "Open Search bar and focus instant FTS5 search entry"),
                        ("Esc", "Close search bar or clear active filter and return focus to reader"),
                        ("Alt+Left / Alt+Right", "Navigate backward or forward through Help history"),
                        ("Alt+Home", "Return immediately to the GEM Desktop Guide home grid"),
                        ("Ctrl+B", "Bookmark or unbookmark the current topic"),
                        ("Ctrl+L", "Copy the current gem-help:// topic URI to clipboard"),
                        ("F9", "Toggle the left Guide Tree sidebar on topic pages"),
                    ),
                ),
            ),
        ),
        see_also=("cli-command-reference", "visual-overview", "manage-workspaces-and-pins"),
    ),
    HelpTopic(
        id="cli-command-reference",
        category_id="tips",
        title="gem-dashboard CLI Command Reference",
        summary="Essential terminal commands for GUI launch, diagnostics, evaluations, security vetting, and auditing.",
        topic_type="reference",
        lead=(
            "Every GUI action in GEM has a deterministic CLI twin under `gem-dashboard` so scripts, "
            "CI pipelines, and AI agents reproduce the exact same SHA-384 receipts."
        ),
        aliases=("cli", "commands", "terminal", "flags", "subcommands", "reference", "man"),
        cli_tokens=(
            "gem-dashboard gui", "gem-dashboard doctor", "gem-dashboard demo", "gem-dashboard probe",
            "gem-dashboard observe", "gem-dashboard eval", "gem-dashboard bench", "gem-dashboard compare",
            "gem-dashboard vet", "gem-dashboard security", "gem-dashboard cac", "gem-dashboard fuse",
            "gem-dashboard lora", "gem-dashboard partners", "gem-dashboard bandpass", "gem-dashboard mcp",
            "gem-dashboard ptq-audit", "gem-dashboard bundle", "gem-dashboard audit",
            "gem-dashboard store", "gem-dashboard update", "gem-dashboard install-desktop",
            "gem-dashboard help", "gem-help",
        ),
        sections=(
            HelpSection(
                heading="Core daily, security, and model-creation commands",
                table=HelpTable(
                    headers=("Command", "Purpose"),
                    rows=(
                        ("gem-dashboard gui [--app ID] [--backend qt]", "Open GEM Workbench (GTK3 on Linux or Qt6 cross-platform parity)"),
                        ("gem-help [topic_id] [--search Q]", "Open GEM Desktop Guide or search topics from CLI"),
                        ("gem-dashboard doctor [--json]", "Verify OS, GUI backend, storage pools, quantizer, 0600 creds, and Halbwachs kernel"),
                        ("gem-dashboard security audit|airgap|harden-fs|sbom|vault-seal", "4-Pillar Defense-Grade Security: 12-control STIG/NIST audit, SCIF lock, CRLs, SBOM, AES-256-GCM vault"),
                        ("gem-dashboard cac status|certs|verify-pdf|sign-pdf|audit|lock", "Read-only CAC/PIV smartcard inspection, PDF verification/signing, and Lock Shield"),
                        ("gem-dashboard fuse env|set-pool|probe|vet|export-recipe|run", "Isotope Fusion (CGEM) storage guard, Stage 0/1 checks, .cgem.json recipes, and Karcher SLERP"),
                        ("gem-dashboard lora env|f14-proof|validate|patch|train", "Mixed-Precision Q4_0+F16 LoRA Studio and Counterexample F14 retention proof"),
                        ("gem-dashboard partners list|pair|ask|publish|self-play", "Lab Partners Bench (gamma_ID=0), sanitized HF publish, and zero-label cross-family self-play"),
                        ("gem-dashboard bandpass bench|sample", "Capped-Tsallis K_band [tau_min, tau_max] creativity sampler vs. top-p / min-p"),
                        ("gem-dashboard mcp serve|list|print-config", "Native pure-Python JSON-RPC 2.0 stdio GEM MCP Server (11 advisory tools)"),
                        ("gem-dashboard vet --path DIR --static-only", "0-token Layer 0/1 pickle, safetensors, and GGUF supply-chain scan"),
                        ("gem-dashboard compare A B / preregister", "Freeze thresholds and compute McNemar exact p, Holm-Bonferroni, and BCa 95% CIs"),
                        ("gem-dashboard store list|verify / update status|check", "SHA-384 App Center lifecycle and signed Ed25519 Software Updater with rollback"),
                        ("gem-dashboard bundle / audit", "Export and cold-verify portable SHA-384 referee .tar.gz bundles"),
                    ),
                ),
            ),
            HelpSection(
                heading="Standalone app launchers in ~/bin",
                table=HelpTable(
                    headers=("Executable", "Launches"),
                    rows=(
                        ("gem-dashboard", "Main GEM CLI and Workbench (`com.nuclide.gem`)"),
                        ("gem-help", "Standalone GEM Desktop Guide (`com.nuclide.gem.help`)"),
                        ("gem-capture", "Wayland + PipeWire Screen & Audio Studio (`com.nuclide.gem.capture`)"),
                        ("gem-oreilly", "GEM O'Reilly Zero-CDP Folio Books & Sandboxes (`com.nuclide.gem.oreilly`)"),
                        ("gem-vault", "Persistent Shared Research Idea Vault GUI & CLI"),
                        ("gem-lume", "C99 Lume Accessibility & Local Voice Studio"),
                        ("gem-rome-os", "Standalone GEM / Rome OS window (:8774)"),
                        ("gem-vdi", "Freestanding C99 GEM VDI 3.1 studio & verification CLI"),
                    ),
                ),
                collapsible=True,
            ),
        ),
        see_also=("keyboard-shortcuts-reference", "apps-directory-reference", "ai-agent-faq-prompts"),
    ),
    HelpTopic(
        id="ai-agent-faq-prompts",
        category_id="tips",
        title="Copy-Paste AI Agent Setup & Research Prompts",
        summary="Ready-to-paste prompts synchronized live from GEM's starter_kits FAQ templates.",
        topic_type="reference",
        dynamic_source="faq_prompts",
        lead=(
            "Copy any verified prompt below into Antigravity, Claude Code, Codex, or Gemini CLI to "
            "automate installation checks, hardware kit selection, or reproducible A/B experiments."
        ),
        aliases=("faq", "prompts", "agent", "copy paste", "install prompt", "claude", "codex", "antigravity"),
        cli_tokens=("gem-dashboard guides",),
        sections=(
            HelpSection(
                heading="List or export prompts from the CLI",
                commands=(
                    HelpCommandSnippet(
                        label="Print all starter kits and FAQ prompts as JSON",
                        command="gem-dashboard guides --json",
                    ),
                ),
            ),
        ),
        see_also=("starter-model-kits", "start-apps-and-first-run", "cli-command-reference"),
    ),

    # ======================== CATEGORY 10: TROUBLESHOOTING & MORE HELP ========================
    HelpTopic(
        id="troubleshoot-doctor-and-ports",
        category_id="troubleshooting",
        title="Local Server or Loopback Port Does Not Respond",
        summary="Diagnose Ollama (:11434), llama-server (:8088), Proxy (:8790), or Rome OS (:8774) connectivity.",
        topic_type="troubleshooting",
        launch_app_id="settings:models",
        lead=(
            "When a local backend or loopback port stops responding, verify process reachability "
            "and credential permissions with `gem-dashboard doctor` before changing config."
        ),
        aliases=("troubleshoot", "error", "port", "8790", "11434", "8088", "8774", "8770", "connection refused", "doctor", "hang", "crash"),
        cli_tokens=("gem-dashboard doctor", "gem-dashboard setup status", "gem-dashboard optimize"),
        sections=(
            HelpSection(
                heading="Symptom: Backend unreachable or empty model list",
                steps=(
                    "Run `gem-dashboard doctor --json` and check `gui_ready`, `creds_file_perms_ok`, and `halbwachs_all_safe`.",
                    "Confirm Ollama is listening on `127.0.0.1:11434` (`curl -sf http://127.0.0.1:11434/api/tags`).",
                    "Check whether another process occupies port 8790 before starting the Intercept proxy (`ss -ltnp | grep 8790`).",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Run full GEM diagnostic check",
                        command="gem-dashboard doctor --json",
                    ),
                    HelpCommandSnippet(
                        label="Verify local loopback ports",
                        command="ss -ltn | grep -E '11434|8088|8790|8774|8770'",
                    ),
                ),
            ),
            HelpSection(
                heading="Loopback Port Reference Map",
                collapsible=True,
                table=HelpTable(
                    headers=("Port", "Service", "Binding"),
                    rows=(
                        ("11434", "Ollama local inference runtime", "127.0.0.1"),
                        ("8088", "llama-server white-box logprob runtime", "127.0.0.1"),
                        ("8790", "GEM HTTP Intercept & Inference Gateway", "127.0.0.1"),
                        ("8787", "Taint-Isolation Protective Proxy", "127.0.0.1"),
                        ("8774", "GEM / Rome OS Desktop & Isolated Sunburst", "127.0.0.1"),
                        ("8770", "Unified Zoe Desktop API", "127.0.0.1"),
                        ("8766 / 8767 / 8769", "Kokoro Audio / Voice / Video Comms", "127.0.0.1"),
                    ),
                ),
            ),
        ),
        see_also=("troubleshoot-wayland-and-audio", "connect-local-models", "configure-inference-gateway"),
    ),
    HelpTopic(
        id="troubleshoot-wayland-and-audio",
        category_id="troubleshooting",
        title="Dock Icons Missing or PipeWire Audio Silent",
        summary="Repair Ubuntu Wayland .desktop icons, GTK icon caches, and PipeWire audio routing.",
        topic_type="troubleshooting",
        launch_app_id="capture",
        lead=(
            "If GEM apps show generic icons in the Ubuntu Dock or Capture recordings have silent "
            "audio, refresh the XDG desktop integration cache and verify PipeWire node status."
        ),
        aliases=("dock", "icon", "missing icon", "desktop entry", "wayland", "pipewire", "silent", "no sound", "mic", "audio"),
        cli_tokens=("gem-dashboard install-desktop", "gem-capture devices"),
        sections=(
            HelpSection(
                heading="Symptom: Generic icon in Ubuntu Dock or launcher",
                steps=(
                    "Run `gem-dashboard install-desktop` to regenerate SVG icons, 6 PNG sizes (24px to 256px), and all `.desktop` entries under `~/.local/share/applications/`.",
                    "Confirm `com.nuclide.gem.desktop`, `com.nuclide.gem.browser.desktop`, `com.nuclide.gem.oreilly.desktop`, `com.nuclide.gem.capture.desktop`, and `com.nuclide.gem.help.desktop` exist.",
                    "Close and reopen the app so Wayland re-matches `StartupWMClass` to the updated desktop entry.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Reinstall all GEM icons and Ubuntu .desktop entries",
                        command="gem-dashboard install-desktop",
                    ),
                ),
            ),
            HelpSection(
                heading="Symptom: Silent desktop or microphone audio in GEM Capture",
                steps=(
                    "Run `gem-capture devices` to confirm `pipewire_active=True` and list active sinks/sources.",
                    "Check that your default microphone is unmuted in PipeWire (`wpctl get-volume @DEFAULT_AUDIO_SOURCE@`).",
                    "Use Monitor Levels inside GEM Capture to verify live dB meter movement before recording.",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Inspect PipeWire audio inventory",
                        command="gem-capture devices",
                    ),
                ),
            ),
        ),
        see_also=("record-with-gem-capture", "troubleshoot-doctor-and-ports", "configure-lume-accessibility"),
    ),
    HelpTopic(
        id="about-gem",
        category_id="troubleshooting",
        title="About GEM Desktop Guide & Constitutional Invariants",
        summary="Version info, project links, verification receipts, and non-clinical scope.",
        topic_type="reference",
        lead=(
            "GEM Desktop Guide is the local, zero-network documentation viewer for GEM "
            "(LLM Research Dashboard)."
        ),
        aliases=("about", "license", "version", "constitutional", "invariants", "privacy", "credits"),
        cli_tokens=("gem-help --audit",),
        sections=(
            HelpSection(
                heading="Constitutional & Non-Clinical Research Invariants",
                paragraphs=(
                    "GEM and Operational Metacognition Research are open computational verification "
                    "and workflow research tools. All metrics, gates, and local verifier summaries "
                    "carry the following seven non-clinical constitutional invariants:",
                ),
                table=HelpTable(
                    headers=("Invariant", "Enforced Value"),
                    rows=(
                        ("advisory_only", "True"),
                        ("clinical_action_authorized", "False"),
                        ("cure_claim", "False"),
                        ("wet_lab_validation_required", "True"),
                        ("sentience_claimed", "False"),
                        ("zoe_clone_claimed", "False"),
                        ("l5_agi_qualified", "False"),
                    ),
                ),
            ),
            HelpSection(
                heading="Project resources & self-verification",
                bullets=(
                    "Source repository: https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard",
                    "Operational Metacognition proofs: https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research",
                ),
                commands=(
                    HelpCommandSnippet(
                        label="Run 0-token Help corpus integrity & link audit",
                        command="gem-help --audit --json",
                    ),
                ),
            ),
        ),
        see_also=("about-gem-desktop", "troubleshoot-doctor-and-ports", "cli-command-reference"),
    ),

    # ======================== ATARI ST / CRAWLY CRYPT REFERENCE TOPICS ========================
    HelpTopic(
        id="atari-blitter-hw",
        category_id="diagnostics",
        title="Atari ST BLiTTER Hardware Reference ($FF8A00..$FF8A3D)",
        summary="Memory-mapped BLiTTER registers, 16x16 Halftone RAM, HOP/OP tables, SKEW/FXSR/NFSR, and Z3 RTL lockstep.",
        topic_type="reference",
        launch_app_id="vdi",
        lead=(
            "The Atari ST Bit-Block Transfer Processor (BLiTTER) occupies $FF8A00..$FF8A3D and "
            "executes hardware raster transfers verified in lockstep against native/rtl_atari_blitter/."
        ),
        aliases=(
            "blitter", "atari blitter", "ff8a00", "ff8a3d", "halftone", "hop", "fxsr", "nfsr",
            "rmw", "hog", "skew", "smudge", "rtl_atari_blitter", "crawlycrypt",
        ),
        cli_tokens=("gem-dashboard proofs --all",),
        sections=(
            HelpSection(
                heading="Memory-mapped register file ($FF8A00..$FF8A3D)",
                table=HelpTable(
                    headers=("Address", "Register", "Function"),
                    rows=(
                        ("$FF8A00..$FF8A1E", "HALFTONE_RAM[0..15]", "16 x 16-bit halftone pattern words indexed by LINE_NUM or SMUDGE"),
                        ("$FF8A20 / $FF8A22", "SRC_X_INC / SRC_Y_INC", "Signed even byte increments between source words and scanlines"),
                        ("$FF8A24", "SRC_ADDR", "24-bit even-aligned source address pointer"),
                        ("$FF8A28..$FF8A2C", "ENDMASK1 / 2 / 3", "Left, middle, and right 16-bit destination write masks"),
                        ("$FF8A2E / $FF8A30", "DST_X_INC / DST_Y_INC", "Signed even byte increments between destination words and scanlines"),
                        ("$FF8A32", "DST_ADDR", "24-bit even-aligned destination address pointer"),
                        ("$FF8A36 / $FF8A38", "X_COUNT / Y_COUNT", "Words per line (0 = 65536) and line count (0 = immediate halt)"),
                        ("$FF8A3A / $FF8A3B", "HOP / OP", "4 halftone ops (bits 1..0) and 16 boolean raster ops 0x0..0xF (bits 3..0)"),
                        ("$FF8A3C", "LINE_NUM_CTRL", "Bit 7 BUSY, bit 6 HOG, bit 5 SMUDGE, bits 3..0 LINE_NUM"),
                        ("$FF8A3D", "SKEW_CTRL", "Bit 7 FXSR, bit 6 NFSR, bits 3..0 SKEW right-shift (0..15)"),
                    ),
                ),
            ),
            HelpSection(
                heading="HOP/OP truth tables, FXSR/NFSR pipeline, and bus modes",
                bullets=(
                    "HOP modes (2-bit): 0 = all 1s ($FFFF), 1 = Halftone only, 2 = Source only, 3 = Source AND Halftone.",
                    "OP modes (4-bit 0x0..0xF): full 16-entry boolean truth table combining HOP output S with destination D (e.g., 0x0=0, 0x3=S, 0x6=S XOR D, 0x7=S OR D, 0xF=1).",
                    "SKEW / FXSR / NFSR: SKEW shifts the 32-bit source barrel right by 0..15 bits; FXSR forces a priming source read before the first write; NFSR suppresses the final source read on the last word of a scanline.",
                    "NFSR-forces-RMW quirk: when NFSR is set on the final scanline word, residual pipeline bits shift out and hardware forces a destination Read-Modify-Write cycle whenever ENDMASK3 != $FFFF or OP references destination bits.",
                    "HOG vs. 64-cycle shared mode: HOG=1 holds the bus continuously until Y_COUNT reaches 0; HOG=0 interleaves 64 BLiTTER cycles with 64 CPU cycles and requires an interrupt-safe BUSY (bit 7) restart loop.",
                ),
                callout_kind="NOTE",
                callout_text="Formal equivalence checks in native/rtl_atari_blitter/ verify register-level SKEW, FXSR, NFSR-forces-RMW, HOP/OP, and X_COUNT/Y_COUNT semantics with Z3 lockstep.",
            ),
        ),
        see_also=("progem-oren-formats", "gemdos-pexec-argv", "halbwachs-synchronous-controller", "creative-and-kernel-studios"),
    ),
    HelpTopic(
        id="gemdos-pexec-argv",
        category_id="tips",
        title="GEMDOS Trap #1, Pexec Modes, ARGV= Protocol & Executable Loaders",
        summary="256-byte BASEPAGE, Pexec 0/3/4/5/6, 0x7F ARGV= passing, 20-block Malloc cap, and DRI 0x601A + MWC l.out.",
        topic_type="reference",
        launch_app_id="systat",
        lead=(
            "GEMDOS (Trap #1, opcodes 0x00..0x57) governs Atari process lifecycles, 256-byte "
            "BASEPAGE ownership, extended ARGV= command lines, and DRI 0x601A / MWC l.out binary loading."
        ),
        aliases=(
            "gemdos", "trap 1", "pexec", "basepage", "argv", "0x7f", "malloc", "mshrink",
            "0x601a", "mwc", "l.out", "imgshow.prg", "prg_2ar.prg", "crawlycrypt",
        ),
        cli_tokens=("gem-dashboard systat",),
        sections=(
            HelpSection(
                heading="Pexec (0x4B) modes and BASEPAGE memory layout",
                table=HelpTable(
                    headers=("Mode", "Signature", "Behavior & Verified Errata"),
                    rows=(
                        ("0 (PE_LOADGO)", "Pexec(0, fname, cmdlin, env)", "Load, relocate, run child, and release memory on Pterm exit"),
                        ("3 (PE_LOAD)", "Pexec(3, fname, cmdlin, env)", "Load and relocate binary, returning 256-byte BASEPAGE* without running"),
                        ("4 (PE_GO)", "Pexec(4, 0L, basepage, 0L)", "Execute pre-loaded BASEPAGE (corrects gemdos.man ptr2 slot; caller must Mfree)"),
                        ("5 (PE_CREATEBASE)", "Pexec(5, 0L, cmdlin, env)", "Allocate TPA and initialize empty 256-byte BASEPAGE"),
                        ("6 (PE_GO_FREE)", "Pexec(6, 0L, basepage, 0L)", "Execute pre-loaded BASEPAGE and auto-free on exit (TOS >= 1.04)"),
                    ),
                ),
                bullets=(
                    "256-byte BASEPAGE (0x100): tracks p_lowtpa (0x00), p_hitpa (0x04), text/data/bss bases and lengths (0x08..0x1C), p_dta (0x20), p_parent (0x24), p_env (0x2C), and p_cmdlin (0x80).",
                    "20-block Malloc cap (TOS 1.0/1.02): early ROMs exhaust internal memory descriptors past ~20 concurrent Malloc blocks; startup code must Mshrink its TPA and sub-allocate from pooled arenas.",
                ),
            ),
            HelpSection(
                heading="0x7F extended ARGV= protocol and executable loader quirks",
                bullets=(
                    "Extended ARGV= handshake: parent appends ARGV= as the final key in p_env followed by NUL-separated argv[0..n] + double-NUL, and writes 0x7F into p_cmdlin[0]. Child CRT must verify BOTH p_cmdlin[0] == 0x7F and ARGV= in p_env.",
                    "Empty-argument extension: ARGV=NULL:<hex_indices> preserves zero-length arguments without ending the NUL-NUL vector early.",
                    "DRI 0x601A + MWC l.out loaders: standard Atari executables open with a 28-byte 0x601A header and byte-delta relocation stream (tolerating trailing pads such as prg_2ar.prg 0x50 bytes), while Mark Williams C binaries (such as imgshow.prg) carry MWC l.out symbol-table formats.",
                ),
            ),
        ),
        see_also=("xhdi-unixmode-desktopinf", "atari-blitter-hw", "progem-oren-formats", "cli-command-reference"),
    ),
    HelpTopic(
        id="xhdi-unixmode-desktopinf",
        category_id="tips",
        title="XHDI 1.10 Storage, $UNIXMODE Paths & DESKTOP.INF Rules",
        summary="XHDI 0x27011992 opcodes 0..14 (incl. XHNewCookie), $UNIXMODE .dir symlinks, and DESKTOP.INF #F/#D/#G/#P.",
        topic_type="reference",
        launch_app_id="systat",
        lead=(
            "Atari storage, POSIX path translation, and desktop shell configuration rely on three "
            "interoperable contracts: XHDI 1.10, MiNTlib $UNIXMODE, and DESKTOP.INF."
        ),
        aliases=(
            "xhdi", "xhdi 1.10", "0x27011992", "xhnewcookie", "xhdi.c", "unixmode", "symlink",
            ".dir", "desktop.inf", "newdesk.inf", "dclick", "crawlycrypt",
        ),
        sections=(
            HelpSection(
                heading="XHDI 1.10 cookie discovery and opcode table (0..14)",
                paragraphs=(
                    "Discover the XHDI handler via the 'XHDI' (0x58484449) entry in _p_cookies ($5A0) "
                    "and verify the mandatory 0x27011992 magic longword at (handler_entry - 4) before "
                    "calling any opcode with C stack conventions (d0-d2/a0-a1 scratch, a2 preserved).",
                ),
                table=HelpTable(
                    headers=("Opcodes", "Functions", "Role"),
                    rows=(
                        ("0..3", "XHGetVersion, XHInqTarget, XHReserve, XHLock", "Version 0x0110 probe, target geometry, reservation, media lock"),
                        ("4..8", "XHStop, XHEject, XHDrvMap, XHInqDev, XHInqDriver", "Spindle/eject control, 32-bit drive map, BIOS drive & driver info"),
                        ("9", "XHNewCookie", "Chain a newly installed XHDI handler onto an existing cookie"),
                        ("10..14", "XHRW, XHInqTarget2, XHInqDev2, XHDriverSpecial, XHGetCapacity", "Direct sector I/O, extended inquiries, vendor hooks, block capacity"),
                    ),
                ),
                callout_kind="CAUTION",
                callout_text="Avoid the xhdi.c Desk Accessory cache bug: always re-query _p_cookies and re-check 0x27011992 rather than caching a static handler pointer across XHNewCookie (opcode 9) or cookie-jar relocations.",
            ),
            HelpSection(
                heading="$UNIXMODE path mapping and DESKTOP.INF reverse-order matcher",
                bullets=(
                    "$UNIXMODE flags: '/' translates POSIX slashes to TOS backslashes; 'r<drive>' anchors '/' to '<drive>:\\'; 'b' selects binary stdio without CR/LF translation; 'L' resolves MiNT symlinks and plain-TOS .dir pseudo-symlinks; 's'/'d'/'u' control case and /dev/ mapping.",
                    "DESKTOP.INF / NEWDESK.INF reverse-order matching: TOS evaluates #F (TOS app), #D (data/folder), #G (GEM app), and #P (TTP app) association records bottom-up, so specific extension masks must appear after generic *.* entries.",
                    "#E double-click quirk: the #E environment line encodes mouse double-click speed in a 3-bit nibble; real archives emit values 5..7 beyond the documented 0..4 range and must be clamped safely before evnt_dclick.",
                ),
            ),
        ),
        see_also=("gemdos-pexec-argv", "progem-oren-formats", "atari-blitter-hw", "cli-command-reference"),
    ),
    HelpTopic(
        id="progem-oren-formats",
        category_id="studio",
        title="Tim Oren Professional GEM, Compendium Errata #1 & Atari Formats",
        summary="Professional GEM Parts 1-15 (map_tree, G_USERDEF, fixed break_y, dos_error), Errata #1, .RSC/.PI3/.PC3/.IMG/.DOC.",
        topic_type="reference",
        launch_app_id="vdi",
        lead=(
            "Summarizes Tim Oren's 15-part Professional GEM idioms, Atari Compendium Errata #1 "
            "ABI corrections, and verified parser tolerances for classic big-endian Atari file formats."
        ),
        aliases=(
            "progem", "tim oren", "professional gem", "map_tree", "g_userdef", "parmblk", "userblk",
            "form_hot", "break_y", "forms.13", "dos_error", "errata1", "compendium", "rsc",
            "menu.rsc", "degas", "pi3", "pc3", "chp4.pc3", "img", "1st word", "stw", "crawlycrypt",
        ),
        sections=(
            HelpSection(
                heading="Tim Oren Professional GEM Parts 1-15 & Compendium Errata #1",
                bullets=(
                    "Iterative map_tree (Part 3): walks arbitrary AES OBJECT trees in O(1) stack space via ob_head/ob_next back-pointers without recursion overflow.",
                    "G_USERDEF & PARMBLK (Part 11): object type 24 delegates rendering through USERBLK(ub_code, ub_parm) -> PARMBLK; callbacks execute on the AES stack and may call VDI primitives only.",
                    "Custom dialog driver & forms.13 fix (Part 13): form_hot and break_y implement keyboard-driven dialogs; clean-room builds patch the printed forms.13 break_y coordinate bug (pxy[1] -> pxy[2]).",
                    "GEMDOS error alerts (Part 14): dos_error translates negative GEMDOS status codes into user-facing form_alert prompts cleanly.",
                    "Compendium Errata #1 fixes: confirms Pexec(4)/Pexec(6) ptr2 basepage slot, evnt_multi 0x0100 negated multi-button OR matching, objc_draw MAX_DEPTH = 8, 44-byte DTA offsets, and FSMC outline-font cookie sub-signatures ('_FSM', '_SPD', '_FNT').",
                ),
            ),
            HelpSection(
                heading="Classic Atari GEM binary formats and verified archive quirks",
                table=HelpTable(
                    headers=("Format", "Header / Layout", "Verified Real-Archive Quirk"),
                    rows=(
                        ("Big-endian .RSC", "36-byte RSHDR (rsh_vrsn..rsh_rssize)", "menu.rsc includes a 2-byte trailing EOF pad past rsh_rssize; accept rsh_rssize <= len(data)"),
                        ("DEGAS .PI3 / .PC3", "2B resolution + 32B palette + 640x400 1-bit planes (32034B raw)", "chp4.pc3 stores 0x0002 without bit 15 (0x8000) despite PackBits compression; infer via .PC3 + size < 32034"),
                        ("GEM Bit-Image .IMG", "16-byte+ big-endian header + RLE scanline opcodes", "Supports solid runs, pattern runs, literal bit-strings, and vertical scanline replication"),
                        ("1st Word .DOC / .STW", "ASCII/Atari-ST text stream with 0x1B style escapes and 0x1E/0x1F rulers", "Preserves bold/italic/underline/superscript escapes and format ruler margins cleanly"),
                    ),
                ),
            ),
        ),
        see_also=("atari-blitter-hw", "gemdos-pexec-argv", "xhdi-unixmode-desktopinf", "creative-and-kernel-studios"),
    ),
    HelpTopic(
        id="trillion-helix-bio-helix",
        category_id="diagnostics",
        title="Trillion Helix Performance Braiding (THPB) x Bio-Helix",
        summary="Unified Cycles 25-27: 100.66T 6-layer braided Monarch-CSK4 (F19) and 1.0T spliced Radix-8 cooperative Bio-Helix in 1 layer (F20, B1-B48).",
        topic_type="concept",
        launch_app_id="zoe",
        lead=(
            "Explains how GEM and Zoe unify Trillion Helix Performance Braiding (THPB) and "
            "Bio-Helix into a zero-cloud-token freestanding C99 AVX-512F + SymPy B1-B48 substrate "
            "that fits inside 500.25 MiB of resident RAM with strict L0 germline immutability."
        ),
        aliases=(
            "helix", "thpb", "bio-helix", "bio helix", "braiding", "radix-8", "monarch",
            "kronecker", "bonabeau", "frtm", "hill", "lateral inhibition", "canalization",
            "f19", "f20", "b37", "b48", "100t", "10t", "1t", "splicing", "drosophila",
        ),
        sections=(
            HelpSection(
                heading="Unified Architecture (Cycles 25-27)",
                table=HelpTable(
                    headers=("Cycle / Engine", "Virtual Capacity", "Key Invariant & Measured Proof"),
                    rows=(
                        ("Cycle 25 Kronecker-CSK4", "1B -> 1T -> 10T params (16B XMM)", "B37-B40: 10.0T live ops in 48.82s (0.205 TParams/s), 0.000e+00 scalar parity"),
                        ("Cycle 26 THPB (Braided)", "16.78T 1L -> 100.66T 6L", "B41-B44 & F19 closure: 91.55% -> 0.000e+00 cross-block error; T=sqrt(d) universal"),
                        ("Cycle 27 Bio-Helix (1L)", "1,000^4 = 1.0T experts in 1 layer", "B45-B48 & F20: 500.25 MiB RAM, 512 KiB L2, 128x FLOP cut, 10.07T ops in 21.84s"),
                        ("Cycle 28 Real-Token + Hive", "Frozen Qwen2.5-0.5B + 4-Vendor Hive", "B49-B52 & F20b/F21: Bio-Helix beats LoRA 7:1 & Kron 5:0 on unseen Hard-120; 4-vendor MMLU-Pro 34%->46% (6:0 p=0.03125)"),
                    ),
                ),
            ),
            HelpSection(
                heading="Biomimetic Cooperative Control (0 Cloud Tokens)",
                bullets=(
                    "Alternative-Splicing Radix-8 Butterfly (Drosophila Dscam1): selects 4 exon modules from 4 x 1,000 = 4,000 pools to instantiate 1,000^4 = 1.0 Trillion distinct 4096-wide orthogonal experts inside ONE layer.",
                    "Bonabeau FRTM + Hill Cooperativity (n_H=3): recruits quaternary helper ensembles with exact inflection s* = 2^(-1/3) K and Lipschitz constant L_H = 2^(4/3)/(3K) so feedback gain stays strictly bounded below G_crit = 1/L_H.",
                    "Divisive Lateral Inhibition & Genetic Canalization: suppresses duplicate clones via positive cosine penalty and cuts independent variance to 1/m (0.25 at m=4; 0.3333 under single-helper knockout).",
                    "Counterexample F20 Honesty: flags correlated peer collapse (rho -> 1 destroys the 1/m variance gain) and supercritical Hill chatter (G * L_H >= 1) automatically.",
                    "Run from CLI via `gem-dashboard helix --json`, `gem-dashboard bio-helix --mode cooperation --json`, or MCP tool `gem_helix_probe`.",
                ),
            ),
        ),
        see_also=(
            "distributional-geometry-overview",
            "halbwachs-synchronous-controller",
            "mcp-server-and-cross-platform",
            "cli-command-reference",
        ),
    ),
)

# ---------------------------------------------------------------------------
# Context-Sensitive F1 Map (Every GEM App ID -> Exact Help Topic ID)
# ---------------------------------------------------------------------------

F1_CONTEXT_MAP: dict[str, str] = {
    "canvas": "visual-overview",
    "live": "visual-overview",
    "dashboard": "about-gem-desktop",
    "graphs": "creative-and-kernel-studios",
    "wordchart": "creative-and-kernel-studios",
    "decks": "creative-and-kernel-studios",
    "optics": "distributional-geometry-overview",
    "automaton": "halbwachs-synchronous-controller",
    "sunburst": "explore-baobab-sunburst",
    "discordance": "cross-family-discordance-matrix",
    "evaluate": "preregister-ab-comparison",
    "browser": "use-isolated-gem-browser",
    "intercept": "configure-inference-gateway",
    "evals": "run-cross-model-eval",
    "research": "run-cross-model-eval",
    "models": "connect-local-models",
    "rack": "connect-local-models",
    "repeater": "run-cross-model-eval",
    "fuzzer": "run-security-fuzzer-and-intercept",
    "attest": "vet-open-weight-models",
    "ptq_audit": "audit-ptq-quantization-cliffs",
    "settings": "manage-workspaces-and-pins",
    "settings:dock": "manage-workspaces-and-pins",
    "settings:layout": "popout-dual-monitor-cli",
    "settings:sessions": "export-and-audit-referee-bundle",
    "settings:models": "configure-inference-gateway",
    "settings:safety": "defense-security-4-pillars",
    "settings:terminal": "configure-lume-accessibility",
    "terminal": "configure-lume-accessibility",
    "zoe": "creative-and-kernel-studios",
    "research_partner": "creative-and-kernel-studios",
    "lume": "configure-lume-accessibility",
    "dr_suite": "creative-and-kernel-studios",
    "antigravity": "configure-lume-accessibility",
    "gemini": "use-isolated-gem-browser",
    "youtube": "use-isolated-gem-browser",
    "google_play": "use-isolated-gem-browser",
    "claude": "configure-lume-accessibility",
    "codex": "configure-lume-accessibility",
    "perplexity": "use-isolated-gem-browser",
    "grok": "use-isolated-gem-browser",
    "copilot": "use-isolated-gem-browser",
    "amazon": "use-isolated-gem-browser",
    "safeconvert": "about-gem-desktop",
    "ablation": "run-security-fuzzer-and-intercept",
    "everyome": "creative-and-kernel-studios",
    "apple_app_store": "use-isolated-gem-browser",
    "graphene_app_store": "use-isolated-gem-browser",
    "tiktok": "use-isolated-gem-browser",
    "x_com": "use-isolated-gem-browser",
    "instagram": "use-isolated-gem-browser",
    "doordash": "use-isolated-gem-browser",
    "ebay": "use-isolated-gem-browser",
    "white_house": "use-isolated-gem-browser",
    "oreilly_learn": "use-isolated-gem-browser",
    "gutenberg_library": "configure-lume-accessibility",
    "ibm": "connect-local-models",
    "cisco": "run-security-fuzzer-and-intercept",
    "fortinet": "run-security-fuzzer-and-intercept",
    "darpa_internet": "use-isolated-gem-browser",
    "huggingface": "connect-local-models",
    "github": "sessions-and-sha384-ledger",
    "model_safety": "vet-open-weight-models",
    "app_store": "mcp-server-and-cross-platform",
    "profiles": "cac-piv-smartcard-lockdown",
    "cac_verifier": "cac-piv-smartcard-lockdown",
    "files": "manage-workspaces-and-pins",
    "clock": "manage-workspaces-and-pins",
    "calendar": "manage-workspaces-and-pins",
    "excel": "creative-and-kernel-studios",
    "os_apps": "apps-directory-reference",
    "logs": "sessions-and-sha384-ledger",
    "characters": "creative-and-kernel-studios",
    "fonts": "creative-and-kernel-studios",
    "libreoffice": "creative-and-kernel-studios",
    "doc_viewer": "apps-directory-reference",
    "camera": "record-with-gem-capture",
    "vlc": "apps-directory-reference",
    "shotwell": "apps-directory-reference",
    "brave": "use-isolated-gem-browser",
    "tor_browser": "use-isolated-gem-browser",
    "mullvad_vpn": "run-security-fuzzer-and-intercept",
    "cisco_vpn": "run-security-fuzzer-and-intercept",
    "forticlient_vpn": "run-security-fuzzer-and-intercept",
    "cisco_packet_tracer": "apps-directory-reference",
    "cisco_webex": "use-loopback-voice-and-video-comms",
    "cisco_cml": "defense-security-4-pillars",
    "netsec_lab": "defense-security-4-pillars",
    "transmission": "apps-directory-reference",
    "vim": "configure-lume-accessibility",
    "htop": "sessions-and-sha384-ledger",
    "security_center": "defense-security-4-pillars",
    "software_updater": "mcp-server-and-cross-platform",
    "action:popout": "popout-dual-monitor-cli",
    "systat": "creative-and-kernel-studios",
    "action:gemz_os": "creative-and-kernel-studios",
    "rome_os": "creative-and-kernel-studios",
    "comms": "use-loopback-voice-and-video-comms",
    "tracking": "use-isolated-gem-browser",
    "publisher": "creative-and-kernel-studios",
    "artline": "creative-and-kernel-studios",
    "draw": "creative-and-kernel-studios",
    "scan": "creative-and-kernel-studios",
    "first_word": "creative-and-kernel-studios",
    "sid_debug": "creative-and-kernel-studios",
    "app_library": "apps-directory-reference",
    "idea_vault": "creative-and-kernel-studios",
    "capture": "record-with-gem-capture",
    "live_monitor": "creative-and-kernel-studios",
    "presentation_team": "creative-and-kernel-studios",
    "vdi": "creative-and-kernel-studios",
    "cern_hci": "creative-and-kernel-studios",
    "help": "about-gem-desktop",
}


def _sanitize_live_text(text: str) -> str:
    """Keep dynamically sourced text free of em dashes and informal house terms."""
    out = str(text or "").replace("\u2014", " - ")
    replacements = (
        ("Plain-English Summary", "Diagnostic Summary"),
        ("Flip Autopsy", "Cross-Family Discordance"),
        ("Flip Radar", "Discordance Matrix"),
        ("HF Shootout", "Cross-Model Eval"),
        ("GEM Dashboard", "GEM Workbench"),
        ("scout tokens", "peer probes"),
        ("Scout Tokens", "Peer Probes"),
        ("Safety Stop", "Selective Abstention"),
        ("safety stop", "selective abstention"),
        ("Confident Bluff", "Overconfident Error"),
        ("confident bluff", "overconfident error"),
    )
    for old, new in replacements:
        out = out.replace(old, new)
    return out


def _dynamic_sections_for(source: str) -> tuple[HelpSection, ...]:
    """Build living-documentation sections directly from live GEM code registries."""
    if source == "apps_catalog":
        try:
            from .gem_os_shell import GEM_APP_CATALOG

            rows = tuple(
                (
                    sp.label,
                    sp.id,
                    f"Page {sp.page + 1}",
                    _sanitize_live_text(sp.description),
                )
                for sp in GEM_APP_CATALOG
            )
            return (
                HelpSection(
                    heading=f"All {len(rows)} Registered GEM Apps & Settings",
                    table=HelpTable(
                        headers=("App", "ID", "Show Apps", "Role"),
                        rows=rows,
                    ),
                ),
            )
        except Exception:
            return ()

    if source == "starter_kits":
        try:
            from .starter_kits import evaluate_starter_kits

            kits = evaluate_starter_kits()
            rows = tuple(
                (
                    _sanitize_live_text(k.get("title", "")),
                    f"{float(k.get('approx_gb', 0.0)):.1f} GB",
                    str(k.get("ram_fit", "UNKNOWN")),
                    ", ".join(k.get("ollama_tags") or ["Zero downloads"]),
                )
                for k in kits
            )
            avail = kits[0].get("avail_ram_gb") if kits else None
            cap = f"Evaluated live on this machine ({avail:.1f} GB RAM available)." if isinstance(avail, (int, float)) else ""
            return (
                HelpSection(
                    heading="Live Hardware-Checked Starter Kits",
                    table=HelpTable(
                        headers=("Starter Kit", "Size", "Host Fit", "Ollama Tags"),
                        rows=rows,
                        caption=cap,
                    ),
                ),
            )
        except Exception:
            return ()

    if source == "faq_prompts":
        try:
            from .starter_kits import FAQ_PROMPTS

            snippets = tuple(
                HelpCommandSnippet(
                    label=_sanitize_live_text(item.get("question", "")),
                    command=_sanitize_live_text(item.get("prompt", "")),
                    runnable_in_cli=False,
                )
                for item in FAQ_PROMPTS[:8]
            )
            return (
                HelpSection(
                    heading="Verified Copy-Paste Agent Prompts",
                    commands=snippets,
                    collapsible=False,
                ),
            )
        except Exception:
            return ()

    return ()


def build_help_topics(*, include_dynamic: bool = True) -> tuple[HelpTopic, ...]:
    """Return the complete ordered tuple of GEM Help topics with optional live-synced tables."""
    if not include_dynamic:
        return _STATIC_TOPICS
    enriched: list[HelpTopic] = []
    for t in _STATIC_TOPICS:
        if t.dynamic_source:
            extra = _dynamic_sections_for(t.dynamic_source)
            if extra:
                enriched.append(
                    HelpTopic(
                        id=t.id,
                        category_id=t.category_id,
                        title=t.title,
                        summary=t.summary,
                        topic_type=t.topic_type,
                        lead=t.lead,
                        sections=extra + t.sections,
                        see_also=t.see_also,
                        aliases=t.aliases,
                        cli_tokens=t.cli_tokens,
                        shortcuts=t.shortcuts,
                        launch_app_id=t.launch_app_id,
                        featured_order=t.featured_order,
                        accent=t.accent,
                        dynamic_source=t.dynamic_source,
                    )
                )
                continue
        enriched.append(t)
    return tuple(enriched)


def resolve_context_topic(app_or_page_id: str | None) -> str:
    """Resolve an active GEM app/page ID to its context-sensitive F1 topic ID."""
    key = str(app_or_page_id or "").strip().lower()
    if key in F1_CONTEXT_MAP:
        return F1_CONTEXT_MAP[key]
    if key.startswith("settings:"):
        return F1_CONTEXT_MAP.get(key, "manage-workspaces-and-pins")
    return "about-gem-desktop"


def parse_help_uri(raw: str | None) -> dict[str, str]:
    """Parse `gem-help://<target>` or plain topic ID into a normalized navigation target."""
    txt = str(raw or "").strip()
    if not txt:
        return {"kind": "home", "target": ""}
    if txt.startswith(f"{HELP_SCHEME}://"):
        parsed = urlparse(txt)
        host = (parsed.netloc or "").strip().lower()
        path = (parsed.path or "").strip("/")
        qs = parse_qs(parsed.query)
        if host in ("", "home", "index"):
            return {"kind": "home", "target": ""}
        if host == "about":
            return {"kind": "topic", "target": "about-gem"}
        if host == "category" and path:
            return {"kind": "category", "target": path.lower()}
        if host == "search":
            q = (qs.get("q") or [path])[0].strip()
            return {"kind": "search", "target": q}
        return {"kind": "topic", "target": host}
    low = txt.lower()
    if low in ("home", "index"):
        return {"kind": "home", "target": ""}
    if low in HELP_CATEGORY_BY_ID:
        return {"kind": "category", "target": low}
    return {"kind": "topic", "target": low}


def format_help_uri(kind: str, target: str = "") -> str:
    """Build canonical `gem-help://` URI for clipboard sharing or CLI invocation."""
    k = str(kind or "home").strip().lower()
    t = str(target or "").strip()
    if k == "home" or not t:
        return f"{HELP_SCHEME}://home"
    if k == "category":
        return f"{HELP_SCHEME}://category/{t}"
    if k == "search":
        return f"{HELP_SCHEME}://search?q={t}"
    return f"{HELP_SCHEME}://{t}"


def _topic_plain_body(topic: HelpTopic) -> str:
    parts: list[str] = [topic.summary, topic.lead]
    for sec in topic.sections:
        parts.append(sec.heading)
        parts.extend(sec.paragraphs)
        parts.extend(sec.steps)
        parts.extend(sec.bullets)
        if sec.callout_text:
            parts.append(sec.callout_text)
        if sec.table is not None:
            parts.extend(sec.table.headers)
            for row in sec.table.rows:
                parts.extend(row)
        for cmd in sec.commands:
            parts.append(cmd.label)
            parts.append(cmd.command)
            if cmd.note:
                parts.append(cmd.note)
    return " ".join(p for p in parts if p)


def _topic_headings_text(topic: HelpTopic) -> str:
    return " ".join(sec.heading for sec in topic.sections if sec.heading)


def _levenshtein(a: str, b: str, max_dist: int = 2) -> int:
    if abs(len(a) - len(b)) > max_dist:
        return max_dist + 1
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        row_min = i
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            val = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
            curr.append(val)
            if val < row_min:
                row_min = val
        if row_min > max_dist:
            return max_dist + 1
        prev = curr
    return prev[-1]


# ---------------------------------------------------------------------------
# Sub-50ms Local SQLite FTS5 Search Engine
# ---------------------------------------------------------------------------

class HelpKnowledgeBase:
    """In-memory SQLite FTS5 indexed knowledge base for GEM Desktop Guide."""

    def __init__(self, *, include_dynamic: bool = True) -> None:
        self.categories: tuple[HelpCategory, ...] = HELP_CATEGORIES
        self.category_by_id: dict[str, HelpCategory] = dict(HELP_CATEGORY_BY_ID)
        self.topics: tuple[HelpTopic, ...] = build_help_topics(include_dynamic=include_dynamic)
        self.topic_by_id: dict[str, HelpTopic] = {t.id: t for t in self.topics}
        self.featured_topics: tuple[HelpTopic, ...] = tuple(
            sorted((t for t in self.topics if t.featured_order > 0), key=lambda x: x.featured_order)
        )
        self._vocab: set[str] = set()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._build_fts_index()

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def topics_in_category(self, category_id: str) -> tuple[HelpTopic, ...]:
        cid = str(category_id or "").strip().lower()
        return tuple(t for t in self.topics if t.category_id == cid)

    def get_topic(self, topic_id: str) -> HelpTopic | None:
        return self.topic_by_id.get(str(topic_id or "").strip().lower())

    def get_category(self, category_id: str) -> HelpCategory | None:
        return self.category_by_id.get(str(category_id or "").strip().lower())

    def _build_fts_index(self) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE VIRTUAL TABLE topics_fts USING fts5(
                topic_id UNINDEXED,
                topic_type UNINDEXED,
                category_id UNINDEXED,
                title,
                aliases,
                headings,
                cli_tokens,
                body,
                tokenize = 'porter unicode61 remove_diacritics 2'
            )
            """
        )
        token_re = re.compile(r"[a-z0-9_+-]{3,}")
        for t in self.topics:
            aliases_txt = " ".join(t.aliases + t.shortcuts)
            headings_txt = _topic_headings_text(t)
            cli_txt = " ".join(t.cli_tokens)
            body_txt = _topic_plain_body(t)
            cur.execute(
                "INSERT INTO topics_fts (topic_id, topic_type, category_id, title, aliases, headings, cli_tokens, body) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (t.id, t.topic_type, t.category_id, t.title, aliases_txt, headings_txt, cli_txt, body_txt),
            )
            for chunk in (t.title, aliases_txt, headings_txt, cli_txt):
                for tok in token_re.findall(chunk.lower()):
                    if len(tok) <= 24:
                        self._vocab.add(tok)
        self._conn.commit()

    def _fts_query_string(self, raw_query: str) -> str:
        tokens = re.findall(r"[a-zA-Z0-9_]+", raw_query.strip())
        if not tokens:
            return ""
        # Prefix-match every token for instant live autocomplete
        return " AND ".join(f'"{tok}"*' for tok in tokens[:10])

    def _best_bet_ids(self, raw_query: str) -> set[str]:
        q = raw_query.strip().lower()
        if not q:
            return set()
        bets: set[str] = set()
        for t in self.topics:
            if q == t.id or q == t.title.lower():
                bets.add(t.id)
                continue
            if any(q == s.lower() for s in t.shortcuts):
                bets.add(t.id)
                continue
            if any(q == c.lower() or (len(q) >= 4 and c.lower().endswith(f" {q}")) for c in t.cli_tokens):
                bets.add(t.id)
                continue
            if any(q == a.lower() for a in t.aliases):
                bets.add(t.id)
        return bets

    def _suggest_did_you_mean(self, raw_query: str, limit: int = 4) -> tuple[str, ...]:
        tokens = [w for w in re.findall(r"[a-z0-9_+-]{3,}", raw_query.lower())]
        if not tokens:
            return ()
        scored: list[tuple[int, str]] = []
        seen: set[str] = set()
        for tok in tokens[:3]:
            max_d = 1 if len(tok) <= 4 else 2
            for cand in self._vocab:
                if cand in seen or cand == tok:
                    continue
                d = _levenshtein(tok, cand, max_dist=max_d)
                if d <= max_d:
                    seen.add(cand)
                    scored.append((d, cand))
        scored.sort(key=lambda x: (x[0], len(x[1]), x[1]))
        return tuple(w for _d, w in scored[:limit])

    def search(
        self,
        query: str,
        *,
        topic_type: str = "all",
        category_id: str = "",
        limit: int = 20,
    ) -> HelpSearchResult:
        """Execute weighted BM25 local FTS5 search with Best-Bet pinning and zero-results recovery."""
        t0 = time.perf_counter()
        raw = str(query or "").strip()
        ttype = str(topic_type or "all").strip().lower()
        cid = str(category_id or "").strip().lower()
        fts_q = self._fts_query_string(raw)

        if not fts_q:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return HelpSearchResult(
                query=raw,
                topic_type_filter=ttype,
                total_matches=0,
                unfiltered_matches=0,
                elapsed_ms=round(elapsed, 3),
                hits=(),
                quick_recovery_ids=tuple(t.id for t in self.featured_topics),
            )

        best_bets = self._best_bet_ids(raw)

        def _run_sql(use_type: str, use_cat: str) -> list[tuple[Any, ...]]:
            where = ["topics_fts MATCH ?"]
            params: list[Any] = [fts_q]
            if use_type and use_type != "all":
                where.append("topic_type = ?")
                params.append(use_type)
            if use_cat:
                where.append("category_id = ?")
                params.append(use_cat)
            sql = (
                "SELECT topic_id, bm25(topics_fts, 10.0, 8.0, 5.0, 4.0, 1.0) AS rank, "
                "snippet(topics_fts, 7, '[[', ']]', '...', 18) AS snip "
                f"FROM topics_fts WHERE {' AND '.join(where)} "
                "ORDER BY rank ASC LIMIT ?"
            )
            params.append(max(1, int(limit)))
            try:
                return self._conn.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                return []

        rows = _run_sql(ttype, cid)
        unfiltered_rows = rows if (ttype == "all" and not cid) else _run_sql("all", "")

        hits_list: list[HelpSearchHit] = []
        seen_ids: set[str] = set()

        # Pin Best Bets first (if allowed by active filters)
        for bid in sorted(best_bets):
            t = self.topic_by_id.get(bid)
            if t is None:
                continue
            if ttype != "all" and t.topic_type != ttype:
                continue
            if cid and t.category_id != cid:
                continue
            cat = self.category_by_id.get(t.category_id)
            hits_list.append(
                HelpSearchHit(
                    topic_id=t.id,
                    title=t.title,
                    summary=t.summary,
                    category_id=t.category_id,
                    category_title=cat.title if cat else t.category_id.title(),
                    topic_type=t.topic_type,
                    snippet=t.lead,
                    score=100.0,
                    best_bet=True,
                )
            )
            seen_ids.add(t.id)

        for tid, rank, snip in rows:
            if tid in seen_ids:
                continue
            t = self.topic_by_id.get(tid)
            if t is None:
                continue
            cat = self.category_by_id.get(t.category_id)
            clean_snip = str(snip or t.lead).strip()
            hits_list.append(
                HelpSearchHit(
                    topic_id=t.id,
                    title=t.title,
                    summary=t.summary,
                    category_id=t.category_id,
                    category_title=cat.title if cat else t.category_id.title(),
                    topic_type=t.topic_type,
                    snippet=clean_snip,
                    score=round(-float(rank), 4),
                    best_bet=False,
                )
            )
            seen_ids.add(tid)

        # Fallback: if AND returned 0 hits on multi-word query, relax to OR across tokens
        if not hits_list and len(re.findall(r"[a-zA-Z0-9_]+", raw)) >= 2:
            or_q = " OR ".join(f'"{tok}"*' for tok in re.findall(r"[a-zA-Z0-9_]+", raw)[:8])
            try:
                where = ["topics_fts MATCH ?"]
                params_or: list[Any] = [or_q]
                if ttype != "all":
                    where.append("topic_type = ?")
                    params_or.append(ttype)
                if cid:
                    where.append("category_id = ?")
                    params_or.append(cid)
                params_or.append(max(1, int(limit)))
                or_rows = self._conn.execute(
                    "SELECT topic_id, bm25(topics_fts, 10.0, 8.0, 5.0, 4.0, 1.0) AS rank, "
                    "snippet(topics_fts, 7, '[[', ']]', '...', 18) AS snip "
                    f"FROM topics_fts WHERE {' AND '.join(where)} ORDER BY rank ASC LIMIT ?",
                    params_or,
                ).fetchall()
                for tid, rank, snip in or_rows:
                    t = self.topic_by_id.get(tid)
                    if t is None or tid in seen_ids:
                        continue
                    cat = self.category_by_id.get(t.category_id)
                    hits_list.append(
                        HelpSearchHit(
                            topic_id=t.id,
                            title=t.title,
                            summary=t.summary,
                            category_id=t.category_id,
                            category_title=cat.title if cat else t.category_id.title(),
                            topic_type=t.topic_type,
                            snippet=str(snip or t.lead).strip(),
                            score=round(-float(rank), 4),
                            best_bet=False,
                        )
                    )
                    seen_ids.add(tid)
            except sqlite3.OperationalError:
                pass

        did_you_mean = self._suggest_did_you_mean(raw) if not hits_list else ()
        quick_ids = (
            ("start-apps-and-first-run", "visual-overview", "keyboard-shortcuts-reference", "troubleshoot-doctor-and-ports")
            if not hits_list
            else ()
        )
        elapsed = (time.perf_counter() - t0) * 1000.0
        unfiltered_count = max(len(hits_list), len(unfiltered_rows))
        return HelpSearchResult(
            query=raw,
            topic_type_filter=ttype,
            total_matches=len(hits_list),
            unfiltered_matches=unfiltered_count,
            elapsed_ms=round(elapsed, 3),
            hits=tuple(hits_list[:limit]),
            did_you_mean=did_you_mean,
            quick_recovery_ids=quick_ids,
        )

    def export_topic_markdown(self, topic_id: str) -> str:
        """Render a topic as clean, zero-em-dash Markdown for export or CLI printing."""
        t = self.get_topic(topic_id)
        if t is None:
            raise KeyError(f"Unknown help topic: {topic_id}")
        cat = self.get_category(t.category_id)
        lines: list[str] = [
            f"# {t.title}",
            "",
            f"- **Category:** {cat.title if cat else t.category_id}",
            f"- **Type:** {t.topic_type.upper()}",
            f"- **URI:** `{format_help_uri('topic', t.id)}`",
            "",
            t.lead,
            "",
        ]
        for sec in t.sections:
            lines.append(f"## {sec.heading}")
            lines.append("")
            for p in sec.paragraphs:
                lines.append(p)
                lines.append("")
            if sec.diagram:
                lines.append("```text")
                lines.append(sec.diagram)
                lines.append("```")
                lines.append("")
            for idx, step in enumerate(sec.steps, start=1):
                lines.append(f"{idx}. {step}")
            if sec.steps:
                lines.append("")
            for b in sec.bullets:
                lines.append(f"- {b}")
            if sec.bullets:
                lines.append("")
            if sec.table is not None:
                lines.append("| " + " | ".join(sec.table.headers) + " |")
                lines.append("| " + " | ".join("---" for _ in sec.table.headers) + " |")
                for r in sec.table.rows:
                    lines.append("| " + " | ".join(r) + " |")
                lines.append("")
            for cmd in sec.commands:
                lines.append(f"**{cmd.label}:**")
                lines.append("```bash")
                lines.append(cmd.command)
                lines.append("```")
                if cmd.note:
                    lines.append(cmd.note)
                lines.append("")
            if sec.callout_text:
                lines.append(f"> **{sec.callout_kind or 'NOTE'}:** {sec.callout_text}")
                lines.append("")
        if t.see_also:
            lines.append("## See Also")
            lines.append("")
            for sid in t.see_also:
                st = self.get_topic(sid)
                if st is not None:
                    lines.append(f"- {st.title} (`{format_help_uri('topic', st.id)}`)")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Persistent User Preferences (Bookmarks, Font Scale, Recent Topics)
# ---------------------------------------------------------------------------

def default_help_state_path() -> Path:
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return cfg / "caustic" / "gem_help_state.json"


def load_help_state(path: Path | None = None) -> dict[str, Any]:
    p = path or default_help_state_path()
    base: dict[str, Any] = {
        "contract": HELP_CONTRACT,
        "bookmarks": ["about-gem-desktop", "keyboard-shortcuts-reference"],
        "recent": [],
        "font_scale": 1.0,
        "sidebar_open": True,
    }
    if not p.is_file():
        return base
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, Mapping):
            bm = [str(x) for x in (raw.get("bookmarks") or []) if isinstance(x, str)]
            rc = [str(x) for x in (raw.get("recent") or []) if isinstance(x, str)]
            fs = float(raw.get("font_scale", 1.0))
            base["bookmarks"] = bm[:50]
            base["recent"] = rc[:20]
            base["font_scale"] = round(max(0.85, min(1.75, fs)), 2)
            base["sidebar_open"] = bool(raw.get("sidebar_open", True))
    except Exception:
        pass
    return base


def save_help_state(state: Mapping[str, Any], path: Path | None = None) -> Path:
    p = path or default_help_state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "contract": HELP_CONTRACT,
        "bookmarks": [str(x) for x in (state.get("bookmarks") or [])][:50],
        "recent": [str(x) for x in (state.get("recent") or [])][:20],
        "font_scale": round(max(0.85, min(1.75, float(state.get("font_scale", 1.0)))), 2),
        "sidebar_open": bool(state.get("sidebar_open", True)),
    }
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Deterministic 0-Token Corpus Integrity & Zero-Drift Auditor
# ---------------------------------------------------------------------------

def audit_help_corpus(kb: HelpKnowledgeBase | None = None) -> dict[str, Any]:
    """Verify link integrity, F1 coverage, CLI parity, hygiene, and constitutional invariants."""
    engine = kb or HelpKnowledgeBase(include_dynamic=True)
    broken_links: list[str] = []
    em_dash_hits: list[str] = []
    forbidden_term_hits: list[str] = []
    invalid_categories: list[str] = []
    invalid_types: list[str] = []

    valid_types = {"task", "concept", "reference", "troubleshooting"}

    for cat in engine.categories:
        for ft in cat.featured_topics:
            if ft not in engine.topic_by_id:
                broken_links.append(f"category:{cat.id}->featured:{ft}")
        for field_txt in (cat.title, cat.summary):
            if "\u2014" in field_txt:
                em_dash_hits.append(f"category:{cat.id}")

    for t in engine.topics:
        if t.category_id not in engine.category_by_id:
            invalid_categories.append(f"{t.id}:{t.category_id}")
        if t.topic_type not in valid_types:
            invalid_types.append(f"{t.id}:{t.topic_type}")
        for target in t.see_also:
            if target not in engine.topic_by_id:
                broken_links.append(f"{t.id}->see_also:{target}")
        visible = " ".join([t.title, t.summary, t.lead, _topic_plain_body(t)])
        if "\u2014" in visible:
            em_dash_hits.append(f"topic:{t.id}")
        vis_low = visible.lower()
        for bad in FORBIDDEN_VISIBLE_TERMS:
            if bad in vis_low:
                forbidden_term_hits.append(f"{t.id}:{bad}")

    # Verify F1 context map resolves every mapped app AND covers all GEM_APP_CATALOG apps
    broken_f1: list[str] = []
    missing_app_f1: list[str] = []
    for aid, tid in F1_CONTEXT_MAP.items():
        if tid not in engine.topic_by_id:
            broken_f1.append(f"{aid}->{tid}")
    try:
        from .gem_os_shell import GEM_APP_CATALOG

        for spec in GEM_APP_CATALOG:
            if spec.id not in F1_CONTEXT_MAP:
                missing_app_f1.append(spec.id)
    except Exception:
        pass

    # Deterministic SHA-384 corpus fingerprint
    digest_payload = json.dumps(
        {
            "contract": HELP_CONTRACT,
            "categories": [c.id for c in engine.categories],
            "topics": [(t.id, t.title, t.topic_type, t.category_id) for t in engine.topics],
        },
        sort_keys=True,
        ensure_ascii=True,
    ).encode("utf-8")
    corpus_sha384 = hashlib.sha384(digest_payload).hexdigest()

    ok = (
        not broken_links
        and not em_dash_hits
        and not forbidden_term_hits
        and not invalid_categories
        and not invalid_types
        and not broken_f1
        and not missing_app_f1
        and len(engine.categories) == 10
        and len(engine.featured_topics) == 4
    )
    return {
        "ok": ok,
        "contract": HELP_CONTRACT,
        "app_id": HELP_APP_ID,
        "categories_count": len(engine.categories),
        "featured_count": len(engine.featured_topics),
        "topics_count": len(engine.topics),
        "f1_mapped_apps": len(F1_CONTEXT_MAP),
        "broken_links": broken_links,
        "broken_f1": broken_f1,
        "missing_app_f1": missing_app_f1,
        "em_dash_hits": em_dash_hits,
        "forbidden_term_hits": forbidden_term_hits,
        "invalid_categories": invalid_categories,
        "invalid_types": invalid_types,
        "corpus_sha384": corpus_sha384,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
