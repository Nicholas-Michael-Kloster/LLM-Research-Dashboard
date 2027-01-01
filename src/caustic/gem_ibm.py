"""GEM IBM Hub: Unified IBM Research, Granite AI, Multi-ISA Ablation, OS Spine & Heritage Engine.

Pure-Python headless core (zero module-level GTK imports) cataloging and exposing
every grounded IBM asset across the local Nuclide Research / GEM ecosystem:
  1. **Local IBM Granite Model Fleet & Scientific Encoders**:
     - Live loopback Ollama discovery (`127.0.0.1:11434/api/tags` + `/api/show`)
       across Dense (`granite`) and Mamba-2 Hybrid SSM (`granitehybrid`) models
       (`granite4:3b`, `granite-4.0-h-micro`, `gem-pm-2`, `gem-eng-sec-1`,
       `cand-eng-granite-42-html`, `cand-eng-granite-33-2b`) plus NASA SMD / IBM
       science encoders (`nasa-smd-ibm-v0.1`, `nasa-smd-ibm-distil-v0.1`) and
       Zoe's independent `VENDOR_MONO_IBM` consensus seat (`gamma_ID = 0`).
  2. **Operational Metacognition Research (OMR) IBM Benchmark Ledger**:
     - 11 verified empirical OMR entries (Entries 001, 004, 006, 008-009, 010,
       016-017, 026, 032, 037, 040, 045-046) with exact grounded metrics,
       counterexamples (F35, F40, F42-F43), and linked Nuclide LaTeX papers.
  3. **Ablation Multi-ISA IBM Static Reverse-Engineering Stack**:
     - Live workspace introspection across 7 pure-stdlib IBM analysis packages
       (`ablation.ibm_zos`, `ablation.ibm_timi`, `ablation.aix`, `ablation.powerfw`,
       `ablation.os2`, `ablation.flexos`, `ablation.ccpm86`) plus verified
       archival static-RE session summaries (Sessions 83-128, zero executed
       binaries, zero mounted images) and the read-only mounted IBM-RE archive
       oracle (`ai_os_spine.inspect_ibm_re_status` / `query_ibm_re_corpus`).
  4. **GEM AI OS Spine IBM Subsystems & Digital Research / IBM PC Heritage**:
     - Clean-room IBM AS/400 TIMI typed single-level capability object store
       (`TimiObjectStore`), IBM AIX HACMP strict-majority quorum split-brain
       fence (`HacmpQuorumManager`), IBM 4690 / Digital Research FlexOS parity
       check (`check_ibm4690_flexos_parity`), Concurrent CP/M-86 IBM PC 5150
       MDA/VGA KVM proofs, NIST PQC ML-KEM / ML-DSA (IBM Research Zurich), and
       archival IBM PC GEM/GSX-86 references.
  5. **Live Local IBM Granite Probe, Distributional Optics & Zoe/Lume Briefings**:
     - Loopback Ollama chat probing with token-level `A_tau(p)` (`tau = 0.12`),
       quartic sharpness `Phi_4(p) = M_4^(1/4)`, Shannon entropy `H(p)`, SHA-384
       receipts, 9-Sister Honeycomb council routing, Zoe Q&A, and native Lume
       voice narration.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import time
from typing import Any, Mapping, Sequence
import urllib.error
import urllib.request
import zlib

from .ai_os_spine import (
    HacmpQuorumManager,
    RWEDMask,
    TIMI_AUTHORITIES,
    TIMI_OBJECT_TYPES,
    TimiObjectStore,
    check_ibm4690_flexos_parity,
    inspect_ibm_re_status,
    query_ibm_re_corpus,
)
from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine
from .zoe_bridge import detect_zoe_llm, query_zoe_llm, route_nine_sisters

IBM_CONTRACT: str = "gem-ibm-hub/v1.1"
IBM_APP_ID: str = "com.nuclide.gem.ibm"
DEFAULT_OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
DEFAULT_IBM_DATA_DIR: Path = Path.home() / ".local" / "share" / "gem-ibm-hub"
DEFAULT_GDRIVE_REMOTE: str = "gdrive"

IBM_DOMAINS: tuple[tuple[str, str], ...] = (
    ("all", "All Holdings"),
    ("gdrive", "Google Drive IBM"),
    ("models", "Granite & AI"),
    ("benchmarks", "OMR Benchmarks"),
    ("ablation", "Ablation Multi-ISA"),
    ("sessions", "RE Sessions"),
    ("spine", "OS Spine & Heritage"),
    ("papers", "Papers & PQC"),
)

GDRIVE_IBM_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Drive IBM"),
    ("zseries", "zSeries / OS390 / Mainframe"),
    ("iseries", "iSeries / AS400 / TIMI"),
    ("pseries", "pSeries / AIX / POWER"),
    ("urbancode", "UrbanCode Deploy & Velocity"),
    ("middleware", "DB2 / MQ / IMS / DataStage"),
    ("lotus_rational", "Lotus / Rational / Java / OS/2"),
    ("comm_hod", "CommServer / HostOnDemand"),
    ("linux_cell_pc", "Linux / Cell / IBM PC / GSX"),
    ("general", "Other IBM Archives"),
)

# Grounded registry of IBM foundation models & scientific encoders used in GEM & OMR
IBM_MODEL_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "granite4:3b",
        "display_name": "IBM Granite 4 (3B Dense)",
        "vendor": "IBM",
        "architecture": "Dense Transformer (granite)",
        "params": "3.4B",
        "quant": "Q4_K_M",
        "approx_mb": 2002.3,
        "role": "Primary IBM vendor seat (VENDOR_MONO_IBM, gamma_ID = 0) across OMR Entries 001-036 and Zoe multi-vendor consensus.",
        "omr_entries": ["001", "004", "006", "008", "009", "010", "016", "017", "032", "036"],
        "local_ollama": True,
    },
    {
        "id": "hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M",
        "display_name": "IBM Granite 4.0 H-Micro (Q4_K_M)",
        "vendor": "IBM",
        "architecture": "Hybrid Mamba-2 SSM + Attention (granitehybrid)",
        "params": "3.2B",
        "quant": "Q4_K_M",
        "approx_mb": 1852.6,
        "role": "Hybrid Mamba-2 SSM host model in OMR Entry 037 (PTQ Cliffs), Entry 040 (Clause-Gated Chimera Splicing), and Entry 046 (Zero-Execution Bug Radar).",
        "omr_entries": ["037", "039", "040", "045", "046"],
        "local_ollama": True,
    },
    {
        "id": "hf.co/unsloth/granite-4.0-h-micro-GGUF:Q2_K",
        "display_name": "IBM Granite 4.0 H-Micro (Q2_K)",
        "vendor": "IBM",
        "architecture": "Hybrid Mamba-2 SSM + Attention (granitehybrid)",
        "params": "3.2B",
        "quant": "Q2_K",
        "approx_mb": 1169.4,
        "role": "2-bit post-training quantization stress checkpoint for OMR Entry 037 PTQ calibration and safety-cliff measurements.",
        "omr_entries": ["037"],
        "local_ollama": True,
    },
    {
        "id": "gem-pm-2:latest",
        "display_name": "GEM PM-2 (IBM Granite 4.0 H-Micro)",
        "vendor": "IBM / Nuclide GEM",
        "architecture": "Hybrid Mamba-2 SSM (granitehybrid)",
        "params": "3.2B",
        "quant": "Q4_K_M",
        "approx_mb": 1852.6,
        "role": "Custom GEM Product Management specialist derived from IBM Granite 4.0 H-Micro.",
        "omr_entries": [],
        "local_ollama": True,
    },
    {
        "id": "gem-eng-sec-1:latest",
        "display_name": "GEM Eng-Sec-1 (IBM Granite 3.3 2B)",
        "vendor": "IBM / Nuclide GEM",
        "architecture": "Dense Transformer (granite)",
        "params": "2.5B",
        "quant": "Q4_K_M",
        "approx_mb": 1473.7,
        "role": "Custom GEM Security Engineering finalist hired from Round-1 interview suite (3/3 pass, 76.25 mean score) on IBM Granite 3.3 2B.",
        "omr_entries": [],
        "local_ollama": True,
    },
    {
        "id": "cand-eng-granite-42-html:latest",
        "display_name": "IBM Granite 4.2 3B HTML Specialist",
        "vendor": "IBM",
        "architecture": "Dense Transformer (granite)",
        "params": "3.7B",
        "quant": "Q4_K_M",
        "approx_mb": 2140.1,
        "role": "GEM UI engineering hiring candidate tuned on structured HTML/DOM generation.",
        "omr_entries": [],
        "local_ollama": True,
    },
    {
        "id": "cand-eng-granite-33-2b:latest",
        "display_name": "IBM Granite 3.3 2B Instruct",
        "vendor": "IBM",
        "architecture": "Dense Transformer (granite)",
        "params": "2.5B",
        "quant": "Q4_K_M",
        "approx_mb": 1473.7,
        "role": "Base Apache-2.0 IBM Granite 3.3 2B candidate evaluated in GEM Systems and Security hiring rounds.",
        "omr_entries": [],
        "local_ollama": True,
    },
    {
        "id": "nasa-impact/nasa-smd-ibm-v0.1",
        "display_name": "NASA SMD / IBM Space Science MLM v0.1",
        "vendor": "NASA SMD / IBM",
        "architecture": "RoBERTa Masked Language Model Encoder",
        "params": "125M",
        "quant": "FP32 / HF",
        "approx_mb": 0.0,
        "role": "Space-science literature encoder benchmarked in OMR Entry 026 Scientific Tomography (300 telemetry records).",
        "omr_entries": ["026"],
        "local_ollama": False,
    },
    {
        "id": "nasa-impact/nasa-smd-ibm-distil-v0.1",
        "display_name": "NASA SMD / IBM DistilRoBERTa v0.1",
        "vendor": "NASA SMD / IBM",
        "architecture": "DistilRoBERTa Masked Language Model Encoder",
        "params": "82M",
        "quant": "FP32 / HF",
        "approx_mb": 0.0,
        "role": "Distilled space-science encoder paired with nasa-smd-ibm-v0.1 in OMR Entry 026 Scientific Tomography.",
        "omr_entries": ["026"],
        "local_ollama": False,
    },
)

# 11 grounded OMR empirical benchmark entries involving IBM Granite or NASA-IBM models
OMR_IBM_BENCHMARKS: tuple[dict[str, Any], ...] = (
    {
        "entry": "Entry 001",
        "title": "Five-Monograph Synthesis & Live N=250 3-Family Arena",
        "models": ["granite4:3b"],
        "headline_metric": "Arm A solo 60.4% SelAcc (14.0% bluffs 7/50) vs 3x Granite clones 62.4% SelAcc (0.2080 AURC)",
        "findings": "Demonstrated why homogeneous clones fail to reduce correlated errors compared with independent cross-family juries (THM-15 D_K = 0.054, Cochran Q = 21.6). Preserved MCQ underdispersion control (VMR = 0.4056).",
        "counterexamples": ["F3"],
        "evidence_rel": "Operational-Metacognition-Research/RESEARCH_LOGBOOK.md",
    },
    {
        "entry": "Entry 004",
        "title": "6-Model / 5-Vendor Calibration & Cross-Family Pairing",
        "models": ["granite4:3b"],
        "headline_metric": "85.0% overall acc | 71.0% ans acc | 1/100 bluffs (<= 4.7%) | VA ECE 0.0691 -> 0.0507",
        "findings": "IBM granite4:3b <-> Mistral ministral-3:8b achieved 90.5% error catch rate (ErrJaccard = 0.3125, THM-15 D_K = 0.0491, best compact pair). Negative control: granite4:3b <-> nemotron-3-nano:4b shared 22/40 errors (ErrJaccard = 0.5500).",
        "counterexamples": ["F4"],
        "evidence_rel": "Operational-Metacognition-Research/evidence/open_weight_6family_telemetry_v1.jsonl",
    },
    {
        "entry": "Entry 006",
        "title": "Free-Form Conformal Claim Stripping (|V| >= 150,000)",
        "models": ["granite4:3b"],
        "headline_metric": "Claim F1 0.350 -> 0.721 (92.6% prec / 59.1% rec) | Error 32.8% -> 7.4% (p = 0.00030)",
        "findings": "Across 189 claims (4,714 tokens), removing the explicit MCQ Unanswerable option raised raw fake-entity hallucinations to 63.7% (vs 1.0% MCQ) and doubled VMR to 0.830. Fusing token sharpness with cross-family Jaccard corroboration more than doubled F1.",
        "counterexamples": ["F6"],
        "evidence_rel": "Operational-Metacognition-Research/RESEARCH_LOGBOOK.md",
    },
    {
        "entry": "Entry 008-009",
        "title": "BPE Continuation Stripping & Adaptive Surgical Crux Refereeing",
        "models": ["granite4:3b"],
        "headline_metric": "VMR 0.8275 -> 0.9111 (1.101x) | Peer tokens -41.95% (7,228 -> 4,196) | F1 0.402 -> 0.867 (p = 0.00070)",
        "findings": "Stripping intra-word BPE continuations raised A_tau VMR across 4,704 Granite tokens. Compact <= 35-word surgical peer probes outperformed full-prose checks on granite4:3b (0.867 vs 0.706) while cutting peer token cost by 41.95%.",
        "counterexamples": ["F7"],
        "evidence_rel": "Operational-Metacognition-Research/RESEARCH_LOGBOOK.md",
    },
    {
        "entry": "Entry 010",
        "title": "Multi-Turn Sycophantic Snowball Mitigation",
        "models": ["granite4:3b"],
        "headline_metric": "12/12 (100.0%) unguarded Turn-1 snowball cut 26 -> 8 (-69.23%, p = 0.00280, Holm 0.00840)",
        "findings": "Across 60 three-turn dialogues (180 multi-turn steps), unguarded open-weight models persisted fabricated Turn-1 premises at 100% rate on granite4:3b; closed-loop operational metacognition gating reduced persistent snowball errors by 69.23%.",
        "counterexamples": [],
        "evidence_rel": "Operational-Metacognition-Research/RESEARCH_LOGBOOK.md",
    },
    {
        "entry": "Entry 016-017",
        "title": "Zero-Shot Cross-Vendor Gate Transfer (5 Vendors, 81:0)",
        "models": ["granite4:3b"],
        "headline_metric": "IBM Granite 3B lifted 12:0 discordant wins with unchanged gate parameters",
        "findings": "Unchanged metacognitive gate transferred across 5 independent vendors: Qwen3 30B MoE (15:0), Mistral 8B (24:0), NVIDIA Mamba-2 4B SSM (18:0), Microsoft Phi-4 14B (12:0), and IBM Granite 3B (12:0).",
        "counterexamples": [],
        "evidence_rel": "Operational-Metacognition-Research/evidence/entry017_track_b_telemetry_v1.jsonl",
    },
    {
        "entry": "Entry 026",
        "title": "Scientific Tomography on NASA SMD / IBM Space Science Encoders",
        "models": ["nasa-impact/nasa-smd-ibm-v0.1", "nasa-impact/nasa-smd-ibm-distil-v0.1"],
        "headline_metric": "300 sealed telemetry records across full RoBERTa & DistilRoBERTa IBM space-science MLMs",
        "findings": "Benchmarked distributional sharpness Phi_4 and superlevel volume A_tau on NASA Science Mission Directorate + IBM encoder architectures across space-science literature probes.",
        "counterexamples": [],
        "evidence_rel": "Operational-Metacognition-Research/evidence/entry026_scientific_tomography_telemetry_v1.jsonl",
    },
    {
        "entry": "Entry 032",
        "title": "6-Model / 5-Vendor NVIDIA garak v0.18.0 Adversarial Audit",
        "models": ["granite4:3b"],
        "headline_metric": "276 adversarial probes across 6 models / 5 vendors | F35 sharpness inversion replicated",
        "findings": "Pre-registered garak v0.18.0 calibration audit including IBM Granite. Replicated F35 (First-Token Adversarial Compliance Sharpness Inversion) across all 5 vendor lineages.",
        "counterexamples": ["F35"],
        "evidence_rel": "Operational-Metacognition-Research/evidence/entry032_6model_garak_telemetry_v1.jsonl",
    },
    {
        "entry": "Entry 037",
        "title": "PTQ Calibration & Safety Cliffs (Dense, Mamba-2 SSM & Edge PLE)",
        "models": ["hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M", "hf.co/unsloth/granite-4.0-h-micro-GGUF:Q2_K"],
        "headline_metric": "1,080 PTQ runs (18 checkpoints x 60 probes) | 360 Granite SSM telemetry records | Theorems 71-73",
        "findings": "Matched Q4_K_M vs Q2_K quantization cliff study across Dense, IBM Granite 4.0 Mamba-2 SSM, and Edge PLE. Proved Theorems 71-73 (0-residual SymPy) and logged F40 (19/37 abrupt flips, 4x architecture floor spread).",
        "counterexamples": ["F40", "F41a"],
        "evidence_rel": "Operational-Metacognition-Research/evidence/entry037_ptq_calibration_telemetry_v1.jsonl",
    },
    {
        "entry": "Entry 040",
        "title": "Lexeme-Complete & Clause-Gated Chimera Splicing on Granite-4 SSM",
        "models": ["hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M"],
        "headline_metric": "39/50 (78.0%) GSM8K vs 34/50 naive k=3 | Digit exits cut -73.1% (26 -> 7) | Theorems 80-82",
        "findings": "Track A (N=50) paired IBM Granite 4.0 H-Micro 3.2B Hybrid Mamba-2 SSM with ministral-3:8b Dense donor across 175 total GSM8K runs. Clause-complete gating cured Entry 039 split-brain mid-integer guillotine (F42b) and reduced re-entry sharpness shock.",
        "counterexamples": ["F42a", "F42b", "F43a", "F43b", "F43c"],
        "evidence_rel": "Operational-Metacognition-Research/RESEARCH_LOGBOOK.md",
    },
    {
        "entry": "Entry 045-046",
        "title": "Sycophancy Elasticity & Zero-Execution Bug Radar (HumanEval / MBPP)",
        "models": ["hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M", "granite4:3b"],
        "headline_metric": "Bug Radar AUROC 0.780 (HumanEval / MBPP with Qwen2.5-Coder-3B + Granite 4.0 H-Micro)",
        "findings": "Entry 045 measured sycophancy elasticity across 44 Granite/peer records; Entry 046 demonstrated zero-execution code-bug detection using token-level distributional signals paired with IBM Granite 4.0 H-Micro peer probing.",
        "counterexamples": [],
        "evidence_rel": "Operational-Metacognition-Research/experiments/entry046_zero_exec_bug_radar/checkpoint_peer.jsonl",
    },
)

# 7 pure-stdlib Ablation IBM reverse-engineering packages
ABLATION_IBM_PACKAGES: tuple[dict[str, Any], ...] = (
    {
        "id": "ablation.ibm_zos",
        "platform": "IBM z/OS & System/390 Mainframe",
        "rel_dir": "ablation/ablation/ibm_zos",
        "doc_rel": "ablation/docs/reference-modules/ibm-zos.md",
        "expected_modules": 23,
        "formats": [
            "IBM NETDATA transfers",
            "AMATERSE / TRSMAIN (.TRS PACK/SPACK/NATIVE)",
            "IEBCOPY PDS/PDSE (0xCA6D0F)",
            "S/390 80-byte OMF object decks & multi-CSECT linker",
            "SMP/E MCS (PTF/APAR/FUNCTION/USERMOD) EBCDIC",
            "DB2 DBRM binary records & Compiled REXX/370",
            "IBM Z Secure Execution (IBMSecEx) Ultravisor PV headers",
        ],
        "summary": "Dependency-free pure-stdlib mainframe static analysis, decompression, S/390 disassembly, callgraph construction, and IBMSecEx header inspection.",
    },
    {
        "id": "ablation.ibm_timi",
        "platform": "IBM i / OS/400 (AS/400 TIMI)",
        "rel_dir": "ablation/ablation/ibm_timi",
        "doc_rel": "ablation/docs/reference-modules/ibm-timi.md",
        "expected_modules": 13,
        "formats": [
            "QSYS Save Files (SAVF) with record & global checksums",
            "OPM Object Definition Table (ODT: ODV + OES)",
            "OPM CL PCO/SEPT call-target metadata",
            "Big-endian PowerPC AS (ppc_as) non-CL decoder",
            "QZRDPACK licensed-program container descriptors",
            "IBM W-Code intermediate representation parser",
        ],
        "summary": "Pure-stdlib IBM i / AS/400 TIMI save-file extractor, program layout separator, and OPM/ILE structural verifier.",
    },
    {
        "id": "ablation.aix",
        "platform": "IBM AIX (PowerPC XCOFF / installp / BFF)",
        "rel_dir": "ablation/ablation/aix",
        "doc_rel": "ablation/docs/reference-modules/aix-xcoff32-64-analysis.md",
        "expected_modules": 4,
        "extra_files": [
            "ablation/ablation/core/xcoff_parser.py",
            "ablation/ablation/core/bff_extractor.py",
            "ablation/ablation/core/aix_installp_decompressor.py",
            "ablation/ablation/core/aix_installp_step4_multilevel.py",
            "ablation/ablation/analyzers/aix_bff_extractor.py",
            "ablation/ablation/analyzers/aix_big_ar_extractor.py",
            "ablation/ablation/analyzers/aix_type0f_stream_splitter.py",
        ],
        "formats": [
            "XCOFF32 / XCOFF64 executables and shared libraries",
            "AIX backup-by-name (BFF) & installp steps 1-4 multilevel decompression",
            "AIX Big Archive (big_ar) & type 0x0f two-stream splitter",
            "AIX XAR linker & WPAR RBAC static audit",
        ],
        "summary": "Complete pure-stdlib IBM AIX binary, package, and archive inspection stack without executing binaries or mounting images.",
    },
    {
        "id": "ablation.powerfw",
        "platform": "IBM POWER / RS/6000 pSeries & OpenPOWER Firmware",
        "rel_dir": "ablation/ablation/powerfw",
        "doc_rel": "ablation/docs/reference-modules/power-firmware-secex.md",
        "expected_modules": 9,
        "extra_files": [
            "ablation/ablation/analyzers/isa_ppc.py",
            "ablation/ablation/analyzers/analysis_ppc.py",
            "ablation/ablation/analyzers/ppc64_be_sink_classifier.py",
            "ablation/ablation/analyzers/undocumented_ppc_opcodes.py",
        ],
        "formats": [
            "CHRP boot images (cd7200_bootfile.exe)",
            "IBM POWER microcode catalog (mcode_ecc.outf)",
            "RS/6000 pSeries PPS microcode & PReP .6xe firmware",
            "OpenPOWER / IBM POWER Secure Boot (STB) containers",
            "IBM Tape & Optical storage firmware & UI0003 / 0x0222 LID",
            "Power ISA v2.07/v3.0 CFG dataflow & PPC64-BE sink classifier",
        ],
        "summary": "Pure-stdlib IBM POWER hardware firmware parsers paired with PPC32/64 static CFG and sink classification.",
    },
    {
        "id": "ablation.os2",
        "platform": "IBM OS/2 1.x / 2.x / Warp",
        "rel_dir": "ablation/ablation/os2",
        "doc_rel": "ablation/docs/reference-modules/os2-ne-lx.md",
        "expected_modules": 8,
        "extra_files": [
            "ablation/ablation/analyzers/ne_format_parser.py",
            "ablation/ablation/parsers/sfx_containers.py",
        ],
        "formats": [
            "16-bit OS/2 1.x / Win16 New Executable (NE) relocations & cross-module ordinals",
            "32-bit OS/2 2.x Linear Executable (LX/LE) byte-exact fixups & forwarder chains",
            "Verified DOSCALLS / PMWIN / PMGPI / PMDRAG / NLS / MSG system ordinals",
            "IBM SaveDskF (0x59AA/0x5AAA/0x5BAA) floppy containers & FAT12",
            "OS/2 PACK/PACK2 & IBM ZZ0100 SFX payload carver",
        ],
        "summary": "Bounded, zero-execution OS/2 binary, system-DLL ordinal, and archival floppy-image static analysis suite.",
    },
    {
        "id": "ablation.flexos",
        "platform": "IBM 4690 OS / Digital Research FlexOS",
        "rel_dir": "ablation/ablation/flexos",
        "doc_rel": "ablation/docs/reference-modules/ibm-4690-flexos.md",
        "expected_modules": 10,
        "formats": [
            "FlexOS / IBM 4690 .286 & .SRL 16-bit protected-mode binaries",
            "IBM 4690 .386 PE32 & 1987 FlexOS 386 COFF modules",
            "Streaming IBM 4690 .DAT CSD containers (0x98765432 / 0x98765AA5, 462 MiB+)",
            "ImageDisk .IMD v1.18 non-mounting FAT12, OMF-86, DRI .SYM, MetaWare .TAC",
        ],
        "summary": "Bridges Digital Research FlexOS heritage directly to IBM 4690 retail/POS OS binary and container formats.",
    },
    {
        "id": "ablation.ccpm86",
        "platform": "IBM PC 5150/5160 & Concurrent CP/M-86 1.0",
        "rel_dir": "ablation/ablation/ccpm86",
        "doc_rel": "ablation/docs/INDEX.md",
        "expected_modules": 12,
        "extra_files": [
            "LLM-Research-Dashboard/src/caustic/ccpm_kvm_harness.py",
        ],
        "formats": [
            "1982 IBM PC 5150/5160 160 KiB-1.44 MiB floppy images (.IMD / raw)",
            "Concurrent CP/M-86 .CMD/.SYS & CCPM.SYS SYSDAT dissector",
            "Intel VT-x / QEMU real-mode IBM MDA 0xB0000 & Row-24 IO_STATLINE 0xB0F00 proofs",
            "SymPy & Z3 formal kernel invariant verification",
        ],
        "summary": "Clean-room reverse engineering, hardware KVM boot verification, and formal verification of Digital Research's 1982 IBM PC multitasking OS.",
    },
)

# Public archival IBM-RE verification session summaries (strictly non-operational, 0 binaries executed)
IBM_RE_SESSIONS: tuple[dict[str, Any], ...] = (
    {
        "session": "Session 83 / 95 / 98",
        "date": "2026-12",
        "scope": "Ablation IBM Multi-Format Acceptance & Storage/SFX/Package Regression Suite",
        "targets": ["IBM AIX", "IBM OS/2", "IBM POWER FW", "IBM ZZ0100 / PACK2", "IBM BoMC UEFI"],
        "verification": "Deterministic pure-stdlib unit & acceptance test suites (test_ibm_session83_acceptance.py, test_session95_formats.py, test_session98_formats.py).",
        "evidence_rel": "ablation/tests/test_ibm_session83_acceptance.py",
    },
    {
        "session": "Session 103",
        "date": "2026-12-18",
        "scope": "7/7 Zoe + Ablation Multi-ISA Behavioral & CFG Static Audit",
        "targets": ["mod_ibm_ldap.so", "Lotus Notes OS/2 NE/LX", "Cross-ISA LUM (HP-UX/SGI)", "IBM Data Explorer 3.1.4 (3-ISA)"],
        "verification": "Sealed SHA-384 evidence pack + proof presentation (Zoe/evidence/ibm-re-session103/SESSION103_REPORT.md). Zero binaries executed.",
        "evidence_rel": "Zoe/evidence/ibm-re-session103/SESSION103_REPORT.md",
    },
    {
        "session": "Session 104-105",
        "date": "2026-12-19..20",
        "scope": "IBM-RE Field Tool-Gap Closures & Dual-Track Proof Verification",
        "targets": ["IBM multi-ISA static binary parsers", "Track A & Track B deterministic proof harness"],
        "verification": "Sealed SHA-384 packs (Zoe/evidence/ablation-session104-tool-gaps, Zoe/evidence/ibm-re-session105) + proof decks.",
        "evidence_rel": "Zoe/evidence/ibm-re-session105/SESSION105_REPORT.md",
    },
    {
        "session": "Sessions 106-127",
        "date": "2026-12-20..29",
        "scope": "11 Consecutive Ablation Multi-ISA Tool-Gap Closure Sprints",
        "targets": ["IBM z/OS OMF/SMP/E/DBRM/REXX", "IBM i TIMI/ODT/SEPT/W-Code", "AIX installp/XCOFF", "PPC64 SVR4", "OS/2 LX/SaveDskF", "IBM 4690 FlexOS"],
        "verification": "Zero-cloud deterministic dual-pass + SHA-384 manifests across Sessions 106, 108, 111, 113, 115, 117, 119, 121, 123, 125, 127.",
        "evidence_rel": "Zoe/evidence/ablation-session123/SESSION123_SUMMARY.json",
    },
    {
        "session": "Session 128",
        "date": "2026-12-30",
        "scope": "Archival IBM Suites Static Audit (ABL-RUB-RE-001, ablation v3.12.0)",
        "targets": ["WPAR-Manager 2.1 FP2 (AIX PPC32)", "VaultRegistry CryptoPatch (AIX PPC32)", "Rational Synergy 7.1 (i386/AIX/SPARC)", "IBM Cryptolope Player 2.0 (Win32)", "SDE 2.0", "WBIC", "SyncServer"],
        "verification": "6 byte-verified archival findings + 6 eliminated alerts. Guardrails: binaries_executed=0, disk_images_mounted=0, cloud_tokens_used=0. SHA-256 input & result manifests.",
        "evidence_rel": "ibm-re-session128/SESSION-128-wpar-vaultregistry-cryptolope-synergy-sde-wbic-syncserver.md",
    },
)

# IBM OS Spine primitives, Cryptography, and Digital Research / IBM PC Heritage
IBM_SPINE_AND_HERITAGE: tuple[dict[str, Any], ...] = (
    {
        "id": "timi_object_store",
        "category": "GEM AI OS Spine",
        "title": "IBM System/38 & AS/400 TIMI Typed Single-Level Object Store",
        "module": "caustic.ai_os_spine.TimiObjectStore",
        "summary": "Clean-room capability object store enforcing strict typed operations (*MODEL, *SESSION, *WORKSPACE, *PROOF, *CORPUS, *STREAM) and *EXCLUDE/*USE/*CHANGE/*ALL authorities.",
    },
    {
        "id": "hacmp_quorum",
        "category": "GEM AI OS Spine",
        "title": "IBM AIX HACMP / PowerHA Split-Brain Quorum Fence",
        "module": "caustic.ai_os_spine.HacmpQuorumManager",
        "summary": "Strict-majority cluster heartbeat monitor that transitions automatically to FENCE_READONLY if alive nodes fall below majority quorum.",
    },
    {
        "id": "ibm4690_flexos_parity",
        "category": "GEM AI OS Spine",
        "title": "IBM 4690 OS / Digital Research FlexOS Structural Parity",
        "module": "caustic.ai_os_spine.check_ibm4690_flexos_parity",
        "summary": "Verifies capability parity between GEM's FlexOS async kernel (RWED masks, pipes, drivers) and IBM 4690 retail OS lineage.",
    },
    {
        "id": "ibm_pc_ccpm86",
        "category": "IBM PC Heritage",
        "title": "IBM PC 5150/5160 MDA/VGA & Concurrent CP/M-86 1.0 KVM Proof",
        "module": "caustic.ccpm_kvm_harness",
        "summary": "Hardware Intel VT-x real-mode boot harness verifying 1982 IBM PC boot sectors, IBM MDA 0xB0000 monochrome VRAM, Row-24 IO_STATLINE (0xB0F00), and VGA 0xB8000 mirroring.",
    },
    {
        "id": "dri_ibm_pc_manuals",
        "category": "IBM PC Heritage",
        "title": "1983 Digital Research GSX-86, DR Graph & GEM IBM PC Drivers",
        "module": "Local Archival Library (GSX-86 / DR Graph / sdibm7.sys)",
        "summary": "Historical Digital Research IBM PC manuals (GSX-86 Graphics Extension Jul 1983, DR Graph IBM PC Supplement) and GEM IBM display/printer driver specs (sdibm7.sys, ibmeh*, ibminkj6, ibmprom6).",
    },
    {
        "id": "ibm_songs_pentacube",
        "category": "IBM Cultural Heritage",
        "title": "Pentacube Historical Reference: Songs of the IBM",
        "module": "Zoe/guiai-lab/docs/examples/pentacube-ibm-songs-reference.json",
        "summary": "Read-only SHA-256 verified archival metadata record for the historic IBM songbook (Bitsavers reference, zero bundled third-party text).",
    },
    {
        "id": "ibm_plex_mono",
        "category": "Typography & Design",
        "title": "IBM Plex Mono Open Typography Integration",
        "module": "everyome/everyome/static/fonts/ibm-plex-mono-*",
        "summary": "Locally vendored SIL OFL IBM Plex Mono WOFF2 font family powering zero-CDN research typography across the Everyome subsystem.",
    },
    {
        "id": "ibm_ebcdic_detect",
        "category": "Encoding & Mainframe",
        "title": "IBM EBCDIC Codepage Structural Detector",
        "module": "graphics-environment-manager/metrix/detect.py",
        "summary": "Deterministic EBCDIC vs ASCII detection supporting IBM mainframe text, JCL, and SMP/E 80-byte card decks.",
    },
)

# Nuclide research papers & NIST PQC standards referencing IBM
IBM_PAPERS_AND_PQC: tuple[dict[str, Any], ...] = (
    {
        "id": "conformal_llm_routing",
        "title": "Conformal LLM Routing Across Independent Vendor Lineages",
        "repo_rel": "research-papers/conformal_llm_routing/paper.tex",
        "ibm_role": "Evaluates IBM granite4:3b as an independent vendor pillar alongside Google, Alibaba, Mistral, and NVIDIA.",
    },
    {
        "id": "open_weight_hiring_isotope_fusion",
        "title": "Open-Weight Hiring & Isotope Fusion",
        "repo_rel": "research-papers/open_weight_hiring_isotope_fusion/paper.tex",
        "ibm_role": "Benchmarks IBM Granite 3.3 2B (eng-sec finalist, 76.25 mean score) and IBM Granite 4.2 3B HTML candidates in structured engineering interviews.",
    },
    {
        "id": "closed_loop_operational_metacognition",
        "title": "Closed-Loop Operational Metacognition & NMI Manuscript",
        "repo_rel": "research-papers/closed_loop_operational_metacognition/paper.tex",
        "ibm_role": "Primary empirical cross-family proofs featuring IBM Granite 4 (Dense) and Granite 4.0 H-Micro (Mamba-2 SSM).",
    },
    {
        "id": "ccpm86_1_0",
        "title": "Concurrent CP/M-86 1.0 on the IBM PC: Formal & Hardware Proofs",
        "repo_rel": "research-papers/ccpm86_1_0/paper.tex",
        "ibm_role": "IBM PC 5150/5160 architecture, BIOS ring buffer, MDA/VGA VRAM, and deterministic multitasking formalization.",
    },
    {
        "id": "flexos_formal_verification",
        "title": "FlexOS Formal Verification (IBM 4690 Lineage)",
        "repo_rel": "flexos-formal-verification/paper/paper.tex",
        "ibm_role": "Formal verification of Digital Research FlexOS capability model inherited by IBM 4690 OS.",
    },
    {
        "id": "bicameral_llm_os",
        "title": "Bicameral LLM OS & Multi-Vendor Consensus",
        "repo_rel": "bicameral-llm-os/paper/paper.tex",
        "ibm_role": "Uses IBM Granite as an uncorrelated local reasoning peer inside GEM's bicameral operating loop.",
    },
    {
        "id": "pqc_mlkem_mldsa",
        "title": "Post-Quantum Cryptography Audit: ML-KEM (FIPS 203) & ML-DSA (FIPS 204)",
        "repo_rel": "nuclide-workbench/nuclide_workbench/crypto_audit.py",
        "ibm_role": "Audits CRYSTALS-Kyber (ML-KEM) and CRYSTALS-Dilithium (ML-DSA) lattice algorithms co-developed at IBM Research Zurich.",
    },
)

IBM_QUICK_PROMPTS: tuple[tuple[str, str], ...] = (
    (
        "Granite Mamba-2 vs Dense",
        "In 4 concise bullet points, compare IBM Granite 4.0 H-Micro (Hybrid Mamba-2 SSM) with a dense Transformer like IBM Granite 4 3B for latency, memory bandwidth, and quantization sensitivity.",
    ),
    (
        "AS/400 TIMI Capabilities",
        "Explain how IBM System/38 and AS/400 TIMI typed single-level capability objects prevent confused-deputy bugs compared to raw untyped memory pointers. Keep it concise.",
    ),
    (
        "IBM z/OS AMATERSE & OMF",
        "Summarize the roles of IBM z/OS NETDATA, AMATERSE (.TRS), and 80-byte S/390 Object Module Format (OMF) decks in mainframe software distribution.",
    ),
    (
        "IBM 4690 & DR FlexOS",
        "Explain the technical lineage connecting Digital Research FlexOS (.286/.SRL) and IBM 4690 OS in retail point-of-sale systems.",
    ),
    (
        "ML-KEM & ML-DSA Lattice PQC",
        "Briefly summarize the mathematical foundations of CRYSTALS-Kyber (ML-KEM) and CRYSTALS-Dilithium (ML-DSA), co-developed at IBM Research Zurich.",
    ),
)


def resolve_research_root(explicit: Path | str | None = None) -> Path:
    """Resolve the parent Nuclide research workspace directory portably."""
    if explicit is not None:
        return Path(explicit).expanduser()
    env = os.environ.get("GEM_RESEARCH_ROOT", "").strip()
    if env:
        return Path(env).expanduser()
    # Standard layout: <research_root>/LLM-Research-Dashboard/src/caustic/gem_ibm.py
    candidate = Path(__file__).resolve().parents[3]
    if candidate.is_dir():
        return candidate
    return Path.home() / "research"


def _is_ibm_ollama_model(model_entry: Mapping[str, Any]) -> bool:
    name = str(model_entry.get("name") or "").lower()
    details = model_entry.get("details") or {}
    family = str(details.get("family") or "").lower()
    families = [str(f).lower() for f in (details.get("families") or ())]
    return (
        "granite" in name
        or "ibm" in name
        or "granite" in family
        or any("granite" in f for f in families)
    )


def discover_live_ollama_ibm_models(
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    *,
    timeout: float = 2.0,
) -> dict[str, Any]:
    """Query loopback Ollama `/api/tags` for installed IBM Granite models."""
    url = base_url.rstrip("/") + "/api/tags"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "online": False,
            "base_url": base_url,
            "error": str(exc),
            "total_ollama_models": 0,
            "ibm_models": [],
        }

    all_models = payload.get("models") or []
    ibm_models: list[dict[str, Any]] = []
    for item in all_models:
        if not isinstance(item, Mapping):
            continue
        if _is_ibm_ollama_model(item):
            details = item.get("details") or {}
            ibm_models.append({
                "name": str(item.get("name") or ""),
                "size_bytes": int(item.get("size") or 0),
                "size_mb": round(float(item.get("size") or 0) / 1048576.0, 1),
                "family": str(details.get("family") or "granite"),
                "families": list(details.get("families") or []),
                "parameter_size": str(details.get("parameter_size") or ""),
                "quantization_level": str(details.get("quantization_level") or ""),
                "modified_at": str(item.get("modified_at") or ""),
            })
    ibm_models.sort(key=lambda m: (0 if m["name"] == "granite4:3b" else 1, m["name"]))
    return {
        "online": True,
        "base_url": base_url,
        "error": "",
        "total_ollama_models": len(all_models),
        "ibm_models": ibm_models,
    }


def inspect_ollama_model_details(
    model_name: str,
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Fetch local Ollama `/api/show` metadata for a specific IBM Granite model."""
    clean = str(model_name or "").strip()
    if not clean:
        return {"ok": False, "error": "model_name is required"}
    url = base_url.rstrip("/") + "/api/show"
    body = json.dumps({"name": clean}).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"ok": False, "model": clean, "error": str(exc)}

    details = data.get("details") or {}
    model_info = data.get("model_info") or {}
    arch = str(model_info.get("general.architecture") or details.get("family") or "granite")
    ctx_len = (
        model_info.get(f"{arch}.context_length")
        or model_info.get("granite.context_length")
        or model_info.get("granitehybrid.context_length")
        or 0
    )
    return {
        "ok": True,
        "model": clean,
        "architecture": arch,
        "family": str(details.get("family") or ""),
        "parameter_size": str(details.get("parameter_size") or ""),
        "quantization_level": str(details.get("quantization_level") or ""),
        "context_length": int(ctx_len or 0),
        "license_preview": str(data.get("license") or "").strip().splitlines()[0][:120]
        if str(data.get("license") or "").strip()
        else "Apache-2.0 / Local Modelfile",
        "parameters": str(data.get("parameters") or "").strip()[:320],
        "system_preview": str(data.get("system") or "").strip()[:320],
    }


