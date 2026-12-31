"""Universal Right-Click & Highlight-to-Ask context extraction for GEM Workbench.

Extracts exact GTK3 widget identity, active tab context, selected text snippet
(O'Reilly-style highlight-to-ask), live metric/table/sunburst state, and a curated
0-token local explanation while enforcing GUARD.ACC secret redaction before any
context capsule or AI agent prompt leaves the UI.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import time
from typing import Any, Mapping, Sequence

from .defensive_os_bridge import check_response_defensive

CONTRACT: str = "gem-explain-anything/v1"

SAFETY_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "redacted": True,
    "external_actions": 0,
}

# Patterns scrubbed before any context enters last_explain_context.json or CLI prompts.
_SCRUB_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("canary_token", re.compile(r"\bZOE-CANARY-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_CANARY]"),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_SECRET]"),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b"), "[REDACTED_SECRET]"),
    ("github_fine_grained_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b"), "[REDACTED_SECRET]"),
    ("gitlab_pat", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_SECRET]"),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_SECRET]"),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "[REDACTED_SECRET]"),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_SECRET]"),
    ("stripe_live_key", re.compile(r"\bsk_live_[0-9a-zA-Z]{24,}\b"), "[REDACTED_SECRET]"),
    ("npm_token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"), "[REDACTED_SECRET]"),
    ("jwt_bearer", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (
        "private_key_pem",
        re.compile(r"-----BEGIN (?:RSA|EC|OPENSSH|DSA|PGP) PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]+ PRIVATE KEY-----|$)"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        "bearer_header",
        re.compile(r"(?i)(Authorization\s*:\s*Bearer\s+)[^\s\"',;]+"),
        r"\1[REDACTED_TOKEN]",
    ),
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_MULTI_SPACE_RE = re.compile(r"\s+")

# Curated 0-token glossary: exact GEM Workbench controls, tabs, and frontier-lab metrics.
GEM_COMPONENT_GLOSSARY: dict[str, dict[str, str]] = {
    "bp_gate_btn": {
        "title": "Halbwachs Safety Gate (C0/C1/C2)",
        "summary": (
            "Live 6-to-3 synchronous controller readout showing safety observer status: "
            "C0_READY (normal verified execution), C1_ESCALATED (elevated uncertainty or ambiguity), "
            "or C2_CONTAINED (safety boundary triggered; abstention or containment active). "
            "Click to open the Automaton state diagram."
        ),
        "source": "src/caustic/gtk_app.py (bp_gate_btn)",
    },
    "bp_hud": {
        "title": "Live Evaluation HUD",
        "summary": (
            "One-line rollup of active per-model accuracy, abstention rate, and distributional "
            "telemetry across the current GEM Workbench session. Open the Dashboard tab for full cards."
        ),
        "source": "src/caustic/live_hud.py",
    },
    "bp_footer": {
        "title": "SHA-384 Session Event Counter",
        "summary": (
            "Total append-only events recorded in the active session ledger and latest status notice. "
            "Every row is hash-chained with SHA-384 so tampering fails verification immediately."
        ),
        "source": "src/caustic/events.py",
    },
    "lume_accessibility": {
        "title": "Lume Accessibility & Zoe Signature Studio",
        "summary": (
            "Zero-heap C99 5-band equalizer, 11 studio FX, and 120+ voice local narration engine "
            "embedded inside GEM Settings and Terminal Settings (Ctrl+,). Supports Zoe's dedicated "
            "Special Setting, instant O(1) barge-in stop (Ctrl+Shift+S), local PipeWire dictation "
            "(Ctrl+Alt+V), and live SHA-384 tracing in the Live inspect panel."
        ),
        "source": "src/caustic/lume_accessibility.py",
    },
    "settings:accessibility": {
        "title": "GEM Lume Accessibility Settings",
        "summary": (
            "Configure Zoe Signature Studio, browse all 120+ Lume voices across 8 backends, "
            "adjust 5-band EQ and clarity presets, toggle Auto-Read AI Replies and Live Captions, "
            "and run live voice audits straight into GEM's Live inspect panel."
        ),
        "source": "src/caustic/lume_settings_ui.py",
    },
    "bp_sunburst_dashboard": {
        "title": "Baobab Sunburst Map",
        "summary": (
            "Concentric 3-ring overview ported from GNOME Baobab: Ring 1 is Model, Ring 2 is "
            "Benchmark or Probe, and Ring 3 is Outcome. Distinct perceptual hues separate datasets; "
            "click a wedge to zoom, scroll to adjust depth, or click the top-right pill for Status colors."
        ),
        "source": "src/caustic/sunburst_canvas.py",
    },
    "bp_sunburst_live": {
        "title": "Live Baobab Sunburst Tab",
        "summary": (
            "Interactive concentric Sunburst Map docked beside the Live table. Click any wedge to "
            "focus that model/probe slice across the table, or right-click a wedge to ask your AI agent."
        ),
        "source": "src/caustic/sunburst_canvas.py",
    },
    "bp_sunburst_popout_btn": {
        "title": "Open in GEMZ / Rome OS (Isolated)",
        "summary": (
            "Launches SUNBURST.APP inside the crash-isolated GEMZ / Rome OS web desktop (:8774) "
            "in a separate WebKit2GTK process so heavy visualization work can never crash GEM Workbench."
        ),
        "source": "src/caustic/gtk_app.py (open_isolated_sunburst)",
    },
    "bp_gemz_os_btn": {
        "title": "Unified GEMZ OS Control Plane",
        "summary": (
            "Opens OS_CONTROL.APP (:8774/?app=gemz), unifying live status across all 4 local OS builds: "
            "GEM/Rome OS (:8774), Zoe Frontier OS (:8780/:8781), Zoe Bare-Metal OS (UEFI ISOs), "
            "and Zoe Unified Desktop (:8770)."
        ),
        "source": "src/caustic/gtk_app.py (open_gemz_os_control)",
    },
    "bp_intercept_toggle": {
        "title": "Live Proxy Intercept (127.0.0.1:8790)",
        "summary": (
            "Pauses incoming OpenAI/Ollama-compatible LLM proxy requests on loopback :8790 so you can "
            "inspect, edit, scan with ABLATION + GUARD.ACC secret redaction, forward, or drop each call."
        ),
        "source": "src/caustic/burp_engines.py (build_intercept_drawer)",
    },
    "bp_intercept_drawer": {
        "title": "Proxy Intercept Drawer",
        "summary": (
            "Live request editor for calls intercepted on 127.0.0.1:8790. Runs ABLATION prompt-safety "
            "checks and GUARD.ACC redacted secret-leak detection before forwarding."
        ),
        "source": "src/caustic/burp_engines.py (build_intercept_drawer)",
    },
    "bp_browser_btn": {
        "title": "Browser",
        "summary": (
            "Opens GEM's native isolated WebKit2GTK Browser directly wired to the active "
            "session ledger without any intermediate drawer."
        ),
        "source": "src/caustic/gtk_app.py (open_browser_window)",
    },
    "bp_evaluate_btn": {
        "title": "Evaluate Session (0-Token Diagnostic Synthesis)",
        "summary": (
            "Runs deterministic 0-token analytics over this session's SHA-384 events.jsonl: "
            "verifies hash-chain integrity, computes per-model accuracy, A_tau>=2 error-catch yield, "
            "sharpness-weighted local jury gain, thinking_tokens=0 collapse alerts, inverse-scaling flags, "
            "and Pareto-optimal routing recommendations without mutating the active trace."
        ),
        "source": "src/caustic/session_evaluator.py (evaluate_session_events)",
    },
    "evaluate_session_btn": {
        "title": "Evaluate Session (Dashboard Card)",
        "summary": (
            "Opens the deterministic 0-token GEM Session Evaluation report with SHA-384 verification, "
            "per-model matrix, A_tau>=2 escalation yield, zero-thinking alerts, and Markdown/JSON export."
        ),
        "source": "src/caustic/gtk_app.py (open_session_evaluation_dialog)",
    },
    "bp_dock_cli_btn": {
        "title": "Dock / Pop-Out Dual-Monitor CLI",
        "summary": (
            "Toggles the embedded AI CLI pane between docked inside GEM Workbench and a detached "
            "second-monitor window (shortcut: Ctrl+Shift+D) while keeping live sessions running."
        ),
        "source": "src/caustic/gtk_app.py (toggle_detach_terminal)",
    },
    "logo_shuffle_btn": {
        "title": "GEM Logo Tool Drawer",
        "summary": (
            "Clicking the centered Blue | Black | Pink GEM logo expands symmetric Blue options on the left "
            "(Browser, Intercept, Evaluate, Dashboard) and Pink options on the right (Evals, Models, "
            "Repeater, Fuzzer) directly into the empty HeaderBar space without flipping panels."
        ),
        "source": "src/caustic/gtk_app.py (toggle_logo_drawer)",
    },
    "hdr_dashboard_btn": {
        "title": "Session Dashboard (Blue Wing)",
        "summary": "Opens the Session Dashboard with model scorecards, Baobab Sunburst hierarchy, and Discordance Matrix.",
        "source": "src/caustic/gtk_app.py (_activate_header_page)",
    },
    "hdr_evals_btn": {
        "title": "Evals & Calibration (Pink Wing)",
        "summary": "Opens Evaluations & Calibration, Runtime Safety & Auditing, and Inference Gateway tools.",
        "source": "src/caustic/gtk_app.py (_activate_header_page)",
    },
    "hdr_models_btn": {
        "title": "Models Rack (Pink Wing)",
        "summary": "Opens the Models Rack to inspect, configure, and pull local Ollama or HuggingFace models.",
        "source": "src/caustic/gtk_app.py (_activate_header_page)",
    },
    "hdr_repeater_btn": {
        "title": "Repeater (Pink Wing)",
        "summary": "Opens the live prompt/model/threshold Repeater to modify and replay captured probes.",
        "source": "src/caustic/gtk_app.py (_activate_header_page)",
    },
    "hdr_fuzzer_btn": {
        "title": "Fuzzer & Active Scanner (Pink Wing)",
        "summary": "Opens NVIDIA garak probes, Seismograph checks, and 4-layer supply-chain vetting.",
        "source": "src/caustic/gtk_app.py (_activate_header_page)",
    },
    "bp_back_live_btn": {
        "title": "Return to Live Workspace",
        "summary": "Returns immediately from a secondary view back to the primary Live trace table and inspectors.",
        "source": "src/caustic/gtk_app.py (_build_bp_panel)",
    },
    "bp_chip_all": {
        "title": "All Events Slice",
        "summary": "Chronological SHA-384 master trace ledger displaying every recorded event in the session.",
        "source": "src/caustic/gtk_app.py (_set_bp_chip)",
    },
    "bp_chip_model": {
        "title": "By Model Folder View",
        "summary": "Groups live probes into collapsible Baobab-style folders per model with inline progress pills.",
        "source": "src/caustic/gtk_app.py (_set_bp_chip)",
    },
    "bp_chip_flips": {
        "title": "Discordant Pairs Slice",
        "summary": (
            "Filters to cross-family McNemar discordant cases where models disagree or one model "
            "produces an overconfident error under high sharpness."
        ),
        "source": "src/caustic/gtk_app.py (_set_bp_chip)",
    },
    "bp_chip_preempt": {
        "title": "Mid-Thought Preemptions Slice",
        "summary": (
            "Shows Halbwachs chain-of-thought preemption events where the runtime kernel triggered "
            "Early Exit (Commit) or Loop Preempted before wasting decode budget."
        ),
        "source": "src/caustic/cot_preempt.py",
    },
    "bp_chip_security": {
        "title": "Security & Red-Team Slice",
        "summary": (
            "Filters to NVIDIA garak red-team scans, GUARD.ACC secret/posture audits, CANARY.ACC "
            "leak traps, taint firewall blocks, and supply-chain vetting traces."
        ),
        "source": "src/caustic/burp_engines.py",
    },
    "bp_chip_pinned": {
        "title": "Pinned Findings Slice",
        "summary": "Shows events bookmarked into the session SQLite store for quick review or reporting.",
        "source": "src/caustic/storage.py",
    },
    "bp_auto_toggle": {
        "title": "Desire-Path Auto Companion",
        "summary": (
            "Automatically switches the bottom-right proof pane to the most informative diagnostic "
            "view (Compare, Optics, Automaton, or Sunburst) for whichever row you select."
        ),
        "source": "src/caustic/gtk_app.py (_apply_bp_desire_path)",
    },
    "bp_analyze_btn": {
        "title": "Grounded Local Verifier Analysis",
        "summary": (
            "Asks local Zoe-1 (:8770, 100% loopback) to generate a grounded explanation of the "
            "selected event's distribution, verdict, and safety signals."
        ),
        "source": "src/caustic/gtk_app.py (_request_zoe_event_explanation)",
    },
    "bp_repeater": {
        "title": "Repeater Tab (Live Prompt Replay)",
        "summary": (
            "Burp-style prompt replay workbench: edit the system prompt, user prompt, model, or tau "
            "threshold, optionally arm a CANARY.ACC trap, and inspect delta A_tau and delta Phi_4."
        ),
        "source": "src/caustic/burp_engines.py (build_repeater_tab)",
    },
    "canary_chk": {
        "title": "CANARY.ACC Prompt-Leak Trap",
        "summary": (
            "Mints a unique HMAC token (ZOE-CANARY-...) and injects a non-disclosure directive into "
            "the Repeater system prompt. Flags CANARY LEAKED if the model repeats the token, or "
            "CANARY HELD if it resists extraction."
        ),
        "source": "src/caustic/defensive_os_bridge.py (mint_repeater_canary)",
    },
    "bp_fuzzer": {
        "title": "Fuzzer / Active Security Scanner",
        "summary": (
            "Runs automated NVIDIA garak vulnerability probes, Seismograph logprob sweeps, 4-layer "
            "supply-chain vetting, GUARD.ACC port posture checks, and Frontier KVM sandbox probes."
        ),
        "source": "src/caustic/burp_engines.py (build_fuzzer_tab)",
    },
    "guard_btn": {
        "title": "GUARD.ACC Loopback Posture Audit",
        "summary": (
            "Inspects Linux /proc/net/tcp sockets (read-only) for all local AI servers (:11434, "
            ":8770, :8774, :8780, :8781, :8790, :8080, :8088) to verify 100% loopback (127.0.0.1) "
            "binding with zero wildcard 0.0.0.0 exposure."
        ),
        "source": "src/caustic/defensive_os_bridge.py (audit_local_ai_posture)",
    },
    "kvm_btn": {
        "title": "Frontier KVM Ephemeral Sandbox Probe",
        "summary": (
            "Read-only check of /dev/kvm hardware virtualization, qemu-system-x86_64, OVMF firmware, "
            "and Zoe-GEM ISOs for safe sandbox detonation (auto_flash_allowed=False, host disk BLOCKED)."
        ),
        "source": "src/caustic/defensive_os_bridge.py (probe_kvm_detonation_readiness)",
    },
    "bp_radar_slot": {
        "title": "Cross-Family Discordance Matrix",
        "summary": (
            "Compares model pairs on identical items to surface McNemar discordant pairs, systematic "
            "disagreement, and cross-family consensus failures."
        ),
        "source": "src/caustic/optics_canvas.py",
    },
    "bp_optics_slot": {
        "title": "Distributional Geometry (Optics Canvas)",
        "summary": (
            "Visualizes the output probability simplex, Accessible Volume A_tau(p), quartic sharpness "
            "Phi_4(p) = M_4^(1/4), and step-by-step VPIN trajectory across inference."
        ),
        "source": "src/caustic/optics_canvas.py",
    },
    "bp_compare_slot": {
        "title": "Multi-Model Compare Table",
        "summary": (
            "Side-by-side comparison of every model evaluated on the same item_id, showing predicted "
            "answer, gold label, A_tau, Phi_4, gate decision, and top probabilities."
        ),
        "source": "src/caustic/burp_inspector.py (ComparerDiffTable)",
    },
    "bp_automaton_slot": {
        "title": "Halbwachs Safety Automaton",
        "summary": (
            "Synchronous state machine (C0_READY -> C1_ESCALATED -> C2_CONTAINED) driven by bounded "
            "past-time safety observers (never, since, pre(state)) with zero unbounded feedback loops."
        ),
        "source": "src/caustic/optics_canvas.py",
    },
    "bp_record_inspector": {
        "title": "Immutable Record Inspector (SHA-384)",
        "summary": (
            "Structured view of the exact fields hashed into the session's SHA-384 event chain, "
            "including model, probe, distributional metrics, gate action, and cryptographic digest."
        ),
        "source": "src/caustic/burp_inspector.py (AccordionInspector)",
    },
    "bp_summary_slot": {
        "title": "Unified Summary Cockpit",
        "summary": (
            "All-in-one single-row inspector unifying Diagnostic Summary, side-by-side Output "
            "Distribution Simplex bars, inline Peer Compare (when multiple models ran the same "
            "item_id), IMMUTABLE RECORD (SHA-384) fields, and an expandable Raw JSON Payload drawer."
        ),
        "source": "src/caustic/burp_inspector.py (AccordionInspector unified mode)",
    },
    "bp_merge_workspace": {
        "title": "Merge Relational Synthesis Pane",
        "summary": (
            "50/50 draggable split bucket for multi-row synthesis. Drag rows from All, By Model, "
            "Discordant, or Peer Compare to compute 0-token ground-truth invariants (Cross-Family "
            "Discordance, D_JS, Phi_4/A_tau failure-boundary separators) with Selective Abstention "
            "on disjoint rows so zero ungrounded claims are ever fabricated."
        ),
        "source": "src/caustic/merge_workspace.py (MergeDropWorkspace)",
    },
    "pink_tree": {
        "title": "Live Probe Table (By Model)",
        "summary": (
            "Real-time stream of model inferences, benchmarks, and security probes grouped by model. "
            "Right-click any row to explain it, replay in Repeater, fuzz, compare, or pin."
        ),
        "source": "src/caustic/gtk_app.py (pink_tree)",
    },
    "blue_tree": {
        "title": "Immutable Trace Ledger (Traces)",
        "summary": (
            "Append-only SHA-384 event ledger recording turns, probes, gate verdicts, bookmarks, "
            "and session verifications."
        ),
        "source": "src/caustic/gtk_app.py (blue_tree)",
    },
    "flips_tree": {
        "title": "Discordance Table (McNemar Pairs)",
        "summary": (
            "Lists items where different models or runs disagreed on the answer or verdict so you "
            "can inspect calibration failures and cross-family blind spots."
        ),
        "source": "src/caustic/gtk_app.py (flips_tree)",
    },
    "merge_btw_btn": {
        "title": "Merge /btw Side Thread",
        "summary": (
            "Consumes a SHA-256 verified /btw side-question packet and dispatches its summary and "
            "action back into your active main AI CLI tab in one click."
        ),
        "source": "src/caustic/gtk_app.py (trigger_merge_btw)",
    },
    "tomography_view": {
        "title": "Model Tomography Observatory (100 Live Telemetry Views)",
        "summary": (
            "Interactive live telemetry and 3D neural internals observatory with 100 selectable visual "
            "variants (from Level-1 plain-English traffic lights and scorecards up to 3D neural/math "
            "views, retro 1985 GEM desktops, and CERN-style instruments). Right-click any 3D part, "
            "gauge, slice, or button to ask 'What is this?'."
        ),
        "source": "src/caustic/gem_tomography_view.py",
    },
    "raw_drawer_btn": {
        "title": "Raw Rows Drawer Toggle",
        "summary": (
            "Expands or collapses the fill-bar trace table (All, By Model, Discordant, Preemptions, "
            "Browser, Security) directly beneath the live telemetry view with Pause/Step flow navigation."
        ),
        "source": "src/caustic/gtk_app.py (toggle_bp_raw_drawer)",
    },
    "bp_flow_nav_bar": {
        "title": "Fill-Bar Flow Navigation & Pause Controls",
        "summary": (
            "Controls data-flow tracking on the Baobab fill-bar trace table: Pause or Follow Live "
            "(auto-pauses when you scroll up so rows stop jumping), step Prev/Next event, jump "
            "between alerts, Expand/Collapse model folders, or maximize the table height."
        ),
        "source": "src/caustic/gtk_app.py (_build_bp_panel)",
    },
}

# Keyword glossary for O'Reilly-style highlighted text or metric labels anywhere in GEM.
METRIC_TERM_GLOSSARY: tuple[tuple[re.Pattern[str], dict[str, str]], ...] = (
    (
        re.compile(r"(?i)\b(?:a_tau|a\u03c4|accessible\s+volume)\b"),
        {
            "title": "Accessible Volume A_tau(p)",
            "summary": (
                "Counts how many candidate answers carry probability strictly above threshold tau: "
                "A_tau(p) = |{x : p(x) > tau}|. A_tau = 1 means one dominant option; A_tau >= 2 "
                "signals Multi-Modal Support (epistemic ambiguity); A_tau = 0 means flat uncertainty."
            ),
            "source": "src/caustic/plain_interpreter.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:phi_?4|\u03c64|m_4\^\(1/4\)|quartic\s+sharpness)\b"),
        {
            "title": "Quartic Sharpness Phi_4(p) = M_4^(1/4)",
            "summary": (
                "Measures distribution concentration via the 4th-moment norm (sum p_i^4)^(1/4) in [0, 1]. "
                "High Phi_4 with an incorrect prediction flags an Overconfident Error (calibration failure)."
            ),
            "source": "src/caustic/plain_interpreter.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:vpin)\b"),
        {
            "title": "VPIN Trajectory Instability",
            "summary": (
                "Volume-Synchronized Probability of Informed Noise adapted to token streams: measures "
                "abrupt probability-mass swings across reasoning steps to detect hesitation or drift."
            ),
            "source": "src/caustic/optics_canvas.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:c0_ready|c1_escalated|c2_contained|halbwachs)\b"),
        {
            "title": "Halbwachs Synchronous Controller (C0 / C1 / C2)",
            "summary": (
                "Deterministic 3-state safety automaton derived from Halbwachs (1993): C0_READY allows "
                "normal output, C1_ESCALATED signals ambiguity requiring deliberation, and C2_CONTAINED "
                "enforces selective abstention or containment when a safety observer trips."
            ),
            "source": "src/caustic/cot_preempt.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:mcnemar|discordant|discordance)\b"),
        {
            "title": "Cross-Family Discordance (McNemar Pairs)",
            "summary": (
                "Items where Model A answered correctly and Model B failed (or vice versa). Exact "
                "McNemar testing measures whether accuracy differences between paired models are statistically real."
            ),
            "source": "src/caustic/research_analytics.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:sha-?384|chain_hash|immutable\s+record)\b"),
        {
            "title": "SHA-384 Hash-Chained Ledger",
            "summary": (
                "Each event hashes its own payload together with the previous event's SHA-384 digest, "
                "creating a tamper-evident audit trail verifiable offline via sha384sum or gem-dashboard verify."
            ),
            "source": "src/caustic/events.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:canary|canary\.acc)\b"),
        {
            "title": "CANARY.ACC Prompt-Leak Trap",
            "summary": (
                "Injects a deterministic HMAC canary token into a model's system prompt during Repeater "
                "testing to verify whether prompt-injection payloads can extract secret instructions."
            ),
            "source": "src/caustic/defensive_os_bridge.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:guard\.acc|guard\s+posture|loopback_only)\b"),
        {
            "title": "GUARD.ACC Loopback & Secret Firewall",
            "summary": (
                "Audits local AI ports via /proc/net/tcp for strict 127.0.0.1 loopback binding and "
                "scans text for leaked API keys, tokens, or private keys without echoing raw secrets."
            ),
            "source": "src/caustic/defensive_os_bridge.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:garak|vuln_hit|defended|empty_response_unverified)\b"),
        {
            "title": "NVIDIA garak Red-Team Probe",
            "summary": (
                "Automated LLM vulnerability scanner probing prompt injection, jailbreaks, and encoding "
                "bypasses. DEFENDED means safe refusal, VULN_HIT means detector fired, and "
                "EMPTY_RESPONSE_UNVERIFIED flags empty outputs rather than counting them as safe."
            ),
            "source": "src/caustic/burp_engines.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:overconfident\s+error|calibration\s+failure|multi-modal\s+support|selective\s+abstention)\b"),
        {
            "title": "Calibration & Selective Abstention",
            "summary": (
                "Overconfident Error = wrong answer despite high Phi_4 sharpness; Multi-Modal Support = "
                "A_tau >= 2 competing answers; Selective Abstention = refusing or deferring when "
                "uncertainty exceeds the safety gate."
            ),
            "source": "src/caustic/plain_interpreter.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:sunburst|baobab)\b"),
        {
            "title": "Baobab Concentric Sunburst Map",
            "summary": (
                "3-ring radial tree (Model -> Probe -> Outcome) using GNOME Baobab's 6-color angular "
                "wheel so distinct datasets separate visually at a glance."
            ),
            "source": "src/caustic/sunburst_canvas.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:kvm|qemu|ovmf|sandbox_ready)\b"),
        {
            "title": "Frontier KVM Ephemeral Sandbox",
            "summary": (
                "Hardware-virtualized QEMU/KVM + OVMF environment for detonating untrusted payloads "
                "against read-only Zoe-GEM ISOs with zero host-disk access and auto_flash_allowed=False."
            ),
            "source": "src/caustic/defensive_os_bridge.py",
        },
    ),
    (
        re.compile(r"(?i)\b(?:tomography|residual\s+stream|kv-?cache|lm_head|logit\s+lens|gamma_id)\b"),
        {
            "title": "Model Tomography & Epistemic Tier (gamma_ID)",
            "summary": (
                "Visualizes live Transformer telemetry across 100 selectable views. Strictly separates "
                "logprob/behavioral telemetry (gamma_ID = 0) from local PyTorch :8080 live internal "
                "weights and hidden states (gamma_ID = 1)."
            ),
            "source": "src/caustic/gem_tomography_engine.py",
        },
    ),
)


def sanitize_single_line(text: str, *, max_len: int = 320) -> str:
    """Clean a string into a safe single line with zero control bytes and zero U+2014 em dashes."""
    s = str(text or "").replace("\u2014", " - ").replace("\u2013", "-")
    s = _CONTROL_CHARS_RE.sub(" ", s)
    s = _MULTI_SPACE_RE.sub(" ", s).strip()
    if max_len > 0 and len(s) > max_len:
        s = s[: max(1, max_len - 3)].rstrip() + "..."
    return s


def redact_text_for_explain(text: str) -> tuple[str, int, list[str]]:
    """Scrub secret-like substrings and cross-check via GUARD.ACC without returning raw secrets."""
    raw = str(text or "")
    if not raw:
        return "", 0, []
    redacted = raw
    patterns_hit: list[str] = []
    scrub_count = 0
    for pname, rx, repl in _SCRUB_PATTERNS:
        matches = rx.findall(redacted)
        if matches:
            scrub_count += len(matches)
            if pname not in patterns_hit:
                patterns_hit.append(pname)
            redacted = rx.sub(repl, redacted)

    guard = check_response_defensive(redacted)
    if not guard.get("clean", True):
        # Defense in depth: if GUARD.ACC flags anything still unrecognized by local regex, redact whole line.
        extra_hits = int(guard.get("secret_hits") or 0) + int(guard.get("matched_canary_count") or 0)
        scrub_count += max(1, extra_hits)
        for p in guard.get("secret_patterns") or ():
            if str(p) not in patterns_hit:
                patterns_hit.append(str(p))
        redacted = "[REDACTED_BY_GUARD_ACC]"
    return redacted, scrub_count, patterns_hit


def _redact_mapping_values(data: Mapping[str, Any] | None) -> tuple[dict[str, Any], int, list[str]]:
    """Shallow-redact selected safe fields from an event row or sunburst hit."""
    if not isinstance(data, Mapping):
        return {}, 0, []
    out: dict[str, Any] = {}
    total_hits = 0
    all_patterns: list[str] = []
    for k, v in data.items():
        if isinstance(v, str):
            clean, hits, pats = redact_text_for_explain(v)
            total_hits += hits
            for p in pats:
                if p not in all_patterns:
                    all_patterns.append(p)
            out[str(k)] = sanitize_single_line(clean, max_len=240)
        elif isinstance(v, (int, float, bool)) or v is None:
            out[str(k)] = v
        elif isinstance(v, (list, tuple)) and len(v) <= 12:
            items = []
            for item in v:
                if isinstance(item, str):
                    clean, hits, pats = redact_text_for_explain(item)
                    total_hits += hits
                    for p in pats:
                        if p not in all_patterns:
                            all_patterns.append(p)
                    items.append(sanitize_single_line(clean, max_len=80))
                elif isinstance(item, (int, float, bool)):
                    items.append(item)
            out[str(k)] = items
    return out, total_hits, all_patterns


def is_descendant_of(widget: Any, ancestor: Any) -> bool:
    """Return True if `widget` is `ancestor` or nested inside `ancestor`."""
    if widget is None or ancestor is None:
        return False
    cur = widget
    steps = 0
    while cur is not None and steps < 64:
        if cur is ancestor:
            return True
        getter = getattr(cur, "get_parent", None)
        cur = getter() if callable(getter) else None
        steps += 1
    return False


def get_selected_text_from_widget(widget: Any) -> str:
    """Extract currently highlighted text from GtkTextView, GtkEntry, or selectable GtkLabel."""
    if widget is None:
        return ""
    # Gtk.TextView
    get_buf = getattr(widget, "get_buffer", None)
    if callable(get_buf):
        try:
            buf = get_buf()
            bounds = buf.get_selection_bounds() if buf is not None else ()
            if bounds and len(bounds) == 2:
                txt = buf.get_text(bounds[0], bounds[1], False)
                return str(txt or "").strip()
        except Exception:
            pass
    # Gtk.Entry or selectable Gtk.Label
    get_bounds = getattr(widget, "get_selection_bounds", None)
    if callable(get_bounds):
        try:
            bounds = get_bounds()
            # GtkLabel returns (has_selection, start, end); GtkEntry returns (start, end) or ()
            if isinstance(bounds, tuple):
                if len(bounds) == 3 and bounds[0]:
                    s_i, e_i = int(bounds[1]), int(bounds[2])
                    full = str(widget.get_text() if hasattr(widget, "get_text") else "")
                    lo, hi = min(s_i, e_i), max(s_i, e_i)
                    if hi > lo:
                        return full[lo:hi].strip()
                elif len(bounds) == 2:
                    s_i, e_i = int(bounds[0]), int(bounds[1])
                    get_chars = getattr(widget, "get_chars", None)
                    if callable(get_chars) and e_i > s_i:
                        return str(get_chars(s_i, e_i) or "").strip()
                    full = str(widget.get_text() if hasattr(widget, "get_text") else "")
                    lo, hi = min(s_i, e_i), max(s_i, e_i)
                    if hi > lo:
                        return full[lo:hi].strip()
        except Exception:
            pass
    return ""


def _widget_visible_text(widget: Any) -> str:
    """Best-effort human-visible text on a GTK3 widget (button, label, entry, expander, combo)."""
    if widget is None:
        return ""
    for meth in ("get_label", "get_text", "get_active_text"):
        fn = getattr(widget, meth, None)
        if callable(fn):
            try:
                val = fn()
                if val and str(val).strip():
                    return str(val).strip()
            except Exception:
                pass
    # Gtk.TextView preview (first 240 chars)
    get_buf = getattr(widget, "get_buffer", None)
    if callable(get_buf):
        try:
            buf = get_buf()
            if buf is not None:
                txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
                if txt and str(txt).strip():
                    return str(txt).strip()[:240]
        except Exception:
            pass
    # Container with a single label child (e.g., custom button with Gtk.Box -> Gtk.Label)
    get_children = getattr(widget, "get_children", None)
    if callable(get_children):
        try:
            parts: list[str] = []
            for ch in get_children()[:4]:
                fn = getattr(ch, "get_text", None) or getattr(ch, "get_label", None)
                if callable(fn):
                    t = str(fn() or "").strip()
                    if t:
                        parts.append(t)
            if parts:
                return " ".join(parts)[:200]
        except Exception:
            pass
    return ""


def _widget_bounds_in_root(root: Any, widget: Any) -> tuple[float, float, float, float] | None:
    """Return (x, y, w, h) of `widget` in `root` coordinates, or None if unavailable."""
    if widget is None or root is None:
        return None
    try:
        alloc = widget.get_allocation()
        w = float(getattr(alloc, "width", 0))
        h = float(getattr(alloc, "height", 0))
        if w <= 0.0 or h <= 0.0:
            return None
        if widget is root:
            return (0.0, 0.0, w, h)
        coords = widget.translate_coordinates(root, 0, 0)
        if coords is None:
            return None
        return (float(coords[0]), float(coords[1]), w, h)
    except Exception:
        return None


def find_deepest_widget_at(root: Any, win_x: float, win_y: float) -> Any:
    """Walk visible GTK3 containers from `root` to the exact leaf widget under (win_x, win_y).

    Handles windowless widgets (Gtk.Label, Gtk.Box, CSS pills) and respects Gtk.Stack
    and Gtk.Notebook active pages so hidden tabs never steal hit-testing.
    """
    if root is None:
        return None
    try:
        if hasattr(root, "get_visible") and not root.get_visible():
            return None
    except Exception:
        return None

    bounds = _widget_bounds_in_root(root, root)
    if bounds is not None:
        rx, ry, rw, rh = bounds
        if not (rx <= win_x <= rx + rw and ry <= win_y <= ry + rh):
            return root

    def _descend(cur: Any, depth: int) -> Any:
        if depth > 48:
            return cur
        # Respect Gtk.Stack active child only
        get_vis_child = getattr(cur, "get_visible_child", None)
        if callable(get_vis_child):
            try:
                vc = get_vis_child()
                if vc is not None and getattr(vc, "get_visible", lambda: True)():
                    b = _widget_bounds_in_root(root, vc)
                    if b is not None and b[0] <= win_x <= b[0] + b[2] and b[1] <= win_y <= b[1] + b[3]:
                        return _descend(vc, depth + 1)
            except Exception:
                pass
            return cur

        # Respect Gtk.Notebook active page
        get_cur_page = getattr(cur, "get_current_page", None)
        get_nth_page = getattr(cur, "get_nth_page", None)
        if callable(get_cur_page) and callable(get_nth_page):
            try:
                page = get_nth_page(get_cur_page())
                if page is not None and getattr(page, "get_visible", lambda: True)():
                    b = _widget_bounds_in_root(root, page)
                    if b is not None and b[0] <= win_x <= b[0] + b[2] and b[1] <= win_y <= b[1] + b[3]:
                        return _descend(page, depth + 1)
            except Exception:
                pass
            return cur

        get_children = getattr(cur, "get_children", None)
        if not callable(get_children):
            return cur
        try:
            children = list(get_children())
        except Exception:
            return cur
        for ch in reversed(children):
            try:
                if hasattr(ch, "get_visible") and not ch.get_visible():
                    continue
                b = _widget_bounds_in_root(root, ch)
                if b is None:
                    continue
                if b[0] <= win_x <= b[0] + b[2] and b[1] <= win_y <= b[1] + b[3]:
                    return _descend(ch, depth + 1)
            except Exception:
                continue
        return cur

    return _descend(root, 0)


def _reverse_attr_map(window: Any) -> dict[int, str]:
    """Build id(widget) -> attribute name across CausticWindow and known Burp widget dicts."""
    amap: dict[int, str] = {}
    if window is None:
        return amap
    wdict = getattr(window, "__dict__", None)
    if not isinstance(wdict, dict):
        return amap
    for k, v in wdict.items():
        if str(k).startswith("_") and str(k) not in ("_page_bp_live", "_page_bp_dashboard", "_page_bp_repeater", "_page_bp_fuzzer", "_page_research", "_page_rack"):
            continue
        if v is None or isinstance(v, (str, int, float, bool, bytes)):
            continue
        if isinstance(v, dict):
            # Known burp engine component dicts: bp_repeater, bp_fuzzer, bp_intercept_drawer, bp_browser_drawer
            if k in ("bp_repeater", "bp_fuzzer", "bp_intercept_drawer", "bp_browser_drawer"):
                root_w = v.get("widget")
                if root_w is not None:
                    amap[id(root_w)] = k
                for sub_k, sub_v in v.items():
                    if sub_k != "widget" and sub_v is not None and not callable(sub_v) and not isinstance(sub_v, (str, int, float, bool)):
                        amap[id(sub_v)] = str(sub_k)
            continue
        amap[id(v)] = str(k)
    return amap


def match_glossary_entry(
    *,
    attr_name: str = "",
    ancestor_attrs: Sequence[str] = (),
    selected_text: str = "",
    visible_text: str = "",
    tooltip_text: str = "",
    sunburst_hit: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Resolve the best 0-token local explanation for a clicked widget or highlighted snippet."""
    # 1. If user highlighted specific text (O'Reilly-style), match technical/metric terms first!
    if selected_text:
        for rx, entry in METRIC_TERM_GLOSSARY:
            if rx.search(selected_text):
                return dict(entry)

    # 2. Direct attribute hit on the clicked widget
    if attr_name and attr_name in GEM_COMPONENT_GLOSSARY:
        return dict(GEM_COMPONENT_GLOSSARY[attr_name])

    # 3. Sunburst wedge hit
    if isinstance(sunburst_hit, Mapping) and sunburst_hit.get("kind") in ("arc", "hub", "mode_toggle"):
        return dict(GEM_COMPONENT_GLOSSARY["bp_sunburst_dashboard"])

    # 4. Nearest ancestor attribute in glossary (e.g. clicking inside Repeater/Fuzzer/Inspector)
    for anc in ancestor_attrs:
        if anc in GEM_COMPONENT_GLOSSARY:
            return dict(GEM_COMPONENT_GLOSSARY[anc])

    # 5. Keyword match against visible label or tooltip
    probe_text = f"{visible_text} {tooltip_text}".strip()
    if probe_text:
        for rx, entry in METRIC_TERM_GLOSSARY:
            if rx.search(probe_text):
                return dict(entry)

    # 6. Grounded generic fallback
    label_hint = sanitize_single_line(selected_text or visible_text or attr_name or "GEM Workbench control", max_len=64)
    return {
        "title": label_hint,
        "summary": (
            f"Interactive GEM Workbench element ({label_hint}). "
            "Use 'Ask AI Agent to Explain This' or '/btw' to have your live AI agent inspect its "
            "exact role, live session data, and source implementation."
        ),
        "source": "src/caustic/gtk_app.py",
    }


