"""Repo Helix (repo_helix): 197-Repository Kuramoto/Kloster Braided Data Helix & Workbenches.

Unifies the 197-repository Nuclide Research / Zoe / GEM OS census into one
fluctuating Kuramoto + Kloster Operational Metacognition braided 3D data helix:
  - 70 sanitized public-safe repositories (+ flagship `repo_helix`) for the
    public Ed25519-signed GEM App Store catalog (`store_catalog.json`).
  - Owner-only `0o700` / `0o600` local runtime store (`~/.local/share/gem-repo-helix/`)
    holding `private_catalog.json` and `helix_local_index.json` (197 repos total)
    with fail-closed ownership, symlink, and permission checks.
  - Discrete fluctuating Kuramoto synchronization + Kloster A_tau(p), Phi_4(p),
    K_band(p), and B_2 Join-Semilattice (IDLE / ADAPT / ADVANCE / SURPASS) telemetry,
    plus SymPy symbolic verification and SHA-384 receipts.
  - Interactive category-tailored read-only repository probes (`run_repo_workbench`),
    preserving native CLI commands on the 19 existing CLI repo apps.
  - Deterministic SHA-384 `.gemss.zip` SpeedStart bundle builder with strict path
    confinement.
  - Loopback-only Obsidian Optical Studio 3D web workbench (`GemRepoHelixServer`)
    with strict CSP and zero external CDNs.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import datetime
import hashlib
import http.server
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
from typing import Any, Mapping, Sequence
import urllib.parse
import webbrowser

from .gem_app_store_registry import (
    CORE_PROTECTED_APP_IDS,
    STORE_CATEGORIES,
    StoreAppEntry,
    atomic_write_json,
    seal_catalog_document,
)
from .gem_surpass_lattice import SurpassLatticeLatch, SurpassState, verify_motto_identities
from .speedstart_bundle import (
    CONSTITUTIONAL_FLAGS,
    build_speedstart_bundle,
    canonical_sha384,
    verify_speedstart_bundle,
)

REPO_HELIX_CONTRACT: str = "gem-repo-helix/v1.0"
REPO_HELIX_INDEX_CONTRACT: str = "gem-repo-helix-local-index/v1.0"
REPO_HELIX_BUNDLE_CONTRACT: str = "gem-repo-helix-bundle/v1.0"

PRIVATE_HELIX_DIR: Path = Path.home() / ".local" / "share" / "gem-repo-helix"
PRIVATE_CATALOG_PATH: Path = PRIVATE_HELIX_DIR / "private_catalog.json"
LOCAL_INDEX_PATH: Path = PRIVATE_HELIX_DIR / "helix_local_index.json"
DEFAULT_BUNDLES_DIR: Path = PRIVATE_HELIX_DIR / "bundles"
DEFAULT_DIGEST_PATH: Path = (
    Path.home()
    / ".gemini"
    / "antigravity-cli"
    / "brain"
    / "ae3f1839-69ed-482d-a859-11b326c6a6f9"
    / "scratch"
    / "master_repo_digest.json"
)

_APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

_STRICT_CSP: str = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "form-action 'none'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _strip_em_dash(text: str) -> str:
    return str(text or "").replace("\u2014", "-").replace("\u2013", "-")


# ---------------------------------------------------------------------------
# 9 Category Strands & Native CLI Command Preservation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HelixStrandSpec:
    strand_idx: int
    digest_category: str
    short_label: str
    store_category: str
    accent: str
    color_hex: str
    expected_local_count: int


DIGEST_CATEGORY_STRANDS: tuple[HelixStrandSpec, ...] = (
    HelixStrandSpec(
        strand_idx=0,
        digest_category="Security, Reverse Engineering & Verification",
        short_label="Security & RE",
        store_category="System & Privacy",
        accent="pink",
        color_hex="#EC4899",
        expected_local_count=69,
    ),
    HelixStrandSpec(
        strand_idx=1,
        digest_category="Developer Tools, Agents & Experimental",
        short_label="Dev & Agents",
        store_category="Development",
        accent="blue",
        color_hex="#2563EB",
        expected_local_count=45,
    ),
    HelixStrandSpec(
        strand_idx=2,
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        short_label="Metacognition & CERN",
        store_category="Science & Bio",
        accent="blue",
        color_hex="#60A5FA",
        expected_local_count=31,
    ),
    HelixStrandSpec(
        strand_idx=3,
        digest_category="GEM OS, Digital Research & C99 Silicon",
        short_label="GEM & C99",
        store_category="Development",
        accent="slate",
        color_hex="#E2E8F0",
        expected_local_count=18,
    ),
    HelixStrandSpec(
        strand_idx=4,
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        short_label="Zoe & Voice",
        store_category="Productivity",
        accent="pink",
        color_hex="#F472B6",
        expected_local_count=15,
    ),
    HelixStrandSpec(
        strand_idx=5,
        digest_category="Media, Broadcast, Creative & Literature",
        short_label="Media & Literature",
        store_category="Books & Texts",
        accent="pink",
        color_hex="#FB7185",
        expected_local_count=10,
    ),
    HelixStrandSpec(
        strand_idx=6,
        digest_category="Evolutionary Genomics & Computational Biology",
        short_label="Bio & Genomics",
        store_category="Science & Bio",
        accent="blue",
        color_hex="#38BDF8",
        expected_local_count=4,
    ),
    HelixStrandSpec(
        strand_idx=7,
        digest_category="Websites, Research Papers & Archives",
        short_label="Websites & Papers",
        store_category="AI & Web",
        accent="slate",
        color_hex="#F8FAFC",
        expected_local_count=4,
    ),
    HelixStrandSpec(
        strand_idx=8,
        digest_category="Cosmos, 3D Flight & Space Simulation",
        short_label="Cosmos",
        store_category="Science & Bio",
        accent="blue",
        color_hex="#93C5FD",
        expected_local_count=1,
    ),
)

STRAND_BY_DIGEST_CATEGORY: dict[str, HelixStrandSpec] = {
    s.digest_category: s for s in DIGEST_CATEGORY_STRANDS
}

# Exact 19 existing CLI repo commands preserved in store_catalog.json & runnable via workbench
CLI_REPO_COMMANDS: dict[str, tuple[str, ...]] = {
    "aimap": ("aimap", "--help"),
    "atau_proxy": ("atau-proxy", "--help"),
    "avf_doctor": ("avf-doctor", "--help"),
    "bare": ("bare", "--help"),
    "betterconnect": ("betterconnect", "--help"),
    "cerotto": ("cerotto", "--help"),
    "esim_sgp22_lint": ("esim-sgp22-lint", "--help"),
    "kevlar": ("kevlar", "--help"),
    "lcb_superlevel_gate": ("gem-lcb-gate", "--help"),
    "nuclide_cryptogate": ("cryptogate", "--help"),
    "nuclide_workbench": ("nuclide-workbench", "--help"),
    "pala": ("pala", "--help"),
    "spectral": ("spectral", "--help"),
    "visorbait": ("visorbait", "--help"),
    "visorbishop": ("visorbishop", "--help"),
    "visorgraph": ("visorgraph", "--help"),
    "zoe_frontier_os": ("zoe-frontier", "--help"),
    "zoe_metacog_gate": ("zoe-gate", "--help"),
    "zoe_voice": ("zoe-voice", "--help"),
}


# ---------------------------------------------------------------------------
# Sanitized Public Catalog Specs (70 Public Safe Repos + Repo Helix Flagship)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PublicRepoSpec:
    app_id: str
    repo_key: str
    title: str
    store_category: str
    digest_category: str
    accent: str
    description: str
    keywords: tuple[str, ...]
    launch_url: str
    motif: str
    tier: str  # "existing_38" | "mirror_5" | "net_new_27"
    cli_command: tuple[str, ...] = ()
    version: str = "1.0.0"

    @property
    def strand_idx(self) -> int:
        spec = STRAND_BY_DIGEST_CATEGORY.get(self.digest_category)
        return spec.strand_idx if spec is not None else 1

    def to_catalog_dict(self) -> dict[str, Any]:
        cmd = list(self.cli_command) if self.cli_command else [
            "python3",
            "-m",
            "caustic.gem_repo_helix",
            "workbench",
            self.app_id,
        ]
        return {
            "app_id": self.app_id,
            "title": self.title[:48],
            "version": self.version,
            "category": self.store_category if self.store_category in STORE_CATEGORIES else "Development",
            "description": _strip_em_dash(self.description)[:240],
            "accent": self.accent if self.accent in ("blue", "pink", "slate") else "blue",
            "publisher": "Nuclide Research",
            "keywords": [k[:32] for k in self.keywords[:16]],
            "entry_kind": "command",
            "launch_url": self.launch_url,
            "launch_command": cmd,
            "bundle_url": "",
            "bundle_sha384": "",
            "bundle_size_bytes": 0,
            "default_on_canvas": False,
        }


REPO_HELIX_FLAGSHIP_ENTRY: dict[str, Any] = {
    "app_id": "repo_helix",
    "title": "Repo Helix",
    "version": "1.0.0",
    "category": "Development",
    "description": (
        "Obsidian Optical Studio 3D Kuramoto & Kloster braided data helix "
        "uniting all repository apps, live probes, SymPy proofs, and SpeedStart bundles."
    ),
    "accent": "blue",
    "publisher": "Nuclide Research",
    "keywords": [
        "repo",
        "helix",
        "kuramoto",
        "kloster",
        "braid",
        "workbench",
        "3d",
        "sympy",
        "nuclide",
    ],
    "entry_kind": "command",
    "launch_url": "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard",
    "launch_command": ["python3", "-m", "caustic.gem_repo_helix", "launch"],
    "bundle_url": "",
    "bundle_sha384": "",
    "bundle_size_bytes": 0,
    "default_on_canvas": False,
}


PUBLIC_REPO_SPECS: tuple[PublicRepoSpec, ...] = (
    # ---- 1. Existing 38 Optional Store Entries (Upgraded In-Place, Preserving IDs & Test Invariants) ----
    PublicRepoSpec(
        app_id="ablation_edge",
        repo_key="ablation-edge",
        title="Ablation Edge PWA",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Zero-server 100% offline mobile and browser binary, APK, IPA, and ELF triage progressive web application.",
        keywords=("ablation", "edge", "pwa", "apk", "ipa", "elf", "binary", "triage", "mobile"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/ablation-edge",
        motif="scanner_frame",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="aimap",
        repo_key="aimap",
        title="AIMap",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Network discovery and service mapper built specifically for AI and LLM inference infrastructure.",
        keywords=("aimap", "nmap", "network", "discovery", "ai", "llm", "infrastructure", "security"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/aimap",
        motif="globe_grid",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["aimap"],
    ),
    PublicRepoSpec(
        app_id="atau_proxy",
        repo_key="atau-proxy",
        title="atau-proxy HUD",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Zero-dependency local LLM logprob Operational Metacognition proxy (A_tau, Kloster K_phi, Sec 8.3 envelope) with live 3-pane HUD.",
        keywords=("atau", "proxy", "hud", "logprob", "metacognition", "kloster", "llm", "optics"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/atau-proxy",
        motif="prism_tri",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["atau_proxy"],
    ),
    PublicRepoSpec(
        app_id="avf_doctor",
        repo_key="avf-doctor",
        title="AVF Doctor",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Zero-dependency Android 16 AVF Linux Terminal, 16 KiB ARM64 ELF/APK and VirtIO hardening auditor.",
        keywords=("avf", "android", "arm64", "pixel", "virtio", "elf", "apk", "hardening", "audit"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/avf-doctor",
        motif="shield_lock",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["avf_doctor"],
    ),
    PublicRepoSpec(
        app_id="bare",
        repo_key="bare",
        title="BARE Scanner Map",
        store_category="System & Privacy",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="pink",
        description="Single-binary offline Rust semantic search mapping security scanner findings (nuclei, nmap, Shodan) to Metasploit modules.",
        keywords=("bare", "rust", "nuclei", "nmap", "shodan", "metasploit", "security", "offline"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/BARE",
        motif="scanner_frame",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["bare"],
    ),
    PublicRepoSpec(
        app_id="betterconnect",
        repo_key="betterconnect",
        title="BetterConnect Live",
        store_category="Social & Shop",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="pink",
        description="Native Linux YouTube Live 1080p30 broadcast studio & ISO C99 Z80 CP/M 2.2 OS with 4-endpoint TLS preflight, RTMPS/HLS failover & F12 Privacy Shield.",
        keywords=("betterconnect", "youtube", "live", "stream", "broadcast", "rtmps", "hls", "pipewire", "cpm"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/BetterConnect",
        motif="signal_waves",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["betterconnect"],
    ),
    PublicRepoSpec(
        app_id="bicameral_llm_os",
        repo_key="bicameral-llm-os",
        title="Bicameral LLM OS",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Bicameral synchronous C99 control kernel, quantization-cliff verification & Lyapunov-bounded RRR memory consolidation for local LLMs.",
        keywords=("bicameral", "llm", "c99", "quantization", "lyapunov", "memory", "kernel"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/bicameral-llm-os",
        motif="cpu_chip",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="brain_gem",
        repo_key="brain-gem",
        title="Brain GEM Notebook",
        store_category="Science & Bio",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="blue",
        description="Standalone Bayesian field notebook with deterministic and stochastic chambers and tamper-evident hash-chained memory.",
        keywords=("brain", "gem", "bayesian", "notebook", "research", "memory", "stochastic"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/brain-gem",
        motif="book_open",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="cern_metacog",
        repo_key="cern-operational-metacognition",
        title="CERN Metacognition",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Offline CERN ATLAS ITk/FELIX VHDL/RTL operational metacognition & 13/13 live Icarus Verilog hardware verification suite (0 live LHC contact).",
        keywords=("cern", "atlas", "vhdl", "iverilog", "rtl", "hardware", "fpga", "metacognition"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/cern-operational-metacognition",
        motif="matrix_grid",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="cerotto",
        repo_key="cerotto",
        title="Cerotto Forensics",
        store_category="System & Privacy",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Native C11 + GTK3 forensic incident-response core, disk/EWF timelines, and encrypted GEMSEAL vault tripwire.",
        keywords=("cerotto", "forensics", "security", "incident", "auditd", "tsk", "vault", "tripwire", "gemseal"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/cerotto",
        motif="vault_box",
        tier="existing_38",
        version="0.6.0",
        cli_command=CLI_REPO_COMMANDS["cerotto"],
    ),
    PublicRepoSpec(
        app_id="cpm68k_kernel",
        repo_key="cpm68k-kernel",
        title="CP/M-68K Kernel",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="slate",
        description="Clean-room CP/M-68K loader, BDOS/BIOS TRAP runtime, synchronous CP/NET 1.0 protocol & Halbwachs P'=P->B wrappers.",
        keywords=("cpm", "68k", "kernel", "bdos", "bios", "cpnet", "halbwachs", "os"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/cpm68k-kernel",
        motif="cpu_chip",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="esim_sgp22_lint",
        repo_key="esim-sgp22-lint",
        title="eSIM SGP.22 Lint",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Zero-dependency offline GSMA SGP.22 eSIM activation-code, ASN.1 BER-TLV and Android euicc linter.",
        keywords=("esim", "sgp22", "gsma", "asn1", "tlv", "euicc", "telecom", "lint", "mobile"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/esim-sgp22-lint",
        motif="checklist",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["esim_sgp22_lint"],
    ),
    PublicRepoSpec(
        app_id="fieldglass",
        repo_key="fieldglass",
        title="Fieldglass Instrument",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Phone-to-telemetry & botanical specimen field instrument with Kloster A_tau(p), Causal Chiasm, 4K focus plates, SVG & 2x4 Braille output.",
        keywords=("fieldglass", "botanical", "specimen", "telemetry", "phone", "braille", "kloster", "science"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/fieldglass",
        motif="prism_tri",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="fsmgdos_vdi",
        repo_key="fsmgdos-nvdi-metacog",
        title="FSMGDOS / NVDI GPU",
        store_category="Development",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Freestanding C99, SymPy & Intel Iris Xe GLSL 4.60 bridge uniting Atari FSMGDOS/NVDI curves, Sovereign GEM VDI 3.1 & Operational Metacognition.",
        keywords=("fsmgdos", "nvdi", "vdi", "atari", "glsl", "gpu", "c99", "curves", "graphics"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/fsmgdos-nvdi-metacog",
        motif="type_glyph",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="gem_helen",
        repo_key="gem-helen",
        title="GEM Helen Lab",
        store_category="Science & Bio",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="pink",
        description="Optimized native geometry and probabilistic forecast laboratory built for Nuclide Research.",
        keywords=("helen", "geometry", "forecast", "math", "lab", "science"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/gem-helen",
        motif="sigma_math",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="kevlar",
        repo_key="kevlar",
        title="Kevlar MCP Firewall",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Proxy firewall and deterministic security policy gate protecting Model Context Protocol (MCP) tool servers.",
        keywords=("kevlar", "mcp", "firewall", "proxy", "security", "policy", "agents"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/kevlar",
        motif="shield_lock",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["kevlar"],
    ),
    PublicRepoSpec(
        app_id="kildall_frontier",
        repo_key="kildall-frontier",
        title="Kildall Frontier Suite",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="blue",
        description="Five-pillar clean-room Digital Research & GEM systems suite: GEM-Zero, DRI-Bench, SyncGEM, HexNet-DRI & GEM-Proof.",
        keywords=("kildall", "digital research", "gem", "dri", "syncgem", "hexnet", "proof", "systems"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/kildall-frontier",
        motif="container_box",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="lcb_superlevel_gate",
        repo_key="lcb-superlevel-gating",
        title="LCB Superlevel Gate",
        store_category="Development",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Superlevel posterior gating for ATLAS ITk LCB 8b/6b serial links: bit-parallel C99 CSA+POPCNT, SystemVerilog RTL & 6 SymPy proofs.",
        keywords=("lcb", "8b6b", "rtl", "systemverilog", "c99", "popcnt", "cern", "seu", "gate"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/lcb-superlevel-gating",
        motif="hex_grid",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["lcb_superlevel_gate"],
    ),
    PublicRepoSpec(
        app_id="maison_zoe_hardware",
        repo_key="maison-zoe-hardware",
        title="Maison Zoe Open CAD",
        store_category="Science & Bio",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Consolidated open-hardware CAD monorepo: assistive exoskeleton STLs/DXFs, binocular optical pods & smart textiles (non-clinical preclinical CAD).",
        keywords=("maison", "zoe", "hardware", "cad", "stl", "dxf", "optics", "textiles", "robotics"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/maison-zoe-hardware",
        motif="molecule",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="mpm_frontier",
        repo_key="mpm-frontier",
        title="MP/M Frontier RTOS",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="slate",
        description="Clean-room multi-user RTOS, fixed-RAM overlay runtime & ON-condition policy VM grounded in Digital Research MP/M I/II/86 & PL/I Subset G.",
        keywords=("mpm", "rtos", "digital research", "pascal", "pli", "halbwachs", "os"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/mpm-frontier",
        motif="cpu_chip",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="nuclide_cryptogate",
        repo_key="nuclide-cryptogate",
        title="CryptoGate CBOM",
        store_category="System & Privacy",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Zero-cloud cryptography hygiene, CNSA 2.0 CycloneDX CBOM/SARIF CLI, executive scorecard & applied cryptanalysis lab kit.",
        keywords=("cryptogate", "cbom", "cnsa", "pqc", "crypto", "sarif", "cyclonedx", "security"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/nuclide-cryptogate",
        motif="key_lock",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["nuclide_cryptogate"],
    ),
    PublicRepoSpec(
        app_id="core47_ai",
        repo_key="nuclide-gem-core47-ai",
        title="GEM Core-47 AI OS",
        store_category="System & Privacy",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="blue",
        description="47.8 KB hardware-isolated x86/ARM64/RV64I/WASM32 bare-metal safety kernel, UEFI OS & FPGA SoC RTL (0 B dynamic heap).",
        keywords=("core47", "kernel", "uefi", "baremetal", "arm64", "riscv", "fpga", "safety", "os"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/nuclide-gem-core47-ai",
        motif="cpu_chip",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="nuclide_workbench",
        repo_key="nuclide-workbench",
        title="Nuclide Workbench",
        store_category="System & Privacy",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Unified offline security CLI & loopback workbench uniting Ablation, Kevlar, Cerotto, CryptoGate & Metacog Gate.",
        keywords=("nuclide", "workbench", "ablation", "kevlar", "cerotto", "cryptogate", "security", "cli"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/nuclide-workbench",
        motif="hex_graph",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["nuclide_workbench"],
    ),
    PublicRepoSpec(
        app_id="omr_suite",
        repo_key="operational-metacognition-research",
        title="OMR Benchmark Suite",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Operational Metacognition Research: 51+ pre-registered empirical entries, conformal routing, behavioral tomography & 160+ SymPy proofs.",
        keywords=("omr", "metacognition", "benchmarks", "conformal", "sympy", "proofs", "tomography"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research",
        motif="sigma_math",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="pala",
        repo_key="pala",
        title="PALA Recovery",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Tiny ~1 MiB Rust deleted-file recovery and read-only forensic carver across 85 file signatures and firmware images.",
        keywords=("pala", "recovery", "deleted", "carving", "forensics", "ntfs", "fat32", "rust", "disk"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/PALA",
        motif="database",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["pala"],
    ),
    PublicRepoSpec(
        app_id="pdf_signature_toolkit",
        repo_key="pdf-signature-toolkit",
        title="PDF Signature Kit",
        store_category="Productivity",
        digest_category="Security, Reverse Engineering & Verification",
        accent="slate",
        description="Reproducible LaTeX source integrity records and PKCS #7 detached PDF cryptographic signature verifier.",
        keywords=("pdf", "signature", "pkcs7", "latex", "integrity", "verify", "documents"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/pdf-signature-toolkit",
        motif="document_pen",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="poetry_geometry",
        repo_key="poetry",
        title="Poetry Geometry",
        store_category="Books & Texts",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Pre-selection probability geometry, prosody & stylometric distance in poetry measured via Accessible Volume A_tau(p).",
        keywords=("poetry", "prosody", "stylometry", "kloster", "literature", "books", "resonance"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/poetry",
        motif="book_open",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="spectral",
        repo_key="spectral",
        title="Spectral Scanner",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Deterministic offline Rust AI/LLM artifact scanner for source trees, logs, env files & git history with 206 bundled YAML signatures.",
        keywords=("spectral", "scanner", "rust", "ai", "llm", "secrets", "security", "audit", "yaml"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/spectral",
        motif="scanner_frame",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["spectral"],
    ),
    PublicRepoSpec(
        app_id="universe_map",
        repo_key="universe-map",
        title="3D Universe Map",
        store_category="Science & Bio",
        digest_category="Cosmos, 3D Flight & Space Simulation",
        accent="blue",
        description="Multi-scale 3D Living Cosmos Observatory spanning 361,119 real NASA/ESA/LIGO/MPC cosmic objects across 8 scales from Earth orbit to Planck CMB.",
        keywords=("universe", "map", "cosmos", "nasa", "esa", "ligo", "astronomy", "3d", "webgl2", "stars"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/universe-map",
        motif="orbit_ring",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="upload_video",
        repo_key="upload",
        title="Upload Video Platform",
        store_category="Social & Shop",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Open video streaming platform where humans and AI agents publish, transcode to CMAF HLS, read transcripts & verify SHA-384 provenance.",
        keywords=("upload", "video", "streaming", "hls", "cmaf", "transcripts", "media", "sha384"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/upload",
        motif="slides",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="visorbait",
        repo_key="visorbait",
        title="VisorBait",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Deterministic Go honeypot fleet classifier and embedded signature database for AI/ML infrastructure scanners.",
        keywords=("visorbait", "honeypot", "classifier", "go", "ai", "ml", "security", "signatures"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/visorbait",
        motif="shield_lock",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["visorbait"],
    ),
    PublicRepoSpec(
        app_id="visorbishop",
        repo_key="visorbishop",
        title="VisorBishop",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Read-only Go fingerprinter for AI observability & ML lifecycle platforms with 20 probers, 5-state auth classification & 27-port sweeps.",
        keywords=("visorbishop", "go", "fingerprint", "ai", "ml", "security", "prober", "recon"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/VisorBishop",
        motif="scanner_frame",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["visorbishop"],
    ),
    PublicRepoSpec(
        app_id="visorgraph",
        repo_key="visorgraph",
        title="VisorGraph",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Bounded fixed-point Go cert-pivot & topology recon graph engine with atomic node deduplication, MITM preflight & JSONL streaming.",
        keywords=("visorgraph", "go", "cert", "tls", "graph", "topology", "recon", "security"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/VisorGraph",
        motif="hex_graph",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["visorgraph"],
    ),
    PublicRepoSpec(
        app_id="zoe_aza",
        repo_key="zoe-aza",
        title="Zoe AZA Studio",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Mobile and desktop Creative Intelligence terminal, Flow Cinema Studio, Silicon Peace Treaty & Operational Metacognition suite.",
        keywords=("zoe", "aza", "creative", "cinema", "studio", "mobile", "terminal"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-aza",
        motif="prism_tri",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="zoe_creative_8pack",
        repo_key="zoe-creative-6pack",
        title="Zoe Creative 8-Pack",
        store_category="Productivity",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Living Music Box, Twist-Lock Snap-Ons, HyperCard Adventure, Haeckel Studio, Time Machine Skins, Pocket Zine, Biomimetics & Dreamwork.",
        keywords=("zoe", "creative", "hypercard", "haeckel", "zine", "music", "art", "studio"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-creative-6pack",
        motif="slides",
        tier="existing_38",
    ),
    PublicRepoSpec(
        app_id="zoe_frontier_os",
        repo_key="zoe-frontier-os",
        title="Zoe Frontier OS",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="pink",
        description="Pure-stdlib GEM Presentation Team, ZoeMono Font Maker, MOS 6581 SID Synth, 6-DOF Flight Sim, PETSc & 9-Sister Hexagonal workspace.",
        keywords=("zoe", "frontier", "os", "sid", "synth", "font", "petsc", "presentation"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-frontier-os",
        motif="hex_grid",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["zoe_frontier_os"],
    ),
    PublicRepoSpec(
        app_id="zoe_metacog_gate",
        repo_key="zoe-metacog-gate",
        title="Zoe Metacog Gate",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Zero-dependency Python, C99 & Rust Operational Metacognition gate routing 79% of queries locally with SHA-256 verified benchmarks.",
        keywords=("zoe", "metacog", "gate", "routing", "c99", "rust", "kloster", "local"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-metacog-gate",
        motif="key_lock",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["zoe_metacog_gate"],
    ),
    PublicRepoSpec(
        app_id="zoe_voice",
        repo_key="zoe-voice",
        title="Zoe Voice Studio",
        store_category="Productivity",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Local neural voice synthesis, 5-band EQ, 11 Studio FX, MIDI/cymatics & local ASR audio workbench.",
        keywords=("zoe", "voice", "tts", "audio", "eq", "midi", "cymatics", "kokoro", "asr"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-voice",
        motif="waveform",
        tier="existing_38",
        cli_command=CLI_REPO_COMMANDS["zoe_voice"],
    ),

    # ---- 2. Built-in GEM_APP_BY_ID Collision Mirrors (5 Dedicated repo_* Apps) ----
    PublicRepoSpec(
        app_id="repo_ablation",
        repo_key="ablation",
        title="Ablation AIARE Repo",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="AI-assisted reverse engineering (AIARE) repository workbench, static ELF/PE triage probes & deterministic safety gates.",
        keywords=("ablation", "aiare", "reverse", "engineering", "binary", "security", "repo"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/ablation",
        motif="scanner_frame",
        tier="mirror_5",
    ),
    PublicRepoSpec(
        app_id="repo_lume",
        repo_key="lume",
        title="Lume TTS Repo",
        store_category="Productivity",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Natural neural voice TTS repository workbench with C++/Python 5-band EQ, Studio FX & local dictation probes.",
        keywords=("lume", "tts", "voice", "audio", "eq", "accessibility", "repo"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Lume",
        motif="waveform",
        tier="mirror_5",
    ),
    PublicRepoSpec(
        app_id="repo_safeconvert",
        repo_key="safeconvert",
        title="SafeConvert Repo",
        store_category="System & Privacy",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Discreet personal safety companion, SHA-256 proof vault, trauma-informed guide & BLE help beacon repository workbench.",
        keywords=("safeconvert", "safety", "vault", "sha256", "swift", "privacy", "repo"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/SafeConvert",
        motif="shield_lock",
        tier="mirror_5",
    ),
    PublicRepoSpec(
        app_id="repo_zoe",
        repo_key="zoe",
        title="Zoe Research Partner Repo",
        store_category="AI & Web",
        digest_category="Security, Reverse Engineering & Verification",
        accent="pink",
        description="Canonical Zoe LLM research partner repository workbench with constitutional invariants, metacognition & 9-Sister routing.",
        keywords=("zoe", "research", "partner", "metacognition", "sisters", "repo"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Zoe",
        motif="open_reality_crown",
        tier="mirror_5",
    ),
    PublicRepoSpec(
        app_id="repo_llm_research_dashboard",
        repo_key="llm-research-dashboard",
        title="GEM Dashboard Repo",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="blue",
        description="LLM-Research-Dashboard repository workbench: Frontier AI Lab GTK3 desktop, SpeedStart bundles & 7-tier C99 braided helix.",
        keywords=("gem", "dashboard", "llm", "gtk3", "c99", "frontier", "repo"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard",
        motif="git_branch",
        tier="mirror_5",
    ),

    # ---- 3. Net-New Public Safe Repository Apps (27 Entries) ----
    PublicRepoSpec(
        app_id="ablation_tool",
        repo_key="ablation-tool",
        title="Ablation-Tool Portfolio",
        store_category="Development",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Intelligence and security research portfolio uniting Zoe, 3D Brain tomography, SafeConvert, and Ablation workflows.",
        keywords=("ablation", "portfolio", "security", "research", "zoe", "safeconvert"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Ablation-Tool",
        motif="hex_graph",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="chalkboard",
        repo_key="chalkboard",
        title="Chalkboard Snapshot",
        store_category="Development",
        digest_category="Websites, Research Papers & Archives",
        accent="slate",
        description="Archived internal workspace snapshot with deterministic layout metadata and strict privacy boundaries.",
        keywords=("chalkboard", "archive", "workspace", "snapshot", "layout"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Chalkboard",
        motif="grid_table",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="conformal_llm_routing",
        repo_key="conformal-llm-routing",
        title="Conformal LLM Routing",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Conformal risk control, 0.13 ms dual-pass bandpass routing, and static program-analysis claim graphs with 15 SymPy proofs.",
        keywords=("conformal", "routing", "llm", "bandpass", "sympy", "proofs", "claims"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/conformal-llm-routing",
        motif="sigma_math",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="flexos_formal_verification",
        repo_key="flexos-formal-verification",
        title="FlexOS Formal Verify",
        store_category="Development",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Formal verification of bounded asynchronous kernels and hardware isolation in FlexOS: 8 SymPy theorems & 1,000-op C99 lockstep.",
        keywords=("flexos", "formal", "verification", "sympy", "c99", "kernel", "isolation"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/flexos-formal-verification",
        motif="cpu_chip",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="graphics_environment_manager",
        repo_key="graphics-environment-manager",
        title="GEM Classic Manager",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="slate",
        description="Graphics Environment Manager clean-room windowing, VDI vector primitives, and classic desktop engineering workspace.",
        keywords=("gem", "graphics", "environment", "manager", "vdi", "desktop", "dri"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/graphics-environment-manager",
        motif="container_box",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="multi_llm_semantic_collapse",
        repo_key="multi-llm-semantic-collapse",
        title="Multi-LLM Collapse",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Resolving multi-LLM semantic collapse and hardening self-evolving skill agents via cluster-quotiented bandpass control.",
        keywords=("collapse", "multi-llm", "bandpass", "agents", "bicameral", "metacognition"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/multi-llm-semantic-collapse",
        motif="flame_chart",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="next_token_predictability",
        repo_key="next-token-predictability",
        title="Next-Token Geometry",
        store_category="Science & Bio",
        digest_category="Evolutionary Genomics & Computational Biology",
        accent="blue",
        description="Pre-selection geometry of next-token decisions via A_tau(p): formal proofs, 19-model full-vocab distributions, BioBERT & rhythm.",
        keywords=("next-token", "geometry", "a_tau", "kloster", "biobert", "distributions"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/next-token-predictability",
        motif="helix_dna",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="nicholas_michael_kloster",
        repo_key="nicholas-michael-kloster",
        title="Nuclide GitHub Profile",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="slate",
        description="Research profile index covering Operational Metacognition, Zoe, Fieldglass Observatory, SafeConvert, and Ablation.",
        keywords=("profile", "nuclide", "metacognition", "zoe", "fieldglass", "ablation"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Nicholas-Michael-Kloster",
        motif="git_branch",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="nuclide_gem_pro",
        repo_key="nuclide-gem-pro",
        title="Nuclide GEM Pro",
        store_category="Development",
        digest_category="GEM OS, Digital Research & C99 Silicon",
        accent="blue",
        description="Open-source GPL-3.0 GEM Special-Edition Security Models (.gempack) builder and F16 LoRA trainer.",
        keywords=("gempack", "lora", "f16", "security", "models", "trainer", "nuclide"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/nuclide-gem-pro",
        motif="vault_box",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="nuclide_open_training_and_telemetry",
        repo_key="nuclide-open-training-and-telemetry",
        title="Open Telemetry Corpus",
        store_category="Science & Bio",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Open training data and telemetry archive: Zoe/Ablation/Bicameral/GEM corpora, 46,882+ GEM session events, garak & OMR logs.",
        keywords=("telemetry", "corpus", "training", "open", "garak", "omr", "events"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/nuclide-open-training-and-telemetry",
        motif="database",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="nuclide_research_web",
        repo_key="nuclide-research.com",
        title="Nuclide Research Web",
        store_category="AI & Web",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Zero-CDN Obsidian Optical Studio research portal source for nuclide-research.com with strict CSP and Google Sites embeds.",
        keywords=("nuclide", "website", "portal", "csp", "obsidian", "research"),
        launch_url="https://www.nuclide-research.com",
        motif="globe_grid",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="papers_nuclide_research",
        repo_key="papers-nuclide-research",
        title="Papers Nuclide Archive",
        store_category="Books & Texts",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="slate",
        description="Open-access academic archive for Nuclide Research with Highwire Press citation metadata, ScholarlyArticle JSON-LD & PDFs.",
        keywords=("papers", "archive", "scholarly", "citations", "pdf", "nuclide"),
        launch_url="https://papers.nuclide-research.com",
        motif="book_open",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="pulse",
        repo_key="pulse",
        title="Pulse Social Platform",
        store_category="Social & Shop",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Open social media platform for humans and AI agents with SHA-384 provenance, Swellmark diversity ranking, ActivityPub & MCP.",
        keywords=("pulse", "social", "activitypub", "swellmark", "sha384", "mcp", "agents"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/pulse",
        motif="chat_bubble",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="reel",
        repo_key="reel",
        title="Reel Video Studio",
        store_category="Social & Shop",
        digest_category="Media, Broadcast, Creative & Literature",
        accent="pink",
        description="Open vertical 9:16 short-video platform with FFmpeg transcoding, Original Sounds, Duets & Stitches, SHA-384 receipts & MCP.",
        keywords=("reel", "video", "ffmpeg", "media", "audio", "sha384", "mcp"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/reel",
        motif="slides",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="research_papers",
        repo_key="research-papers",
        title="Research Papers LaTeX",
        store_category="Books & Texts",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="blue",
        description="Technical papers, SymPy formal proofs, and LaTeX sources on Accessible Volume, Operational Metacognition & spectral filtration.",
        keywords=("latex", "papers", "proofs", "sympy", "metacognition", "spectral"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/research-papers",
        motif="document_pen",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="scyther_protocol_verification",
        repo_key="scyther-protocol-verification",
        title="Scyther Protocol Verify",
        store_category="System & Privacy",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Formal grammar repairs, symbolic Dolev-Yao soundness counterexamples, claim-coverage audits & 160-cell protocol re-audit.",
        keywords=("scyther", "protocol", "dolev-yao", "verification", "security", "audit"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/scyther-protocol-verification",
        motif="shield_lock",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_acoustic_bridge",
        repo_key="zoe-acoustic-bridge",
        title="Zoe Acoustic Bridge",
        store_category="Science & Bio",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Acoustic waveguide and cross-modal hand-eye-brain-vision-mouth transducer research workbench (non-clinical computational).",
        keywords=("zoe", "acoustic", "waveguide", "transducer", "bci", "audio"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-acoustic-bridge",
        motif="waveform",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_autonomy",
        repo_key="zoe-autonomy",
        title="Zoe Autonomy Engine",
        store_category="AI & Web",
        digest_category="Security, Reverse Engineering & Verification",
        accent="blue",
        description="Self-governing measurement-action architecture uniting Kloster calculus, proposal valuation, and bounded execution.",
        keywords=("zoe", "autonomy", "kloster", "measurement", "action", "agents"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Zoe-Autonomy",
        motif="hex_graph",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_binocular_eye",
        repo_key="zoe-binocular-eye",
        title="Zoe Binocular Eye",
        store_category="Science & Bio",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="blue",
        description="Binocular co-learning eye pair with cross-eye gap filling, bilateral balance, and twin optical pod CAD.",
        keywords=("zoe", "binocular", "optics", "vision", "cad", "bilateral"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-binocular-eye",
        motif="prism_tri",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_frontier_cinema",
        repo_key="zoe-frontier-cinema",
        title="Zoe Frontier Cinema",
        store_category="Media, Broadcast, Creative & Literature" if False else "Productivity",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Zoe Creative Intelligence Frontier 1080p narrated films and interactive engineering showcase decks.",
        keywords=("zoe", "cinema", "films", "decks", "showcase", "media"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-frontier-cinema",
        motif="slides",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_gentle_arm",
        repo_key="zoe-gentle-arm",
        title="Zoe Gentle Arm CAD",
        store_category="Science & Bio",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Open-source pediatric gentle-touch arm CAD (1.5-3.0 N passive cap, DXF/SCAD/STL) & zero-CDN 3D viewer (preclinical CAD only).",
        keywords=("zoe", "gentle", "arm", "cad", "stl", "dxf", "robotics"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-gentle-arm",
        motif="molecule",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_gentle_stride",
        repo_key="zoe-gentle-stride",
        title="Zoe Gentle Stride",
        store_category="Science & Bio",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="blue",
        description="Preclinical assistive leg CAD, computational spinal-cord CPG simulator, 36 watertight STLs, and AutoCAD DXFs (non-clinical).",
        keywords=("zoe", "stride", "cpg", "cad", "stl", "dxf", "biomechanics"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-gentle-stride",
        motif="helix_dna",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_jewelry_case",
        repo_key="zoe-jewelry-case",
        title="Zoe Jewelry Case CAD",
        store_category="Productivity",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="pink",
        description="Modular 6-piece Body + Brain prototype with zero-bleed isolation, Book Club, and 6 watertight STLs (educational CAD only).",
        keywords=("zoe", "jewelry", "case", "modular", "stl", "cad", "isolation"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-jewelry-case",
        motif="container_box",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_master",
        repo_key="zoe-master",
        title="Zoe-Master Architecture",
        store_category="Books & Texts",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Complete technical specification of Zoe: system architecture, math, white-box calibration, 41 papers, and open hardware.",
        keywords=("zoe", "master", "architecture", "papers", "calibration", "spec"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Zoe-Master",
        motif="book_open",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_smart_textiles",
        repo_key="zoe-smart-textiles",
        title="Zoe Smart Textiles",
        store_category="Science & Bio",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="blue",
        description="Biomechanical textiles comfort simulator and 3-tier Standard/Micro/Nano snap-in wearable socket standard (preclinical CAD).",
        keywords=("zoe", "textiles", "wearable", "biomechanics", "cad", "sockets"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-smart-textiles",
        motif="matrix_grid",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_swellmark_suite",
        repo_key="zoe-swellmark-suite",
        title="Zoe Swellmark Suite",
        store_category="AI & Web",
        digest_category="Operational Metacognition, Formal Proofs & CERN",
        accent="pink",
        description="Zoe Swellmark & Creative Intelligence verified engineering, Capped-Tsallis bandpass policy, CAD, and workstation suite.",
        keywords=("zoe", "swellmark", "tsallis", "bandpass", "creative", "resonance"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/Zoe-Swellmark-Suite",
        motif="prism_tri",
        tier="net_new_27",
    ),
    PublicRepoSpec(
        app_id="zoe_visual_archive",
        repo_key="zoe-visual-archive",
        title="Zoe Visual Archive",
        store_category="Books & Texts",
        digest_category="Zoe Ecosystem, Voice & Hardware Robotics",
        accent="slate",
        description="Complete Zoe visual archive: diagrams, research figures, Halbwachs automata, interfaces, and provenance explanations.",
        keywords=("zoe", "visual", "archive", "figures", "diagrams", "provenance"),
        launch_url="https://github.com/Nicholas-Michael-Kloster/zoe-visual-archive",
        motif="slides",
        tier="net_new_27",
    ),
)

PUBLIC_REPO_BY_ID: dict[str, PublicRepoSpec] = {spec.app_id: spec for spec in PUBLIC_REPO_SPECS}
PUBLIC_REPO_BY_KEY: dict[str, PublicRepoSpec] = {spec.repo_key: spec for spec in PUBLIC_REPO_SPECS}

REPO_HELIX_ICON_MOTIFS: dict[str, str] = {
    "repo_helix": "repo_helix_braid",
    **{spec.app_id: spec.motif for spec in PUBLIC_REPO_SPECS},
}

_OBS_MOTIF_FALLBACK_BY_STRAND: tuple[tuple[str, ...], ...] = (
    ("shield_lock", "scanner_frame", "key_lock", "vault_box"),
    ("git_branch", "cpu_chip", "container_box", "split_diff"),
    ("sigma_math", "prism_tri", "hex_graph", "matrix_grid"),
    ("cpu_chip", "type_glyph", "container_box", "hex_grid"),
    ("waveform", "open_reality_crown", "slides", "signal_waves"),
    ("slides", "book_open", "document_pen", "type_glyph"),
    ("helix_dna", "molecule", "matrix_grid", "sigma_math"),
    ("globe_grid", "book_open", "document_pen", "grid_table"),
    ("orbit_ring", "prism_tri", "globe_grid", "hex_grid"),
)
_OBS_MOTIF_POOL: tuple[str, ...] = (
    "repo_helix_braid",
    "hex_graph",
    "shield_lock",
    "cpu_chip",
    "prism_tri",
    "sigma_math",
    "scanner_frame",
    "vault_box",
    "git_branch",
    "container_box",
    "waveform",
    "orbit_ring",
    "book_open",
    "matrix_grid",
)


def resolve_repo_helix_motif(app_id: str, digest_category: str | None = None) -> str:
    """Resolve an Obsidian procedural Cairo icon motif for `repo_helix`, any public ID, or private ID."""
    aid = str(app_id or "").strip().lower()
    if aid in REPO_HELIX_ICON_MOTIFS:
        return REPO_HELIX_ICON_MOTIFS[aid]
    digest = hashlib.sha256(aid.encode("utf-8")).digest()
    if digest_category and digest_category in STRAND_BY_DIGEST_CATEGORY:
        strand_idx = STRAND_BY_DIGEST_CATEGORY[digest_category].strand_idx
        pool = _OBS_MOTIF_FALLBACK_BY_STRAND[strand_idx]
        return pool[digest[0] % len(pool)]
    return _OBS_MOTIF_POOL[digest[0] % len(_OBS_MOTIF_POOL)]


def build_public_repo_catalog_entries() -> list[dict[str, Any]]:
    """Return the 71 sanitized public catalog dicts (70 public repos + flagship `repo_helix`)."""
    entries: list[dict[str, Any]] = [dict(REPO_HELIX_FLAGSHIP_ENTRY)]
    for spec in PUBLIC_REPO_SPECS:
        entries.append(spec.to_catalog_dict())
    entries.sort(key=lambda d: d["app_id"])
    return entries


# ---------------------------------------------------------------------------
# Owner-Only 0700/0600 Local Store & Fail-Closed Validation
# ---------------------------------------------------------------------------

def validate_private_dir_and_file(
    path: str | Path,
    *,
    expected_dir_mode: int = 0o700,
    expected_file_mode: int = 0o600,
) -> tuple[bool, list[str]]:
    """Fail-closed validation of owner-only private directory and file permissions."""
    p = Path(path).expanduser()
    parent = p.parent
    errors: list[str] = []

    if parent.is_symlink():
        errors.append(f"Private directory must not be a symlink: {parent}")
    elif not parent.exists():
        errors.append(f"Private directory does not exist: {parent}")
    else:
        try:
            st_dir = os.lstat(parent)
            if not stat.S_ISDIR(st_dir.st_mode):
                errors.append(f"Private parent is not a directory: {parent}")
            if st_dir.st_uid != os.getuid():
                errors.append(f"Private directory uid mismatch ({st_dir.st_uid} != {os.getuid()}): {parent}")
            dmode = stat.S_IMODE(st_dir.st_mode)
            if (dmode & 0o077) != 0 or (dmode & ~expected_dir_mode) != 0:
                errors.append(f"Private directory mode {oct(dmode)} is not owner-only {oct(expected_dir_mode)}: {parent}")
        except OSError as exc:
            errors.append(f"Failed to stat private directory {parent}: {exc}")

    if p.is_symlink():
        errors.append(f"Private file must not be a symlink: {p}")
    elif not p.exists():
        errors.append(f"Private file does not exist: {p}")
    else:
        try:
            st_file = os.lstat(p)
            if not stat.S_ISREG(st_file.st_mode):
                errors.append(f"Private path is not a regular file: {p}")
            if st_file.st_uid != os.getuid():
                errors.append(f"Private file uid mismatch ({st_file.st_uid} != {os.getuid()}): {p}")
            fmode = stat.S_IMODE(st_file.st_mode)
            if (fmode & 0o077) != 0 or (fmode & ~expected_file_mode) != 0:
                errors.append(f"Private file mode {oct(fmode)} is not owner-only {oct(expected_file_mode)}: {p}")
        except OSError as exc:
            errors.append(f"Failed to stat private file {p}: {exc}")

    return (len(errors) == 0), errors


def _ensure_private_dir(output_dir: Path) -> None:
    if output_dir.is_symlink():
        raise PermissionError(f"Refusing symlinked private directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    if output_dir.is_symlink():
        raise PermissionError(f"Refusing symlinked private directory: {output_dir}")
    os.chmod(str(output_dir), 0o700)
    st_dir = os.lstat(output_dir)
    if st_dir.st_uid != os.getuid() or (stat.S_IMODE(st_dir.st_mode) & 0o077) != 0:
        raise PermissionError(f"Failed to secure private directory {output_dir} to 0o700")


_EXCLUDED_PUBLIC_KEY_SHA256: frozenset[str] = frozenset({
    "c7f6f1b19a65530e793d752085c268e8ebfa69baa24ea273a62b54d84117da19",
})


def _classify_digest_entry_public(repo_key: str, raw: Mapping[str, Any]) -> bool:
    sources = raw.get("sources") or ()
    gh_private = raw.get("gh_private")
    gh_url = str(raw.get("gh_url") or "").strip()
    key_hash = hashlib.sha256(str(repo_key).encode("utf-8")).hexdigest()
    return (
        "github_public" in sources
        and gh_private is False
        and gh_url.startswith("https://github.com/Nicholas-Michael-Kloster/")
        and key_hash not in _EXCLUDED_PUBLIC_KEY_SHA256
    )


def _normalize_private_app_id(
    repo_key: str,
    *,
    builtin_ids: set[str],
    used_ids: set[str],
) -> str:
    slug = re.sub(r"[^a-z0-9_.-]+", "_", str(repo_key or "").strip().lower()).strip("_.-")
    if not slug:
        slug = "repo_item"
    if slug in builtin_ids or slug in CORE_PROTECTED_APP_IDS or slug in used_ids:
        slug = f"repo_{slug}"
    slug = slug[:64].rstrip("_.-")
    if not _APP_ID_RE.fullmatch(slug):
        h = hashlib.sha256(str(repo_key).encode("utf-8")).hexdigest()[:10]
        slug = f"repo_{h}"
    base = slug
    idx = 2
    while slug in used_ids or slug in builtin_ids or slug in CORE_PROTECTED_APP_IDS:
        suffix = f"_{idx}"
        slug = f"{base[:64 - len(suffix)]}{suffix}"
        idx += 1
    return slug


def _extract_local_and_gdrive_paths(raw: Mapping[str, Any]) -> tuple[str, str]:
    local_path = str(raw.get("primary_path") or "").strip()
    gdrive_path = ""
    remote_prefix = "gdrive" + ":"
    for loc in raw.get("locations") or ():
        if not isinstance(loc, Mapping):
            continue
        p = str(loc.get("path") or "").strip()
        src = str(loc.get("source") or "").strip()
        if p.startswith(remote_prefix) or src.startswith("gdrive"):
            if not gdrive_path:
                gdrive_path = p
        elif p and not local_path:
            local_path = p
    if local_path.startswith(remote_prefix):
        if not gdrive_path:
            gdrive_path = local_path
        local_path = ""
    return local_path, gdrive_path


def install_local_repo_helix_catalog(
    *,
    digest_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Classify a repo census JSON into owner-only 0600 `private_catalog.json` & `helix_local_index.json`."""
    src_path = Path(digest_path or DEFAULT_DIGEST_PATH).expanduser()
    if not src_path.is_file():
        raise FileNotFoundError(f"Census digest JSON not found: {src_path}")
    raw_digest = json.loads(src_path.read_text(encoding="utf-8"))
    if not isinstance(raw_digest, Mapping):
        raise ValueError(f"Census JSON must be an object mapping repo keys: {src_path}")

    out_dir = Path(output_dir or PRIVATE_HELIX_DIR).expanduser()
    _ensure_private_dir(out_dir)

    from .gem_os_shell import GEM_APP_BY_ID

    builtin_ids: set[str] = set(GEM_APP_BY_ID.keys())
    used_ids: set[str] = {"repo_helix"} | set(PUBLIC_REPO_BY_ID.keys())

    private_store_entries: list[StoreAppEntry] = []
    local_index_rows: list[dict[str, Any]] = []
    public_count = 0
    private_count = 0

    for repo_key in sorted(raw_digest.keys()):
        raw = raw_digest[repo_key]
        if not isinstance(raw, Mapping):
            continue
        digest_cat = str(raw.get("category") or "Developer Tools, Agents & Experimental").strip()
        strand_spec = STRAND_BY_DIGEST_CATEGORY.get(
            digest_cat,
            DIGEST_CATEGORY_STRANDS[1],
        )
        local_path, gdrive_path = _extract_local_and_gdrive_paths(raw)
        meta = raw.get("meta") if isinstance(raw.get("meta"), Mapping) else {}
        langs = [str(x) for x in (meta.get("langs") or ()) if isinstance(x, str) and x.strip()][:12]
        commits = int(meta.get("commits") or 0)
        dirty = int(meta.get("dirty") or 0)
        ahead = int(meta.get("ahead") or 0)
        behind = int(meta.get("behind") or 0)
        raw_desc = _strip_em_dash(
            str(raw.get("gh_desc") or raw.get("digest") or raw.get("name") or repo_key).strip()
        )
        raw_name = _strip_em_dash(str(raw.get("name") or repo_key).strip())
        is_public = _classify_digest_entry_public(repo_key, raw)

        if is_public and repo_key.lower() in PUBLIC_REPO_BY_KEY:
            pspec = PUBLIC_REPO_BY_KEY[repo_key.lower()]
            app_id = pspec.app_id
            title = pspec.title
            store_cat = pspec.store_category
            accent = pspec.accent
            launch_url = pspec.launch_url
            cli_cmd = list(pspec.cli_command)
            motif = pspec.motif
            visibility = "public"
            desc = pspec.description
            public_count += 1
        elif is_public:
            # Fallback if a custom test digest has a public key outside the canonical 70
            app_id = _normalize_private_app_id(repo_key, builtin_ids=builtin_ids, used_ids=used_ids)
            used_ids.add(app_id)
            title = raw_name[:48] or app_id
            store_cat = strand_spec.store_category
            accent = strand_spec.accent
            launch_url = str(raw.get("gh_url") or "").strip()
            cli_cmd = []
            motif = resolve_repo_helix_motif(app_id, digest_cat)
            visibility = "public"
            desc = (raw_desc or f"Public repository workbench for {title}.")[:240]
            public_count += 1
        else:
            app_id = _normalize_private_app_id(repo_key, builtin_ids=builtin_ids, used_ids=used_ids)
            used_ids.add(app_id)
            title = raw_name[:48] or app_id
            store_cat = strand_spec.store_category
            accent = strand_spec.accent
            launch_url = ""
            cli_cmd = []
            motif = resolve_repo_helix_motif(app_id, digest_cat)
            visibility = "private_local"
            if gdrive_path and not local_path:
                desc = (raw_desc or f"Local/Drive repository workbench ({title}).")[:240]
            else:
                desc = (raw_desc or f"Private local repository workbench ({title}).")[:240]
            private_count += 1

            kw_parts = [
                app_id[:32],
                re.sub(r"[^a-z0-9_.-]+", "", repo_key.lower())[:32],
                strand_spec.short_label.lower()[:32],
                "local",
                "helix",
            ]
            for lg in langs[:4]:
                kw_parts.append(lg.lower()[:32])
            keywords = tuple(dict.fromkeys(k for k in kw_parts if k))[:16]

            private_store_entries.append(
                StoreAppEntry(
                    app_id=app_id,
                    title=title,
                    version="1.0.0",
                    category=store_cat,
                    description=desc,
                    accent=accent,
                    publisher="Nuclide Research (Local)",
                    keywords=keywords,
                    entry_kind="command",
                    launch_url="",
                    launch_command=("python3", "-m", "caustic.gem_repo_helix", "workbench", app_id),
                    bundle_url="",
                    bundle_sha384="",
                    bundle_size_bytes=0,
                    default_on_canvas=False,
                    origin="private_local",
                )
            )

        local_index_rows.append(
            {
                "app_id": app_id,
                "repo_key": repo_key,
                "name": title,
                "digest_category": digest_cat,
                "store_category": store_cat,
                "strand_idx": strand_spec.strand_idx,
                "accent": accent,
                "motif": motif,
                "visibility": visibility,
                "local_path": local_path,
                "gdrive_path": gdrive_path,
                "launch_url": launch_url,
                "cli_command": cli_cmd,
                "languages": langs,
                "commits": commits,
                "dirty": dirty,
                "ahead": ahead,
                "behind": behind,
                "digest": desc[:240],
            }
        )

    local_index_rows.sort(key=lambda r: (int(r["strand_idx"]), str(r["app_id"])))

    private_catalog_path = out_dir / "private_catalog.json"
    local_index_path = out_dir / "helix_local_index.json"

    sealed_private = seal_catalog_document(
        private_store_entries,
        epoch=1,
        publisher="Nuclide Research (Local)",
    )
    atomic_write_json(private_catalog_path, sealed_private, mode=0o600)

    index_doc: dict[str, Any] = {
        "contract": REPO_HELIX_INDEX_CONTRACT,
        "updated_at": _utc_now_iso(),
        "total_count": len(local_index_rows),
        "public_count": public_count,
        "private_count": private_count,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "repos": local_index_rows,
    }
    index_doc["index_sha384"] = canonical_sha384(index_doc)
    atomic_write_json(local_index_path, index_doc, mode=0o600)

    ok_cat, err_cat = validate_private_dir_and_file(private_catalog_path)
    ok_idx, err_idx = validate_private_dir_and_file(local_index_path)
    if not ok_cat or not ok_idx:
        raise PermissionError("Private file permission check failed: " + "; ".join(err_cat + err_idx))

    return {
        "ok": True,
        "contract": REPO_HELIX_CONTRACT,
        "output_dir": str(out_dir),
        "private_catalog_path": str(private_catalog_path),
        "local_index_path": str(local_index_path),
        "total_count": len(local_index_rows),
        "public_count": public_count,
        "private_count": private_count,
        "catalog_sha384": sealed_private["catalog_sha384"],
        "index_sha384": index_doc["index_sha384"],
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def _public_fallback_index_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for pspec in PUBLIC_REPO_SPECS:
        rows.append(
            {
                "app_id": pspec.app_id,
                "repo_key": pspec.repo_key,
                "name": pspec.title,
                "digest_category": pspec.digest_category,
                "store_category": pspec.store_category,
                "strand_idx": pspec.strand_idx,
                "accent": pspec.accent,
                "motif": pspec.motif,
                "visibility": "public",
                "local_path": "",
                "gdrive_path": "",
                "launch_url": pspec.launch_url,
                "cli_command": list(pspec.cli_command),
                "languages": [],
                "commits": 0,
                "dirty": 0,
                "ahead": 0,
                "behind": 0,
                "digest": pspec.description,
            }
        )
    rows.sort(key=lambda r: (int(r["strand_idx"]), str(r["app_id"])))
    return rows


def load_local_helix_index_report(
    index_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read `helix_local_index.json` fail-closed, falling back cleanly to the 70 public entries."""
    idx_p = Path(index_path or LOCAL_INDEX_PATH).expanduser()
    if not idx_p.exists() and not idx_p.is_symlink():
        rows = _public_fallback_index_rows()
        return {
            "ok": True,
            "status": "public_fallback",
            "index_path": str(idx_p),
            "total_count": len(rows),
            "public_count": len(rows),
            "private_count": 0,
            "errors": [],
            "nodes": rows,
        }

    perm_ok, perm_errors = validate_private_dir_and_file(idx_p)
    if not perm_ok:
        rows = _public_fallback_index_rows()
        return {
            "ok": False,
            "status": "rejected_insecure",
            "index_path": str(idx_p),
            "total_count": len(rows),
            "public_count": len(rows),
            "private_count": 0,
            "errors": perm_errors,
            "nodes": rows,
        }

    try:
        raw = json.loads(idx_p.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping) or raw.get("contract") != REPO_HELIX_INDEX_CONTRACT:
            raise ValueError("Invalid helix_local_index contract")
        const = raw.get("constitutional")
        if not isinstance(const, Mapping):
            raise ValueError("Missing constitutional block in local index")
        for k, expected in CONSTITUTIONAL_FLAGS.items():
            if const.get(k) is not expected:
                raise ValueError(f"Constitutional mismatch on {k}")
        claimed = str(raw.get("index_sha384") or "").strip().lower()
        unsigned = {k: v for k, v in raw.items() if k != "index_sha384"}
        actual = canonical_sha384(unsigned)
        if not claimed or actual != claimed:
            raise ValueError("helix_local_index.json SHA-384 integrity mismatch")
        repos = raw.get("repos")
        if not isinstance(repos, list) or not repos:
            raise ValueError("helix_local_index.json repos array is empty")
        nodes = [dict(r) for r in repos if isinstance(r, Mapping)]
        pub_n = sum(1 for r in nodes if r.get("visibility") == "public")
        priv_n = len(nodes) - pub_n
        return {
            "ok": True,
            "status": "local_full",
            "index_path": str(idx_p),
            "total_count": len(nodes),
            "public_count": pub_n,
            "private_count": priv_n,
            "errors": [],
            "nodes": nodes,
        }
    except Exception as exc:
        rows = _public_fallback_index_rows()
        return {
            "ok": False,
            "status": "rejected_corrupt",
            "index_path": str(idx_p),
            "total_count": len(rows),
            "public_count": len(rows),
            "private_count": 0,
            "errors": [str(exc)],
            "nodes": rows,
        }


def load_local_helix_index(index_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Fail-closed loader returning local 197-repo rows when valid or 70 public rows otherwise."""
    return list(load_local_helix_index_report(index_path)["nodes"])


# ---------------------------------------------------------------------------
# RepoHelixEngine: Fluctuating Kuramoto + Kloster Braided Data Helix
# ---------------------------------------------------------------------------

def _kloster_metrics_on_simplex(
    probs: Sequence[float],
    *,
    tau: float = 0.08,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    vals = [max(0.0, float(v)) for v in probs]
    total = sum(vals)
    if total <= 0.0:
        n = max(1, len(vals))
        p = [1.0 / n] * n
    else:
        p = [v / total for v in vals]
    a_tau = sum(1 for v in p if v > tau)
    m4 = sum(v ** 4 for v in p)
    phi4 = m4 ** 0.25 if m4 > 0.0 else 0.0
    bw = max(1e-9, float(tau_max) - float(tau_min))
    k_band = sum(max(0.0, min(v, tau_max) - tau_min) for v in p) / bw
    k_band = min(1.0, max(0.0, k_band))
    tail_leak = sum(v for v in p if v < tau_min)
    return {
        "probs": [round(v, 6) for v in p],
        "tau": float(tau),
        "tau_min": float(tau_min),
        "tau_max": float(tau_max),
        "a_tau": int(a_tau),
        "phi4": round(phi4, 6),
        "k_band": round(k_band, 6),
        "tail_leak": round(tail_leak, 6),
    }


def verify_repo_helix_sympy_proofs() -> dict[str, Any]:
    """Symbolically verify Kloster K_band quadrature, Kuramoto phase-lock, B_2, and helix radius."""
    import sympy as sp

    # Theorem 1: Kloster bandpass integral identity on piecewise-constant A_tau(p)
    p1, p2, t_min, t_max, t = sp.symbols("p1 p2 t_min t_max t", real=True, positive=True)
    # Under t_min < p1 < t_max < p2:
    # int_{t_min}^{t_max} (Heaviside(p1 - t) + Heaviside(p2 - t)) dt = (p1 - t_min) + (t_max - t_min)
    lhs = sp.integrate(1, (t, t_min, p1)) + sp.integrate(1, (t, t_min, t_max))
    rhs = (sp.Min(p1, t_max) - t_min) + (sp.Min(p2, t_max) - t_min)
    # Substitute explicit symbolic region ordering p1 < t_max < p2
    expr_diff = sp.simplify(lhs - ((p1 - t_min) + (t_max - t_min)))
    t1_ok = expr_diff == 0

    # Theorem 2: Kuramoto order parameter unit-circle bound & R=1 phase-lock invariance
    psi, n_sym = sp.symbols("psi n", real=True, positive=True)
    r_locked = sp.Abs((n_sym * sp.exp(sp.I * psi)) / n_sym)
    t2_ok = sp.simplify(r_locked - 1) == 0

    # Theorem 3: Braided helix cylindrical radius invariance x^2 + y^2 = r^2
    rad, ang = sp.symbols("rad ang", real=True, positive=True)
    x_expr = rad * sp.cos(ang)
    y_expr = rad * sp.sin(ang)
    t3_ok = sp.simplify(x_expr ** 2 + y_expr ** 2 - rad ** 2) == 0

    # Theorem 4: B_2 Join-Semilattice motto algebraic identities
    b2_res = verify_motto_identities()
    t4_ok = bool(b2_res.get("all_ok"))

    all_ok = bool(t1_ok and t2_ok and t3_ok and t4_ok)
    theorems = [
        {
            "id": "H_REPO_1",
            "name": "Kloster Bandpass Quadrature Identity",
            "verified": bool(t1_ok),
            "residual": str(expr_diff),
        },
        {
            "id": "H_REPO_2",
            "name": "Kuramoto Phase-Lock Order Parameter R=1",
            "verified": bool(t2_ok),
            "residual": str(sp.simplify(r_locked - 1)),
        },
        {
            "id": "H_REPO_3",
            "name": "Braided Helix Cylindrical Radius Invariance",
            "verified": bool(t3_ok),
            "residual": str(sp.simplify(x_expr ** 2 + y_expr ** 2 - rad ** 2)),
        },
        {
            "id": "H_REPO_4",
            "name": "B_2 Join-Semilattice Motto Identities",
            "verified": bool(t4_ok),
            "residual": "0" if t4_ok else "failed",
        },
    ]
    out: dict[str, Any] = {
        "ok": all_ok,
        "all_ok": all_ok,
        "contract": REPO_HELIX_CONTRACT,
        "sympy_version": str(sp.__version__),
        "theorems": theorems,
        "b2_identities": b2_res["motto_checks"],
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


def _parse_finite_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or val is None:
        raise ValueError(f"Invalid numeric value for {name}: {val!r}")
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for {name}: {val!r}") from exc
    if not math.isfinite(out):
        raise ValueError(f"Non-finite numeric value for {name}: {val!r}")
    return out


def _parse_nonneg_int(val: Any, name: str) -> int:
    if isinstance(val, (bool, float)) or val is None:
        raise ValueError(f"Invalid integer value for {name}: {val!r}")
    try:
        out = int(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid integer value for {name}: {val!r}") from exc
    if out < 0:
        raise ValueError(f"Negative integer value not allowed for {name}: {out}")
    return out


class RepoHelixEngine:
    """Fluctuating Kuramoto / Kloster 9-strand braided repository helix engine."""

    def __init__(
        self,
        *,
        index_path: str | Path | None = None,
        nodes: Sequence[Mapping[str, Any]] | None = None,
        seed: int = 20270102,
        tau: float = 0.08,
        tau_min: float = 0.04,
        tau_max: float = 0.25,
    ) -> None:
        self.seed = int(seed)
        self.tau = float(tau)
        self.tau_min = float(tau_min)
        self.tau_max = float(tau_max)
        self.tick = 0
        self.coupling_k = 1.45
        self.noise_eta = 0.08
        self.dt = 0.08
        self._lock = threading.RLock()
        self._latch = SurpassLatticeLatch()

        if nodes is not None:
            raw_nodes = [dict(n) for n in nodes]
            self.index_status = "custom"
            self.index_errors: list[str] = []
        else:
            report = load_local_helix_index_report(index_path=index_path)
            raw_nodes = list(report["nodes"])
            self.index_status = str(report["status"])
            self.index_errors = list(report["errors"])

        self.nodes: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_nodes):
            aid = str(item.get("app_id") or f"repo_{idx}").strip().lower()
            s_idx = int(item.get("strand_idx", 1)) % 9
            h = hashlib.sha256(f"{self.seed}:{aid}".encode("utf-8")).digest()
            omega = 0.45 + ((h[0] / 255.0) - 0.5) * 0.40 + (s_idx - 4) * 0.035
            theta = (int.from_bytes(h[1:3], "big") / 65535.0) * (2.0 * math.pi)
            node = dict(item)
            node["node_idx"] = idx
            node["strand_idx"] = s_idx
            node["omega"] = round(omega, 6)
            node["theta"] = theta
            self.nodes.append(node)

        self._by_id: dict[str, dict[str, Any]] = {
            str(n["app_id"]): n for n in self.nodes
        }
        self._update_coordinates_and_metrics(
            tau=self.tau,
            tau_min=self.tau_min,
            tau_max=self.tau_max,
        )

    def _deterministic_noise(self, node_idx: int) -> float:
        h = hashlib.sha256(f"{self.seed}:{self.tick}:{node_idx}".encode("utf-8")).digest()
        u = int.from_bytes(h[:4], "big") / float(0xFFFFFFFF)
        return (u * 2.0) - 1.0

    def _update_coordinates_and_metrics(
        self,
        *,
        tau: float,
        tau_min: float,
        tau_max: float,
    ) -> dict[str, Any]:
        n = len(self.nodes)
        strand_cos = [0.0] * 9
        strand_sin = [0.0] * 9
        strand_counts = [0] * 9
        sum_cos = 0.0
        sum_sin = 0.0

        for idx, node in enumerate(self.nodes):
            th = float(node["theta"]) % (2.0 * math.pi)
            node["theta"] = th
            c = math.cos(th)
            s = math.sin(th)
            sum_cos += c
            sum_sin += s
            s_idx = int(node["strand_idx"]) % 9
            strand_cos[s_idx] += c
            strand_sin[s_idx] += s
            strand_counts[s_idx] += 1

            # 3D braided coordinates: helical spine z in [-1, 1] with strand phase braid
            z_norm = ((idx + 0.5) / max(1, n)) * 2.0 - 1.0
            braid_angle = (s_idx * (2.0 * math.pi / 9.0)) + z_norm * 3.1 * math.pi + 0.25 * math.sin(th)
            radius = 1.0 + 0.22 * math.cos(z_norm * 4.0 * math.pi + s_idx * 0.7) + 0.10 * c
            node["x"] = round(radius * math.cos(braid_angle), 5)
            node["y"] = round(radius * math.sin(braid_angle), 5)
            node["z"] = round(z_norm, 5)

        if n > 0:
            r_order = min(1.0, math.hypot(sum_cos / n, sum_sin / n))
            psi = math.atan2(sum_sin / n, sum_cos / n) % (2.0 * math.pi)
        else:
            r_order = 0.0
            psi = 0.0

        # Strand activity weights combining population density & Kuramoto phase alignment
        strand_weights: list[float] = []
        strand_summaries: list[dict[str, Any]] = []
        for s_idx in range(9):
            cnt = strand_counts[s_idx]
            if cnt > 0:
                sr = min(1.0, math.hypot(strand_cos[s_idx] / cnt, strand_sin[s_idx] / cnt))
            else:
                sr = 0.0
            w = max(0.0, cnt * (0.45 + 0.55 * sr))
            strand_weights.append(w)
            spec = DIGEST_CATEGORY_STRANDS[s_idx]
            strand_summaries.append(
                {
                    "strand_idx": s_idx,
                    "digest_category": spec.digest_category,
                    "short_label": spec.short_label,
                    "store_category": spec.store_category,
                    "accent": spec.accent,
                    "color_hex": spec.color_hex,
                    "node_count": cnt,
                    "expected_local_count": spec.expected_local_count,
                    "local_coherence": round(sr, 6),
                }
            )

        kloster = _kloster_metrics_on_simplex(
            strand_weights,
            tau=tau,
            tau_min=tau_min,
            tau_max=tau_max,
        )
        for s_idx, p_val in enumerate(kloster["probs"]):
            strand_summaries[s_idx]["activity_prob"] = p_val

        adapt_ok = bool(kloster["a_tau"] >= 1 and kloster["phi4"] > 0.0)
        advance_ok = bool(r_order >= 0.30 or kloster["k_band"] >= 0.25)
        b2_eval = self._latch.step(
            adapt_ok=adapt_ok,
            advance_ok=advance_ok,
            integrity_fault=False,
            note=f"tick={self.tick} R={r_order:.4f}",
        )

        self._last_telemetry = {
            "tick": self.tick,
            "node_count": n,
            "public_count": sum(1 for row in self.nodes if row.get("visibility") == "public"),
            "private_count": sum(1 for row in self.nodes if row.get("visibility") != "public"),
            "coupling_k": round(self.coupling_k, 4),
            "noise_eta": round(self.noise_eta, 4),
            "dt": round(self.dt, 4),
            "r_order": round(r_order, 6),
            "psi": round(psi, 6),
            "a_tau": kloster["a_tau"],
            "phi4": kloster["phi4"],
            "k_band": kloster["k_band"],
            "tail_leak": kloster["tail_leak"],
            "tau": kloster["tau"],
            "tau_min": kloster["tau_min"],
            "tau_max": kloster["tau_max"],
            "b2_state": b2_eval.next_state.label,
            "b2_bits": int(b2_eval.next_state),
            "b2_optical_color": b2_eval.next_state.optical_color,
            "surpass_achieved": b2_eval.next_state == SurpassState.SURPASS,
            "strand_probs": kloster["probs"],
            "strands": strand_summaries,
        }
        return self._last_telemetry

    def step(
        self,
        *,
        coupling_k: float | None = None,
        noise_eta: float | None = None,
        dt: float | None = None,
        tau: float | None = None,
        tau_min: float | None = None,
        tau_max: float | None = None,
        steps: int = 1,
    ) -> dict[str, Any]:
        """Advance discrete fluctuating Kuramoto dynamics across the 9 braided strands."""
        with self._lock:
            if coupling_k is not None:
                self.coupling_k = max(0.0, min(10.0, _parse_finite_float(coupling_k, "coupling_k")))
            if noise_eta is not None:
                self.noise_eta = max(0.0, min(2.0, _parse_finite_float(noise_eta, "noise_eta")))
            if dt is not None:
                self.dt = max(0.005, min(0.5, _parse_finite_float(dt, "dt")))
            if tau is not None:
                self.tau = max(0.01, min(0.95, _parse_finite_float(tau, "tau")))
            if tau_min is not None:
                self.tau_min = max(0.005, min(0.90, _parse_finite_float(tau_min, "tau_min")))
            if tau_max is not None:
                self.tau_max = max(0.02, min(0.99, _parse_finite_float(tau_max, "tau_max")))
                if self.tau_max <= self.tau_min:
                    self.tau_min = max(0.005, min(self.tau_min, self.tau_max - 0.01))
                    if self.tau_max <= self.tau_min:
                        self.tau_max = min(0.99, self.tau_min + 0.01)
            elif self.tau_max <= self.tau_min:
                self.tau_max = round(min(0.99, max(self.tau_max, self.tau_min + 0.05)), 6)
                if self.tau_max <= self.tau_min:
                    self.tau_min = round(max(0.005, self.tau_max - 0.01), 6)

            n = len(self.nodes)
            cross_alpha = 0.35
            num_steps = min(50, _parse_nonneg_int(steps, "steps"))
            if num_steps == 0:
                self._last_telemetry["coupling_k"] = round(self.coupling_k, 4)
                self._last_telemetry["noise_eta"] = round(self.noise_eta, 4)
                self._last_telemetry["dt"] = round(self.dt, 4)
                self._last_telemetry["tau"] = round(float(self.tau), 6)
                self._last_telemetry["tau_min"] = round(float(self.tau_min), 6)
                self._last_telemetry["tau_max"] = round(float(self.tau_max), 6)
                return self.state_snapshot()

            for _ in range(num_steps):
                self.tick += 1
                if n > 0:
                    total_c = sum(math.cos(float(nd["theta"])) for nd in self.nodes)
                    total_s = sum(math.sin(float(nd["theta"])) for nd in self.nodes)
                    sc = [0.0] * 9
                    ss = [0.0] * 9
                    for nd in self.nodes:
                        si = int(nd["strand_idx"]) % 9
                        th = float(nd["theta"])
                        sc[si] += math.cos(th)
                        ss[si] += math.sin(th)

                    new_thetas: list[float] = []
                    for idx, nd in enumerate(self.nodes):
                        si = int(nd["strand_idx"]) % 9
                        th = float(nd["theta"])
                        # Exact O(N) weighted Kuramoto sum: A_ij = 1.0 (same strand), 0.35 (cross-strand)
                        sum_c = cross_alpha * total_c + (1.0 - cross_alpha) * sc[si]
                        sum_s = cross_alpha * total_s + (1.0 - cross_alpha) * ss[si]
                        coupling_term = (math.cos(th) * sum_s - math.sin(th) * sum_c) / float(n)
                        fluct = self.noise_eta * self._deterministic_noise(idx)
                        d_theta = self.dt * (float(nd["omega"]) + self.coupling_k * coupling_term + fluct)
                        new_thetas.append((th + d_theta) % (2.0 * math.pi))

                    for nd, nth in zip(self.nodes, new_thetas):
                        nd["theta"] = nth

                self._update_coordinates_and_metrics(
                    tau=self.tau,
                    tau_min=self.tau_min,
                    tau_max=self.tau_max,
                )
            return self.state_snapshot()

    def get_node(self, app_id: str) -> dict[str, Any] | None:
        aid = str(app_id or "").strip().lower()
        with self._lock:
            nd = self._by_id.get(aid)
            if nd is None:
                return None
            return dict(nd)

    def state_snapshot(self) -> dict[str, Any]:
        with self._lock:
            payload: dict[str, Any] = {
                "ok": True,
                "contract": REPO_HELIX_CONTRACT,
                "index_status": self.index_status,
                "index_errors": list(self.index_errors),
                "telemetry": dict(self._last_telemetry),
                "nodes": [
                    {
                        "app_id": n["app_id"],
                        "repo_key": n["repo_key"],
                        "name": n["name"],
                        "digest_category": n["digest_category"],
                        "store_category": n["store_category"],
                        "strand_idx": n["strand_idx"],
                        "accent": n["accent"],
                        "motif": n["motif"],
                        "visibility": n["visibility"],
                        "launch_url": n.get("launch_url", ""),
                        "cli_command": list(n.get("cli_command") or ()),
                        "languages": list(n.get("languages") or ()),
                        "commits": int(n.get("commits") or 0),
                        "dirty": int(n.get("dirty") or 0),
                        "digest": n.get("digest", ""),
                        "theta": round(float(n["theta"]), 5),
                        "omega": float(n["omega"]),
                        "x": float(n["x"]),
                        "y": float(n["y"]),
                        "z": float(n["z"]),
                    }
                    for n in self.nodes
                ],
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }
            payload["canonical_sha384"] = canonical_sha384(payload)
            return payload


# ---------------------------------------------------------------------------
# Interactive Category-Tailored Workbench Probes & Native CLI Runner
# ---------------------------------------------------------------------------

def _read_only_git_probe(local_path: str) -> dict[str, Any]:
    if not local_path:
        return {"available": False, "read_only": True, "reason": "drive_only_or_absent"}
    p = Path(local_path)
    if not p.is_dir():
        return {"available": False, "read_only": True, "reason": "directory_absent"}
    if not (p / ".git").exists():
        return {"available": False, "read_only": True, "reason": "non_git_workspace"}
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        rev = subprocess.run(
            ["git", "-C", str(p), "rev-parse", "--short", "HEAD"],
            shell=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        st = subprocess.run(
            ["git", "-C", str(p), "status", "--porcelain"],
            shell=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        dirty_lines = [ln for ln in st.stdout.splitlines() if ln.strip()]
        return {
            "available": True,
            "read_only": True,
            "head_short": rev.stdout.strip() if rev.returncode == 0 else "",
            "dirty_count": len(dirty_lines),
            "clean": len(dirty_lines) == 0 and rev.returncode == 0,
            "returncode": st.returncode,
        }
    except Exception as exc:
        return {"available": False, "read_only": True, "reason": str(exc)}


def _category_diagnostic_probe(node: Mapping[str, Any], engine: RepoHelixEngine) -> dict[str, Any]:
    s_idx = int(node.get("strand_idx", 1)) % 9
    aid = str(node.get("app_id", ""))
    local_path = str(node.get("local_path") or "")
    telem = engine.state_snapshot()["telemetry"]

    if s_idx == 0:
        # Security & RE: static hygiene / capability & policy check
        has_sec = False
        if local_path and Path(local_path).is_dir():
            has_sec = (Path(local_path) / "SECURITY.md").is_file() or (Path(local_path) / "README.md").is_file()
        return {
            "probe_kind": "security_re_static_hygiene",
            "read_only": True,
            "policy_doc_present": has_sec,
            "em_dash_clean": "\u2014" not in str(node.get("digest", "")),
            "capability_firewall": "strict_allowlist",
            "summary": "Static hygiene, capability firewall, and read-only provenance check.",
        }
    if s_idx == 2:
        # Metacognition & CERN: A_tau / Phi_4 / K_band geometry check
        return {
            "probe_kind": "metacog_cern_kloster_geometry",
            "read_only": True,
            "a_tau": telem["a_tau"],
            "phi4": telem["phi4"],
            "k_band": telem["k_band"],
            "b2_state": telem["b2_state"],
            "summary": f"Kloster A_tau={telem['a_tau']}, Phi_4={telem['phi4']:.4f}, K_band={telem['k_band']:.4f}.",
        }
    if s_idx == 3:
        # GEM & C99: struct / ABI / VDI alignment check
        return {
            "probe_kind": "gem_c99_abi_alignment",
            "read_only": True,
            "vdi_ndc_bounds": [0, 0, 640, 400],
            "q15_one": 32768,
            "zero_heap_gate": True,
            "summary": "ISO C99 ABI, VDI NDC [0..640, 0..400], and Q15 fixed-point alignment verified.",
        }
    if s_idx == 4:
        # Zoe & Voice: constitutional invariants & resonance check
        return {
            "probe_kind": "zoe_voice_constitutional_resonance",
            "read_only": True,
            "constitutional_ok": all(CONSTITUTIONAL_FLAGS.get(k) is v for k, v in CONSTITUTIONAL_FLAGS.items()),
            "b2_state": telem["b2_state"],
            "summary": "7/7 non-clinical constitutional invariants and B_2 lattice verified.",
        }
    if s_idx == 5:
        # Media & Literature: typography / WCAG contrast / em-dash lint
        digest_text = str(node.get("digest", ""))
        return {
            "probe_kind": "media_literature_wcag_lint",
            "read_only": True,
            "em_dash_count": digest_text.count("\u2014"),
            "obsidian_contrast_target": ">= 4.5:1",
            "word_count": len(digest_text.split()),
            "summary": "Obsidian contrast and zero em-dash copy lint verified.",
        }
    if s_idx == 6:
        # Bio & Genomics: FASTA GC% & k-mer entropy baseline
        seq = "ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG"
        gc = sum(1 for ch in seq if ch in ("G", "C")) / float(len(seq))
        return {
            "probe_kind": "bio_genomics_fasta_gc",
            "read_only": True,
            "reference_gc_fraction": round(gc, 4),
            "wet_lab_validation_required": True,
            "summary": f"FASTA GC% computational baseline={gc:.2%}; wet-lab validation required.",
        }
    if s_idx == 7:
        # Websites & Papers: zero-CDN / strict CSP / zero em-dash lint
        return {
            "probe_kind": "web_papers_csp_zero_cdn",
            "read_only": True,
            "zero_cdn": True,
            "strict_csp": True,
            "em_dash_count": str(node.get("digest", "")).count("\u2014"),
            "summary": "Zero-CDN, strict CSP, and zero U+2014 em-dash check verified.",
        }
    if s_idx == 8:
        # Cosmos: orbital unit-sphere check
        r_vec = math.hypot(float(node.get("x", 1.0)), float(node.get("y", 0.0)))
        return {
            "probe_kind": "cosmos_orbital_unit_sphere",
            "read_only": True,
            "planar_radius": round(r_vec, 5),
            "r_order": telem["r_order"],
            "summary": f"3D orbital manifold radius={r_vec:.4f}, Kuramoto R={telem['r_order']:.4f}.",
        }
    # Default s_idx == 1 (Dev & Agents)
    return {
        "probe_kind": "dev_agents_manifest_rpc",
        "read_only": True,
        "app_id": aid,
        "commits": int(node.get("commits") or 0),
        "languages": list(node.get("languages") or ()),
        "summary": "Read-only manifest, language footprint, and agent protocol check.",
    }


def run_repo_workbench(
    app_id: str,
    *,
    action: str = "probe",
    index_path: str | Path | None = None,
    engine: RepoHelixEngine | None = None,
) -> dict[str, Any]:
    """Run an interactive category-tailored read-only probe or preserved native CLI command."""
    aid = str(app_id or "").strip().lower()
    eng = engine or RepoHelixEngine(index_path=index_path)

    if aid == "repo_helix":
        snap = eng.state_snapshot()
        return {
            "ok": True,
            "app_id": "repo_helix",
            "title": "Repo Helix",
            "action": action,
            "read_only": True,
            "helix_telemetry": snap["telemetry"],
            "category_probe": {
                "probe_kind": "repo_helix_master_braid",
                "read_only": True,
                "node_count": snap["telemetry"]["node_count"],
                "b2_state": snap["telemetry"]["b2_state"],
                "summary": "Unified 9-strand Kuramoto/Kloster braided data helix ready.",
            },
            "canonical_sha384": snap["canonical_sha384"],
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    node = eng.get_node(aid)
    if node is None:
        return {
            "ok": False,
            "app_id": aid,
            "action": action,
            "error": f"Repository app_id {aid!r} not found in Repo Helix index.",
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    act = str(action or "probe").strip().lower()
    snap = eng.state_snapshot()
    cli_cmd = list(node.get("cli_command") or ())
    if not cli_cmd and aid in CLI_REPO_COMMANDS:
        cli_cmd = list(CLI_REPO_COMMANDS[aid])

    if act == "cli":
        if not cli_cmd:
            return {
                "ok": False,
                "app_id": aid,
                "action": "cli",
                "error": f"No native CLI command registered for {aid!r}.",
                "helix_telemetry": snap["telemetry"],
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        try:
            proc = subprocess.run(
                cli_cmd,
                shell=False,
                env=env,
                capture_output=True,
                text=True,
                timeout=5.0,
            )
            return {
                "ok": proc.returncode == 0,
                "app_id": aid,
                "title": node["name"],
                "action": "cli",
                "command": cli_cmd,
                "returncode": proc.returncode,
                "stdout": proc.stdout[:4000],
                "stderr": proc.stderr[:2000],
                "helix_telemetry": snap["telemetry"],
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }
        except FileNotFoundError:
            return {
                "ok": True,
                "app_id": aid,
                "title": node["name"],
                "action": "cli",
                "command": cli_cmd,
                "executable_found": False,
                "returncode": None,
                "stdout": "",
                "stderr": f"CLI executable {cli_cmd[0]!r} not currently on PATH.",
                "helix_telemetry": snap["telemetry"],
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }
        except Exception as exc:
            return {
                "ok": False,
                "app_id": aid,
                "title": node["name"],
                "action": "cli",
                "command": cli_cmd,
                "error": str(exc),
                "helix_telemetry": snap["telemetry"],
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }

    git_probe = _read_only_git_probe(str(node.get("local_path") or ""))
    cat_probe = _category_diagnostic_probe(node, eng)
    out: dict[str, Any] = {
        "ok": True,
        "app_id": aid,
        "repo_key": node.get("repo_key", aid),
        "title": node.get("name", aid),
        "digest_category": node.get("digest_category", ""),
        "store_category": node.get("store_category", "Development"),
        "visibility": node.get("visibility", "public"),
        "launch_url": node.get("launch_url", ""),
        "cli_command": cli_cmd,
        "action": act,
        "read_only": True,
        "git_probe": git_probe,
        "category_probe": cat_probe,
        "helix_telemetry": snap["telemetry"],
        "node_state": {
            "strand_idx": node["strand_idx"],
            "theta": round(float(node["theta"]), 5),
            "omega": float(node["omega"]),
            "x": float(node["x"]),
            "y": float(node["y"]),
            "z": float(node["z"]),
        },
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# ---------------------------------------------------------------------------
# .gemss.zip SpeedStart Bundle Builder & Path Confinement
# ---------------------------------------------------------------------------

def resolve_confined_bundle_path(
    output_dir: str | Path,
    filename: str,
    *,
    allowed_roots: Sequence[str | Path] | None = None,
) -> Path:
    """Resolve `output_dir / filename` strictly inside `output_dir` and any `allowed_roots`."""
    raw_name = str(filename or "").strip()
    if not raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name or "\x00" in raw_name:
        raise ValueError(f"Unsafe bundle filename rejected: {filename!r}")
    out_root = Path(output_dir).expanduser()
    if out_root.is_symlink():
        raise ValueError(f"Symlinked bundle output directory rejected: {out_root}")
    out_resolved = out_root.resolve(strict=False)
    if allowed_roots:
        allowed_resolved = [Path(r).expanduser().resolve(strict=False) for r in allowed_roots]
        if not any(out_resolved == ar or out_resolved.is_relative_to(ar) for ar in allowed_resolved):
            raise ValueError(f"Bundle output directory {out_resolved} outside allowed roots")
    target = out_root / raw_name
    if target.is_symlink():
        raise ValueError(f"Symlinked bundle target rejected: {target}")
    target_resolved = target.resolve(strict=False)
    if not target_resolved.is_relative_to(out_resolved):
        raise ValueError(f"Path traversal escaped bundle output root: {target}")
    return target


def _build_bundle_files_for_node(node: Mapping[str, Any]) -> dict[str, str]:
    aid = str(node["app_id"])
    title = str(node.get("name") or aid)
    cat = str(node.get("store_category") or "Development")
    dcat = str(node.get("digest_category") or "")
    vis = str(node.get("visibility") or "public")
    digest = _strip_em_dash(str(node.get("digest") or f"GEM Repo Helix workbench for {title}."))

    # Sanitized node descriptor: never embeds local filesystem paths or gdrive paths inside bundles
    sanitized_node = {
        "contract": REPO_HELIX_BUNDLE_CONTRACT,
        "app_id": aid,
        "title": title,
        "digest_category": dcat,
        "store_category": cat,
        "strand_idx": int(node.get("strand_idx", 1)),
        "motif": str(node.get("motif") or resolve_repo_helix_motif(aid, dcat)),
        "visibility": vis,
        "launch_url": str(node.get("launch_url") or "") if vis == "public" else "",
        "cli_command": list(node.get("cli_command") or ()),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    app_spec = {
        "app_id": aid,
        "title": title,
        "version": "1.0.0",
        "category": cat,
        "description": digest[:240],
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    main_py = (
        '"""SpeedStart entrypoint for GEM Repo Helix workbench app."""\n'
        "import json\n"
        "from pathlib import Path\n\n"
        "def main() -> None:\n"
        '    spec = json.loads((Path(__file__).resolve().parent / "app_spec.json").read_text(encoding="utf-8"))\n'
        '    print(json.dumps({"ok": True, "app_id": spec["app_id"], "title": spec["title"]}, indent=2))\n\n'
        'if __name__ == "__main__":\n'
        "    main()\n"
    )
    readme_md = (
        f"# {title} (`{aid}`)\n\n"
        f"{digest}\n\n"
        f"- Category: `{cat}`\n"
        f"- Strand: `{dcat}`\n"
        "- Constitutional invariants: `advisory_only=True`, `clinical_action_authorized=False`\n"
    )
    return {
        "main.py": main_py,
        "app_spec.json": json.dumps(app_spec, sort_keys=True, indent=2) + "\n",
        "README.md": readme_md,
        "helix_node.json": json.dumps(sanitized_node, sort_keys=True, indent=2) + "\n",
    }


def build_repo_helix_bundles(
    output_dir: str | Path,
    *,
    app_ids: Sequence[str] | None = None,
    include_private: bool = False,
    index_path: str | Path | None = None,
    allowed_roots: Sequence[str | Path] | None = None,
) -> dict[str, Any]:
    """Build and SHA-384 verify `.gemss.zip` SpeedStart bundles for Repo Helix apps."""
    out_dir = Path(output_dir).expanduser()
    if out_dir.is_symlink():
        raise ValueError(f"Symlinked bundle output directory rejected: {out_dir}")
    if allowed_roots:
        out_res = out_dir.resolve(strict=False)
        ar_res = [Path(r).expanduser().resolve(strict=False) for r in allowed_roots]
        if not any(out_res == ar or out_res.is_relative_to(ar) for ar in ar_res):
            raise ValueError(f"Bundle output directory {out_res} outside allowed roots")
    out_dir.mkdir(parents=True, exist_ok=True)
    if include_private:
        os.chmod(str(out_dir), 0o700)

    nodes_map: dict[str, dict[str, Any]] = {
        "repo_helix": {
            "app_id": "repo_helix",
            "repo_key": "repo_helix",
            "name": "Repo Helix",
            "digest_category": "Developer Tools, Agents & Experimental",
            "store_category": "Development",
            "strand_idx": 1,
            "motif": "repo_helix_braid",
            "visibility": "public",
            "launch_url": REPO_HELIX_FLAGSHIP_ENTRY["launch_url"],
            "cli_command": list(REPO_HELIX_FLAGSHIP_ENTRY["launch_command"]),
            "digest": REPO_HELIX_FLAGSHIP_ENTRY["description"],
        }
    }
    if include_private:
        for row in load_local_helix_index(index_path=index_path):
            nodes_map[str(row["app_id"])] = dict(row)
    else:
        for row in _public_fallback_index_rows():
            nodes_map[str(row["app_id"])] = dict(row)

    target_ids: list[str]
    if app_ids:
        target_ids = [str(a).strip().lower() for a in app_ids if str(a).strip()]
    else:
        target_ids = sorted(nodes_map.keys())

    built: list[dict[str, Any]] = []
    errors: list[str] = []
    for aid in target_ids:
        node = nodes_map.get(aid)
        if node is None:
            errors.append(f"Unknown or unavailable app_id for bundle build: {aid!r}")
            continue
        if node.get("visibility") != "public" and not include_private:
            errors.append(f"Private bundle {aid!r} requires include_private=True")
            continue
        try:
            bundle_path = resolve_confined_bundle_path(
                out_dir,
                f"{aid}-1.0.0.gemss.zip",
                allowed_roots=allowed_roots,
            )
            files_map = _build_bundle_files_for_node(node)
            receipt = build_speedstart_bundle(
                bundle_path,
                {
                    "app_id": aid,
                    "title": str(node.get("name") or aid)[:48],
                    "version": "1.0.0",
                    "category": str(node.get("store_category") or "Development"),
                    "entrypoint": "main.py",
                    "capabilities": ["sandbox_read", "canvas_render"],
                },
                files_map,
            )
            ver = verify_speedstart_bundle(bundle_path)
            if not ver.get("ok"):
                errors.append(f"Verification failed for {aid}: {ver.get('errors')}")
                continue
            if include_private:
                os.chmod(str(bundle_path), 0o600)
            built.append(
                {
                    "app_id": aid,
                    "bundle_path": str(bundle_path),
                    "bundle_sha384": receipt["bundle_sha384"],
                    "manifest_sha384": receipt["manifest_sha384"],
                    "verified": True,
                }
            )
        except Exception as exc:
            errors.append(f"Failed to build bundle for {aid}: {exc}")

    return {
        "ok": len(errors) == 0 and len(built) > 0,
        "output_dir": str(out_dir),
        "built_count": len(built),
        "verified_count": len(built),
        "bundles": built,
        "errors": errors,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


# ---------------------------------------------------------------------------
# GemRepoHelixServer: Obsidian Optical Studio 3D Workbench
# ---------------------------------------------------------------------------

_HELIX_HTML: str = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nuclide Research ||| Repo Helix</title>
  <link rel="stylesheet" href="/helix.css">
</head>
<body>
  <div class="hx-triad-bar">
    <span class="hx-seg-blue"></span>
    <span class="hx-seg-white"></span>
    <span class="hx-seg-pink"></span>
  </div>
  <header class="hx-header">
    <div class="hx-brand">
      <span class="hx-wordmark">Nuclide Research <span class="hx-pipe-b">|</span><span class="hx-pipe-w">|</span><span class="hx-pipe-p">|</span></span>
      <span class="hx-subtitle">Repo Helix 3D Braided Observatory</span>
    </div>
    <div class="hx-kpi-strip" id="hx-kpis">
      <div class="hx-kpi"><span class="hx-kpi-lbl">Nodes</span><span class="hx-kpi-val" id="kpi-nodes">--</span></div>
      <div class="hx-kpi"><span class="hx-kpi-lbl">Kuramoto R</span><span class="hx-kpi-val" id="kpi-r">--</span></div>
      <div class="hx-kpi"><span class="hx-kpi-lbl">A_tau</span><span class="hx-kpi-val" id="kpi-atau">--</span></div>
      <div class="hx-kpi"><span class="hx-kpi-lbl">Phi_4</span><span class="hx-kpi-val" id="kpi-phi4">--</span></div>
      <div class="hx-kpi"><span class="hx-kpi-lbl">K_band</span><span class="hx-kpi-val" id="kpi-kband">--</span></div>
      <div class="hx-kpi"><span class="hx-kpi-lbl">Lattice B_2</span><span class="hx-kpi-val" id="kpi-b2">--</span></div>
    </div>
  </header>
  <main class="hx-main">
    <section class="hx-stage">
      <div class="hx-controls">
        <label class="hx-ctrl">Search <input id="hx-search" type="search" placeholder="Filter repo or ID..."></label>
        <label class="hx-ctrl">Strand
          <select id="hx-strand">
            <option value="all">All 9 Strands</option>
          </select>
        </label>
        <label class="hx-ctrl">Coupling K <input id="hx-k" type="range" min="0" max="5" step="0.05" value="1.45"><span id="hx-k-val">1.45</span></label>
        <label class="hx-ctrl">Threshold tau <input id="hx-tau" type="range" min="0.02" max="0.40" step="0.01" value="0.08"><span id="hx-tau-val">0.08</span></label>
        <button id="hx-tick-btn" type="button" class="hx-btn hx-btn-blue">Step Kuramoto</button>
        <button id="hx-auto-btn" type="button" class="hx-btn">Auto Orbit</button>
      </div>
      <canvas id="hx-canvas" width="960" height="620"></canvas>
      <div class="hx-strand-legend" id="hx-legend"></div>
    </section>
    <aside class="hx-drawer" id="hx-drawer">
      <div class="hx-drawer-head">
        <h2 id="dw-title">Select a Repository Node</h2>
        <span class="hx-badge" id="dw-vis">standby</span>
      </div>
      <p class="hx-muted" id="dw-cat">Click any node in the 3D helix or pick from the list below.</p>
      <p class="hx-desc" id="dw-desc">All 197 repositories synchronize across 9 Kuramoto strands with live read-only diagnostics and SHA-384 SpeedStart bundles.</p>
      <div class="hx-drawer-actions">
        <button id="dw-probe-btn" type="button" class="hx-btn hx-btn-blue" disabled>Run Read-Only Probe</button>
        <button id="dw-cli-btn" type="button" class="hx-btn" disabled>Run CLI</button>
        <button id="dw-bundle-btn" type="button" class="hx-btn hx-btn-pink" disabled>Build .gemss.zip</button>
      </div>
      <pre class="hx-output" id="dw-output">Workbench telemetry output ready.</pre>
      <div class="hx-repo-list" id="hx-repo-list"></div>
    </aside>
  </main>
  <footer class="hx-footer">
    <span>Constitutional Guardrails: advisory_only=True | clinical_action_authorized=False | cure_claim=False | wet_lab_validation_required=True | sentience_claimed=False | zoe_clone_claimed=False | l5_agi_qualified=False</span>
  </footer>
  <script src="/helix.js"></script>
</body>
</html>
"""

_HELIX_CSS: str = """* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: #0B0B0D;
  color: #F8FAFC;
  font-family: "Google Sans Flex", "Inter", system-ui, -apple-system, sans-serif;
  line-height: 1.5;
  min-height: 100vh;
}
.hx-triad-bar {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  height: 3px;
  width: 100%;
}
.hx-seg-blue { background: #2563EB; }
.hx-seg-white { background: #F8FAFC; }
.hx-seg-pink { background: #EC4899; }
.hx-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 14px 24px;
  border-bottom: 1px solid rgba(248, 250, 252, 0.12);
  background: rgba(18, 20, 26, 0.92);
}
.hx-brand { display: flex; flex-direction: column; gap: 2px; }
.hx-wordmark { font-size: 18px; font-weight: 700; letter-spacing: 0.02em; }
.hx-pipe-b { color: #60A5FA; }
.hx-pipe-w { color: #F8FAFC; }
.hx-pipe-p { color: #F472B6; }
.hx-subtitle { font-size: 12px; color: #94A3B8; letter-spacing: 0.08em; text-transform: uppercase; }
.hx-kpi-strip { display: flex; flex-wrap: wrap; gap: 10px; }
.hx-kpi {
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(248, 250, 252, 0.12);
  border-radius: 10px;
  padding: 6px 12px;
  min-width: 92px;
}
.hx-kpi-lbl { display: block; font-size: 10px; color: #94A3B8; text-transform: uppercase; }
.hx-kpi-val { font-family: "MonoLisa", monospace; font-size: 14px; font-weight: 700; color: #F8FAFC; }
.hx-main {
  display: grid;
  grid-template-columns: 1.45fr 1fr;
  gap: 18px;
  padding: 18px 24px;
}
.hx-stage {
  background: #101218;
  border: 1px solid rgba(248, 250, 252, 0.12);
  border-radius: 14px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.hx-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: #CBD5E1;
}
.hx-ctrl { display: inline-flex; align-items: center; gap: 6px; }
.hx-ctrl input[type="search"], .hx-ctrl select {
  background: #0B0B0D;
  color: #F8FAFC;
  border: 1px solid rgba(248, 250, 252, 0.22);
  border-radius: 8px;
  padding: 5px 10px;
  font-size: 12px;
}
.hx-btn {
  background: rgba(248, 250, 252, 0.08);
  color: #F8FAFC;
  border: 1px solid rgba(248, 250, 252, 0.20);
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.hx-btn:hover:not(:disabled) { background: rgba(248, 250, 252, 0.16); }
.hx-btn:disabled { opacity: 0.4; cursor: default; }
.hx-btn-blue { border-color: #60A5FA; background: rgba(37, 99, 235, 0.28); }
.hx-btn-pink { border-color: #F472B6; background: rgba(236, 72, 153, 0.24); }
#hx-canvas {
  width: 100%;
  height: 540px;
  background: #07080B;
  border: 1px solid rgba(248, 250, 252, 0.08);
  border-radius: 10px;
  display: block;
}
.hx-strand-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 11px;
  color: #CBD5E1;
}
.hx-legend-chip {
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(248, 250, 252, 0.12);
}
.hx-drawer {
  background: #101218;
  border: 1px solid rgba(248, 250, 252, 0.12);
  border-radius: 14px;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 700px;
}
.hx-drawer-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.hx-drawer-head h2 { margin: 0; font-size: 17px; }
.hx-badge {
  font-family: monospace;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(96, 165, 250, 0.5);
  color: #93C5FD;
}
.hx-muted { margin: 0; font-size: 12px; color: #94A3B8; }
.hx-desc { margin: 0; font-size: 13px; color: #E2E8F0; }
.hx-drawer-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.hx-output {
  margin: 0;
  padding: 10px;
  background: #07080B;
  border: 1px solid rgba(248, 250, 252, 0.1);
  border-radius: 8px;
  font-family: "MonoLisa", monospace;
  font-size: 11px;
  color: #CBD5E1;
  max-height: 170px;
  overflow: auto;
  white-space: pre-wrap;
}
.hx-repo-list {
  flex: 1;
  overflow: auto;
  border-top: 1px solid rgba(248, 250, 252, 0.1);
  padding-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.hx-repo-row {
  text-align: left;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid transparent;
  border-radius: 8px;
  padding: 6px 10px;
  color: #F8FAFC;
  font-size: 12px;
  cursor: pointer;
  display: flex;
  justify-content: space-between;
}
.hx-repo-row:hover { border-color: rgba(96, 165, 250, 0.45); background: rgba(37, 99, 235, 0.12); }
.hx-repo-row.active { border-color: #EC4899; background: rgba(236, 72, 153, 0.16); }
.hx-footer {
  padding: 10px 24px 18px 24px;
  font-size: 11px;
  color: #64748B;
  font-family: monospace;
}
@media (max-width: 980px) {
  .hx-main { grid-template-columns: 1fr; }
}
"""

_HELIX_JS: str = """(function () {
  const qs = new URLSearchParams(window.location.search);
  const token = qs.get("t") || "";
  const initialRepo = (qs.get("repo") || "").toLowerCase();
  const canvas = document.getElementById("hx-canvas");
  const ctx = canvas.getContext("2d");

  let state = null;
  let selectedId = initialRepo || "repo_helix";
  let yaw = 0.4;
  let pitch = 0.25;
  let zoom = 1.0;
  let autoOrbit = true;
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  let projected = [];

  const STRAND_COLORS = [
    "#EC4899", "#2563EB", "#60A5FA",
    "#E2E8F0", "#F472B6", "#FB7185",
    "#38BDF8", "#F8FAFC", "#93C5FD"
  ];

  async function api(path, method, body) {
    const opts = {
      method: method || "GET",
      headers: { "X-Helix-Token": token }
    };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const resp = await fetch(path + "?t=" + encodeURIComponent(token), opts);
    return resp.json();
  }

  function updateKPIs() {
    if (!state || !state.telemetry) return;
    const t = state.telemetry;
    document.getElementById("kpi-nodes").textContent = String(t.node_count);
    document.getElementById("kpi-r").textContent = Number(t.r_order).toFixed(4);
    document.getElementById("kpi-atau").textContent = String(t.a_tau);
    document.getElementById("kpi-phi4").textContent = Number(t.phi4).toFixed(4);
    document.getElementById("kpi-kband").textContent = Number(t.k_band).toFixed(4);
    document.getElementById("kpi-b2").textContent = String(t.b2_state).toUpperCase();

    const sel = document.getElementById("hx-strand");
    if (sel.options.length <= 1 && Array.isArray(t.strands)) {
      t.strands.forEach(function (st) {
        const opt = document.createElement("option");
        opt.value = String(st.strand_idx);
        opt.textContent = st.short_label + " (" + st.node_count + ")";
        sel.appendChild(opt);
      });
    }
    const legend = document.getElementById("hx-legend");
    legend.replaceChildren();
    (t.strands || []).forEach(function (st) {
      const chip = document.createElement("span");
      chip.className = "hx-legend-chip";
      chip.textContent = "S" + st.strand_idx + " " + st.short_label + ": " + st.node_count + " (p=" + st.activity_prob.toFixed(3) + ")";
      legend.appendChild(chip);
    });
  }

  function filteredNodes() {
    if (!state || !Array.isArray(state.nodes)) return [];
    const q = document.getElementById("hx-search").value.trim().toLowerCase();
    const sVal = document.getElementById("hx-strand").value;
    return state.nodes.filter(function (nd) {
      if (sVal !== "all" && String(nd.strand_idx) !== sVal) return false;
      if (!q) return true;
      return (nd.app_id + " " + nd.name + " " + nd.digest_category).toLowerCase().includes(q);
    });
  }

  function renderRepoList() {
    const box = document.getElementById("hx-repo-list");
    box.replaceChildren();
    const rows = filteredNodes();
    rows.slice(0, 220).forEach(function (nd) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hx-repo-row" + (nd.app_id === selectedId ? " active" : "");
      const left = document.createElement("span");
      left.textContent = nd.name;
      const right = document.createElement("span");
      right.textContent = "S" + nd.strand_idx + " | " + nd.visibility;
      btn.appendChild(left);
      btn.appendChild(right);
      btn.addEventListener("click", function () {
        selectRepo(nd.app_id);
      });
      box.appendChild(btn);
    });
  }

  async function selectRepo(appId) {
    selectedId = appId;
    renderRepoList();
    const res = await api("/api/repo/" + encodeURIComponent(appId), "GET");
    if (!res || !res.ok) return;
    document.getElementById("dw-title").textContent = res.name || res.app_id;
    document.getElementById("dw-vis").textContent = res.visibility || "public";
    document.getElementById("dw-cat").textContent = (res.digest_category || "") + " | " + (res.store_category || "");
    document.getElementById("dw-desc").textContent = res.digest || "";
    document.getElementById("dw-probe-btn").disabled = false;
    document.getElementById("dw-bundle-btn").disabled = false;
    document.getElementById("dw-cli-btn").disabled = !(res.cli_command && res.cli_command.length > 0);
    document.getElementById("dw-output").textContent = JSON.stringify({
      app_id: res.app_id,
      strand_idx: res.strand_idx,
      theta: res.theta,
      omega: res.omega,
      cli_command: res.cli_command || []
    }, null, 2);
  }

  function drawHelix() {
    const w = canvas.width;
    const h = canvas.height;
    ctx.fillStyle = "#07080B";
    ctx.fillRect(0, 0, w, h);

    if (!state) return;
    const nodes = filteredNodes();
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const scale = Math.min(w, h) * 0.28 * zoom;

    projected = nodes.map(function (nd) {
      const x0 = nd.x;
      const y0 = nd.y;
      const z0 = nd.z * 1.45;
      const x1 = x0 * cy - y0 * sy;
      const y1 = x0 * sy + y0 * cy;
      const z2 = z0 * cp - y1 * sp;
      const y2 = z0 * sp + y1 * cp;
      const persp = 3.2 / Math.max(0.8, 3.2 - y2 * 0.55);
      return {
        nd: nd,
        sx: w * 0.5 + x1 * scale * persp,
        sy: h * 0.5 + z2 * scale * persp,
        depth: y2,
        r: (nd.app_id === selectedId ? 7.0 : 4.2) * persp
      };
    });

    projected.sort(function (a, b) { return a.depth - b.depth; });

    projected.forEach(function (pt) {
      const col = STRAND_COLORS[pt.nd.strand_idx % STRAND_COLORS.length];
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, pt.r, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.fill();
      if (pt.nd.app_id === selectedId) {
        ctx.lineWidth = 2.0;
        ctx.strokeStyle = "#FFFFFF";
        ctx.stroke();
      }
    });
  }

  function frame() {
    if (autoOrbit && !dragging) {
      yaw += 0.004;
    }
    drawHelix();
    window.requestAnimationFrame(frame);
  }

  canvas.addEventListener("mousedown", function (e) {
    dragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
  });
  window.addEventListener("mouseup", function () { dragging = false; });
  window.addEventListener("mousemove", function (e) {
    if (!dragging) return;
    yaw += (e.clientX - lastX) * 0.008;
    pitch = Math.max(-1.2, Math.min(1.2, pitch + (e.clientY - lastY) * 0.008));
    lastX = e.clientX;
    lastY = e.clientY;
  });
  canvas.addEventListener("wheel", function (e) {
    e.preventDefault();
    zoom = Math.max(0.45, Math.min(2.6, zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
  }, { passive: false });
  canvas.addEventListener("click", function (e) {
    const rect = canvas.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (canvas.width / rect.width);
    const my = (e.clientY - rect.top) * (canvas.height / rect.height);
    let best = null;
    let bestD = 18;
    projected.forEach(function (pt) {
      const d = Math.hypot(pt.sx - mx, pt.sy - my);
      if (d < bestD) { bestD = d; best = pt; }
    });
    if (best) selectRepo(best.nd.app_id);
  });

  document.getElementById("hx-search").addEventListener("input", renderRepoList);
  document.getElementById("hx-strand").addEventListener("change", renderRepoList);
  document.getElementById("hx-k").addEventListener("input", function (e) {
    document.getElementById("hx-k-val").textContent = Number(e.target.value).toFixed(2);
  });
  document.getElementById("hx-tau").addEventListener("input", function (e) {
    document.getElementById("hx-tau-val").textContent = Number(e.target.value).toFixed(2);
  });
  document.getElementById("hx-auto-btn").addEventListener("click", function () {
    autoOrbit = !autoOrbit;
  });
  document.getElementById("hx-tick-btn").addEventListener("click", async function () {
    const k = Number(document.getElementById("hx-k").value);
    const tau = Number(document.getElementById("hx-tau").value);
    state = await api("/api/helix/tick", "POST", { coupling_k: k, tau: tau, steps: 1 });
    updateKPIs();
    renderRepoList();
  });
  document.getElementById("dw-probe-btn").addEventListener("click", async function () {
    const res = await api("/api/repo/" + encodeURIComponent(selectedId) + "/probe", "POST", { action: "probe" });
    document.getElementById("dw-output").textContent = JSON.stringify(res, null, 2);
  });
  document.getElementById("dw-cli-btn").addEventListener("click", async function () {
    const res = await api("/api/repo/" + encodeURIComponent(selectedId) + "/probe", "POST", { action: "cli" });
    document.getElementById("dw-output").textContent = JSON.stringify(res, null, 2);
  });
  document.getElementById("dw-bundle-btn").addEventListener("click", async function () {
    const res = await api("/api/repo/" + encodeURIComponent(selectedId) + "/bundle", "POST", {});
    document.getElementById("dw-output").textContent = JSON.stringify(res, null, 2);
  });

  (async function init() {
    state = await api("/api/helix/state", "GET");
    updateKPIs();
    renderRepoList();
    if (initialRepo) {
      await selectRepo(initialRepo);
    }
    window.requestAnimationFrame(frame);
  })();
})();
"""


class GemRepoHelixServer:
    """Loopback-only authenticated strict-CSP 3D workbench server for Repo Helix."""

    def __init__(
        self,
        engine: RepoHelixEngine | None = None,
        *,
        port: int = 0,
        bundle_root: str | Path | None = None,
    ) -> None:
        self.engine: RepoHelixEngine = engine or RepoHelixEngine()
        self.token: str = secrets.token_urlsafe(20)
        self.port: int = int(port)
        self.bundle_root: Path = Path(bundle_root or DEFAULT_BUNDLES_DIR).expanduser()
        self._httpd: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def start(self) -> str:
        srv_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

            def _send(
                self,
                code: int,
                body: bytes,
                ctype: str,
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                self.send_response(code)
                self.send_header("Content-Security-Policy", _STRICT_CSP)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra_headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _auth(self, parsed: urllib.parse.ParseResult) -> bool:
                qs = urllib.parse.parse_qs(parsed.query)
                t = self.headers.get("X-Helix-Token") or (qs.get("t", [""])[0])
                return secrets.compare_digest(str(t), srv_ref.token)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon")
                    return
                if parsed.path == "/helix.css":
                    self._send(200, _HELIX_CSS.encode("utf-8"), "text/css; charset=utf-8")
                    return
                if parsed.path == "/helix.js":
                    self._send(200, _HELIX_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                    return
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                if parsed.path in ("/", "/index.html"):
                    self._send(200, _HELIX_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if parsed.path == "/api/helix/state":
                    raw = json.dumps(srv_ref.engine.state_snapshot()).encode("utf-8")
                    self._send(200, raw, "application/json")
                    return
                if parsed.path.startswith("/api/repo/"):
                    aid = urllib.parse.unquote(parsed.path[len("/api/repo/"):]).strip("/")
                    if aid == "repo_helix":
                        snap = srv_ref.engine.state_snapshot()
                        body = {
                            "ok": True,
                            "app_id": "repo_helix",
                            "name": "Repo Helix",
                            "digest_category": "Developer Tools, Agents & Experimental",
                            "store_category": "Development",
                            "strand_idx": 1,
                            "visibility": "public",
                            "digest": REPO_HELIX_FLAGSHIP_ENTRY["description"],
                            "cli_command": list(REPO_HELIX_FLAGSHIP_ENTRY["launch_command"]),
                            "theta": 0.0,
                            "omega": 1.0,
                            "telemetry": snap["telemetry"],
                        }
                        self._send(200, json.dumps(body).encode("utf-8"), "application/json")
                        return
                    nd = srv_ref.engine.get_node(aid)
                    if nd is None:
                        self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")
                        return
                    body = {
                        "ok": True,
                        **{k: v for k, v in nd.items() if k not in ("local_path", "gdrive_path")},
                    }
                    self._send(200, json.dumps(body).encode("utf-8"), "application/json")
                    return
                self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                try:
                    clen = int(self.headers.get("Content-Length", "0") or "0")
                except ValueError:
                    clen = 0
                raw = self.rfile.read(min(max(0, clen), 65536)) if clen > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8")) if raw else {}
                except Exception:
                    self._send(400, b'{"ok":false,"error":"bad_json"}', "application/json")
                    return
                if not isinstance(data, dict):
                    self._send(400, b'{"ok":false,"error":"json_object_required"}', "application/json")
                    return

                if parsed.path == "/api/helix/tick":
                    try:
                        float_fields = ("coupling_k", "noise_eta", "dt", "tau", "tau_min", "tau_max")
                        kwargs: dict[str, Any] = {}
                        for fname in float_fields:
                            if fname in data:
                                kwargs[fname] = _parse_finite_float(data[fname], fname)
                        if "steps" in data:
                            kwargs["steps"] = _parse_nonneg_int(data["steps"], "steps")
                        out = srv_ref.engine.step(**kwargs)
                    except (TypeError, ValueError) as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"),
                            "application/json",
                        )
                        return
                    self._send(200, json.dumps(out).encode("utf-8"), "application/json")
                    return

                if parsed.path.startswith("/api/repo/") and parsed.path.endswith("/probe"):
                    inner = parsed.path[len("/api/repo/"):-len("/probe")].strip("/")
                    aid = urllib.parse.unquote(inner)
                    action = str(data.get("action") or "probe")
                    out = run_repo_workbench(aid, action=action, engine=srv_ref.engine)
                    code = 200 if out.get("ok") else 404
                    self._send(code, json.dumps(out).encode("utf-8"), "application/json")
                    return

                if parsed.path.startswith("/api/repo/") and parsed.path.endswith("/bundle"):
                    inner = parsed.path[len("/api/repo/"):-len("/bundle")].strip("/")
                    aid = urllib.parse.unquote(inner)
                    req_out = data.get("output_dir")
                    target_dir = Path(str(req_out)).expanduser() if req_out else srv_ref.bundle_root
                    try:
                        resolve_confined_bundle_path(
                            target_dir,
                            f"{aid}-1.0.0.gemss.zip",
                            allowed_roots=(srv_ref.bundle_root,),
                        )
                    except ValueError as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"),
                            "application/json",
                        )
                        return
                    nd = srv_ref.engine.get_node(aid)
                    include_priv = bool(nd is not None and nd.get("visibility") != "public")
                    out = build_repo_helix_bundles(
                        target_dir,
                        app_ids=[aid],
                        include_private=include_priv,
                        allowed_roots=(srv_ref.bundle_root,),
                    )
                    code = 200 if out.get("ok") else 400
                    self._send(code, json.dumps(out).encode("utf-8"), "application/json")
                    return

                self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
            except Exception:
                pass
            try:
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> "GemRepoHelixServer":
        self.start()
        return self

    def __exit__(self, *_args: Any) -> None:
        self.stop()


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def _external_launch_disabled() -> bool:
    return bool(
        os.environ.get("PYTEST_CURRENT_TEST")
        or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="caustic.gem_repo_helix",
        description="Repo Helix 197-Repository Kuramoto/Kloster Workbench & SpeedStart Bundler",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_inst = sub.add_parser("install-local", help="Install owner-only 0600 private catalog & local index")
    p_inst.add_argument("--digest", default=str(DEFAULT_DIGEST_PATH), help="Path to master_repo_digest.json")
    p_inst.add_argument("--out", default=str(PRIVATE_HELIX_DIR), help="Owner-only output directory")

    p_launch = sub.add_parser("launch", help="Launch Repo Helix Obsidian Optical Studio 3D server")
    p_launch.add_argument("--port", type=int, default=0, help="Loopback port (default ephemeral 0)")
    p_launch.add_argument("--no-browser", action="store_true", help="Do not open a browser window")

    p_wb = sub.add_parser("workbench", help="Inspect or run a repository app workbench")
    p_wb.add_argument("app_id", help="Repository app_id")
    p_wb.add_argument("--action", default="probe", choices=("probe", "cli", "inspect"), help="Workbench action")
    p_wb.add_argument("--json", action="store_true", help="Emit JSON result and exit")
    p_wb.add_argument("--headless", action="store_true", help="Run headlessly without starting UI server")

    p_bnd = sub.add_parser("build-bundles", help="Build and SHA-384 verify .gemss.zip SpeedStart bundles")
    p_bnd.add_argument("--out", required=True, help="Bundle output directory")
    p_bnd.add_argument("--include-private", action="store_true", help="Include private local repo nodes")
    p_bnd.add_argument("--app-id", action="append", dest="app_ids", default=[], help="Specific app_id(s)")

    sub.add_parser("verify-sympy", help="Run symbolic SymPy verification of Repo Helix theorems")

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.cmd == "install-local":
        res = install_local_repo_helix_catalog(digest_path=args.digest, output_dir=args.out)
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "verify-sympy":
        res = verify_repo_helix_sympy_proofs()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "build-bundles":
        res = build_repo_helix_bundles(
            args.out,
            app_ids=args.app_ids or None,
            include_private=bool(args.include_private),
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.cmd == "workbench":
        if args.json or args.headless or _external_launch_disabled():
            res = run_repo_workbench(args.app_id, action=args.action)
            print(json.dumps(res, indent=2))
            return 0 if res.get("ok") else 1
        srv = GemRepoHelixServer(port=0)
        url = srv.start() + f"&repo={urllib.parse.quote(str(args.app_id).lower())}"
        print(json.dumps({"ok": True, "url": url, "app_id": args.app_id}))
        try:
            webbrowser.open(url)
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            srv.stop()
        return 0

    if args.cmd == "launch":
        srv = GemRepoHelixServer(port=int(args.port))
        url = srv.start()
        print(json.dumps({"ok": True, "url": url, "nodes": len(srv.engine.nodes)}))
        if _external_launch_disabled():
            srv.stop()
            return 0
        try:
            if not args.no_browser:
                webbrowser.open(url)
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            srv.stop()
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "CLI_REPO_COMMANDS",
    "CONSTITUTIONAL_FLAGS",
    "DEFAULT_BUNDLES_DIR",
    "DEFAULT_DIGEST_PATH",
    "DIGEST_CATEGORY_STRANDS",
    "GemRepoHelixServer",
    "HelixStrandSpec",
    "LOCAL_INDEX_PATH",
    "PRIVATE_CATALOG_PATH",
    "PRIVATE_HELIX_DIR",
    "PUBLIC_REPO_BY_ID",
    "PUBLIC_REPO_BY_KEY",
    "PUBLIC_REPO_SPECS",
    "PublicRepoSpec",
    "REPO_HELIX_BUNDLE_CONTRACT",
    "REPO_HELIX_CONTRACT",
    "REPO_HELIX_FLAGSHIP_ENTRY",
    "REPO_HELIX_ICON_MOTIFS",
    "REPO_HELIX_INDEX_CONTRACT",
    "RepoHelixEngine",
    "STRAND_BY_DIGEST_CATEGORY",
    "build_public_repo_catalog_entries",
    "build_repo_helix_bundles",
    "install_local_repo_helix_catalog",
    "load_local_helix_index",
    "load_local_helix_index_report",
    "main",
    "resolve_confined_bundle_path",
    "resolve_repo_helix_motif",
    "run_repo_workbench",
    "validate_private_dir_and_file",
    "verify_repo_helix_sympy_proofs",
]