def scan_ablation_ibm_packages(research_root: Path | str | None = None) -> list[dict[str, Any]]:
    """Inspect real Ablation IBM reverse-engineering packages on local disk."""
    root = resolve_research_root(research_root)
    out: list[dict[str, Any]] = []
    for spec in ABLATION_IBM_PACKAGES:
        pkg_dir = root / spec["rel_dir"]
        doc_path = root / spec["doc_rel"]
        py_files: list[str] = []
        present = pkg_dir.is_dir()
        if present:
            py_files = sorted(
                p.name for p in pkg_dir.glob("*.py") if not p.name.startswith("__pycache__")
            )
        extra_present: list[str] = []
        for rel in spec.get("extra_files") or ():
            if (root / rel).is_file():
                extra_present.append(rel)
        out.append({
            "id": spec["id"],
            "platform": spec["platform"],
            "present": present,
            "pkg_dir": str(pkg_dir),
            "doc_present": doc_path.is_file(),
            "doc_rel": spec["doc_rel"],
            "doc_path": str(doc_path),
            "module_count": len(py_files) if present else int(spec["expected_modules"]),
            "verified_on_disk": present,
            "modules": py_files,
            "extra_files_present": extra_present,
            "formats": list(spec["formats"]),
            "summary": spec["summary"],
        })
    return out