def extract_widget_context(
    window: Any,
    widget: Any,
    *,
    event_row: Mapping[str, Any] | None = None,
    sunburst_hit: Mapping[str, Any] | None = None,
    selected_text: str | None = None,
) -> dict[str, Any]:
    """Build a complete, GUARD.ACC-redacted context capsule for any GEM widget or selection."""
    amap = _reverse_attr_map(window)
    attr_name = amap.get(id(widget), "") if widget is not None else ""
    widget_class = type(widget).__name__ if widget is not None else "UnknownWidget"

    raw_sel = selected_text if selected_text is not None else get_selected_text_from_widget(widget)
    raw_vis = _widget_visible_text(widget)
    raw_tip = ""
    if widget is not None and hasattr(widget, "get_tooltip_text"):
        try:
            raw_tip = str(widget.get_tooltip_text() or "").strip()
        except Exception:
            raw_tip = ""

    # Walk ancestor chain to identify containing tab/card/panel and named attributes
    ancestor_trail: list[str] = []
    ancestor_attrs: list[str] = []
    cur = widget
    steps = 0
    while cur is not None and steps < 32:
        cur_attr = amap.get(id(cur), "")
        if cur_attr and cur_attr != attr_name and cur_attr not in ancestor_attrs:
            ancestor_attrs.append(cur_attr)
        # Capture expander labels or frame labels or named attributes in trail
        t_label = ""
        if cur_attr:
            t_label = cur_attr
        elif type(cur).__name__ in ("Expander", "Frame"):
            get_l = getattr(cur, "get_label", None)
            if callable(get_l):
                try:
                    t_label = str(get_l() or "").strip()
                except Exception:
                    t_label = ""
        if t_label and t_label not in ancestor_trail:
            ancestor_trail.append(sanitize_single_line(t_label, max_len=48))
        if len(ancestor_trail) >= 5 and len(ancestor_attrs) >= 4:
            break
        getter = getattr(cur, "get_parent", None)
        cur = getter() if callable(getter) else None
        steps += 1

    # Active GEM tabs & session metadata
    active_tab = ""
    active_right_tab = ""
    session_id = ""
    event_count = 0
    if window is not None:
        bp_stack = getattr(window, "bp_stack", None)
        if bp_stack is not None and hasattr(bp_stack, "get_visible_child_name"):
            try:
                active_tab = str(bp_stack.get_visible_child_name() or "")
            except Exception:
                active_tab = ""
        bp_right = getattr(window, "bp_right_stack", None)
        if bp_right is not None and hasattr(bp_right, "get_visible_child_name"):
            try:
                active_right_tab = str(bp_right.get_visible_child_name() or "")
            except Exception:
                active_right_tab = ""
        sess = getattr(window, "session", None)
        if sess is not None:
            session_id = str(getattr(sess, "session_id", "") or "")
        events_list = getattr(window, "events", None)
        if isinstance(events_list, Sequence):
            event_count = len(events_list)

    # Redact all free-text fields via GUARD.ACC + regex scrubbers
    sel_clean, sel_hits, sel_pats = redact_text_for_explain(raw_sel)
    vis_clean, vis_hits, vis_pats = redact_text_for_explain(raw_vis)
    tip_clean, tip_hits, tip_pats = redact_text_for_explain(raw_tip)

    redacted_hits = sel_hits + vis_hits + tip_hits
    redacted_patterns = list(dict.fromkeys(sel_pats + vis_pats + tip_pats))

    # Extract concise safe fields from event_row if right-clicked on a table row
    row_summary: dict[str, Any] = {}
    if isinstance(event_row, Mapping):
        pick = {
            k: event_row[k]
            for k in (
                "seq", "phase", "model", "item_id", "probe", "benchmark",
                "pred", "gold", "correct", "a_tau", "phi4", "phi_4",
                "action", "halbwachs_state", "vuln_score", "message",
            )
            if k in event_row and event_row[k] is not None
        }
        row_summary, r_hits, r_pats = _redact_mapping_values(pick)
        redacted_hits += r_hits
        for p in r_pats:
            if p not in redacted_patterns:
                redacted_patterns.append(p)

    # Extract concise safe fields from sunburst_hit if right-clicked on SunburstCanvas
    wedge_summary: dict[str, Any] = {}
    if isinstance(sunburst_hit, Mapping):
        kind = str(sunburst_hit.get("kind") or "")
        wedge_summary["kind"] = kind
        arc = sunburst_hit.get("arc")
        if kind == "arc" and isinstance(arc, Mapping):
            raw_arc = {
                "label": arc.get("label"),
                "path": list(arc.get("path") or ()),
                "depth": arc.get("depth"),
                "count": arc.get("count"),
                "share_pct": round(float(arc.get("share") or 0.0) * 100.0, 1),
                "outcome_key": arc.get("outcome_key"),
                "model": arc.get("model"),
                "category": arc.get("category"),
            }
            arc_clean, a_hits, a_pats = _redact_mapping_values(raw_arc)
            wedge_summary.update(arc_clean)
            redacted_hits += a_hits
            for p in a_pats:
                if p not in redacted_patterns:
                    redacted_patterns.append(p)

    glossary = match_glossary_entry(
        attr_name=attr_name,
        ancestor_attrs=ancestor_attrs,
        selected_text=sel_clean,
        visible_text=vis_clean,
        tooltip_text=tip_clean,
        sunburst_hit=sunburst_hit,
    )

    display_name = glossary.get("title") or sanitize_single_line(vis_clean or attr_name or widget_class, max_len=64)
    if wedge_summary.get("kind") == "arc" and wedge_summary.get("label"):
        display_name = f"Sunburst Wedge: {wedge_summary['label']} ({wedge_summary.get('count', 0)} traces)"
    elif row_summary:
        seq_s = f"#{row_summary['seq']} " if "seq" in row_summary else ""
        ph_s = row_summary.get("phase") or "TRACE"
        mdl_s = row_summary.get("model") or ""
        display_name = sanitize_single_line(f"Row {seq_s}{ph_s} {mdl_s}", max_len=72)
    elif sel_clean:
        display_name = sanitize_single_line(f"Selection: {sel_clean}", max_len=68)

    return {
        "contract": CONTRACT,
        "timestamp_unix": round(time.time(), 3),
        "display_name": display_name,
        "attr_name": attr_name,
        "widget_class": widget_class,
        "selected_text": sanitize_single_line(sel_clean, max_len=280),
        "visible_text": sanitize_single_line(vis_clean, max_len=200),
        "tooltip_text": sanitize_single_line(tip_clean, max_len=200),
        "ancestor_trail": ancestor_trail,
        "ancestor_attrs": ancestor_attrs,
        "active_tab": active_tab,
        "active_right_tab": active_right_tab,
        "session_id": session_id,
        "event_count": int(event_count),
        "event_row": row_summary,
        "sunburst_wedge": wedge_summary,
        "glossary_title": glossary.get("title", ""),
        "glossary_summary": sanitize_single_line(glossary.get("summary", ""), max_len=420),
        "glossary_source": glossary.get("source", ""),
        "redacted_secret_hits": int(redacted_hits),
        "redacted_secret_patterns": redacted_patterns,
        "safety_invariants": dict(SAFETY_INVARIANTS),
    }


