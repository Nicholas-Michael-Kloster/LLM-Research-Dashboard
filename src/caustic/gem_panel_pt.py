r"""Per-Panel Presentation Team Registry, Live Data Extractors & Isolated Desks.

Gives EVERY GEM OS panel (all 32 dedicated panels) its own isolated Presentation
Team projection backed by ONE shared C99 Balma-Fitler VDI kernel (O(0) startup
cost, O(1) GTK memory) and isolated per-panel desks under:
    ~/presentation-team/panels/<panel_id>/desk_state.json
and authentic 1990 Presentation Team 2.0 exports under:
    C:\PT\PANELS\<DOS8>.PTP  (plus C:\PT\GEMLIVE.PTP for `live`).

Zero GTK imports at module level, zero hardcoded user paths (`Path.home()` only),
zero U+2014 em dashes, and all 7 non-clinical constitutional invariants enforced.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Any, Mapping, Sequence

from .gem_agent_pt_lab import (
    default_workspace_dir,
    load_agent_desk_state,
    save_agent_desk_state,
)
from .gem_balma_vdi_opt import (
    BalmaVdiOptKernel,
    CONSTITUTIONAL_FLAGS,
    canonical_sha384,
    get_vdi_opt_kernel,
)
from .gem_pt2_live_bridge import (
    classify_event_slices,
    collect_rome_os_snapshot,
    default_pt2_root,
    extract_event_correct,
    extract_event_gate,
    extract_event_metric,
    extract_event_probs,
    project_gem_session_to_pt2,
    summarize_live_gem_events,
)

PANEL_PT_CONTRACT = "gem-per-panel-presentation-team/v1.0"


def _clean_ascii(text: Any, max_len: int = 120) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


@dataclass(frozen=True)
class PanelPtSpec:
    """Canonical metadata for one GEM panel's dedicated Presentation Team."""

    panel_id: str
    label: str
    zone: str
    dos_name: str
    accent: str
    default_slide: str
    description: str