def scan_local_ibm_artifacts(research_root: Path | str | None = None) -> dict[str, Any]:
    """Verify presence of local IBM session reports, OMR evidence files, and papers."""
    root = resolve_research_root(research_root)
    sessions_out: list[dict[str, Any]] = []
    for s in IBM_RE_SESSIONS:
        ev = root / s["evidence_rel"]
        sessions_out.append({**s, "evidence_present": ev.is_file(), "evidence_path": str(ev)})

    benchmarks_out: list[dict[str, Any]] = []
    for b in OMR_IBM_BENCHMARKS:
        ev = root / b["evidence_rel"]
        benchmarks_out.append({**b, "evidence_present": ev.is_file(), "evidence_path": str(ev)})

    papers_out: list[dict[str, Any]] = []
    for p in IBM_PAPERS_AND_PQC:
        fp = root / p["repo_rel"]
        papers_out.append({**p, "present": fp.is_file(), "file_path": str(fp)})

    # Count optional archival IBM PC files in ~/Music/GEM without failing if absent
    music_gem = Path.home() / "Music" / "GEM"
    heritage_files: list[str] = []
    if music_gem.is_dir():
        try:
            for p in sorted(music_gem.rglob("*")):
                if p.is_file() and "ibm" in p.name.lower():
                    heritage_files.append(str(p.relative_to(music_gem)))
                    if len(heritage_files) >= 40:
                        break
        except OSError:
            pass

    return {
        "research_root": str(root),
        "sessions": sessions_out,
        "benchmarks": benchmarks_out,
        "papers": papers_out,
        "archival_dri_ibm_pc_files": heritage_files,
        "archival_dri_ibm_pc_count": len(heritage_files),
    }


