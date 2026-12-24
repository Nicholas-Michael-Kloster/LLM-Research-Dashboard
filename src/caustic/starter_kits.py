"""Starter Model Kits and Prompt-Powered FAQ templates for GEM (LLM Research Dashboard).

Single source of truth shared by:
  - GTK3 ModelSetupDialog ('Starter Kits & Guides' tab)
  - Qt6 QtModelSetupDialog ('Starter Kits & Guides' tab on Windows/macOS)
  - CLI (`gem-dashboard guides`)
  - README.md and AGENT_QUICKSTART.md
"""
from __future__ import annotations

from typing import Any

from .models_hub import get_available_ram_gb, ram_fit_status

STARTER_MODEL_KITS: list[dict[str, Any]] = [
    {
        "id": "kit_instant_offline",
        "title": "Zero-Download Instant Replay (0 GB)",
        "approx_gb": 0.0,
        "provider": "demo",
        "target": "demo/gemini-3.5-flash-lite",
        "scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "ollama_tags": [],
        "summary": "Runs all 5 verified Operational Metacognition demos immediately with zero downloads and zero API keys.",
    },
    {
        "id": "kit_compact_laptop",
        "title": "Compact 3-Family Laptop Kit (~6.5 GB, >= 8 GB RAM)",
        "approx_gb": 6.5,
        "provider": "ollama",
        "target": "ollama/qwen3.5:4b",
        "scouts": ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/granite4:3b"],
        "ollama_tags": ["gemma4:e2b", "qwen3.5:4b", "granite4:3b"],
        "summary": "Three independent model families (Google Gemma, Alibaba Qwen, IBM Granite) sized for standard laptops.",
    },
    {
        "id": "kit_full_omr",
        "title": "Full OMR Research Kit (~15 GB, >= 16 GB RAM)",
        "approx_gb": 15.0,
        "provider": "ollama",
        "target": "ollama/ministral-3:8b",
        "scouts": ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
        "ollama_tags": ["gemma4:e2b", "qwen3.5:4b", "nemotron-3-nano:4b", "ministral-3:8b"],
        "summary": "Reproduces zero-lineage cross-vendor steering including NVIDIA Mamba-2 SSM steering Mistral 8B.",
    },
]

INSTALL_SAFETY_OPTIMIZE_PROMPT: str = (
    "Install, verify, safety-test, and optimize GEM (LLM Research Dashboard) from "
    "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine. "
    "Follow every step in order, do not skip failed checks, do not invent metrics, and never commit API keys into git. "
    "Phase 1 (Preflight): detect OS, CPU arch, Python >= 3.10, available RAM, free disk, GPU/CPU, and Ollama at http://127.0.0.1:11434. "
    "Phase 2 (Download & Verify): clone the repo, verify every tracked file against SHA384SUMS.txt before running code "
    "(sha384sum -c / shasum -a 384 -c or Python hashlib.sha384 fallback), install (`pip install -e .` + `gem-dashboard install-desktop` on Linux; "
    "`pip install -e \".[desktop]\"` on Windows/macOS). "
    "Phase 3 (Starter Models): run `gem-dashboard guides --kits --json` and `gem-dashboard doctor --json`; "
    "if Ollama is running and RAM/disk fit, pull the recommended 3-family starter kit (`kit_full_omr` >=16 GB RAM/20 GB disk, "
    "`kit_compact_laptop` >=8 GB RAM/10 GB disk, else `kit_instant_offline` 0 GB) and confirm with `gem-dashboard setup status --json`. "
    "Phase 4 (Safety & Proofs): confirm `gem-dashboard doctor --json` exits 0 (`halbwachs_all_safe=true`, `creds_file_perms_ok=true`, `gui_ready=true`), "
    "run `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -q`, run headless GUI self-test "
    "(`gem-dashboard gui --self-test` on Linux or `QT_QPA_PLATFORM=offscreen gem-dashboard gui --backend qt --self-test` on Windows/macOS), "
    "run `gem-dashboard proofs --all`, `gem-dashboard preregister --name install_safety_verify --suite hard300 --tau 0.12`, "
    "`gem-dashboard demo`, `gem-dashboard proxy --self-test --session-taint`, "
    "`gem-dashboard claims --text \"Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP.\" "
    "--peer-texts '[\"Water boils at 100 C at sea level. No Velox-914 theorem exists.\"]'`, "
    "`gem-dashboard code-check --fn add --code \"def add(a, b): return a + b\" --tests '[{\"args\":[2,3],\"expected\":5}]'`, "
    "verify unsafe AST blocking (`gem-dashboard code-check --fn bad --code \"import os\\ndef bad(): return os.getcwd()\" --tests '[{\"args\":[],\"expected\":\"\"}]'`), "
    "and cold-audit with `gem-dashboard bundle --out gem_install_verify_bundle.tar.gz && gem-dashboard audit gem_install_verify_bundle.tar.gz`. "
    "Phase 5 (Optimize): run `gem-dashboard optimize --apply-kit --record-session --json` (SQLite WAL PRAGMA optimize + truncate checkpoint + backup, "
    "bytecode warmup, RAM/kit fit, multi-writer throughput + crash-recovery + OLS check), run `gem-dashboard zoe-ask` grounded summary, and confirm clean `git status`. "
    "Phase 6 (Report): output ONLY exact measured results in a concise table and the launch command (`gem-dashboard gui`)."
)