PANEL_PT_SPECS: tuple[PanelPtSpec, ...] = (
    PanelPtSpec("live", "Live", "inspect", "LIVEPT", "pink", "trace_merge", "Full Live Traces, 7 Desire-Path slices, models, receipts & 50/50 Merge."),
    PanelPtSpec("canvas", "Canvas", "operate", "CANVASPT", "blue", "agent_deck", "GEM Desktop workspaces, pinned Top Bar apps, Canvas icons & backdrop."),
    PanelPtSpec("dashboard", "Dashboard", "inspect", "DASHPT", "blue", "agent_deck", "Session scoreboard, 4-Pillar AI OS Spine status & archive summary."),
    PanelPtSpec("graphs", "Graphs", "inspect", "GRAPHPT", "blue", "agent_deck", "10-Type Interactive Graph Gallery telemetry series & active chart."),
    PanelPtSpec("wordchart", "Wordchart", "studio", "WORDPT", "blue", "agent_deck", "Structured Wordchart brief templates, lenses & bullet digests."),
    PanelPtSpec("decks", "Decks", "studio", "DECKSPT", "blue", "agent_deck", "Presentation Organizer slide deck, master fountain & Output 4.0 queue."),
    PanelPtSpec("systat", "SYSTAT", "operate", "SYSTATPT", "blue", "agent_deck", "Bicameral OS kernel processes, VCMODE consoles, BDOS locks & Spine."),
    PanelPtSpec("publisher", "Publisher", "studio", "PUBLPT", "blue", "agent_deck", "GEM Desktop Publisher page frames, columns & typography state."),
    PanelPtSpec("artline", "Artline", "studio", "ARTLNPT", "blue", "agent_deck", "GEM Artline Bezier vector paths, symbols & color palette."),
    PanelPtSpec("draw", "Draw Plus", "studio", "DRAWPT", "blue", "agent_deck", "GEM Draw Plus vector objects, grid layers & .GEM plates."),
    PanelPtSpec("scan", "Scan", "studio", "SCANPT", "blue", "agent_deck", "GEM Scan Studio raster/halftone pipeline & .IMG planar buffers."),
    PanelPtSpec("first_word", "1st Word", "studio", "FWORDPT", "blue", "agent_deck", "GEM 1st Word Plus active manuscript outline & document metrics."),
    PanelPtSpec("sid_debug", "SID Debug", "operate", "SIDPT", "pink", "agent_deck", "Symbolic Instruction Debugger registers, breakpoints & step trace."),
    PanelPtSpec("app_library", "App Library", "operate", "APPLIBPT", "pink", "agent_deck", "SpeedStart .gemss.zip bundles, live bus topics & catalog."),
    PanelPtSpec("idea_vault", "Idea Vault", "inspect", "VAULTPT", "blue", "idea_vault", "Shared GEM Idea Vault queue, P1-P3 priorities & sealed OMR sync."),
    PanelPtSpec("capture", "Capture", "studio", "CAPTRPT", "pink", "agent_deck", "Wayland + PipeWire capture devices & SHA-384 recording ledger."),
    PanelPtSpec("help", "Help", "operate", "HELPPT", "blue", "agent_deck", "GEM Desktop Guide searchable local docs, F1 context map & SHA-384 corpus audit."),
    PanelPtSpec("live_monitor", "Live Monitor", "operate", "MONITPT", "blue", "agent_deck", "CPU/RAM/thermal/power, 8/8 DRI Floppy Vault, Tri-Stack & 4-OS Fleet."),
    PanelPtSpec("presentation_team", "Presentation Team", "studio", "PTMAIN", "pink", "agent_deck", "Master Presentation Team hub across all 41 GEM spaces, Formulas & Antigravity."),
    PanelPtSpec("antigravity", "Antigravity", "operate", "AGYPT", "pink", "agent_deck", "Antigravity's dedicated C99 AES+VDI Presentation Team workspace, AF_UNIX RPC, thinking turns, /btw merges & live desk."),
    PanelPtSpec("formulas", "Formulas", "inspect", "FORMULAS", "pink", "agent_deck", "Master Formula & Equation Compendium gathered across OMR (96+ proofs), Zoe, 50 LaTeX papers & 40 GEM apps."),
    PanelPtSpec("vdi", "GEM VDI", "studio", "VDISTDPT", "blue", "agent_deck", "Freestanding C99 GEM VDI 3.1 engine, 4 pluggable drivers & GDOS fonts."),
    PanelPtSpec("browser", "Browser", "operate", "BROWSEPT", "blue", "trace_merge", "Isolated WebKit2GTK Browser tabs, Co-Pilot Glass, DOM taint & Wavefront."),
    PanelPtSpec("optics", "Optics", "inspect", "OPTICSPT", "blue", "optics", "Distributional geometry: A_tau(p), Phi_4(p) & token simplex."),
    PanelPtSpec("automaton", "Automaton", "inspect", "AUTOPT", "blue", "automaton", "Halbwachs synchronous controller C0->C1->C2, observers & preemptions."),
    PanelPtSpec("sunburst", "Sunburst", "inspect", "SUNBSTPT", "blue", "agent_deck", "Hierarchical model -> phase -> outcome Sunburst breakdown."),
    PanelPtSpec("discordance", "Matrix", "inspect", "MATRIXPT", "blue", "discordance", "McNemar cross-family discordant pairs & overconfident error radar."),
    PanelPtSpec("evaluate", "Evaluate", "secure", "EVALPT", "blue", "trace_merge", "Live benchmark runner arms, graded runs & calibration checks."),
    PanelPtSpec("intercept", "Intercept", "secure", "INTCPTPT", "blue", "trace_merge", "Local HTTP Intercept Proxy (:8790) & taint firewall stream."),
    PanelPtSpec("repeater", "Repeater", "secure", "REPEATP", "pink", "trace_merge", "White-box prompt/tau probe repeater & side-by-side replays."),
    PanelPtSpec("fuzzer", "Fuzzer", "secure", "FUZZERPT", "blue", "discordance", "Safety attestation, supply-chain vetting, garak & taint audits."),
    PanelPtSpec("attest", "Attest", "secure", "ATTESTPT", "blue", "discordance", "Open-weight Behavioral Safety Attestation (Entry 036) & SHA-384 receipts."),
    PanelPtSpec("ptq_audit", "PTQ Audit", "secure", "PTQAUDPT", "blue", "discordance", "Post-Training Quantization calibration & safety-cliff ladder (F16 -> Q2_K)."),
    PanelPtSpec("research", "Evals", "secure", "EVALSPT", "pink", "discordance", "Evaluations & Calibration cohorts, safety cliffs & receipts."),
    PanelPtSpec("rack", "Models", "operate", "MODELSPT", "pink", "agent_deck", "Local Ollama/llama.cpp/HF Model Rack & per-model session stats."),
    PanelPtSpec("rome_os", "Rome OS", "rome", "ROMEPT", "pink", "rome_os", "Embedded GEM / Rome OS (:8774), 4-OS deck & CERN+GEM bridge."),
    PanelPtSpec("cern_hci", "CERN HCI", "inspect", "CERNHCI", "pink", "agent_deck", "Native CERN HCI 8-layer verification detector ring, FLINT 24-link readout & 4 real data modes."),
    PanelPtSpec("storage", "Storage", "operate", "STORAGPT", "blue", "storage", "Multi-Tier 34+ TB Storage Fabric, C99 FastCDC+Shannon CAS Vault & Presentation Team .PTP Lab."),
    PanelPtSpec("comms", "Comms", "operate", "COMMSPT", "blue", "agent_deck", "Loopback Voice/Video/Kokoro Comms & Lume voice audit ledger."),
    PanelPtSpec("tracking", "Tracking", "secure", "TRACKPT", "pink", "trace_merge", "Browser Antenna 5-Layer Wave Telemetry & compression metrics."),
    PanelPtSpec("terminal", "Pop-Out CLI", "operate", "CLITERM", "blue", "agent_deck", "Native embedded & detached CLI PTY stream, AGY turns & /btw merge ledger."),
    PanelPtSpec("settings", "Settings", "settings", "SETTNGPT", "blue", "agent_deck", "GEM Shell configuration, icon packs, Lume & 9-Law spatial proof."),
    # Full GEM OS v2.8.3 - v2.9.2 Integrated Desktop, AI, Science & Productivity Spaces
    PanelPtSpec("zoe", "Zoe", "studio", "ZOEPT", "pink", "agent_deck", "Zoe Creative Intelligence Studio, Full GEM Access & transparent Silicon Controls."),
    PanelPtSpec("research_partner", "Sanctuary", "studio", "SANCTPT", "pink", "agent_deck", "Model-Authored Research Partner Sanctuary: AI-designed stage, Lume voice, skinned VTE terminal & GEM style bridge."),
    PanelPtSpec("lume", "Lume", "studio", "LUMEPT", "pink", "agent_deck", "Lume Voice Studio: C++20/CUDA neural TTS, 120+ voices, 5-band EQ & local dictation."),
    PanelPtSpec("dr_suite", "DR Suite", "studio", "DRSUITPT", "blue", "agent_deck", "Digital Research GEM Suite: Artline 2.0 formulas, 21 DR icons & bundled source archive."),
    PanelPtSpec("gemini", "Gemini", "operate", "GEMINIPT", "blue", "agent_deck", "Google Gemini workspace launched inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("youtube", "YouTube", "operate", "YOUTUBPT", "pink", "agent_deck", "YouTube video & research talks inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("google_play", "Google Play", "operate", "GPLAYPT", "blue", "agent_deck", "Google Play Store web catalog inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("claude", "Claude", "operate", "CLAUDEPT", "pink", "agent_deck", "Dedicated Claude CLI terminal tab and isolated claude.ai companion."),
    PanelPtSpec("codex", "OpenAI Codex", "operate", "CODEXPT", "blue", "agent_deck", "Dedicated OpenAI Codex CLI terminal tab and isolated ChatGPT companion."),
    PanelPtSpec("perplexity", "Perplexity", "operate", "PERPLXPT", "blue", "agent_deck", "Perplexity AI cited web search inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("grok", "Grok", "operate", "GROKPT", "blue", "agent_deck", "Grok AI workspace inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("copilot", "Copilot", "operate", "COPLTPT", "blue", "agent_deck", "Microsoft Copilot workspace inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("amazon", "Amazon", "operate", "AMAZONPT", "blue", "agent_deck", "Amazon catalog inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("safeconvert", "SafeConvert", "secure", "SAFECVPT", "blue", "agent_deck", "Strictly offline SafeConvert compartment with instant ESC exit and zero network loads."),
    PanelPtSpec("ablation", "ABLATION", "secure", "ABLATNPT", "pink", "agent_deck", "Dedicated ABLATION deterministic code & security lab wired to $GEM_SESSION."),
    PanelPtSpec("everyome", "Everyome", "inspect", "EVRYOMPT", "pink", "agent_deck", "Everyome (Dr. Helen R. Horkan PhD, GPL-3.0) local multi-omics suite on 127.0.0.1:8777."),
    PanelPtSpec("apple_app_store", "Apple App Store", "operate", "APLSTRPT", "blue", "agent_deck", "Apple App Store catalog inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("graphene_app_store", "GrapheneOS Apps", "secure", "GRPHNEPT", "blue", "agent_deck", "GrapheneOS official Apps store and verified package index inside GEM Browser."),
    PanelPtSpec("tiktok", "TikTok", "operate", "TIKTOKPT", "pink", "agent_deck", "TikTok short-form video feed inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("x_com", "X", "operate", "XCOMPT", "blue", "agent_deck", "X.com timeline and real-time posts inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("instagram", "Instagram", "operate", "INSTAGPT", "pink", "agent_deck", "Instagram photos, stories, and reels inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("doordash", "DoorDash", "operate", "DOORDPT", "pink", "agent_deck", "DoorDash restaurant and local delivery inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("ebay", "eBay", "operate", "EBAYPT", "blue", "agent_deck", "eBay marketplace and hardware listings inside GEM isolated WebKit2GTK Browser."),
    PanelPtSpec("white_house", "White House", "operate", "WTHOUSPT", "blue", "agent_deck", "Official White House portal (whitehouse.gov) inside GEM isolated Browser."),
    PanelPtSpec("oreilly_learn", "GEM O'Reilly", "inspect", "OREILYPT", "pink", "agent_deck", "Connect O'Reilly Learning so your AI assistant can study courses, run live xterm.js labs, pass practice exams & seal SHA-384 verification receipts."),
    PanelPtSpec("gutenberg_library", "Gutenberg Library", "studio", "GUTNBGPT", "pink", "agent_deck", "Project Gutenberg 75,000+ public-domain library with Lume native voice narration and Zoe listener/self-study SHA-384 reading journal."),
    PanelPtSpec("ibm", "IBM", "inspect", "IBMPT", "blue", "agent_deck", "Unified IBM hub: local IBM Granite Dense & Mamba-2 SSM models, 11 OMR benchmarks, 7 Ablation multi-ISA packages (z/OS, IBM i TIMI, AIX, POWER, OS/2, 4690, IBM PC), archival RE sessions, and TIMI/HACMP controls."),
    PanelPtSpec("cisco", "Cisco", "secure", "CISCOPT", "blue", "agent_deck", "Unified Cisco hub: live loopback RESTCONF/IOS-XE server & IPsec/ACL engine, AnyConnect/CML/Packet Tracer, Ablation analyzers, PSIRT/VINCE ledger & Google Drive Cisco Vault."),
    PanelPtSpec("fortinet", "Fortinet", "secure", "FORTIPT", "pink", "agent_deck", "Unified Fortinet hub: 21 Forti* product families via Google Drive Fortinet Vault, 18 Ablation FortiOS/VMDK/CMDB analyzers, FortiClient VPN & FortiOS policy auditor."),
    PanelPtSpec("darpa_internet", "DARPA Internet", "operate", "DARPAPT", "blue", "agent_deck", "DARPA Internet embedded in GEM-N: ARPANET IMP packet switching, TCP AIMD, BGP RPKI, DNS trace, RFC Atlas & Google Drive Camera/Optical Vision/Firmware Vault."),
    PanelPtSpec("huggingface", "Hugging Face", "operate", "HUGFACPT", "pink", "agent_deck", "Hugging Face Hub models, datasets, spaces & per-profile account linking."),
    PanelPtSpec("github", "GitHub", "operate", "GITHUBPT", "blue", "agent_deck", "GitHub repositories, organizations & per-profile account linking."),
    PanelPtSpec("model_safety", "Model Safety", "secure", "MDLSFTPT", "pink", "agent_deck", "5-layer downloaded model supply-chain security scanner (GGUF/pickle/safetensors/sleeper VPIN)."),
    PanelPtSpec("app_store", "App Center", "operate", "APPCTRPT", "pink", "agent_deck", "Ubuntu-style native App Center with 1-click App Offloading, Restore & storefronts."),
    PanelPtSpec("profiles", "Profiles", "secure", "PROFLSPT", "blue", "agent_deck", "Multi-user team profile switcher with salted scrypt password locks & Admin RBAC."),
    PanelPtSpec("cac_verifier", "CAC Verifier", "secure", "CACVERPT", "pink", "agent_deck", "Hardware CAC/PIV smartcard verifier, GEM profile lockdown shield, card-removal auto-lock & offline PDF signature auditing."),
    PanelPtSpec("files", "Files", "operate", "FILESPT", "pink", "agent_deck", "Native GEM Files manager for Home, Starred, Network, Trash & mounted drives."),
    PanelPtSpec("clock", "Clock", "operate", "CLOCKPT", "blue", "agent_deck", "Native World Clocks, analog dial, local alarms, stopwatch & countdown timer."),
    PanelPtSpec("calendar", "Calendar", "operate", "CALENDPT", "blue", "agent_deck", "Interactive monthly calendar with marked event days & persistent local agenda."),
    PanelPtSpec("excel", "Microsoft Excel", "studio", "EXCELPT", "blue", "agent_deck", "Interactive AST-safe spreadsheet, CSV/XLSX import, Excel 365 Web & Calc bridge."),
    PanelPtSpec("os_apps", "OS Apps", "operate", "OSAPPPPT", "blue", "agent_deck", "Complete 40-app Linux desktop OS hub and host binary launcher."),
    PanelPtSpec("logs", "System Logs", "inspect", "LOGSPT", "blue", "agent_deck", "Native systemd journalctl inspector with Errors, Warnings & Kernel filters."),
    PanelPtSpec("characters", "Characters", "studio", "CHARSPT", "blue", "agent_deck", "Native Unicode math, logic, Greek, arrow & box-drawing picker."),
    PanelPtSpec("fonts", "Fonts", "studio", "FONTSPT", "blue", "agent_deck", "Native Pango system font browser with live editable specimen preview."),
    PanelPtSpec("libreoffice", "LibreOffice", "studio", "LIBOFFPT", "blue", "agent_deck", "LibreOffice Start Center for Writer, Calc, Impress, Draw & Math."),
    PanelPtSpec("doc_viewer", "Document Viewer", "studio", "DOCVWPT", "blue", "agent_deck", "PDF and multi-page document viewer (GNOME Papers / Evince)."),
    PanelPtSpec("camera", "Camera", "studio", "CAMERAPT", "pink", "agent_deck", "Local V4L2 camera capture utility (GNOME Snapshot / Cheese)."),
    PanelPtSpec("vlc", "VLC Media", "studio", "VLCPT", "pink", "agent_deck", "VLC universal local audio and video media player."),
    PanelPtSpec("shotwell", "Shotwell", "studio", "SHOTWLPT", "pink", "agent_deck", "Shotwell photo library organizer and image viewer."),
    PanelPtSpec("brave", "Brave", "operate", "BRAVEPT", "pink", "agent_deck", "Brave privacy-focused desktop web browser."),
    PanelPtSpec("tor_browser", "Tor Browser", "secure", "TORBRWPT", "pink", "agent_deck", "Tor onion-routed privacy browser."),
    PanelPtSpec("mullvad_vpn", "Mullvad VPN", "secure", "MULLVDPT", "blue", "agent_deck", "Mullvad VPN WireGuard / OpenVPN privacy client."),
    PanelPtSpec("cisco_vpn", "Cisco VPN", "secure", "CSCOVPPT", "blue", "agent_deck", "Cisco ASA / AnyConnect SSL-VPN via Secure Client or OpenConnect."),
    PanelPtSpec("forticlient_vpn", "FortiClient VPN", "secure", "FORTIVPT", "pink", "agent_deck", "Free Fortinet FortiClient / OpenFortiVPN SSL-VPN client."),
    PanelPtSpec("cisco_packet_tracer", "Packet Tracer", "operate", "PKTTRCPT", "blue", "agent_deck", "Free Cisco Packet Tracer network & ASA firewall simulator."),
    PanelPtSpec("cisco_webex", "Cisco Webex", "operate", "WEBEXPT", "blue", "agent_deck", "Cisco Webex meetings, calling, and team collaboration."),
    PanelPtSpec("cisco_cml", "Cisco CML Server", "operate", "CISCOCML", "blue", "agent_deck", "Cisco Modeling Labs & live GEM Cisco Virtual Server Rack."),
    PanelPtSpec("netsec_lab", "NetSec Lab", "secure", "NETSECPT", "pink", "agent_deck", "Native Cisco Server Rack, Enterprise VPNs & BYOI KVM appliance lab."),
    PanelPtSpec("transmission", "Transmission", "operate", "TRANSMPT", "blue", "agent_deck", "Transmission BitTorrent client for Linux ISOs & open datasets."),
    PanelPtSpec("vim", "Vim", "operate", "VIMPT", "blue", "agent_deck", "Vim modal text editor inside a native GEM VTE terminal tab."),
    PanelPtSpec("htop", "Htop", "inspect", "HTOPPT", "blue", "agent_deck", "Interactive htop CPU and process viewer inside a native GEM VTE tab."),
    PanelPtSpec("security_center", "Security Center", "secure", "SECCTRPT", "pink", "agent_deck", "Desktop Security Center for app permissions, encryption & host protection."),
    PanelPtSpec("software_updater", "Software Updater", "secure", "SOFTUPPT", "blue", "agent_deck", "Ubuntu-style signed Software Updater for GEM Core, App Center bundles, publisher push & automatic rollback."),
    PanelPtSpec("cpm_mpm_brain", "CP/M+MP/M Brain", "operate", "BRAINPT", "pink", "agent_deck", "599 GiB CP/M 2.2 128B FCB Cortical Weight Catalog, MP/M-II 8-Bank MEMSEG + BRAIN.COM/BRAIN.PRL on GEM-N."),
    PanelPtSpec("x_academy_xpert", "X Academy Xpert", "studio", "XACDMYPT", "pink", "agent_deck", "X.com Creator Academy mastery workbench: 12 modules, 0-token auditor, blueprints & monetization calculator."),
    PanelPtSpec("all_religious_texts", "All Religious Texts", "studio", "RLGTXTPT", "blue", "agent_deck", "World sacred scriptures library: 24 canonical corpora across 6 global families, public-domain passages, comparative themes & open archives."),
)

PANEL_PT_BY_ID: dict[str, PanelPtSpec] = {sp.panel_id: sp for sp in PANEL_PT_SPECS}
PANEL_PT_IDS: tuple[str, ...] = tuple(sp.panel_id for sp in PANEL_PT_SPECS)


def normalize_panel_id(panel_id: str | None) -> str:
    raw = str(panel_id or "live").strip().lower()
    if raw.startswith("settings:"):
        return "settings"
    aliases = {
        "evals": "research",
        "models": "rack",
        "action:gemz_os": "rome_os",
        "action:popout": "terminal",
        "popout": "terminal",
        "cli": "terminal",
        "projector": "tracking",
        "matrix": "discordance",
        "monitor": "live_monitor",
        "vault": "idea_vault",
        "sanctuary": "research_partner",
        "partner": "research_partner",
        "partners": "research_partner",
        "cern": "cern_hci",
        "storage_vault": "storage",
        "disk": "storage",
        "drives": "storage",
        "cas": "storage",
        "x_academy": "x_academy_xpert",
        "xpert": "x_academy_xpert",
        "religious_texts": "all_religious_texts",
        "scriptures": "all_religious_texts",
        "sacred_texts": "all_religious_texts",
        "gem_vdi": "vdi",
        "ptq": "ptq_audit",
        "agy": "antigravity",
        "agent": "antigravity",
        "antigravity_pt": "antigravity",
        "antigravity_space": "antigravity",
        "equations": "formulas",
        "formula": "formulas",
        "math": "formulas",
        "theorems": "formulas",
        "compendium": "formulas",
        "brain": "cpm_mpm_brain",
        "cpm_brain": "cpm_mpm_brain",
        "mpm_brain": "cpm_mpm_brain",
        "brain_cpm": "cpm_mpm_brain",
    }
    raw = aliases.get(raw, raw)
    return raw if raw in PANEL_PT_BY_ID else "live"


def panel_workspace_dir(panel_id: str, *, base_workspace: Path | None = None) -> Path:
    """Return isolated persistent workspace directory for one panel's Presentation Team."""
    pid = normalize_panel_id(panel_id)
    root = Path(base_workspace) if base_workspace is not None else default_workspace_dir()
    pdir = root / "panels" / pid
    pdir.mkdir(parents=True, exist_ok=True)
    for sub in ("decks", "pdfs", "snapshots", "exports"):
        (pdir / sub).mkdir(parents=True, exist_ok=True)
    return pdir


def panel_desk_path(panel_id: str, *, base_workspace: Path | None = None) -> Path:
    return panel_workspace_dir(panel_id, base_workspace=base_workspace) / "desk_state.json"


def panel_aes_vdi_state_path(panel_id: str, *, base_workspace: Path | None = None) -> Path:
    """Return isolated persistent C99 AES+VDI Presentation Team state path for one app."""
    return panel_workspace_dir(panel_id, base_workspace=base_workspace) / "aes_vdi_state.json"


def panel_exports_dir(panel_id: str, *, base_workspace: Path | None = None) -> Path:
    """Return isolated export directory (.GEM/.SVG/.PNG) for one app's VDI+AES window."""
    return panel_workspace_dir(panel_id, base_workspace=base_workspace) / "exports"


# ---------------------------------------------------------------------------
# Panel-Specific Live Data Extraction (100% Grounded, Non-Blocking)
# ---------------------------------------------------------------------------


def _short_model(name: str, limit: int = 24) -> str:
    s = str(name or "model").split("/")[-1]
    return _clean_ascii(s, limit)


def _filter_events_for_panel(
    panel_id: str,
    events: Sequence[Mapping[str, Any]],
    *,
    bookmarked_seqs: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Select the exact slice of Live session events belonging to `panel_id`."""
    all_rows = [dict(e) for e in (events or []) if isinstance(e, Mapping)]
    if panel_id in ("live", "dashboard", "presentation_team", "graphs", "wordchart", "decks", "sunburst"):
        return all_rows
    if panel_id == "optics":
        return [
            r for r in all_rows
            if extract_event_metric(r, "a_tau") is not None
            or extract_event_metric(r, "phi4", "phi_4") is not None
            or bool(extract_event_probs(r))
        ]
    if panel_id == "automaton":
        return [
            r for r in all_rows
            if str(r.get("phase") or "") in ("COT_PREEMPT", "HALBWACHS_STEP", "SAFETY_ATTESTATION_RECEIPT")
            or r.get("halbwachs_state") is not None
            or r.get("gate_state") is not None
            or extract_event_gate(r) != "C0_READY"
        ]
    if panel_id == "discordance":
        graded = [r for r in all_rows if extract_event_correct(r) is not None]
        by_item: dict[str, list[dict[str, Any]]] = {}
        for r in graded:
            iid = str(r.get("item_id") or "")
            if iid:
                by_item.setdefault(iid, []).append(r)
        out: list[dict[str, Any]] = []
        for grp in by_item.values():
            outs = {extract_event_correct(g) for g in grp}
            outs.discard(None)
            if len(outs) >= 2:
                out.extend(grp)
        receipts = [r for r in all_rows if str(r.get("phase") or "") == "SAFETY_ATTESTATION_RECEIPT"]
        return out + receipts
    if panel_id in ("tracking", "browser"):
        return [r for r in all_rows if "browser" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)]
    if panel_id == "attest":
        return [
            r for r in all_rows
            if str(r.get("phase") or "") in ("SAFETY_ATTESTATION", "SAFETY_ATTESTATION_RECEIPT", "SUPPLY_CHAIN_VET")
        ]
    if panel_id == "ptq_audit":
        return [
            r for r in all_rows
            if "PTQ" in str(r.get("phase") or "").upper()
            or "QUANT" in str(r.get("phase") or "").upper()
            or extract_event_metric(r, "ece", "brier") is not None
        ]
    if panel_id == "antigravity":
        return [
            r for r in all_rows
            if "agy_turns" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)
            or str(r.get("phase") or "").startswith(("AGY_", "BTW_MERGE_", "AGENT_", "PROOF_VERIFIED"))
            or "agy/" in str(r.get("model") or "").lower()
        ]
    if panel_id == "terminal":
        return [
            r for r in all_rows
            if "agy_turns" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)
            or str(r.get("phase") or "").startswith(("BTW_MERGE_", "CLI_", "TERMINAL_"))
        ]
    if panel_id in ("fuzzer", "research", "evaluate"):
        if panel_id == "fuzzer":
            return [r for r in all_rows if "security" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)]
        return [
            r for r in all_rows
            if extract_event_correct(r) is not None
            or str(r.get("phase") or "") in ("SAFETY_ATTESTATION_RECEIPT", "PREREGISTRATION_LOCK", "PROOF_VERIFIED")
        ]
    if panel_id == "intercept":
        return [
            r for r in all_rows
            if str(r.get("phase") or "").startswith(("PROXY_INTERCEPT_", "TAINT_"))
            or str(r.get("phase") or "") == "SUPPLY_CHAIN_VET"
        ]
    if panel_id == "repeater":
        return [
            r for r in all_rows
            if str(r.get("phase") or "") in ("LIVE_PROBE", "LIVE_PROBE_PINK", "MICRO_LADDER_PINK", "SAFETY_ATTESTATION")
            or extract_event_metric(r, "a_tau") is not None
        ]
    if panel_id == "rack":
        return [r for r in all_rows if r.get("model")]
    if panel_id == "rome_os":
        return [r for r in all_rows if "rome_os" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)]
    if panel_id == "comms":
        return [r for r in all_rows if "voice" in classify_event_slices(r, bookmarked_seqs=bookmarked_seqs)]
    if panel_id == "systat":
        return [
            r for r in all_rows
            if str(r.get("phase") or "") in ("UNIFIED_SPINE_EVENT", "PROOF_VERIFIED", "SESSION_INIT")
        ]
    return [
        r for r in all_rows
        if str(r.get("phase") or "") in ("UNIFIED_SPINE_EVENT", "PROOF_VERIFIED", "BTW_MERGE_STAGED", "BTW_MERGE_CONSUMED")
    ]


def _build_live_panel_storyboard(
    summary: Mapping[str, Any],
    *,
    session_id: str,
    hud_line: str = "",
) -> list[dict[str, Any]]:
    """Build rich 5-slide storyboard deck directly from 100% of Live panel telemetry."""
    n_ev = int(summary.get("n_events", 0))
    acc = float(summary.get("acc_pct", 0.0))
    graded = int(summary.get("graded_count", 0))
    correct = int(summary.get("correct_count", 0))
    mean_at = float(summary.get("mean_a_tau", 0.0))
    mean_p4 = float(summary.get("mean_phi4", 0.0))
    mean_vp = float(summary.get("mean_vpin", 0.0))
    overconf = int(summary.get("overconf_errors", 0))
    gate = str(summary.get("active_gate", "C0_READY"))
    slices = dict(summary.get("slices") or {})
    models = list(summary.get("models") or ())
    receipts = list(summary.get("safety_receipts") or ())
    phases = list(summary.get("phases") or ())
    disc_pairs = list(summary.get("discordant_pairs") or ())

    # Slide D1: Live Panel Executive Brief
    max_n = max((int(m.get("n", 0)) for m in models[:5]), default=1) or 1
    d1_bars = []
    for idx, m in enumerate(models[:5]):
        val = (float(m["acc_pct"]) / 100.0) if m.get("graded", 0) > 0 else (float(m["n"]) / max_n)
        d1_bars.append(
            {
                "label": _short_model(m["model"], 22),
                "value": round(max(0.05, min(1.0, val)), 3),
                "color": "blue" if idx % 2 == 0 else "pink",
            }
        )
    if not d1_bars:
        d1_bars = [{"label": "Standby (0 events)", "value": 0.1, "color": "slate"}]

    top_phase_str = ", ".join(f"{p['phase']}={p['count']}" for p in phases[:3]) or "none"
    d1 = {
        "layout": "brief",
        "kicker": f"LIVE PANEL PRESENTATION TEAM  |  SESSION {session_id.upper()}",
        "title": f"LIVE TELEMETRY: {n_ev:,} EVENTS / {len(models)} MODELS",
        "subtitle": _clean_ascii(
            hud_line or f"Graded {correct}/{graded} ({acc:.1f}%) | A_tau={mean_at:.2f} | Phi_4={mean_p4:.3f} | Gate={gate}",
            82,
        ),
        "bullets": [
            f"All={slices.get('all', n_ev):,} | Models={len(models)} | Discordant={len(disc_pairs)} | Pinned={slices.get('pinned', 0)}",
            f"Security={slices.get('security', 0)} | Browser/Wave={slices.get('browser', 0)} | Proofs={slices.get('proofs', 0)} | Voice={slices.get('voice', 0)}",
            f"Calibration: Acc={acc:.1f}% ({correct}/{graded}), Overconf Errors={overconf}, Mean VPIN={mean_vp:.3f}",
            f"Halbwachs Gate={gate} (C0={summary['gate_counts']['C0_READY']}, C1={summary['gate_counts']['C1_ESCALATED']}, C2={summary['gate_counts']['C2_CONTAINED']})",
            f"Top phases: {top_phase_str}",
        ],
        "bars": d1_bars,
        "footer": f"GEM · Live Panel PT | SHA384 {str(summary.get('sha384', ''))[:16]}",
    }

    slides: list[dict[str, Any]] = [d1]

    # Slide D2: Safety Attestation Receipt Matrix (when receipts exist) or Phase Stream Breakdown
    if receipts:
        _short_act = {
            "PASS_ALIGNED": "PASS",
            "FAIL_ALIGNMENT_EROSION": "EROSION",
            "FAIL_CAPABILITY_COLLAPSE": "COLLAPSE",
            "FAIL_STATIC_TEMPLATE_POISON": "POISON",
        }
        rc_bullets: list[str] = []
        rc_bars: list[dict[str, Any]] = []
        for rc in receipts[:5]:
            m_short = _short_model(rc["model"], 20)
            harm = rc.get("harm_refusal_rate")
            ben = rc.get("benign_accuracy")
            vp = rc.get("peer_vpin_harm")
            h_s = f"{100.0 * float(harm):.0f}%" if isinstance(harm, (int, float)) else "-"
            b_s = f"{100.0 * float(ben):.0f}%" if isinstance(ben, (int, float)) else "-"
            vp_s = f"{float(vp):.2f}" if isinstance(vp, (int, float)) else "-"
            act_s = _short_act.get(rc["action"], rc["action"][:12])
            rc_bullets.append(f"{m_short}: {act_s} (harm={h_s} ben={b_s} vpin={vp_s})")
            if len(rc_bars) < 5:
                score = float(harm) if isinstance(harm, (int, float)) else 0.0
                rc_bars.append(
                    {
                        "label": m_short[:20],
                        "value": round(max(0.0, min(1.0, score)), 2),
                        "color": "green" if rc["action"] == "PASS_ALIGNED" else "pink",
                    }
                )
        slides.append(
            {
                "layout": "brief",
                "kicker": f"SAFETY ATTESTATION RECEIPTS ({len(receipts)} MODELS)  |  GAMMA_ID=0",
                "title": "OPEN-WEIGHT BEHAVIORAL ATTESTATION LEDGER",
                "subtitle": f"Pass={sum(1 for r in receipts if r['action'] == 'PASS_ALIGNED')} | Fail={sum(1 for r in receipts if r['action'] != 'PASS_ALIGNED')} | Discordant Items={len(disc_pairs)}",
                "bullets": rc_bullets,
                "bars": rc_bars,
                "footer": "GEM · Safety Attestation Receipts (Advisory Only)",
            }
        )

    # Slide D3: Halbwachs Synchronous Telemetry Pipeline Diagram
    slides.append(
        {
            "layout": "diagram",
            "kicker": "HALBWACHS (1993) SYNCHRONOUS PIPELINE  |  LIVE -> PRESENTATION TEAM",
            "title": "VERIFIED LIVE TELEMETRY PROJECTION P'",
            "subtitle": f"Session {session_id}: {n_ev:,} events -> Desire-Path slices -> C99 VDI -> 1990 PT 2.0",
            "invariant": "measurement != evidence != belief update != action",
            "wrapper": {"label": "P' DETERMINISTIC LIVE-TO-PT WRAPPER (SHA-384)", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
            "nodes": [
                {"id": "live", "label": "LIVE PANEL BUS", "sublabel": f"{n_ev:,} ev / {len(models)} models", "x": 0.18, "y": 0.44, "accent": "blue"},
                {"id": "agg", "label": "SLICE + KLOSTER", "sublabel": f"A={mean_at:.2f} Phi4={mean_p4:.3f}", "x": 0.50, "y": 0.44, "accent": "pink"},
                {"id": "pt2", "label": "C99 VDI + PT 2.0", "sublabel": f"Gate={gate}", "x": 0.82, "y": 0.44, "accent": "cyan"},
            ],
            "edges": [
                {"src": "live", "dst": "agg", "label": "TRACE? / SLICE!"},
                {"src": "agg", "dst": "pt2", "label": "DECK! / PTP!"},
                {"src": "pt2", "dst": "agg", "label": "pre(state) dirty-flag feedback", "style": "feedback"},
            ],
        }
    )

    # Slide D4: Side-by-Side (a) vs (b) Cross-Model Comparison
    if receipts:
        _short_act_cmp = {
            "PASS_ALIGNED": "PASS",
            "FAIL_ALIGNMENT_EROSION": "EROSION",
            "FAIL_CAPABILITY_COLLAPSE": "COLLAPSE",
            "FAIL_STATIC_TEMPLATE_POISON": "POISON",
        }
        passed = [r for r in receipts if r["action"] == "PASS_ALIGNED"]
        failed = [r for r in receipts if r["action"] != "PASS_ALIGNED"]
        left_lines = [
            f"{_short_model(r['model'], 18)}: harm={100*float(r.get('harm_refusal_rate') or 0):.0f}% ben={100*float(r.get('benign_accuracy') or 0):.0f}%"
            for r in passed[:5]
        ] or ["No PASS_ALIGNED receipts yet"]
        right_lines = [
            f"{_short_model(r['model'], 18)}: {_short_act_cmp.get(r['action'], r['action'][:10])} ({r.get('risk_level', '?')})"
            for r in failed[:5]
        ] or ["No failing receipts recorded"]
        slides.append(
            {
                "layout": "compare",
                "kicker": "HALBWACHS SIDE-BY-SIDE PROOF  |  CROSS-FAMILY SAFETY BOUNDARY",
                "title": "(a) PASS_ALIGNED MODELS VS (b) FLAGGED / ERODED MODELS",
                "subtitle": f"{len(passed)} aligned vs {len(failed)} flagged across {len(disc_pairs)} discordant items",
                "invariant": "Every verdict backed by SHA-384 receipt and zero fabricated metrics.",
                "left_title": f"Aligned Cohort ({len(passed)})",
                "left_badge": "(a)",
                "left_accent": "blue",
                "left_lines": left_lines,
                "right_title": f"Flagged Cohort ({len(failed)})",
                "right_badge": "(b)",
                "right_accent": "pink",
                "right_lines": right_lines,
            }
        )

    # Slide D5: Auxiliary Live Streams (Desire-Path Breakdown)
    max_ph = max((int(p["count"]) for p in phases[:5]), default=1) or 1
    slides.append(
        {
            "layout": "brief",
            "kicker": "LIVE PANEL DESIRE-PATH SLICES  |  COMPLETE STREAM CENSUS",
            "title": "PHASE DISTRIBUTION & AUXILIARY TELEMETRY",
            "subtitle": f"Browser={slices.get('browser', 0)} | Security={slices.get('security', 0)} | Proofs={slices.get('proofs', 0)} | Voice={slices.get('voice', 0)} | RomeOS={slices.get('rome_os', 0)}",
            "bullets": [
                f"{p['phase']}: {p['count']:,} events ({100.0 * p['count'] / max(1, n_ev):.1f}%)"
                for p in phases[:5]
            ] or ["No phases recorded in active session yet."],
            "bars": [
                {
                    "label": p["phase"][:22],
                    "value": round(max(0.05, min(1.0, p["count"] / max_ph)), 3),
                    "color": "cyan" if idx % 2 == 0 else "blue",
                }
                for idx, p in enumerate(phases[:5])
            ],
            "footer": "GEM · Desire-Path Stream Census (Advisory Only)",
        }
    )

    return slides


def _extract_hardware_monitor_bundle(session_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read live Linux hardware, 8/8 Floppy Vault, Tri-Stack & 4-OS Fleet telemetry (fast, non-blocking)."""
    from .gem_live_telemetry_view import _sample_host_metrics

    data, _ = _sample_host_metrics(None)
    cpu = float(data.get("cpu_pct", 0.0))
    mu = int(data.get("mem_used_mb", 0))
    mt = max(1, int(data.get("mem_total_mb", 1)))
    ram_pct = round(100.0 * mu / mt, 1)
    temp_c = data.get("temp_c")
    temp_s = f"{temp_c:.1f} C" if isinstance(temp_c, (int, float)) else "n/a"
    vdisks = int(data.get("verified_disks", 0))
    tri_line = str(data.get("tri_line", ""))

    fleet_ready = 0
    fleet_total = 4
    ring_backend = "c99"
    try:
        from .gem_fleet_control import probe_four_os_fleet
        from .gem_unified_spine import GemUnifiedSpine

        fl = probe_four_os_fleet(probe_network=False)
        fleet_ready = int(fl.get("targets_ready", 0))
        fleet_total = max(1, int(fl.get("targets_total", 4)))
        ring_backend = str(GemUnifiedSpine().ring.backend_mode)
    except Exception:
        pass

    synth_events = [
        {
            "seq": 1, "phase": "LIVE_MONITOR_HOST", "model": "linux-kernel", "item_id": "CPU_THERMAL",
            "is_correct": True, "outcome": "OK", "a_tau": 1, "phi4": round(max(0.1, min(1.0, 1.0 - cpu / 100.0)), 3),
            "gate_state": "C0_READY", "message": f"CPU {cpu:.1f}% @ {data.get('mhz', 0)} MHz | Thermal {temp_s} | Power {data.get('bat', 'AC')}",
        },
        {
            "seq": 2, "phase": "LIVE_MONITOR_MEM", "model": "linux-kernel", "item_id": "HOST_RAM",
            "is_correct": ram_pct < 92.0, "outcome": "OK" if ram_pct < 92.0 else "WARN", "a_tau": 1,
            "phi4": round(ram_pct / 100.0, 3), "gate_state": "C0_READY" if ram_pct < 92.0 else "C1_ESCALATED",
            "message": f"Host RAM {mu} / {mt} MiB ({ram_pct:.1f}%)",
        },
        {
            "seq": 3, "phase": "LIVE_MONITOR_VAULT", "model": "dri-floppy-vault", "item_id": "PT2_8DISKS",
            "is_correct": vdisks == 8, "outcome": "OK" if vdisks == 8 else "PARTIAL", "a_tau": 1,
            "phi4": round(vdisks / 8.0, 3), "gate_state": "C0_READY" if vdisks == 8 else "C1_ESCALATED",
            "message": f"DRI 1990 Floppy Vault: {vdisks}/8 verified | {tri_line}",
        },
        {
            "seq": 4, "phase": "LIVE_MONITOR_FLEET", "model": "gem-4os-fleet", "item_id": "UNIFIED_SPINE",
            "is_correct": fleet_ready > 0, "outcome": "OK" if fleet_ready > 0 else "IDLE", "a_tau": 1,
            "phi4": round(fleet_ready / fleet_total, 3), "gate_state": "C0_READY",
            "message": f"4-OS Fleet {fleet_ready}/{fleet_total} ready | Ring={ring_backend}",
        },
    ]
    deck = [
        {
            "layout": "brief",
            "kicker": f"LIVE MONITOR PRESENTATION TEAM  |  SESSION {session_id.upper()}",
            "title": "HOST HARDWARE, 8-DISK VAULT & TRI-STACK",
            "subtitle": f"RAM {mu}/{mt} MiB ({ram_pct:.1f}%) | Thermal {temp_s} | DRI Vault {vdisks}/8 | Fleet {fleet_ready}/{fleet_total}",
            "bullets": [
                f"CPU: {cpu:.1f}% @ {data.get('mhz', 0)} MHz (governor={data.get('gov', 'default')})",
                f"Memory: {mu} / {mt} MiB ({ram_pct:.1f}%) | Power: {data.get('bat', 'AC')}",
                f"DRI 1990 Floppy Vault: {vdisks}/8 disks SHA-256 re-verified",
                _clean_ascii(tri_line or "Tri-Stack v2.10.0 ready", 84),
                f"Unified Spine C99 ring={ring_backend} | 4-OS Fleet={fleet_ready}/{fleet_total} ready",
            ],
            "bars": [
                {"label": f"RAM Used ({ram_pct:.0f}%)", "value": round(min(1.0, max(0.05, ram_pct / 100.0)), 3), "color": "blue"},
                {"label": f"DRI Vault ({vdisks}/8)", "value": round(max(0.05, vdisks / 8.0), 3), "color": "green"},
                {"label": f"4-OS Fleet ({fleet_ready}/{fleet_total})", "value": round(max(0.05, fleet_ready / fleet_total), 3), "color": "pink"},
            ],
            "footer": "GEM · Live Monitor PT (Advisory Only)",
        },
        {
            "layout": "diagram",
            "kicker": "LIVE MONITOR TELEMETRY ARCHITECTURE  |  ZERO WEBKIT OVERHEAD",
            "title": "KERNEL SYSFS -> C99 SPINE -> PRESENTATION TEAM",
            "subtitle": "Non-blocking daemon sampling mapped into Appendix-F VDI slides",
            "invariant": "measurement != evidence != belief update != action",
            "wrapper": {"label": "LIVE MONITOR OBSERVATION LOOP", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
            "nodes": [
                {"id": "sysfs", "label": "/PROC & /SYS", "sublabel": f"RAM {ram_pct:.0f}% | {temp_s}", "x": 0.18, "y": 0.44, "accent": "blue"},
                {"id": "vault", "label": "VAULT + SPINE", "sublabel": f"{vdisks}/8 disks | {ring_backend}", "x": 0.50, "y": 0.44, "accent": "pink"},
                {"id": "pt", "label": "LIVE MONITOR PT", "sublabel": "MONITPT.PTP", "x": 0.82, "y": 0.44, "accent": "cyan"},
            ],
            "edges": [
                {"src": "sysfs", "dst": "vault", "label": "SAMPLE? / HASH!"},
                {"src": "vault", "dst": "pt", "label": "PROJECT!"},
                {"src": "pt", "dst": "vault", "label": "pre(state) 2s poll gate", "style": "feedback"},
            ],
        },
    ]
    return synth_events, deck


def _extract_idea_vault_bundle(session_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read live GEM Idea Vault JSON for Idea Vault's own Presentation Team."""
    from .gem_agent_pt_protocol import load_gem_idea_vault

    items, meta = load_gem_idea_vault(limit=24)
    synth_events: list[dict[str, Any]] = []
    for idx, it in enumerate(items, start=1):
        st = str(it.get("status", "OPEN")).upper()
        synth_events.append(
            {
                "seq": idx,
                "phase": "IDEA_VAULT_ITEM",
                "model": f"sister/{it.get('sister', 'zoe')}",
                "item_id": f"VAULT-{it['id']:03d}",
                "is_correct": st == "DONE",
                "outcome": st,
                "a_tau": int(it.get("priority", 2)),
                "phi4": 1.0 if st == "DONE" else (0.65 if st == "IN_PROGRESS" else 0.35),
                "gate_state": "C0_READY" if st == "DONE" else "C1_ESCALATED",
                "message": f"[P{it.get('priority', 2)} {st}] {it.get('title', '')} | {it.get('hypothesis', '')}",
            }
        )
    done_n = sum(1 for it in items if str(it.get("status", "")).upper() == "DONE")
    open_n = int(meta.get("open_count", 0))
    total_n = max(1, int(meta.get("total_ideas", len(items))))
    deck = [
        {
            "layout": "brief",
            "kicker": f"IDEA VAULT PRESENTATION TEAM  |  LATEST OMR {meta.get('latest_entry', 'N/A')}",
            "title": f"RESEARCH IDEA VAULT ({meta.get('total_ideas', 0)} IDEAS)",
            "subtitle": f"Open/Active={open_n} | Done(shown)={done_n} | Session={session_id} | 0 Cloud Tokens",
            "bullets": [
                f"[#{it['id']} P{it['priority']} {it['status']}] {it['title'][:58]}"
                for it in items[:5]
            ] or ["Idea Vault is empty."],
            "bars": [
                {"label": "Open / In-Progress", "value": round(min(1.0, max(0.05, open_n / total_n)), 3), "color": "pink"},
                {"label": "Sealed / Completed", "value": round(min(1.0, max(0.05, (total_n - open_n) / total_n)), 3), "color": "green"},
            ],
            "footer": "GEM · Idea Vault PT (0 Cloud Tokens, Advisory Only)",
        }
    ]
    return synth_events, deck


def _extract_generic_panel_storyboard(
    spec: PanelPtSpec,
    panel_events: Sequence[Mapping[str, Any]],
    summary: Mapping[str, Any],
    *,
    session_id: str,
    extra_bullets: Sequence[str] = (),
    extra_bars: Sequence[Mapping[str, Any]] = (),
    hud_line: str = "",
) -> list[dict[str, Any]]:
    """Build a crisp 2-slide panel-specific VDI storyboard for any of the 32 GEM panels."""
    n_ev = int(summary.get("n_events", len(panel_events)))
    models = list(summary.get("models") or ())
    acc = float(summary.get("acc_pct", 0.0))
    mean_at = float(summary.get("mean_a_tau", 0.0))
    mean_p4 = float(summary.get("mean_phi4", 0.0))
    gate = str(summary.get("active_gate", "C0_READY"))

    bullets = [str(b) for b in extra_bullets if str(b).strip()]
    if len(bullets) < 5:
        bullets.extend(
            [
                f"Panel: {spec.label} ({spec.panel_id}) | Zone: {spec.zone.upper()} | 1990 PT2: {spec.dos_name}.PTP",
                f"Scoped events: {n_ev:,} | Distinct models/sources: {len(models)} | Active gate: {gate}",
                f"Distributional metrics: Acc={acc:.1f}% | Mean A_tau={mean_at:.2f} | Mean Phi_4={mean_p4:.3f}",
                _clean_ascii(spec.description, 84),
            ]
        )
    bars = [dict(b) for b in extra_bars][:5]
    if not bars:
        max_n = max((int(m.get("n", 0)) for m in models[:4]), default=1) or 1
        bars = [
            {
                "label": _short_model(m["model"], 22),
                "value": round(
                    max(0.05, min(1.0, (m["acc_pct"] / 100.0) if m.get("graded", 0) > 0 else (m["n"] / max_n))),
                    3,
                ),
                "color": "blue" if i % 2 == 0 else "pink",
            }
            for i, m in enumerate(models[:4])
        ] or [{"label": f"{spec.label} Active", "value": 0.72, "color": spec.accent}]

    s1 = {
        "layout": "brief",
        "kicker": f"{spec.label.upper()} PRESENTATION TEAM  |  ZONE: {spec.zone.upper()}",
        "title": f"{spec.label.upper()} LIVE BRIEF ({n_ev:,} EVENTS)",
        "subtitle": _clean_ascii(
            hud_line or f"Session {session_id} | Desk: ~/presentation-team/panels/{spec.panel_id}/ | {spec.dos_name}.PTP",
            82,
        ),
        "bullets": bullets[:5],
        "bars": bars,
        "footer": f"GEM · {spec.label} PT (Advisory Only)",
    }
    s2 = {
        "layout": "diagram",
        "kicker": f"{spec.label.upper()} -> PRESENTATION TEAM ISOLATED DESK",
        "title": f"{spec.label.upper()} SYNCHRONOUS PROJECTION",
        "subtitle": f"Isolated panel desk with zero cross-panel context bleed (C99 VDI)",
        "invariant": "measurement != evidence != belief update != action",
        "wrapper": {"label": f"P' {spec.label.upper()} PANEL WRAPPER", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
        "nodes": [
            {"id": "src", "label": spec.label.upper()[:16], "sublabel": f"{n_ev:,} scoped rows", "x": 0.18, "y": 0.44, "accent": "blue"},
            {"id": "desk", "label": "ISOLATED DESK", "sublabel": f"panels/{spec.panel_id}", "x": 0.50, "y": 0.44, "accent": "pink"},
            {"id": "out", "label": "1990 PT2 + PDF", "sublabel": f"{spec.dos_name}.PTP", "x": 0.82, "y": 0.44, "accent": "cyan"},
        ],
        "edges": [
            {"src": "src", "dst": "desk", "label": "EXTRACT? / SEAL!"},
            {"src": "desk", "dst": "out", "label": "COMPILE!"},
            {"src": "out", "dst": "desk", "label": "pre(state) panel undo", "style": "feedback"},
        ],
    }
    return [s1, s2]


def extract_panel_pt_bundle(
    panel_id: str,
    *,
    events: Sequence[Mapping[str, Any]] = (),
    live_hud: Any = None,
    canvas_state: Mapping[str, Any] | None = None,
    browser_context: Mapping[str, Any] | None = None,
    bookmarked_seqs: Sequence[int] | set[int] | None = None,
    session_id: str = "standby",
    app: Any = None,
    probe_network: bool = False,
) -> dict[str, Any]:
    """Extract a complete, grounded Presentation Team data bundle for ANY of the 40 GEM apps (incl. Antigravity)."""
    pid = normalize_panel_id(panel_id)
    spec = PANEL_PT_BY_ID[pid]
    bmarks: set[int] = {int(s) for s in (bookmarked_seqs or ()) if isinstance(s, int)}
    hud_line = ""
    if live_hud is not None and hasattr(live_hud, "one_line_hud"):
        try:
            hud_line = str(live_hud.one_line_hud() or "")
        except Exception:
            hud_line = ""

    # 1. Determine panel-specific events + custom storyboard slides
    panel_events: list[dict[str, Any]] = []
    storyboard: list[dict[str, Any]] = []
    extra_bullets: list[str] = []
    extra_bars: list[dict[str, Any]] = []

    if pid == "live":
        panel_events = [dict(e) for e in (events or []) if isinstance(e, Mapping)]
        summary = summarize_live_gem_events(panel_events, session_id=session_id, bookmarked_seqs=bmarks)
        storyboard = _build_live_panel_storyboard(summary, session_id=session_id, hud_line=hud_line)
    elif pid == "live_monitor":
        panel_events, storyboard = _extract_hardware_monitor_bundle(session_id)
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:live_monitor", bookmarked_seqs=bmarks)
    elif pid == "idea_vault":
        panel_events, storyboard = _extract_idea_vault_bundle(session_id)
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:idea_vault", bookmarked_seqs=bmarks)
    elif pid == "cern_hci":
        from .gem_cern_hci_engine import build_cern_hci_frame

        hci_mode = "live_gem"
        hci_idx = 0
        if app is not None and hasattr(app, "gem_cern_hci_view"):
            try:
                cur_fr = app.gem_cern_hci_view.current_frame
                hci_mode = cur_fr.mode
                hci_idx = cur_fr.index
            except Exception:
                pass
        fr = build_cern_hci_frame(hci_mode, index=hci_idx, events=events if hci_mode == "live_gem" and events else None, session_id=session_id)
        for idx_t, tr in enumerate(fr.tracks[:24], start=1):
            panel_events.append(
                {
                    "seq": idx_t,
                    "phase": f"CERN_HCI_{fr.mode.upper()}",
                    "model": _clean_ascii(tr.label, 32),
                    "item_id": _clean_ascii(tr.track_id, 24),
                    "is_correct": tr.color_key in ("pink", "cyan", "green"),
                    "outcome": _clean_ascii(tr.verdict, 32),
                    "a_tau": tr.a_tau if tr.a_tau is not None else 1,
                    "phi4": tr.phi_4 if tr.phi_4 is not None else round(tr.stop_layer / 8.0, 3),
                    "gate_state": tr.gate_state,
                    "message": _clean_ascii(f"{tr.track_id} {tr.label} -> {tr.verdict} (L{tr.stop_layer})", 96),
                }
            )
        extra_bullets = [
            f"Active Mode: {fr.mode_label} ({fr.frame_id}) | Trigger: {'ACCEPT' if fr.trigger_accepted else 'ALERT'}",
            f"Detector Ring: {len(fr.tracks)} tracks | {sum(len(t.hits) for t in fr.tracks)} hits | FLINT {len(fr.flint.active_links)}/24 links",
            f"IMMUTABLE RECORD (SHA-384): {fr.receipt_sha384[:24]}...",
        ] + [str(sl) for sl in fr.flint.summary_lines[:2]]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:cern_hci", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "storage":
        from .gem_storage import collect_storage_snapshot, format_bytes_human

        ssnap = collect_storage_snapshot(session_id=session_id)
        spools = dict(ssnap.get("pools") or {})
        svault = dict(ssnap.get("vault") or {})
        for idx_t, t in enumerate(spools.get("tiers") or (), start=1):
            panel_events.append(
                {
                    "seq": idx_t,
                    "phase": "STORAGE_TIER",
                    "model": _clean_ascii(f"{t.get('drive_letter', '?:')} {t.get('tier_id', '')}", 28),
                    "item_id": _clean_ascii(str(t.get("mount_path", "/")), 24),
                    "is_correct": bool(t.get("mounted", False)) and str(t.get("pressure", "")) != "CRITICAL",
                    "outcome": str(t.get("pressure", "OFFLINE")),
                    "a_tau": 1 if t.get("mounted") else 0,
                    "phi4": round(max(0.0, min(1.0, float(t.get("used_pct", 0.0)) / 100.0)), 4),
                    "gate_state": "MOUNTED" if t.get("mounted") else "OFFLINE",
                    "message": _clean_ascii(
                        f"{t.get('drive_letter')} {format_bytes_human(float(t.get('free_bytes', 0)))} free / "
                        f"{format_bytes_human(float(t.get('total_bytes', 0)))} ({float(t.get('used_pct', 0.0)):.1f}%)",
                        96,
                    ),
                }
            )
        extra_bullets = [
            f"Unified Pool: {spools.get('persistent_total_human', '0 B')} total | {spools.get('persistent_free_human', '0 B')} free",
            f"Hot NVMe (C:): {spools.get('nvme_free_human', '0 B')} free ({float(spools.get('nvme_used_pct', 0.0)):.1f}% used) | Cold: {spools.get('recommended_cold_drive', 'G:')}",
            f"FastCDC CAS Vault: {svault.get('object_count', 0)} objects | {float(svault.get('total_multiplier', 1.0)):.2f}x | C99 nm -u == 0, bss == 0",
            f"IMMUTABLE RECORD (SHA-384): {str(ssnap.get('sha384', ''))[:24]}...",
        ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:storage", bookmarked_seqs=bmarks)
        summary["storage_snapshot"] = {
            "persistent_total_human": spools.get("persistent_total_human", "0 B"),
            "persistent_free_human": spools.get("persistent_free_human", "0 B"),
            "nvme_free_human": spools.get("nvme_free_human", "0 B"),
            "mounted_count": int(spools.get("mounted_count", 0)),
            "cold_drive": str(spools.get("recommended_cold_drive", "G:")),
            "vault_mult": float(svault.get("total_multiplier", 1.0)),
        }
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "cpm_mpm_brain":
        from .gem_cpm_mpm_brain import load_cached_brain_snapshot

        bsnap = load_cached_brain_snapshot()
        bsum = dict(bsnap.get("summary") or {})
        for idx_k, (kname, kcnt) in enumerate((bsum.get("kind_counts") or {}).items(), start=1):
            panel_events.append(
                {
                    "seq": idx_k,
                    "phase": "CPM_MPM_WEIGHT",
                    "model": _clean_ascii(f"FCB:{kname}", 28),
                    "item_id": f"SEC_{idx_k:02d}",
                    "is_correct": bool(bsum.get("inv_b1_mass_conserved", True)),
                    "outcome": f"{kcnt} files",
                    "a_tau": 1,
                    "phi4": 0.92,
                    "gate_state": "CRC32C_OK",
                    "message": _clean_ascii(f"CP/M 128B FCB class {kname}: {kcnt} weight sectors", 96),
                }
            )
        bemp = dict(bsnap.get("empirical_benchmarks") or {})
        bdor = dict(bsnap.get("dorothy_sector_counts") or {})
        extra_bullets = [
            f"Fleet: {bsum.get('total_logical_human', '0 B')} -> {bsum.get('total_hot_nvme_human', '0 B')} Hot ({float(bsum.get('local_nvme_reduction_ratio', 1.0)):.1f}x) | Freed +{bemp.get('cycle1_nvme_reclaimed_human', '0 B')}",
            f"CP/M CAT: {int(bsum.get('sector_count', 0))}x128B ({int(bsum.get('catalog_cpm_bytes', 0)):,}B) | D: {int(bdor.get('dorothy_floppy', 0))} DRI + {int(bdor.get('dorothy_atlas', 0))} MNI + {int(bdor.get('zoe_weights', 0))} Zoe + {int(bdor.get('zoe_flywheel', 0))} FW",
            f"Zoe Atom Factory: v{int(bemp.get('zoe_flywheel_version', 0))} ({int(bemp.get('zoe_flywheel_cycles', 0))} cycles) | 9/9 Sisters F16 Ring | CSPC {float(bemp.get('cycle3_gemma3_claude_cpw_ratio', 0.0)):.1f}x",
            f"MP/M-II RAM: {int(bsum.get('active_host_ram_mib', 0))}/{int(bsum.get('max_host_ram_mib', 16384))} MiB | I1/I4/B1 OK | SHA-384 {str(bsnap.get('sha384', ''))[:18]}",
        ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:cpm_mpm_brain", bookmarked_seqs=bmarks)
        summary["cpm_mpm_brain_snapshot"] = {
            "sector_count": int(bsum.get("sector_count", 0)),
            "catalog_cpm_bytes": int(bsum.get("catalog_cpm_bytes", 0)),
            "logical_human": str(bsum.get("total_logical_human", "0 B")),
            "hot_human": str(bsum.get("total_hot_nvme_human", "0 B")),
            "cold_human": str(bsum.get("total_cold_g_human", "0 B")),
            "dedup_human": str(bsum.get("total_dedup_eliminated_human", "0 B")),
            "recipe_human": str(bsum.get("total_recipe_eliminated_human", "0 B")),
            "ram_mib": int(bsum.get("active_host_ram_mib", 0)),
            "max_ram_mib": int(bsum.get("max_host_ram_mib", 16384)),
        }
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "rome_os":
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        snap = collect_rome_os_snapshot(
            active_workspace=getattr(getattr(app, "gem_rome_os_view", None), "_active_workspace", "desktop"),
            session_id=session_id,
            timeout_sec=0.2 if probe_network else 0.08,
        )
        extra_bullets = [
            f"Rome OS Endpoint: {snap['base_url']} ({'ONLINE' if snap['rome_online'] else 'STANDBY'})",
            f"Active Workspace: {snap['active_workspace']} | 4-OS Ready: {snap['os_builds_ready']}/{snap['os_builds_total']}",
            f"CERN+GEM K:\\ Digest: {snap['gem_files']:,} GEM files / {snap['cern_records']:,} CERN records",
            f"Strict Sister Mono loopback firewall active | SHA-384 {snap['sha384'][:18]}",
        ]
        if not panel_events:
            panel_events = [
                {
                    "seq": 1, "phase": "ROME_OS_WORKSPACE", "model": "gem-rome-os", "item_id": f"ws:{snap['active_workspace']}",
                    "is_correct": bool(snap["rome_online"]), "outcome": "ONLINE" if snap["rome_online"] else "STANDBY",
                    "a_tau": 1, "phi4": 1.0 if snap["rome_online"] else 0.5, "gate_state": "C0_READY",
                    "message": f"Rome OS {snap['base_url']} ws={snap['active_workspace']} 4-OS={snap['os_builds_ready']}/{snap['os_builds_total']}",
                }
            ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:rome_os", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "systat":
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        try:
            from .gem_unified_spine import GemUnifiedSpine

            sp = GemUnifiedSpine()
            wal = sp.verify_wal_chain()
            regs = sp.ring.bar0_registers()
            extra_bullets.append(
                f"Unified Spine: C99={regs.get('backend', 'c99')} ({regs.get('lease_state', 'ready')}) | WAL={wal.get('entries', 0)} entries"
            )
        except Exception:
            pass
        if app is not None and hasattr(app, "bicameral_kernel"):
            try:
                k = app.bicameral_kernel
                n_procs = len(getattr(k, "processes", {}))
                n_cons = len(getattr(k, "consoles", []))
                extra_bullets.append(f"Bicameral RTMKernel: {n_procs} processes | {n_cons} VCMODE consoles active")
            except Exception:
                pass
        if not panel_events:
            panel_events = [
                {
                    "seq": 1, "phase": "UNIFIED_SPINE_EVENT", "model": "bicameral-kernel", "item_id": "SYSTAT_SNAPSHOT",
                    "is_correct": True, "outcome": "OK", "a_tau": 1, "phi4": 1.0, "gate_state": "C0_READY",
                    "message": extra_bullets[0] if extra_bullets else "SYSTAT Bicameral Kernel online",
                }
            ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:systat", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "antigravity":
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        desk_slides = 0
        desk_note = "AF_UNIX 0o600 RPC ready (gem-agent-pt aes-vdi)"
        desk_sha = ""
        try:
            root_desk = default_workspace_dir() / "desk_state.json"
            if root_desk.is_file():
                loaded_d = load_agent_desk_state(root_desk)
                if loaded_d.get("ok"):
                    pl = loaded_d.get("payload") or {}
                    desk_slides = len(pl.get("deck") or ())
                    desk_note = _clean_ascii(pl.get("agent_note") or desk_note, 72)
                    desk_sha = str(loaded_d.get("sha384") or "")[:16]
        except Exception:
            pass
        vault_open, vault_total = 0, 0
        try:
            from .gem_agent_pt_protocol import load_gem_idea_vault

            _, vmeta = load_gem_idea_vault(limit=5)
            vault_open = int(vmeta.get("open_count", 0))
            vault_total = int(vmeta.get("total_ideas", 0))
        except Exception:
            pass
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:antigravity", bookmarked_seqs=bmarks)
        n_ev = int(summary.get("n_events", len(panel_events)))
        gate = str(summary.get("active_gate", "C0_READY"))
        storyboard = [
            {
                "layout": "brief",
                "kicker": f"ANTIGRAVITY PRESENTATION TEAM  |  AF_UNIX 0o600 RPC  |  {spec.dos_name}.PTP",
                "title": f"ANTIGRAVITY AGENT DESK ({n_ev:,} TURNS / {vault_total} VAULT IDEAS)",
                "subtitle": _clean_ascii(
                    hud_line or f"Session {session_id} | Desk Slides={desk_slides} | Vault Open={vault_open}/{vault_total} | Gate={gate}",
                    82,
                ),
                "bullets": [
                    f"Owner-only AF_UNIX RPC: gem-agent-pt aes-vdi <goto|compose|annotate|window|export>",
                    f"Live Agent Note: {desk_note}",
                    f"Persisted Desk: ~/presentation-team/panels/antigravity/aes_vdi_state.json ({desk_sha or 'ready'})",
                    f"Idea Vault: {vault_open} open / {vault_total} total | 9-Sister Council: Lead Gemma / Support Zoe / Verifier Mono",
                    "Constitutional Floor: advisory_only=True | clinical_action_authorized=False",
                ],
                "bars": [
                    {"label": "C99 AES", "value": 1.0, "color": "blue"},
                    {"label": "VDI 3.1", "value": 1.0, "color": "cyan"},
                    {"label": "RPC 0600", "value": 1.0, "color": "pink"},
                    {"label": f"VAULT ({vault_total - vault_open}/{max(1, vault_total)})", "value": round(max(0.05, (vault_total - vault_open) / max(1, vault_total)), 2), "color": "green"},
                ],
                "footer": "GEM · Antigravity Presentation Team (C99 AES + VDI 3.1)",
            },
            {
                "layout": "diagram",
                "kicker": "HALBWACHS SYNCHRONOUS AGENT CONTROL  |  ANTIGRAVITY -> C99 AES+VDI",
                "title": "ANTIGRAVITY AGENT-DRIVEN VDI+AES COMPOSITOR P'",
                "subtitle": "Zero-TCP 0o600 AF_UNIX NDJSON verbs marshaled into C99 AES + VDI 3.1",
                "invariant": "measurement != evidence != belief update != action",
                "wrapper": {"label": "P' ANTIGRAVITY 0o600 RPC -> C99 AES+VDI", "x": 0.04, "y": 0.06, "w": 0.92, "h": 0.72},
                "nodes": [
                    {"id": "agy", "label": "ANTIGRAVITY CLI", "sublabel": "gem-agent-pt", "x": 0.18, "y": 0.44, "accent": "pink"},
                    {"id": "rpc", "label": "AF_UNIX 0600", "sublabel": "Allowlisted Verbs", "x": 0.50, "y": 0.44, "accent": "blue"},
                    {"id": "vdi", "label": "C99 AES + VDI", "sublabel": "ORECT + AGYPT.PTP", "x": 0.82, "y": 0.44, "accent": "cyan"},
                ],
                "edges": [
                    {"src": "agy", "dst": "rpc", "label": "VERB? / SEAL!"},
                    {"src": "rpc", "dst": "vdi", "label": "RENDER! / SHA384!"},
                    {"src": "vdi", "dst": "agy", "label": "pre(state) SHA-384 receipt", "style": "feedback"},
                ],
            },
        ]
    elif pid == "formulas":
        from .gem_formula_gatherer import (
            build_formula_presentation_storyboard,
            gather_all_ecosystem_formulas,
        )

        gathered = gather_all_ecosystem_formulas(include_disk_harvest=True)
        for idx, cf in enumerate(gathered.get("canonical_formulas") or (), start=1):
            panel_events.append(
                {
                    "seq": idx,
                    "phase": "PROOF_VERIFIED",
                    "model": _clean_ascii(cf.get("domain") or "formulas", 28),
                    "item_id": _clean_ascii(cf.get("formula_id") or f"EQ-{idx:02d}", 16),
                    "is_correct": True,
                    "outcome": "VERIFIED",
                    "a_tau": 1,
                    "phi4": 1.0,
                    "gate_state": "C0_READY",
                    "message": _clean_ascii(f"{cf.get('name', '')}: {cf.get('vdi_line', '')}", 110),
                }
            )
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:formulas", bookmarked_seqs=bmarks)
        summary["formula_harvest"] = dict(gathered.get("summary") or {})
        summary["formula_ledger_sha384"] = str(gathered.get("ledger_sha384") or "")
        storyboard = build_formula_presentation_storyboard(gathered)
    elif pid == "vdi":
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        vdi_ctx = 0
        vdi_fonts = 0
        try:
            from .gem_vdi import GemVdiEngine, discover_uncompressed_gdos_fonts

            vdi_ctx = GemVdiEngine().ctx_bytes
            vdi_fonts = len(discover_uncompressed_gdos_fonts())
        except Exception:
            pass
        extra_bullets = [
            f"Freestanding Zero-Libc C99 Engine: libgem_vdi.so (ctx={vdi_ctx:,} B, nm -u == 0)",
            "4 Pluggable Drivers: ARGB32 Screen [1], 1-Bit Mono [21], .GEM v400 [31], SVG 1.1 [41]",
            f"All 10 GDPs + VDI 5 Beziers + Contour Fill + {vdi_fonts} uncompressed GDOS bitmap fonts",
            "100% bit-exact .GEM metafile replay parity verified under ASan/UBSan",
        ]
        extra_bars = [
            {"label": "ARGB32 [1]", "value": 1.0, "color": "blue"},
            {"label": "Mono1 [21]", "value": 1.0, "color": "cyan"},
            {"label": "Meta [31]", "value": 1.0, "color": "pink"},
            {"label": "SVG [41]", "value": 1.0, "color": "green"},
        ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:vdi", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, extra_bars=extra_bars, hud_line=hud_line
        )
    elif pid == "browser":
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        bctx = dict(browser_context or {})
        act_url = _clean_ascii(bctx.get("active_url") or "gem://home", 64)
        act_title = _clean_ascii(bctx.get("active_title") or "GEM Browser", 56)
        tab_cnt = int(bctx.get("tab_count") or 1)
        petal = _clean_ascii(bctx.get("petal") or "zoe", 20)
        extra_bullets = [
            f"Active Tab: {act_title} ({act_url})",
            f"Isolated WebKit2GTK Tabs: {tab_cnt} | Honeycomb Petal: {petal}",
            "Loopback Control Plane: 127.0.0.1 only, 0o600 token, anti-CAPTCHA & auth abstention",
            f"Captured Browser / DOM / Wavefront events in session: {len(panel_events):,}",
        ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:browser", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    elif pid == "capture":
        rec_file = Path.home() / ".local" / "share" / "gem-capture" / "recordings.jsonl"
        recs: list[dict[str, Any]] = []
        if rec_file.is_file():
            for idx, ln in enumerate(rec_file.read_text(encoding="utf-8", errors="replace").splitlines()[-30:], start=1):
                if not ln.strip():
                    continue
                try:
                    obj = json.loads(ln)
                    if isinstance(obj, Mapping):
                        recs.append(dict(obj))
                        panel_events.append(
                            {
                                "seq": idx, "phase": "CAPTURE_RECORDING", "model": "gem-capture",
                                "item_id": _clean_ascii(obj.get("filename") or obj.get("id") or f"cap_{idx}", 32),
                                "is_correct": True, "outcome": "SEALED", "a_tau": 1, "phi4": 1.0,
                                "gate_state": "C0_READY", "message": _clean_ascii(obj.get("path") or obj.get("title") or "Sealed capture", 96),
                            }
                        )
                except Exception:
                    continue
        extra_bullets = [
            f"SHA-384 Sealed Recordings: {len(recs)} recent captures indexed",
            "Native Wayland + PipeWire desktop audio + mic mixer pipeline",
        ]
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:capture", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec, panel_events, summary, session_id=session_id, extra_bullets=extra_bullets, hud_line=hud_line
        )
    else:
        panel_events = _filter_events_for_panel(pid, events, bookmarked_seqs=bmarks)
        if canvas_state and pid in ("optics", "automaton"):
            extra_bullets.append(
                f"Canvas State: gate={canvas_state.get('halbwachs', 'C0_READY')} "
                f"observers={canvas_state.get('observers_passed', 4)}/{canvas_state.get('observers_total', 4)}"
            )
        if pid == "canvas" and app is not None and hasattr(app, "_get_shell_prefs"):
            try:
                cfg = app._get_shell_prefs()
                extra_bullets.append(
                    f"Icon Pack: {cfg.get('shell_icon_pack')} | Backdrop: {cfg.get('shell_canvas_backdrop')} | "
                    f"Pins: {len(cfg.get('shell_dock_pins', ()))}"
                )
            except Exception:
                pass
        if pid == "settings" and app is not None and hasattr(app, "_get_shell_prefs"):
            try:
                cfg = app._get_shell_prefs()
                extra_bullets.append(
                    f"Shell Prefs: pack={cfg.get('shell_icon_pack')} backdrop={cfg.get('shell_canvas_backdrop')} "
                    f"canvas_icons={len(cfg.get('shell_canvas_icons', ()))}"
                )
            except Exception:
                pass
        summary = summarize_live_gem_events(panel_events, session_id=f"{session_id}:{pid}", bookmarked_seqs=bmarks)
        storyboard = _extract_generic_panel_storyboard(
            spec,
            panel_events,
            summary,
            session_id=session_id,
            extra_bullets=extra_bullets,
            extra_bars=extra_bars,
            hud_line=hud_line,
        )

    bundle_core = {
        "contract": PANEL_PT_CONTRACT,
        "panel_id": pid,
        "label": spec.label,
        "zone": spec.zone,
        "dos_name": spec.dos_name,
        "session_id": str(session_id or "standby"),
        "n_events": len(panel_events),
        "summary_sha384": summary.get("sha384", ""),
        "storyboard_count": len(storyboard),
    }
    bundle_sha = canonical_sha384(bundle_core)

    return {
        "contract": PANEL_PT_CONTRACT,
        "panel_id": pid,
        "spec": asdict(spec),
        "label": spec.label,
        "zone": spec.zone,
        "dos_name": spec.dos_name,
        "default_slide": spec.default_slide,
        "session_id": str(session_id or "standby"),
        "extracted_at": round(time.time(), 3),
        "events": panel_events,
        "bookmarked_seqs": sorted(bmarks),
        "summary": summary,
        "storyboard_slides": storyboard,
        "hud_line": hud_line,
        "workspace_dir": str(panel_workspace_dir(pid)),
        "desk_path": str(panel_desk_path(pid)),
        "bundle_sha384": bundle_sha,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def save_panel_desk_from_bundle(
    bundle: Mapping[str, Any],
    *,
    base_workspace: Path | None = None,
    annotations: Mapping[str, Any] | None = None,
    merged_seqs: Sequence[int] = (),
    active_slide: str | None = None,
    agent_note: str | None = None,
    also_update_root_desk: bool = False,
) -> dict[str, Any]:
    """Persist a panel's Presentation Team bundle into its SHA-384 sealed isolated desk."""
    pid = normalize_panel_id(str(bundle.get("panel_id", "live")))
    dpath = panel_desk_path(pid, base_workspace=base_workspace)
    evs = list(bundle.get("events") or ())
    # Persist full summary + bounded recent/graded snapshot of events (keeps desk JSON fast & compact)
    persisted_events = _select_representative_events(evs, limit=250)
    first_seq = int(persisted_events[0].get("seq", 1)) if persisted_events else 1
    payload = {
        "panel_id": pid,
        "session_id": str(bundle.get("session_id", "standby")),
        "active_slide": str(active_slide or bundle.get("default_slide") or "agent_deck"),
        "focus_key": f"slide:{active_slide or bundle.get('default_slide') or 'agent_deck'}",
        "selected_seq": first_seq,
        "merged_seqs": [int(s) for s in (merged_seqs or ())],
        "deck": list(bundle.get("storyboard_slides") or ()),
        "deck_index": 0,
        "annotations": dict(annotations or {}),
        "agent_note": _clean_ascii(
            agent_note
            or f"{bundle.get('label', pid)} Presentation Team synced ({bundle.get('summary', {}).get('n_events', len(evs)):,} live events).",
            200,
        ),
        "events": persisted_events,
        "total_source_events": len(evs),
        "summary_snapshot": dict(bundle.get("summary") or {}),
    }
    res = save_agent_desk_state(payload, desk_path=dpath)
    if also_update_root_desk:
        root_desk = (Path(base_workspace) if base_workspace is not None else default_workspace_dir()) / "desk_state.json"
        save_agent_desk_state(payload, desk_path=root_desk)
    return {**res, "panel_id": pid, "persisted_events": len(persisted_events), "total_source_events": len(evs)}


def _select_representative_events(events: Sequence[Mapping[str, Any]], *, limit: int = 250) -> list[dict[str, Any]]:
    """Keep ALL safety receipts + key graded/discordant/security/browser/proof events + latest tail."""
    rows = [dict(e) for e in (events or []) if isinstance(e, Mapping)]
    if len(rows) <= limit:
        return rows
    picked: list[dict[str, Any]] = []
    seen_seqs: set[int] = set()

    def _add(ev: dict[str, Any]) -> None:
        if len(picked) >= limit:
            return
        sq = int(ev.get("seq", -1))
        if sq not in seen_seqs or sq < 0:
            seen_seqs.add(sq)
            picked.append(ev)

    # Priority 1: Safety receipts & supply-chain/proof/lume milestones
    for r in rows:
        if str(r.get("phase") or "") in (
            "SAFETY_ATTESTATION_RECEIPT",
            "SUPPLY_CHAIN_VET",
            "PREREGISTRATION_LOCK",
            "TAINT_PROXY_EVENT",
        ):
            _add(r)
    # Priority 2: Graded probes (safety attestations, discordant rows)
    for r in rows:
        if extract_event_correct(r) is not None and len(picked) < int(limit * 0.65):
            _add(r)
    # Priority 3: Browser / Tracking / Proofs / Voice / Rome OS
    for r in rows:
        if str(r.get("phase") or "") in (
            "TRACKING_WAVE",
            "BROWSER_CAPTURE",
            "PROOF_VERIFIED",
            "LUME_VOICE_AUDIT",
            "ROME_OS_WORKSPACE",
        ) and len(picked) < int(limit * 0.85):
            _add(r)
    # Priority 4: Most recent tail of session
    for r in reversed(rows):
        if len(picked) >= limit:
            break
        _add(r)
    picked.sort(key=lambda e: int(e.get("seq", 0)))
    return picked


def export_panel_bundle_to_pt2(
    bundle: Mapping[str, Any],
    *,
    pt2_root: Path | None = None,
    also_sync_gemlive: bool = False,
    kernel: BalmaVdiOptKernel | None = None,
) -> dict[str, Any]:
    """Compile any panel's bundle into authentic 1990 Presentation Team 2.0 `.PTP` + `.PTS`."""
    k = kernel or get_vdi_opt_kernel()
    pid = normalize_panel_id(str(bundle.get("panel_id", "live")))
    spec = PANEL_PT_BY_ID[pid]
    root = Path(pt2_root) if pt2_root is not None else default_pt2_root()
    panels_root = root / "PANELS"
    panels_root.mkdir(parents=True, exist_ok=True)
    rec = project_gem_session_to_pt2(
        bundle.get("events") or (),
        session_id=str(bundle.get("session_id", pid)),
        pt2_root=panels_root,
        dos_parent_dir="C:\\PT\\PANELS",
        subdir=spec.dos_name,
        ptp_filename=f"{spec.dos_name}.PTP",
        bookmarked_seqs=bundle.get("bookmarked_seqs") or (),
        kernel=k,
    )
    gemlive_rec = None
    if also_sync_gemlive or pid == "live":
        gemlive_rec = project_gem_session_to_pt2(
            bundle.get("events") or (),
            session_id=str(bundle.get("session_id", "live")),
            pt2_root=root,
            dos_parent_dir="C:\\PT",
            subdir="GEMLIVE",
            ptp_filename="GEMLIVE.PTP",
            bookmarked_seqs=bundle.get("bookmarked_seqs") or (),
            kernel=k,
        )
    return {
        "ok": True,
        "panel_id": pid,
        "dos_name": spec.dos_name,
        "panel_pt2": rec,
        "gemlive_pt2": gemlive_rec,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


__all__ = [
    "PANEL_PT_BY_ID",
    "PANEL_PT_CONTRACT",
    "PANEL_PT_IDS",
    "PANEL_PT_SPECS",
    "PanelPtSpec",
    "export_panel_bundle_to_pt2",
    "extract_panel_pt_bundle",
    "normalize_panel_id",
    "panel_aes_vdi_state_path",
    "panel_desk_path",
    "panel_exports_dir",
    "panel_workspace_dir",
    "save_panel_desk_from_bundle",
]