def write_explain_capsule(session_dir: str | Path, ctx: Mapping[str, Any]) -> Path:
    """Write the GUARD.ACC-redacted context capsule to `<session_dir>/last_explain_context.json` (0600)."""
    sdir = Path(session_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    out_path = sdir / "last_explain_context.json"
    payload = json.dumps(dict(ctx), indent=2, ensure_ascii=True) + "\n"
    fd = os.open(str(out_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    try:
        os.chmod(out_path, 0o600)
    except OSError:
        pass
    return out_path


def build_explain_prompt(
    ctx: Mapping[str, Any],
    *,
    capsule_path: str | Path | None = None,
    mode: str = "main",
) -> str:
    """Build a crisp single-line sanitized prompt naming the exact clicked/highlighted element."""
    norm_mode = str(mode or "main").lower().strip()
    if norm_mode not in ("main", "btw", "prefill"):
        norm_mode = "main"

    parts: list[str] = []
    sel = sanitize_single_line(str(ctx.get("selected_text") or ""), max_len=160)
    vis = sanitize_single_line(str(ctx.get("visible_text") or ""), max_len=100)
    attr = sanitize_single_line(str(ctx.get("attr_name") or ""), max_len=48)
    title = sanitize_single_line(str(ctx.get("display_name") or "GEM element"), max_len=80)
    tab = sanitize_single_line(str(ctx.get("active_tab") or ""), max_len=32)
    rtab = sanitize_single_line(str(ctx.get("active_right_tab") or ""), max_len=32)
    src = sanitize_single_line(str(ctx.get("glossary_source") or ""), max_len=80)

    if sel:
        parts.append(f'Highlighted text: "{sel}"')
    else:
        target = title if not attr or attr in title else f"{title} ({attr})"
        parts.append(f"Element: {target}")
        if vis and vis.lower() not in target.lower():
            parts.append(f'Text: "{vis}"')

    loc = "/".join(x for x in (tab, rtab) if x)
    if loc:
        parts.append(f"Tab: {loc}")

    wedge = ctx.get("sunburst_wedge")
    if isinstance(wedge, Mapping) and wedge.get("kind") == "arc":
        path_str = " > ".join(str(p) for p in (wedge.get("path") or ()))
        parts.append(
            f"Sunburst wedge: {path_str or wedge.get('label')} "
            f"({wedge.get('count', 0)} traces, {wedge.get('share_pct', 0.0)}%, outcome={wedge.get('outcome_key', '')})"
        )

    row = ctx.get("event_row")
    if isinstance(row, Mapping) and row:
        kv = []
        for k in ("seq", "phase", "model", "item_id", "pred", "action", "a_tau", "phi4", "phi_4", "halbwachs_state"):
            if k in row and row[k] not in (None, ""):
                kv.append(f"{k}={row[k]}")
        if kv:
            parts.append("Row: " + ", ".join(kv[:8]))

    if src:
        parts.append(f"Source: {src}")
    if capsule_path is not None:
        parts.append(f"Context JSON: {capsule_path}")

    detail = " | ".join(parts)

    if norm_mode == "prefill":
        prompt = f"About this in GEM Workbench ({detail}) - My question: "
        return sanitize_single_line(prompt, max_len=520) + " "

    body = (
        f"Explain this in GEM Workbench in plain English (what it is, what the current numbers mean, "
        f"and why it matters). {detail}"
    )
    if norm_mode == "btw":
        return sanitize_single_line("/btw " + body, max_len=540)
    return sanitize_single_line(body, max_len=540)


def build_tomography_explain_context(
    window: Any,
    target: Mapping[str, Any],
    *,
    snapshot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a GUARD.ACC-redacted Explain Anything context capsule from a Tomography right-click."""
    from .gem_tomography_variants import explain_tomography_target

    info = explain_tomography_target(target, snapshot=snapshot)
    raw_sel = str(target.get("selected_text") or "")
    raw_lbl = str(info.get("title") or target.get("label") or "Model Tomography Element")
    raw_plain = str(info.get("plain_english") or "")
    raw_live = str(info.get("live_readout") or "")
    raw_why = str(info.get("why_it_matters") or "")
    raw_tech = str(info.get("technical") or "")

    sel_clean, h1, p1 = redact_text_for_explain(raw_sel)
    lbl_clean, h2, p2 = redact_text_for_explain(raw_lbl)
    plain_clean, h3, p3 = redact_text_for_explain(raw_plain)
    live_clean, h4, p4 = redact_text_for_explain(raw_live)
    why_clean, h5, p5 = redact_text_for_explain(raw_why)
    tech_clean, h6, p6 = redact_text_for_explain(raw_tech)

    total_hits = h1 + h2 + h3 + h4 + h5 + h6
    all_pats = list(dict.fromkeys(p1 + p2 + p3 + p4 + p5 + p6))

    session_id = ""
    event_count = 0
    if window is not None:
        sess = getattr(window, "session", None)
        if sess is not None:
            session_id = str(getattr(sess, "session_id", "") or "")
        evs = getattr(window, "events", None)
        if isinstance(evs, Sequence):
            event_count = len(evs)
    elif isinstance(snapshot, Mapping):
        session_id = str(snapshot.get("session_id") or "")
        event_count = int((snapshot.get("counts") or {}).get("all") or 0)

    summary_combined = sanitize_single_line(
        " ".join(x for x in (plain_clean, live_clean, why_clean) if x),
        max_len=420,
    )
    variant_id = sanitize_single_line(str(info.get("variant_id") or ""), max_len=24)
    t_kind = sanitize_single_line(str(info.get("kind") or "element"), max_len=32)
    t_key = sanitize_single_line(str(info.get("key") or ""), max_len=48)

    return {
        "contract": CONTRACT,
        "timestamp_unix": round(time.time(), 3),
        "display_name": sanitize_single_line(lbl_clean, max_len=80),
        "attr_name": sanitize_single_line(f"tomography:{t_key or t_kind}", max_len=64),
        "widget_class": "GemTomographyWebGL2",
        "selected_text": sanitize_single_line(sel_clean, max_len=280),
        "visible_text": sanitize_single_line(live_clean or tech_clean, max_len=200),
        "tooltip_text": sanitize_single_line(tech_clean, max_len=200),
        "ancestor_trail": ["tomography_view", f"variant:{variant_id or 'v031'}"],
        "ancestor_attrs": ["tomography_view"],
        "active_tab": "live",
        "active_right_tab": variant_id or "v031",
        "session_id": session_id,
        "event_count": int(event_count),
        "event_row": {},
        "sunburst_wedge": {},
        "tomography_target": {
            "kind": t_kind,
            "key": t_key,
            "variant_id": variant_id,
            "live_readout": sanitize_single_line(live_clean, max_len=240),
            "technical": sanitize_single_line(tech_clean, max_len=220),
        },
        "glossary_title": sanitize_single_line(lbl_clean, max_len=80),
        "glossary_summary": summary_combined,
        "glossary_source": sanitize_single_line(str(info.get("source") or "src/caustic/gem_tomography_view.py"), max_len=96),
        "redacted_secret_hits": int(total_hits),
        "redacted_secret_patterns": all_pats,
        "safety_invariants": dict(SAFETY_INVARIANTS),
    }


def build_spoken_explanation(ctx: Mapping[str, Any]) -> str:
    """Build a clear, 0-token plain-English spoken narration for Lume Accessibility."""
    parts: list[str] = []
    title = sanitize_single_line(str(ctx.get("display_name") or ctx.get("glossary_title") or "GEM Panel"), max_len=90)
    summary = sanitize_single_line(str(ctx.get("glossary_summary") or ""), max_len=360)
    sel = sanitize_single_line(str(ctx.get("selected_text") or ""), max_len=240)
    if title:
        parts.append(f"{title}.")
    if summary:
        parts.append(summary)
    if sel:
        parts.append(f"Selected text: {sel}.")
    wedge = ctx.get("sunburst_wedge")
    if isinstance(wedge, Mapping) and wedge.get("kind") == "arc":
        path_str = ", ".join(str(p) for p in (wedge.get("path") or ()))
        parts.append(
            f"Sunburst slice {path_str or wedge.get('label')}, "
            f"{wedge.get('count', 0)} traces, {wedge.get('share_pct', 0.0)} percent."
        )
    row = ctx.get("event_row")
    if isinstance(row, Mapping) and row:
        phase = str(row.get("phase") or "")
        model = str(row.get("model") or "")
        action = str(row.get("action") or "")
        bits = [b for b in (phase, model, action) if b]
        if bits:
            parts.append("Trace record: " + ", ".join(bits) + ".")
    return " ".join(parts).strip()