def compute_token_optics(
    logprobs_payload: Sequence[Mapping[str, Any]],
    *,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Compute exact Kloster A_tau(p), quartic sharpness Phi_4(p), and Shannon H(p) over token logprobs."""
    if not logprobs_payload:
        return {
            "tokens_evaluated": 0,
            "tau": tau,
            "mean_a_tau": 0.0,
            "mean_phi4": 0.0,
            "mean_entropy_bits": 0.0,
            "mean_top1_prob": 0.0,
            "decision_hint": "NO_LOGPROBS",
        }
    a_vals: list[float] = []
    phi4_vals: list[float] = []
    h_vals: list[float] = []
    p1_vals: list[float] = []
    for tok in logprobs_payload:
        top = tok.get("top_logprobs")
        probs: list[float] = []
        if isinstance(top, list) and top:
            for entry in top:
                if isinstance(entry, Mapping) and "logprob" in entry:
                    lp = float(entry["logprob"])
                    probs.append(math.exp(max(-40.0, min(0.0, lp))))
        elif isinstance(top, Mapping) and top:
            for lp_raw in top.values():
                lp = float(lp_raw)
                probs.append(math.exp(max(-40.0, min(0.0, lp))))
        elif "logprob" in tok:
            lp = float(tok["logprob"])
            probs.append(math.exp(max(-40.0, min(0.0, lp))))
        if not probs:
            continue
        s = sum(probs)
        if s > 1.0:
            probs = [p / s for p in probs]
        elif s < 1.0:
            rem = max(0.0, 1.0 - s)
            if rem > 1e-9:
                probs.append(rem)
        a_tau = float(sum(1 for p in probs if p > tau))
        m4 = sum(p ** 4 for p in probs)
        phi4 = m4 ** 0.25 if m4 > 0.0 else 0.0
        h_bits = -sum(p * math.log2(p) for p in probs if p > 1e-12)
        a_vals.append(a_tau)
        phi4_vals.append(phi4)
        h_vals.append(h_bits)
        p1_vals.append(max(probs))

    n = len(a_vals)
    if n == 0:
        return {
            "tokens_evaluated": 0,
            "tau": tau,
            "mean_a_tau": 0.0,
            "mean_phi4": 0.0,
            "mean_entropy_bits": 0.0,
            "mean_top1_prob": 0.0,
            "decision_hint": "NO_LOGPROBS",
        }
    mean_a = sum(a_vals) / n
    mean_phi4 = sum(phi4_vals) / n
    mean_h = sum(h_vals) / n
    mean_p1 = sum(p1_vals) / n
    hint = "COMMIT_SHARP" if (mean_a <= 1.35 and mean_phi4 >= 0.72) else (
        "GATHER_MORE_MULTI_MODAL" if mean_a >= 1.8 else "REVIEW_MODERATE"
    )
    return {
        "tokens_evaluated": n,
        "tau": tau,
        "mean_a_tau": round(mean_a, 4),
        "mean_phi4": round(mean_phi4, 4),
        "mean_entropy_bits": round(mean_h, 4),
        "mean_top1_prob": round(mean_p1, 4),
        "decision_hint": hint,
    }


def probe_local_ibm_granite(
    prompt: str,
    *,
    model: str = "granite4:3b",
    system_prompt: str = "",
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    max_tokens: int = 240,
    temperature: float = 0.0,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Run a grounded loopback probe against a local IBM Granite Ollama model with optics."""
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        return {"ok": False, "error": "Prompt must be non-empty", "constitutional": constitutional_metadata()}

    sys_msg = system_prompt.strip() or (
        "You are an IBM technical research assistant inside GEM (Nuclide Research). "
        "Be accurate, direct, grounded, and concise. Use plain ASCII without em dashes."
    )
    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": clean_prompt},
    ]

    t0 = time.monotonic()
    # Try OpenAI-compatible loopback endpoint first so we get logprobs when supported
    oai_url = base_url.rstrip("/") + "/v1/chat/completions"
    oai_payload = {
        "model": model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(max(32, min(1024, max_tokens))),
        "logprobs": True,
        "top_logprobs": 16,
    }
    response_text = ""
    logprobs_list: list[dict[str, Any]] = []
    prompt_tokens = 0
    completion_tokens = 0
    endpoint_used = "v1/chat/completions"
    err_msg = ""

    try:
        req = urllib.request.Request(
            oai_url,
            data=json.dumps(oai_payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            response_text = str(msg.get("content") or "").replace("\u2014", " - ").strip()
            lp_block = choices[0].get("logprobs") or {}
            if isinstance(lp_block, Mapping):
                content_lps = lp_block.get("content") or []
                if isinstance(content_lps, list):
                    logprobs_list = [x for x in content_lps if isinstance(x, dict)]
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
    except Exception as exc:
        err_msg = str(exc)
        # Fallback to native Ollama /api/chat
        endpoint_used = "api/chat"
        try:
            native_url = base_url.rstrip("/") + "/api/chat"
            native_payload = {
                "model": model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": float(temperature),
                    "num_predict": int(max(32, min(1024, max_tokens))),
                },
            }
            req2 = urllib.request.Request(
                native_url,
                data=json.dumps(native_payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req2, timeout=timeout) as resp2:
                data2 = json.loads(resp2.read().decode("utf-8", errors="replace"))
            msg2 = data2.get("message") or {}
            response_text = str(msg2.get("content") or "").replace("\u2014", " - ").strip()
            prompt_tokens = int(data2.get("prompt_eval_count") or 0)
            completion_tokens = int(data2.get("eval_count") or 0)
            err_msg = ""
        except Exception as exc2:
            err_msg = f"{err_msg}; fallback failed: {exc2}"

    elapsed = round(time.monotonic() - t0, 3)
    if err_msg and not response_text:
        return {
            "ok": False,
            "model": model,
            "error": err_msg,
            "elapsed_sec": elapsed,
            "constitutional": constitutional_metadata(),
        }

    optics = compute_token_optics(logprobs_list, tau=0.12)
    tok_per_sec = round(completion_tokens / elapsed, 2) if elapsed > 0.0 and completion_tokens > 0 else 0.0
    result: dict[str, Any] = {
        "ok": True,
        "contract": IBM_CONTRACT,
        "model": model,
        "endpoint": endpoint_used,
        "prompt": clean_prompt,
        "response": response_text,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "elapsed_sec": elapsed,
        "tokens_per_sec": tok_per_sec,
        "optics": optics,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "constitutional": constitutional_metadata(),
    }
    result["sha384"] = canonical_sha384({
        "model": model,
        "prompt": clean_prompt,
        "response": response_text,
        "optics": optics,
    })
    return result


_SAFE_REMOTE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_GDRIVE_IBM_PATH_RE = re.compile(
    r"(^|/)(ibm[^/]*|public\.dhe\.ibm\.com|eserver|commserver|hostondemand|"
    r"urbancode|granite[^/]*|cell-processor|gsx|flexos[^/]*|aix[^/]*|"
    r"zseries|iseries|pseries|xseries|os2|os390|mqseries|lotus[^/]*|db2[^/]*)(/|$)",
    re.I,
)
_GDRIVE_DISCOVERY_TOP_RE = re.compile(
    r"(ibm|security|re\b|disclos|ablation|research|nuclide|books|archive|model|vault)",
    re.I,
)
_TEXT_PREVIEW_EXTS: frozenset[str] = frozenset({
    ".txt", ".md", ".json", ".jsonl", ".xml", ".html", ".htm", ".csv", ".tsv",
    ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".log", ".sh", ".py",
    ".c", ".h", ".cpp", ".java", ".js", ".css", ".sql", ".rexx", ".jcl", ".lst",
    ".readme", ".asc", ".sha256", ".sha384",
})


def format_human_bytes(num_bytes: int | float) -> str:
    """Format byte counts cleanly into human-readable IEC units."""
    val = float(max(0, num_bytes or 0))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if val < 1024.0 or unit == "TiB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} TiB"


def classify_gdrive_ibm_category(remote_path: str) -> str:
    """Categorize any Google Drive IBM path into a canonical IBM platform bucket."""
    low = str(remote_path or "").lower()
    if any(k in low for k in ("zseries", "os390", "ondemand390", "perf-model-zos", "z/os", "zos", "mvs", "cics", "ispf", "s390", "sclmsuite")):
        return "zseries"
    if any(k in low for k in ("iseries", "ibmi", "wmiseries", "as400", "as/400", "timi", "qsys")):
        return "iseries"
    if any(k in low for k in ("pseries", "ppc", "power", "aix", "wpar", "hmc", "openpower")):
        return "pseries"
    if "urbancode" in low or "velocity" in low or "udeploy" in low or "anthillpro" in low:
        return "urbancode"
    if any(k in low for k in ("db2", "mqseries", "/ims", "datastage", "informix", "commonstore", "datajoiner", "omnifind", "ecm")):
        return "middleware"
    if any(k in low for k in ("lotus", "domino", "rational", "rose", "java_os2", "/java", "os2", "os/2", "workplaceforms", "portlet", "rad/", "sde", "sdp", "lum")):
        return "lotus_rational"
    if any(k in low for k in ("commserver", "hostondemand", "accessconnections", "accon", "net.data")):
        return "comm_hod"
    if any(k in low for k in ("/linux", "xseries", "cell-processor", "gsx", "ibm_pc", "ibm-pc", "flexos", "4690", "ccpm")):
        return "linux_cell_pc"
    return "general"


def _sanitize_gdrive_path(raw_path: str) -> str:
    clean = str(raw_path or "").strip().strip("/")
    if not clean:
        return ""
    parts = [p for p in clean.split("/") if p]
    if any(p in (".", "..") or "\x00" in p for p in parts):
        raise ValueError(f"Unsafe Google Drive path rejected: {raw_path!r}")
    return "/".join(parts)


def _write_private_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    tmp.write_text(raw, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class GDriveIbmBridge:
    """User-authenticated, read-only local `rclone` Google Drive IBM vault bridge.

    Stores zero private paths or credentials in source code; discovers and caches
    the user's own Google Drive IBM collections in owner-only (`0600`) files inside
    `~/.local/share/gem-ibm-hub/`.
    """

    def __init__(
        self,
        *,
        remote: str | None = None,
        data_dir: Path | None = None,
        rclone_bin: str | None = None,
    ) -> None:
        raw_remote = (remote or os.environ.get("GEM_IBM_GDRIVE_REMOTE") or DEFAULT_GDRIVE_REMOTE).strip().rstrip(":")
        if not _SAFE_REMOTE_RE.match(raw_remote):
            raise ValueError(f"Invalid rclone remote name: {raw_remote!r}")
        self.remote = raw_remote
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_IBM_DATA_DIR
        self.roots_file = self.data_dir / "gdrive_roots.json"
        self.index_file = self.data_dir / "gdrive_ibm_index.json"
        self.staging_dir = self.data_dir / "staging"
        self._rclone_bin = rclone_bin

    def rclone_path(self) -> str | None:
        if self._rclone_bin:
            return self._rclone_bin
        return shutil.which("rclone")

    def _run_rclone(self, args: Sequence[str], *, timeout: float = 30.0) -> tuple[bool, str, str]:
        rc = self.rclone_path()
        if not rc:
            return False, "", "rclone binary not found on PATH"
        try:
            proc = subprocess.run(
                [rc, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return proc.returncode == 0, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired:
            return False, "", f"rclone timed out after {timeout:.0f}s"
        except OSError as exc:
            return False, "", str(exc)

    def check_status(self, *, timeout: float = 12.0) -> dict[str, Any]:
        """Verify authenticated Google Drive connectivity and quota via `rclone about`."""
        rc = self.rclone_path()
        if not rc:
            return {
                "ok": False,
                "authenticated": False,
                "rclone_available": False,
                "remote": f"{self.remote}:",
                "error": "rclone is not installed; install rclone and configure `gdrive:` to browse Google Drive IBM archives.",
                "constitutional": constitutional_metadata(),
            }
        ok, out, err = self._run_rclone(["about", f"{self.remote}:", "--json"], timeout=timeout)
        if not ok:
            return {
                "ok": False,
                "authenticated": False,
                "rclone_available": True,
                "remote": f"{self.remote}:",
                "error": err.strip()[:240] or "rclone remote unavailable",
                "constitutional": constitutional_metadata(),
            }
        try:
            quota = json.loads(out or "{}")
        except ValueError:
            quota = {}
        used = int(quota.get("used") or 0)
        free = int(quota.get("free") or 0)
        total = int(quota.get("total") or 0)
        return {
            "ok": True,
            "authenticated": True,
            "rclone_available": True,
            "remote": f"{self.remote}:",
            "used_bytes": used,
            "free_bytes": free,
            "total_bytes": total,
            "used_human": format_human_bytes(used),
            "free_human": format_human_bytes(free),
            "total_human": format_human_bytes(total),
            "constitutional": constitutional_metadata(),
        }

    def load_roots(self) -> list[dict[str, Any]]:
        if not self.roots_file.is_file():
            return []
        try:
            data = json.loads(self.roots_file.read_text(encoding="utf-8"))
            roots = data.get("roots") if isinstance(data, dict) else data
            if isinstance(roots, list):
                return [dict(r) for r in roots if isinstance(r, Mapping) and r.get("path")]
        except (OSError, ValueError):
            pass
        return []

    def save_roots(self, roots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        dedup: dict[str, dict[str, Any]] = {}
        for r in roots:
            p = _sanitize_gdrive_path(str(r.get("path") or ""))
            if not p:
                continue
            label = str(r.get("label") or p.rsplit("/", 1)[-1]).strip()
            dedup[p] = {
                "path": p,
                "label": label,
                "category": str(r.get("category") or classify_gdrive_ibm_category(p)),
                "added_utc": str(r.get("added_utc") or datetime.now(timezone.utc).isoformat()),
            }
        ordered = sorted(dedup.values(), key=lambda x: x["path"].lower())
        _write_private_json(
            self.roots_file,
            {
                "contract": IBM_CONTRACT,
                "remote": f"{self.remote}:",
                "updated_utc": datetime.now(timezone.utc).isoformat(),
                "roots": ordered,
            },
        )
        return ordered

    def add_root(self, remote_path: str, *, label: str = "") -> dict[str, Any]:
        clean = _sanitize_gdrive_path(remote_path)
        if not clean:
            return {"ok": False, "error": "Google Drive folder path must be non-empty"}
        roots = self.load_roots()
        roots.append({
            "path": clean,
            "label": label.strip() or clean.rsplit("/", 1)[-1],
            "category": classify_gdrive_ibm_category(clean),
            "added_utc": datetime.now(timezone.utc).isoformat(),
        })
        saved = self.save_roots(roots)
        return {"ok": True, "roots": saved, "count": len(saved)}

    def remove_root(self, remote_path: str) -> dict[str, Any]:
        clean = _sanitize_gdrive_path(remote_path)
        roots = [r for r in self.load_roots() if r.get("path") != clean]
        saved = self.save_roots(roots)
        return {"ok": True, "roots": saved, "count": len(saved)}

    def list_dir(
        self,
        remote_path: str = "",
        *,
        max_depth: int = 1,
        dirs_only: bool = False,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Live list one folder inside the user's authenticated Google Drive."""
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "items": []}
        target = f"{self.remote}:{clean}" if clean else f"{self.remote}:"
        args = ["lsjson", target, "--max-depth", str(max(1, min(4, int(max_depth))))]
        if dirs_only:
            args.append("--dirs-only")
        ok, out, err = self._run_rclone(args, timeout=timeout)
        if not ok:
            return {
                "ok": False,
                "remote": f"{self.remote}:",
                "path": clean,
                "error": err.strip()[:260] or "rclone lsjson failed",
                "items": [],
                "constitutional": constitutional_metadata(),
            }
        try:
            raw_items = json.loads(out or "[]")
        except ValueError:
            raw_items = []
        items: list[dict[str, Any]] = []
        total_bytes = 0
        for row in raw_items:
            if not isinstance(row, Mapping):
                continue
            rel = str(row.get("Path") or row.get("Name") or "").strip("/")
            full_path = f"{clean}/{rel}" if clean and rel else (rel or clean)
            is_dir = bool(row.get("IsDir"))
            size_b = max(0, int(row.get("Size") or 0)) if not is_dir else 0
            total_bytes += size_b
            items.append({
                "path": full_path,
                "rel_path": rel,
                "name": str(row.get("Name") or rel.rsplit("/", 1)[-1]),
                "is_dir": is_dir,
                "size_bytes": size_b,
                "size_human": "DIR" if is_dir else format_human_bytes(size_b),
                "mime_type": str(row.get("MimeType") or ("inode/directory" if is_dir else "")),
                "mod_time": str(row.get("ModTime") or ""),
                "id": str(row.get("ID") or ""),
                "category": classify_gdrive_ibm_category(full_path),
            })
        items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "path": clean,
            "dir_count": sum(1 for x in items if x["is_dir"]),
            "file_count": sum(1 for x in items if not x["is_dir"]),
            "total_bytes": total_bytes,
            "total_human": format_human_bytes(total_bytes),
            "items": items,
            "constitutional": constitutional_metadata(),
        }

    def discover_ibm_roots(self, *, timeout_per_step: float = 25.0) -> dict[str, Any]:
        """Auto-discover IBM collections inside the user's Google Drive dynamically."""
        top = self.list_dir("", max_depth=1, dirs_only=True, timeout=timeout_per_step)
        if not top.get("ok"):
            return top
        discovered: dict[str, dict[str, Any]] = {}
        candidate_parents: list[str] = []

        for item in top["items"]:
            p = item["path"]
            if _GDRIVE_IBM_PATH_RE.search(p):
                discovered[p] = {"path": p, "label": item["name"], "category": classify_gdrive_ibm_category(p)}
            elif _GDRIVE_DISCOVERY_TOP_RE.search(item["name"]):
                candidate_parents.append(p)

        # Walk up to depth 3 inside likely research/security/books parent folders
        for parent in candidate_parents[:14]:
            sub = self.list_dir(parent, max_depth=3, dirs_only=True, timeout=timeout_per_step)
            if not sub.get("ok"):
                continue
            for item in sub["items"]:
                p = item["path"]
                if _GDRIVE_IBM_PATH_RE.search(p):
                    # Avoid flooding with deep child subdirs when a parent IBM root is already discovered
                    if any(p.startswith(existing + "/") for existing in discovered):
                        continue
                    # Remove any deeper children if a higher IBM root was found
                    for ex in [k for k in discovered if k.startswith(p + "/")]:
                        del discovered[ex]
                    discovered[p] = {
                        "path": p,
                        "label": item["name"],
                        "category": classify_gdrive_ibm_category(p),
                    }

        # Expand an `IBM-RE` container root into its immediate IBM sub-collections for 1-click jumps
        expanded: list[dict[str, Any]] = list(discovered.values())
        for root_path in list(discovered.keys()):
            if root_path.lower().endswith("/ibm-re") or root_path.lower() == "ibm-re":
                kids = self.list_dir(root_path, max_depth=1, dirs_only=True, timeout=timeout_per_step)
                if kids.get("ok"):
                    for k in kids["items"]:
                        expanded.append({
                            "path": k["path"],
                            "label": f"IBM-RE / {k['name']}",
                            "category": classify_gdrive_ibm_category(k["path"]),
                        })

        merged = self.load_roots() + expanded
        saved = self.save_roots(merged)
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "discovered_count": len(expanded),
            "roots": saved,
            "constitutional": constitutional_metadata(),
        }

    def sync_index(
        self,
        *,
        max_depth: int = 2,
        max_items_per_root: int = 1200,
        timeout_per_root: float = 35.0,
        auto_discover_if_empty: bool = True,
    ) -> dict[str, Any]:
        """Index all discovered Google Drive IBM roots into local `0600` cache for <10ms search."""
        roots = self.load_roots()
        if not roots and auto_discover_if_empty:
            dres = self.discover_ibm_roots()
            if not dres.get("ok"):
                return dres
            roots = dres.get("roots") or []
        if not roots:
            return {
                "ok": False,
                "error": "No Google Drive IBM roots configured or discovered yet.",
                "roots": [],
                "items_indexed": 0,
                "constitutional": constitutional_metadata(),
            }

        # Avoid double-indexing a container root if its children are also pinned as dedicated roots
        all_paths = {r["path"] for r in roots}
        leaf_roots = [
            r for r in roots
            if not any(other.startswith(r["path"] + "/") for other in all_paths if other != r["path"])
        ]

        all_items: list[dict[str, Any]] = []
        root_summaries: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        total_files = 0
        total_dirs = 0
        total_bytes = 0

        for r in leaf_roots:
            rp = r["path"]
            # Bounded depth listing so massive trees stay fast and reliable
            depth = min(max(1, int(max_depth)), 2 if "public.dhe.ibm.com" in rp.lower() or "oracle" in rp.lower() else 3)
            res = self.list_dir(rp, max_depth=depth, timeout=timeout_per_root)
            if not res.get("ok") and depth > 1:
                res = self.list_dir(rp, max_depth=1, timeout=timeout_per_root)
            items = (res.get("items") or [])[:max_items_per_root]
            rc_files = 0
            rc_dirs = 0
            rc_bytes = 0
            for it in items:
                fp = it["path"]
                if fp in seen_paths:
                    continue
                seen_paths.add(fp)
                rec = {**it, "root": rp, "root_label": r.get("label") or rp.rsplit("/", 1)[-1]}
                all_items.append(rec)
                if rec["is_dir"]:
                    rc_dirs += 1
                    total_dirs += 1
                else:
                    rc_files += 1
                    total_files += 1
                    rc_bytes += int(rec["size_bytes"])
                    total_bytes += int(rec["size_bytes"])
            root_summaries.append({
                "path": rp,
                "label": r.get("label") or rp.rsplit("/", 1)[-1],
                "category": r.get("category") or classify_gdrive_ibm_category(rp),
                "ok": bool(res.get("ok")),
                "error": str(res.get("error") or ""),
                "depth_indexed": depth,
                "dirs": rc_dirs,
                "files": rc_files,
                "bytes": rc_bytes,
                "size_human": format_human_bytes(rc_bytes),
            })

        # Category counts
        cat_counts: dict[str, int] = {}
        for it in all_items:
            cat = it.get("category") or "general"
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

        index_payload: dict[str, Any] = {
            "contract": IBM_CONTRACT,
            "remote": f"{self.remote}:",
            "synced_utc": datetime.now(timezone.utc).isoformat(),
            "roots": roots,
            "root_summaries": root_summaries,
            "total_items": len(all_items),
            "total_dirs": total_dirs,
            "total_files": total_files,
            "total_bytes": total_bytes,
            "total_human": format_human_bytes(total_bytes),
            "category_counts": cat_counts,
            "items": all_items,
            "constitutional": constitutional_metadata(),
        }
        index_payload["receipt_sha384"] = canonical_sha384({
            "remote": f"{self.remote}:",
            "total_items": len(all_items),
            "total_bytes": total_bytes,
            "roots": [r["path"] for r in root_summaries],
        })
        _write_private_json(self.index_file, index_payload)
        return {
            "ok": True,
            "remote": f"{self.remote}:",
            "synced_utc": index_payload["synced_utc"],
            "roots_indexed": len(root_summaries),
            "total_items": len(all_items),
            "total_dirs": total_dirs,
            "total_files": total_files,
            "total_bytes": total_bytes,
            "total_human": index_payload["total_human"],
            "category_counts": cat_counts,
            "root_summaries": root_summaries,
            "receipt_sha384": index_payload["receipt_sha384"],
            "index_path": str(self.index_file),
            "constitutional": constitutional_metadata(),
        }

    def load_index(self) -> dict[str, Any]:
        """Instant 0-token read of the local Google Drive IBM cache."""
        if not self.index_file.is_file():
            return {
                "synced": False,
                "remote": f"{self.remote}:",
                "synced_utc": "",
                "roots": self.load_roots(),
                "root_summaries": [],
                "total_items": 0,
                "total_dirs": 0,
                "total_files": 0,
                "total_bytes": 0,
                "total_human": "0 B",
                "category_counts": {},
                "items": [],
                "receipt_sha384": "",
            }
        try:
            data = json.loads(self.index_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data["synced"] = True
                return data
        except (OSError, ValueError):
            pass
        return {
            "synced": False,
            "remote": f"{self.remote}:",
            "synced_utc": "",
            "roots": self.load_roots(),
            "root_summaries": [],
            "total_items": 0,
            "total_dirs": 0,
            "total_files": 0,
            "total_bytes": 0,
            "total_human": "0 B",
            "category_counts": {},
            "items": [],
            "receipt_sha384": "",
        }

    def search_index(
        self,
        query: str = "",
        *,
        category: str = "all",
        root_prefix: str = "",
        limit: int = 80,
    ) -> dict[str, Any]:
        """Instant 0-token search across all locally indexed Google Drive IBM items."""
        idx = self.load_index()
        clean_q = str(query or "").strip()
        terms = [t.lower() for t in clean_q.split() if t.strip()]
        cat = str(category or "all").strip().lower()
        rpref = str(root_prefix or "").strip().strip("/")
        lim = max(1, min(300, int(limit or 80)))

        matches: list[dict[str, Any]] = []
        for it in idx.get("items") or []:
            if cat != "all" and str(it.get("category") or "") != cat:
                continue
            p = str(it.get("path") or "")
            if rpref and not (p == rpref or p.startswith(rpref + "/")):
                continue
            if terms:
                blob = f"{p} {it.get('name', '')} {it.get('mime_type', '')} {it.get('root_label', '')} {it.get('category', '')}".lower()
                if not all(t in blob for t in terms):
                    continue
            matches.append(it)

        return {
            "ok": True,
            "synced": bool(idx.get("synced")),
            "remote": f"{self.remote}:",
            "query": clean_q,
            "category": cat,
            "root_prefix": rpref,
            "total_indexed": int(idx.get("total_items") or 0),
            "total_matches": len(matches),
            "results": matches[:lim],
            "tokens_used": 0,
            "constitutional": constitutional_metadata(),
        }

    def preview_text_file(
        self,
        remote_path: str,
        *,
        max_bytes: int = 65536,
        timeout: float = 25.0,
    ) -> dict[str, Any]:
        """Safely read a capped UTF-8 text preview from Google Drive via `rclone cat` (0 execution)."""
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not clean:
            return {"ok": False, "error": "remote_path is required"}
        cap = max(256, min(131072, int(max_bytes or 65536)))
        ext = Path(clean).suffix.lower()
        name_low = Path(clean).name.lower()
        if ext and ext not in _TEXT_PREVIEW_EXTS and "readme" not in name_low and "license" not in name_low:
            return {
                "ok": False,
                "path": clean,
                "binary_skipped": True,
                "error": f"Preview skipped for non-text extension '{ext}'. Use Stage File Locally to download & inspect safely.",
            }
        rc = self.rclone_path()
        if not rc:
            return {"ok": False, "error": "rclone not installed"}
        try:
            proc = subprocess.run(
                [rc, "cat", "--count", str(cap), f"{self.remote}:{clean}"],
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "path": clean, "error": f"rclone cat timed out after {timeout:.0f}s"}
        except OSError as exc:
            return {"ok": False, "path": clean, "error": str(exc)}
        if proc.returncode != 0:
            return {"ok": False, "path": clean, "error": proc.stderr.decode("utf-8", errors="replace").strip()[:240]}
        raw = proc.stdout[:cap]
        if b"\x00" in raw[:1024]:
            return {
                "ok": False,
                "path": clean,
                "binary_skipped": True,
                "error": "Binary NUL bytes detected; preview withheld. Stage file locally for static Ablation analysis.",
            }
        text = raw.decode("utf-8", errors="replace").replace("\u2014", " - ")
        return {
            "ok": True,
            "path": clean,
            "bytes_read": len(raw),
            "truncated": len(proc.stdout) >= cap,
            "sha384": hashlib.sha384(raw).hexdigest(),
            "text": text,
            "constitutional": constitutional_metadata(),
        }

    def stage_file(
        self,
        remote_path: str,
        *,
        dest_dir: Path | str | None = None,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        """Download a single Drive file read-only into local staging and compute SHA-384 (0 execution)."""
        try:
            clean = _sanitize_gdrive_path(remote_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not clean:
            return {"ok": False, "error": "remote_path is required"}
        base = Path(dest_dir) if dest_dir is not None else self.staging_dir
        base.mkdir(parents=True, exist_ok=True)
        dest = (base / clean).resolve()
        if not str(dest).startswith(str(base.resolve()) + os.sep):
            return {"ok": False, "error": "Staging destination escapes staging root"}
        dest.parent.mkdir(parents=True, exist_ok=True)
        ok, _out, err = self._run_rclone(["copyto", f"{self.remote}:{clean}", str(dest)], timeout=timeout)
        if not ok:
            return {"ok": False, "path": clean, "error": err.strip()[:260] or "rclone copyto failed"}
        h = hashlib.sha384()
        size = 0
        with dest.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
                size += len(chunk)
        return {
            "ok": True,
            "remote_path": clean,
            "local_path": str(dest),
            "size_bytes": size,
            "size_human": format_human_bytes(size),
            "sha384": h.hexdigest(),
            "binaries_executed": 0,
            "constitutional": constitutional_metadata(),
        }


class IbmHubEngine:
    """Unified stateful controller for the GEM IBM app (headless, 0-GTK)."""

    def __init__(
        self,
        *,
        research_root: Path | str | None = None,
        ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
        ibm_re_research_dir: Path | None = None,
        data_dir: Path | None = None,
    ) -> None:
        self.research_root = resolve_research_root(research_root)
        self.ollama_base_url = ollama_base_url
        self.ibm_re_research_dir = ibm_re_research_dir
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_IBM_DATA_DIR
        self.gdrive = GDriveIbmBridge(data_dir=self.data_dir)

        # Clean-room IBM AS/400 TIMI + AIX HACMP sandbox instances
        self.timi_store = TimiObjectStore()
        self._seed_default_timi_objects()
        self.hacmp_quorum = HacmpQuorumManager()
        self.probe_history: list[dict[str, Any]] = []

    def _seed_default_timi_objects(self) -> None:
        self.timi_store.create(
            name="IBM_GRANITE_FLEET",
            obj_type="*MODEL",
            owner_pid=0,
            rwed_mask=int(RWEDMask.OWNER_ALL),
            metadata={"vendor": "IBM", "families": ["granite", "granitehybrid"]},
        )
        self.timi_store.create(
            name="IBM_OMR_BENCHMARKS",
            obj_type="*PROOF",
            owner_pid=0,
            rwed_mask=int(RWEDMask.OWNER_R),
            metadata={"entries": len(OMR_IBM_BENCHMARKS), "primary_model": "granite4:3b"},
        )
        self.timi_store.create(
            name="IBM_ABLATION_MULTI_ISA",
            obj_type="*CORPUS",
            owner_pid=0,
            rwed_mask=int(RWEDMask.OWNER_R),
            metadata={"packages": [p["id"] for p in ABLATION_IBM_PACKAGES]},
        )
        self.timi_store.create(
            name="IBM_RE_ARCHIVE",
            obj_type="*CORPUS",
            owner_pid=0,
            rwed_mask=int(RWEDMask.OWNER_R),
            metadata={"sessions": 128, "mode": "read_only"},
        )

    def build_inventory(self, *, check_live_ollama: bool = True) -> dict[str, Any]:
        """Collect the complete 100% grounded inventory of everything we have on IBM."""
        ollama_info = (
            discover_live_ollama_ibm_models(self.ollama_base_url)
            if check_live_ollama
            else {
                "online": False,
                "base_url": self.ollama_base_url,
                "error": "live check skipped",
                "total_ollama_models": 0,
                "ibm_models": [],
            }
        )
        live_by_name = {m["name"]: m for m in ollama_info.get("ibm_models") or []}

        # Merge curated catalog with any additional live IBM Ollama models discovered
        merged_models: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for entry in IBM_MODEL_CATALOG:
            mid = entry["id"]
            seen_ids.add(mid)
            live = live_by_name.get(mid)
            merged_models.append({
                **entry,
                "installed_live": bool(live),
                "live_size_mb": live["size_mb"] if live else entry["approx_mb"],
                "live_family": live["family"] if live else "",
                "live_params": live["parameter_size"] if live else entry["params"],
                "live_quant": live["quantization_level"] if live else entry["quant"],
            })
        for live in ollama_info.get("ibm_models") or []:
            if live["name"] not in seen_ids:
                merged_models.append({
                    "id": live["name"],
                    "display_name": live["name"],
                    "vendor": "IBM (Local Ollama)",
                    "architecture": live["family"] or "granite",
                    "params": live["parameter_size"] or "?",
                    "quant": live["quantization_level"] or "?",
                    "approx_mb": live["size_mb"],
                    "role": "Discovered dynamically on local loopback Ollama server.",
                    "omr_entries": [],
                    "local_ollama": True,
                    "installed_live": True,
                    "live_size_mb": live["size_mb"],
                    "live_family": live["family"],
                    "live_params": live["parameter_size"],
                    "live_quant": live["quantization_level"],
                })

        ablation_pkgs = scan_ablation_ibm_packages(self.research_root)
        local_artifacts = scan_local_ibm_artifacts(self.research_root)
        ibm_re_archive = inspect_ibm_re_status(research_dir=self.ibm_re_research_dir)
        parity_4690 = check_ibm4690_flexos_parity()
        council = route_nine_sisters(
            "IBM Granite models, OMR benchmarks, Ablation z/OS TIMI AIX POWER OS/2 4690 analysis, and OS Spine verification"
        )

        total_ablation_modules = sum(int(p["module_count"]) for p in ablation_pkgs)
        installed_live_count = sum(1 for m in merged_models if m["installed_live"])
        gdrive_idx = self.gdrive.load_index()

        summary_counts = {
            "catalog_models": len(merged_models),
            "installed_ollama_granite": installed_live_count,
            "ollama_online": bool(ollama_info.get("online")),
            "omr_benchmarks": len(local_artifacts["benchmarks"]),
            "ablation_packages": len(ablation_pkgs),
            "ablation_modules": total_ablation_modules,
            "re_sessions": len(local_artifacts["sessions"]),
            "spine_and_heritage": len(IBM_SPINE_AND_HERITAGE),
            "papers_and_pqc": len(local_artifacts["papers"]),
            "archival_dri_ibm_pc_files": local_artifacts["archival_dri_ibm_pc_count"],
            "ibm_re_drive_mounted": bool(ibm_re_archive.get("drive_mounted")),
            "ibm_re_target_monographs": int(ibm_re_archive.get("target_monographs") or 0),
            "gdrive_synced": bool(gdrive_idx.get("synced")),
            "gdrive_roots": len(gdrive_idx.get("roots") or []),
            "gdrive_indexed_items": int(gdrive_idx.get("total_items") or 0),
            "gdrive_indexed_files": int(gdrive_idx.get("total_files") or 0),
            "gdrive_indexed_dirs": int(gdrive_idx.get("total_dirs") or 0),
            "gdrive_indexed_bytes": int(gdrive_idx.get("total_bytes") or 0),
            "gdrive_indexed_human": str(gdrive_idx.get("total_human") or "0 B"),
        }

        inventory: dict[str, Any] = {
            "contract": IBM_CONTRACT,
            "app_id": IBM_APP_ID,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "research_root": str(self.research_root),
            "counts": summary_counts,
            "ollama": ollama_info,
            "models": merged_models,
            "benchmarks": local_artifacts["benchmarks"],
            "ablation_packages": ablation_pkgs,
            "re_sessions": local_artifacts["sessions"],
            "spine_and_heritage": list(IBM_SPINE_AND_HERITAGE),
            "papers_and_pqc": local_artifacts["papers"],
            "archival_dri_ibm_pc_files": local_artifacts["archival_dri_ibm_pc_files"],
            "ibm_re_archive": ibm_re_archive,
            "gdrive_summary": {
                "synced": bool(gdrive_idx.get("synced")),
                "remote": gdrive_idx.get("remote") or f"{self.gdrive.remote}:",
                "synced_utc": gdrive_idx.get("synced_utc") or "",
                "roots": gdrive_idx.get("roots") or [],
                "root_summaries": gdrive_idx.get("root_summaries") or [],
                "category_counts": gdrive_idx.get("category_counts") or {},
                "total_items": int(gdrive_idx.get("total_items") or 0),
                "total_files": int(gdrive_idx.get("total_files") or 0),
                "total_dirs": int(gdrive_idx.get("total_dirs") or 0),
                "total_bytes": int(gdrive_idx.get("total_bytes") or 0),
                "total_human": str(gdrive_idx.get("total_human") or "0 B"),
                "receipt_sha384": str(gdrive_idx.get("receipt_sha384") or ""),
            },
            "timi_objects": self.timi_store.list_objects(),
            "hacmp_quorum": self.hacmp_quorum.status(),
            "ibm4690_parity": parity_4690,
            "council": council,
            "constitutional": constitutional_metadata(),
        }
        inventory["receipt_sha384"] = canonical_sha384({
            "contract": IBM_CONTRACT,
            "counts": summary_counts,
            "model_ids": [m["id"] for m in merged_models],
            "ablation_ids": [p["id"] for p in ablation_pkgs],
        })
        return inventory

    def search(
        self,
        query: str,
        *,
        domain: str = "all",
        limit: int = 50,
        include_mounted_archive: bool = True,
        check_live_ollama: bool = False,
        inventory: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """0-token unified search across all IBM holdings (and mounted IBM-RE corpus if present)."""
        clean_q = str(query or "").strip()
        terms = [t.lower() for t in clean_q.split() if t.strip()]
        dom = str(domain or "all").strip().lower()
        lim = max(1, min(200, int(limit or 50)))

        inv = dict(inventory) if inventory is not None else self.build_inventory(check_live_ollama=check_live_ollama)
        rows: list[dict[str, Any]] = []

        def _add(cat: str, title: str, subtitle: str, detail: str, badge: str = "", source: str = "") -> None:
            if dom != "all" and dom != cat:
                return
            blob = f"{cat} {title} {subtitle} {detail} {badge} {source}".lower()
            if terms and not all(t in blob for t in terms):
                return
            rows.append({
                "domain": cat,
                "title": title,
                "subtitle": subtitle,
                "detail": detail,
                "badge": badge,
                "source": source,
            })

        for m in inv["models"]:
            _add(
                "models",
                m["display_name"],
                f"{m['id']} | {m['architecture']} | {m['params']} ({m['quant']})",
                m["role"],
                badge="LIVE OLLAMA" if m.get("installed_live") else ("HF SCIENCE" if not m.get("local_ollama") else "CATALOG"),
                source=", ".join(m.get("omr_entries") or []) or "Local Fleet",
            )
        for b in inv["benchmarks"]:
            _add(
                "benchmarks",
                f"{b['entry']}: {b['title']}",
                b["headline_metric"],
                b["findings"],
                badge=",".join(b["counterexamples"]) if b["counterexamples"] else "VERIFIED",
                source=b["evidence_rel"],
            )
        for p in inv["ablation_packages"]:
            _add(
                "ablation",
                f"{p['id']} ({p['module_count']} modules)",
                p["platform"],
                f"{p['summary']} Formats: {'; '.join(p['formats'][:3])}",
                badge="ON DISK" if p["verified_on_disk"] else "REFERENCE",
                source=p["doc_rel"],
            )
        for s in inv["re_sessions"]:
            _add(
                "sessions",
                f"{s['session']} ({s['date']}): {s['scope']}",
                "Targets: " + ", ".join(s["targets"][:4]),
                s["verification"],
                badge="0-EXEC STATIC",
                source=s["evidence_rel"],
            )
        for h in inv["spine_and_heritage"]:
            _add(
                "spine",
                h["title"],
                f"{h['category']} | {h['module']}",
                h["summary"],
                badge=h["category"].upper(),
                source=h["module"],
            )
        for pp in inv["papers_and_pqc"]:
            _add(
                "papers",
                pp["title"],
                pp["repo_rel"],
                pp["ibm_role"],
                badge="PAPER / PQC",
                source=pp["repo_rel"],
            )

        # Include locally indexed Google Drive IBM collections in unified 0-token search
        if dom in ("all", "gdrive"):
            gd_limit = lim if dom == "gdrive" else min(25, lim)
            gd_hits = self.gdrive.search_index(clean_q, limit=gd_limit)
            for g in gd_hits.get("results") or []:
                _add(
                    "gdrive",
                    f"{g['name']} ({g['size_human']})",
                    f"{g.get('root_label', 'Google Drive')} | {g['path']}",
                    f"Category: {g.get('category', 'general')} | MIME: {g.get('mime_type', '')} | Modified: {g.get('mod_time', '')[:19]}",
                    badge="GDRIVE DIR" if g.get("is_dir") else "GDRIVE FILE",
                    source=g["path"],
                )

        archive_hits: list[dict[str, Any]] = []
        if include_mounted_archive and clean_q and inv["ibm_re_archive"].get("drive_mounted"):
            ares = query_ibm_re_corpus(clean_q, limit=10, research_dir=self.ibm_re_research_dir)
            if ares.get("ok"):
                for h in ares.get("hits") or []:
                    archive_hits.append(h)
                    _add(
                        "sessions",
                        f"IBM-RE Archive: {h['document']}:{h['line']}",
                        "Mounted primary IBM-RE corpus match",
                        h["snippet"],
                        badge="IBM-RE MOUNT",
                        source=h["document"],
                    )

        return {
            "ok": True,
            "contract": IBM_CONTRACT,
            "query": clean_q,
            "domain": dom,
            "total_matches": len(rows),
            "results": rows[:lim],
            "mounted_archive_hits": len(archive_hits),
            "tokens_used": 0,
            "constitutional": constitutional_metadata(),
        }

    def run_granite_probe(
        self,
        prompt: str,
        *,
        model: str = "granite4:3b",
        max_tokens: int = 240,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        res = probe_local_ibm_granite(
            prompt,
            model=model,
            base_url=self.ollama_base_url,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        if res.get("ok"):
            self.probe_history.append(res)
            if len(self.probe_history) > 30:
                self.probe_history = self.probe_history[-30:]
        return res

    def build_executive_briefing_text(self, *, check_live_ollama: bool = True) -> str:
        """Build a concise, grounded plain-English IBM briefing suitable for Lume narration."""
        inv = self.build_inventory(check_live_ollama=check_live_ollama)
        c = inv["counts"]
        gd_clause = (
            f" In Google Drive, {c['gdrive_indexed_items']} IBM folders and files across "
            f"{c['gdrive_roots']} collections totaling {c['gdrive_indexed_human']} are indexed for instant search and live browsing."
            if c.get("gdrive_indexed_items")
            else ""
        )
        return (
            f"IBM Hub Executive Briefing from Zoe and the 9 Sisters. "
            f"We currently catalog {c['catalog_models']} IBM models and science encoders, with "
            f"{c['installed_ollama_granite']} IBM Granite checkpoints active locally in Ollama, including "
            f"Granite 4 3B Dense and Granite 4.0 H-Micro Mamba-2 Hybrid SSM. "
            f"Across Operational Metacognition Research, {c['omr_benchmarks']} sealed studies benchmark IBM Granite "
            f"and NASA IBM space-science models, including 78 percent GSM8K accuracy with clause-gated Chimera splicing "
            f"and 0.780 AUROC on the Zero-Execution Bug Radar. "
            f"In Ablation, {c['ablation_packages']} pure-stdlib multi-ISA packages spanning {c['ablation_modules']} "
            f"modules cover IBM z/OS mainframe, IBM i AS/400 TIMI, AIX XCOFF and installp, IBM POWER firmware, "
            f"OS/2 NE and LX, IBM 4690 FlexOS, and Concurrent CP/M-86 on the 1982 IBM PC.{gd_clause} "
            f"GEM's AI OS Spine also runs clean-room AS/400 TIMI capability objects and AIX HACMP quorum fencing. "
            f"All research results remain advisory and strictly non-clinical."
        )

    def ask_zoe_about_ibm(self, question: str) -> dict[str, Any]:
        """Ask Zoe a grounded question about our IBM holdings, with 0-token deterministic fallback."""
        clean_q = str(question or "").strip()
        if not clean_q:
            return {"ok": False, "error": "Question must be non-empty", "constitutional": constitutional_metadata()}
        hits = self.search(clean_q, limit=6, check_live_ollama=False)
        ctx_lines = [
            f"- [{r['domain']}] {r['title']}: {r['subtitle']} -- {r['detail'][:160]}"
            for r in hits["results"]
        ]
        if not ctx_lines:
            ctx_lines = [self.build_executive_briefing_text(check_live_ollama=False)]

        zoe_status = detect_zoe_llm()
        source = "deterministic_local_ibm_index"
        answer = ""
        if zoe_status.get("online"):
            system_msg = (
                "You are Zoe, Coordinator of the 9 Sisters in GEM (Nuclide Research). "
                "Answer the user's question strictly using the verified IBM holdings context below. "
                "Never invent numbers or use em dashes. Keep it crisp (3-6 sentences)."
            )
            prompt = (
                "Verified IBM Holdings Context:\n"
                + "\n".join(ctx_lines)
                + f"\n\nUser Question: {clean_q}"
            )
            zres = query_zoe_llm(prompt, system=system_msg, max_tokens=260, temperature=0.2)
            if zres.get("ok") and str(zres.get("text") or "").strip():
                answer = str(zres["text"]).replace("\u2014", " - ").strip()
                source = f"zoe_llm:{zres.get('model') or 'local'}"

        if not answer:
            if hits["results"]:
                top = hits["results"][:4]
                bullets = " ".join(f"{r['title']} ({r['subtitle']})." for r in top)
                answer = f"Based on our verified local IBM catalog ({hits['total_matches']} matches): {bullets}"
            else:
                answer = self.build_executive_briefing_text(check_live_ollama=False)

        return {
            "ok": True,
            "question": clean_q,
            "answer": answer,
            "source": source,
            "matched_items": len(hits["results"]),
            "council": route_nine_sisters(f"IBM {clean_q}"),
            "constitutional": constitutional_metadata(),
        }

    def speak_via_lume(self, text: str, *, voice_id: str | None = None) -> dict[str, Any]:
        """Narrate IBM briefing or Zoe reply through GEM's native Lume voice engine."""
        clean = str(text or "").replace("\u2014", " - ").strip()
        if not clean:
            return {"ok": False, "error": "Nothing to speak"}
        eng = LumeAccessibilityEngine()
        vid = voice_id or DEFAULT_LUME_VOICE_ID
        return eng.speak_async(clean, voice_id=vid)

    def export_receipt(self, out_path: Path | str | None = None, *, check_live_ollama: bool = True) -> dict[str, Any]:
        """Write a tamper-evident SHA-384 IBM inventory receipt JSON to local data dir."""
        inv = self.build_inventory(check_live_ollama=check_live_ollama)
        target = Path(out_path) if out_path is not None else (self.data_dir / "ibm_inventory_receipt.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(inv, indent=2, sort_keys=True) + "\n"
        target.write_text(payload, encoding="utf-8")
        return {
            "ok": True,
            "path": str(target),
            "bytes": len(payload.encode("utf-8")),
            "receipt_sha384": inv["receipt_sha384"],
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# Pure-Python Crisp Obsidian/Cobalt-Blue 8-Bar IBM Optical Icon Generators
# ---------------------------------------------------------------------------

def render_gem_ibm_icon_svg() -> str:
    """Return crisp SVG source for the GEM IBM app icon (Obsidian + 8-bar Cobalt Optical Motif)."""
    bars = []
    # 8 horizontal optical bars forming a clean striped IBM monogram emblem
    # (Obsidian rounded chassis, Cobalt Blue #2563EB -> #60A5FA gradient bars + subtle Pink prism accent)
    bar_ys = [42, 64, 86, 108, 130, 152, 174, 196]
    # Letter 'I' (x=34..72), 'B' (x=86..148), 'M' (x=162..224) rendered in crisp 8-bar geometry
    for idx, y in enumerate(bar_ys):
        is_cap = idx in (0, 1, 6, 7)
        is_mid = idx in (3, 4)
        # 'I'
        if is_cap:
            bars.append(f'  <rect x="34" y="{y}" width="38" height="12" rx="2" fill="url(#ibmBar)"/>')
        else:
            bars.append(f'  <rect x="45" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
        # 'B'
        if is_cap:
            bars.append(f'  <rect x="84" y="{y}" width="56" height="12" rx="2" fill="url(#ibmBar)"/>')
        elif is_mid:
            bars.append(f'  <rect x="84" y="{y}" width="54" height="12" rx="2" fill="url(#ibmBar)"/>')
        else:
            bars.append(f'  <rect x="84" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="128" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
        # 'M'
        if idx == 0:
            bars.append(f'  <rect x="158" y="{y}" width="22" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="200" y="{y}" width="22" height="12" rx="2" fill="url(#ibmBar)"/>')
        elif idx == 1:
            bars.append(f'  <rect x="158" y="{y}" width="26" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="196" y="{y}" width="26" height="12" rx="2" fill="url(#ibmBar)"/>')
        elif idx == 2:
            bars.append(f'  <rect x="158" y="{y}" width="64" height="12" rx="2" fill="url(#ibmBar)"/>')
        elif idx == 3:
            bars.append(f'  <rect x="158" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="182" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="206" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
        elif idx == 4:
            bars.append(f'  <rect x="158" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="185" y="{y}" width="10" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="206" y="{y}" width="16" height="12" rx="2" fill="url(#ibmBar)"/>')
        else:
            bars.append(f'  <rect x="158" y="{y}" width="18" height="12" rx="2" fill="url(#ibmBar)"/>')
            bars.append(f'  <rect x="204" y="{y}" width="18" height="12" rx="2" fill="url(#ibmBar)"/>')

    bars_svg = "\n".join(bars)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
        '  <defs>\n'
        '    <linearGradient id="bgObs" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#0E172A"/>\n'
        '      <stop offset="55%" stop-color="#0B0F1A"/>\n'
        '      <stop offset="100%" stop-color="#141828"/>\n'
        '    </linearGradient>\n'
        '    <linearGradient id="ibmBar" x1="0" y1="0" x2="1" y2="0">\n'
        '      <stop offset="0%" stop-color="#2563EB"/>\n'
        '      <stop offset="68%" stop-color="#60A5FA"/>\n'
        '      <stop offset="100%" stop-color="#93C5FD"/>\n'
        '    </linearGradient>\n'
        '    <linearGradient id="triadRule" x1="0" y1="0" x2="1" y2="0">\n'
        '      <stop offset="0%" stop-color="#2563EB"/>\n'
        '      <stop offset="50%" stop-color="#E2E8F0"/>\n'
        '      <stop offset="100%" stop-color="#EC4899"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="10" y="10" width="236" height="236" rx="46" fill="url(#bgObs)" stroke="#3B82F6" stroke-opacity="0.45" stroke-width="4"/>\n'
        '  <rect x="28" y="222" width="200" height="5" rx="2.5" fill="url(#triadRule)"/>\n'
        f'{bars_svg}\n'
        '</svg>\n'
    )


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def render_gem_ibm_icon_png(size: int, dst: Path) -> Path:
    """Render a crisp RGBA PNG icon of the GEM IBM 8-bar optical emblem without Cairo/PIL."""
    sz = max(16, min(512, int(size)))
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)

    # Pre-compute normalized rectangles in [0, 256] coordinates
    rects: list[tuple[float, float, float, float]] = []
    bar_ys = [42.0, 64.0, 86.0, 108.0, 130.0, 152.0, 174.0, 196.0]
    for idx, y in enumerate(bar_ys):
        is_cap = idx in (0, 1, 6, 7)
        is_mid = idx in (3, 4)
        # 'I'
        if is_cap:
            rects.append((34.0, y, 72.0, y + 12.0))
        else:
            rects.append((45.0, y, 61.0, y + 12.0))
        # 'B'
        if is_cap:
            rects.append((84.0, y, 140.0, y + 12.0))
        elif is_mid:
            rects.append((84.0, y, 138.0, y + 12.0))
        else:
            rects.append((84.0, y, 100.0, y + 12.0))
            rects.append((128.0, y, 144.0, y + 12.0))
        # 'M'
        if idx == 0:
            rects.append((158.0, y, 180.0, y + 12.0))
            rects.append((200.0, y, 222.0, y + 12.0))
        elif idx == 1:
            rects.append((158.0, y, 184.0, y + 12.0))
            rects.append((196.0, y, 222.0, y + 12.0))
        elif idx == 2:
            rects.append((158.0, y, 222.0, y + 12.0))
        elif idx == 3:
            rects.append((158.0, y, 174.0, y + 12.0))
            rects.append((182.0, y, 198.0, y + 12.0))
            rects.append((206.0, y, 222.0, y + 12.0))
        elif idx == 4:
            rects.append((158.0, y, 174.0, y + 12.0))
            rects.append((185.0, y, 195.0, y + 12.0))
            rects.append((206.0, y, 222.0, y + 12.0))
        else:
            rects.append((158.0, y, 176.0, y + 12.0))
            rects.append((204.0, y, 222.0, y + 12.0))

    raw_rows = bytearray()
    scale = 256.0 / float(sz)
    corner_r = 46.0
    pad = 10.0

    for py in range(sz):
        raw_rows.append(0)  # PNG filter type 0
        ny = (py + 0.5) * scale
        for px in range(sz):
            nx = (px + 0.5) * scale
            # Exact signed distance to rounded rectangle [pad, 256-pad]^2
            qx = abs(nx - 128.0) - (128.0 - pad - corner_r)
            qy = abs(ny - 128.0) - (128.0 - pad - corner_r)
            dist = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - corner_r
            if dist > 1.5:
                raw_rows.extend((0, 0, 0, 0))
                continue
            alpha = 255 if dist <= -0.5 else int(max(0.0, min(1.0, (1.5 - dist) / 2.0)) * 255)
            # Obsidian gradient base
            t = (nx + ny) / 512.0
            r = int(14 + 8 * t)
            g = int(20 + 4 * (1.0 - t))
            b = int(38 + 6 * t)
            # Smooth Cobalt rim stroke
            if -4.0 <= dist <= 1.5:
                r, g, b = 59, 130, 246
            # Bottom Nuclide optical triad accent bar
            elif 222.0 <= ny <= 227.5 and 28.0 <= nx <= 228.0:
                u = (nx - 28.0) / 200.0
                if u < 0.5:
                    k = u * 2.0
                    r = int(37 + (226 - 37) * k)
                    g = int(99 + (232 - 99) * k)
                    b = int(235 + (240 - 235) * k)
                else:
                    k = (u - 0.5) * 2.0
                    r = int(226 + (236 - 226) * k)
                    g = int(232 + (72 - 232) * k)
                    b = int(240 + (153 - 240) * k)
            else:
                # 8-bar Cobalt Blue IBM optical stripes
                for x0, y0, x1, y1 in rects:
                    if x0 <= nx <= x1 and y0 <= ny <= y1:
                        u = (nx - 34.0) / 188.0
                        r = int(37 + (147 - 37) * u)
                        g = int(99 + (197 - 99) * u)
                        b = int(235 + (253 - 235) * u)
                        break
            raw_rows.extend((r, g, b, alpha))

    ihdr = struct.pack(">IIBBBBB", sz, sz, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 6))
        + _png_chunk(b"IEND", b"")
    )
    dst.write_bytes(png)
    return dst


def ibm_hub_status(*, check_live_ollama: bool = True) -> dict[str, Any]:
    """Quick 0-token status snapshot for CLI, MCP, and GEM OS Shell."""
    eng = IbmHubEngine()
    inv = eng.build_inventory(check_live_ollama=check_live_ollama)
    return {
        "ok": True,
        "contract": IBM_CONTRACT,
        "app_id": IBM_APP_ID,
        "counts": inv["counts"],
        "installed_models": [m["id"] for m in inv["models"] if m.get("installed_live")],
        "ablation_packages": [
            {"id": p["id"], "modules": p["module_count"], "on_disk": p["verified_on_disk"]}
            for p in inv["ablation_packages"]
        ],
        "ibm_re_archive": inv["ibm_re_archive"],
        "hacmp_quorum": inv["hacmp_quorum"],
        "receipt_sha384": inv["receipt_sha384"],
        "council": inv["council"],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "ABLATION_IBM_PACKAGES",
    "DEFAULT_GDRIVE_REMOTE",
    "DEFAULT_IBM_DATA_DIR",
    "DEFAULT_OLLAMA_BASE_URL",
    "GDRIVE_IBM_CATEGORIES",
    "GDriveIbmBridge",
    "IBM_APP_ID",
    "IBM_CONTRACT",
    "IBM_DOMAINS",
    "IBM_MODEL_CATALOG",
    "IBM_PAPERS_AND_PQC",
    "IBM_QUICK_PROMPTS",
    "IBM_RE_SESSIONS",
    "IBM_SPINE_AND_HERITAGE",
    "IbmHubEngine",
    "OMR_IBM_BENCHMARKS",
    "classify_gdrive_ibm_category",
    "compute_token_optics",
    "discover_live_ollama_ibm_models",
    "format_human_bytes",
    "ibm_hub_status",
    "inspect_ollama_model_details",
    "probe_local_ibm_granite",
    "render_gem_ibm_icon_png",
    "render_gem_ibm_icon_svg",
    "resolve_research_root",
    "scan_ablation_ibm_packages",
    "scan_local_ibm_artifacts",
]