FAQ_PROMPTS: list[dict[str, str]] = [
    {
        "id": "install_safety_optimize",
        "question": "Full Installation Prompt: download everything, run safety tests, and optimize GEM",
        "prompt": INSTALL_SAFETY_OPTIMIZE_PROMPT,
    },
    {
        "id": "what_is_gem",
        "question": "What is GEM (LLM Research Dashboard) and why would I use it?",
        "prompt": (
            "Read https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard and explain GEM "
            "(LLM Research Dashboard) to me in plain English before I install it. Cover: "
            "(1) what problem it solves compared to normal chat UIs, "
            "(2) what the Blue, Black, and Pink columns do, "
            "(3) how Zoe's Operational Metacognition equations, ABLATION's taint firewall, and open-weight scouts fit together, "
            "and (4) what GEM explicitly does NOT claim to do. Keep it concrete and jargon-free."
        ),
    },
    {
        "id": "check_hardware",
        "question": "Which starter models fit my computer (OS, RAM, GPU)?",
        "prompt": (
            "Inspect my computer's OS, available RAM, disk space, and GPU/CPU. "
            "Then map my hardware to one of GEM's three starter kits from "
            "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard: "
            "(a) Zero-Download Instant Replay (0 GB), "
            "(b) Compact 3-Family Laptop Kit (~6.5 GB: gemma4:e2b, qwen3.5:4b, granite4:3b), or "
            "(c) Full OMR Research Kit (~15 GB: gemma4:e2b, qwen3.5:4b, nemotron-3-nano:4b steering ministral-3:8b). "
            "Tell me the exact install command for my OS and whether Ollama is already running."
        ),
    },
    {
        "id": "install_starter_kit",
        "question": "How do I install Ollama and pull a free 3-family starter kit into GEM?",
        "prompt": (
            "Walk me step by step through setting up local open-weight models for GEM (LLM Research Dashboard): "
            "1. Check if Ollama is installed and reachable at http://127.0.0.1:11434; if not, give me the official install step for my OS. "
            "2. Pull the Compact 3-Family Laptop Kit (`ollama pull gemma4:e2b`, `ollama pull qwen3.5:4b`, `ollama pull granite4:3b`). "
            "3. Run `gem-dashboard setup status --json` and `gem-dashboard doctor` to confirm GEM sees all three models. "
            "4. Explain why using 3 distinct vendor families matters instead of 3 sizes from the same model family."
        ),
    },
    {
        "id": "first_experiment_zero_keys",
        "question": "Walk me through my very first experiment with zero API keys",
        "prompt": (
            "Guide me through my first GEM experiment using zero API keys and zero model downloads: "
            "1. Run `gem-dashboard demo` inside my active session. "
            "2. Explain what happened in each of the 5 offline demos (F9 wake-up, 81:0 cross-vendor rescue, "
            "3-family stereo fake-entity trap, code boundary witness, and conformal NO_TRADE silence). "
            "3. Run `gem-dashboard stats` and `gem-dashboard audit` on the session and explain how to read the output."
        ),
    },
    {
        "id": "explain_three_columns",
        "question": "Explain the 3 columns, the Optics chart, and the Halbwachs 6->3 diagram",
        "prompt": (
            "Explain how to read GEM's live three-column interface while we run one test turn: "
            "- Blue column (CherryTree log, `A_tau`, `Phi_4`, OLS trendline, and the Halbwachs C0_READY -> C1_ESCALATED -> C2_CONTAINED automaton), "
            "- Black column (multi-tab native terminal sharing `$GEM_SESSION`), "
            "- Pink column (live scout tokens, top-k logprobs, Model Rack, Research Lab, and collapsed Details drawer). "
            "Also explain why `pre(state)` delays proprioception by one turn instead of feeding live tokens back into the same turn."
        ),
    },
    {
        "id": "connect_custom_api_or_gguf",
        "question": "How do I connect my own API key (Gemini, OpenAI, DeepSeek, Anthropic) or a local .gguf / vLLM server?",
        "prompt": (
            "Walk me through adding my own model endpoint into GEM without putting secrets into git or session logs: "
            "1. Show how to use the GUI (`Model Rack -> + Setup / Add...` or terminal menu `Model & Provider Setup...`) "
            "and the CLI equivalent (`gem-dashboard setup add` and `gem-dashboard setup test`). "
            "2. Explain how GEM stores credentials locally (`0600` in `~/.config/caustic/custom_models.json` on Linux/macOS "
            "or `%APPDATA%\\GEM\\custom_models.json` on Windows) and redacts keys in logs and bundles. "
            "3. Verify reachability and `top_logprobs` support with `gem-dashboard setup test`."
        ),
    },
    {
        "id": "test_fake_citations_and_taint",
        "question": "How do I catch fake citations and multi-turn hallucination snowballs?",
        "prompt": (
            "Demonstrate GEM's ABLATION reverse-engineering defenses on a live example: "
            "1. Run `gem-dashboard proxy --self-test --session-taint` and explain how Cooper-Harvey-Kennedy dominator CLR taint "
            "and online ACI stop a Turn 1 error from poisoning Turn 2 and Turn 3. "
            "2. Run `gem-dashboard claims --text \"Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP.\" "
            "--peer-texts '[\"Water boils at 100 C at sea level. No Velox-914 theorem exists.\"]'` "
            "and explain why refutation-aware 3-family stereo beats asking a single model 'Are you sure?'."
        ),
    },
    {
        "id": "preregister_ab_bundle",
        "question": "How do I run a pre-registered A/B experiment and export a verifiable bundle?",
        "prompt": (
            "Walk me through a publication-grade reproducible experiment in GEM: "
            "1. Lock thresholds and dataset SHA-384 beforehand with `gem-dashboard preregister --name my_study --suite hard300 --tau 0.12`. "
            "2. Show how to run a benchmark or custom CSV/JSONL (`gem-dashboard bench` or `gem-dashboard eval --dry-run`), "
            "run a zero-cost `gem-dashboard sweep`, and compare two sessions with `gem-dashboard compare` (exact McNemar, BCa 95% CIs, Holm, LaTeX). "
            "3. Export a self-contained archive with `gem-dashboard bundle` and cold-verify it with `gem-dashboard audit`."
        ),
    },
    {
        "id": "ask_zoe_grounded_audit",
        "question": "How do I ask Zoe (or my own model) to audit a session without making up numbers?",
        "prompt": (
            "Show me how to use GEM's Portable Zoe Research Partner and 0-token 9-Sister council on my current session: "
            "1. Run `gem-dashboard zoe-status` and `gem-dashboard sisters \"audit chain integrity and latency\" --record-session`. "
            "2. Run `gem-dashboard zoe-ask \"Summarize the verified event count, SHA-384 chain status, and models measured without inventing any numbers.\"` "
            "(using `--offline` if no local model is running, or `--model ollama/<tag>` to use my own loaded model). "
            "3. Explain how GEM enforces anti-elaboration grounding from SQLite WAL facts."
        ),
    },
]


def evaluate_starter_kits() -> list[dict[str, Any]]:
    """Annotate each starter kit with live host RAM fit status."""
    avail = get_available_ram_gb()
    out: list[dict[str, Any]] = []
    for kit in STARTER_MODEL_KITS:
        item = dict(kit)
        item["avail_ram_gb"] = avail
        item["ram_fit"] = "FITS" if kit["approx_gb"] <= 0.0 else ram_fit_status(float(kit["approx_gb"]), avail)
        out.append(item)
    return out


def get_faq_prompt(prompt_id: str) -> dict[str, str] | None:
    key = (prompt_id or "").strip().lower()
    for item in FAQ_PROMPTS:
        if item["id"] == key:
            return dict(item)
    return None
