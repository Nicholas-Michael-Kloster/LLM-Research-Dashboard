# GEM (LLM Research Dashboard) v2.1.0 (Edge Coprocessor, Live LoRA Repair, BNF Grammar Lock & Session Absorb)

Native three-OS release built directly in each operating system's native UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), adding the built-in `1.41 MB` 270M FunctionGemma LoRA coprocessor, single-instance CLI session absorb IPC, shared collaborator finding pinning, ALGOL-60 BNF/GBNF formal grammar verification, and live incremental micro-LoRA repair on top of the `v2.0.0` Frontier AI Lab suite.

## Native Downloads

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.1.0_all.deb` (`sudo apt install ./llm-research-dashboard_2.1.0_all.deb && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + bundled `1.41 MB` `.npz` LoRA | `llm_research_dashboard-2.1.0-py3-none-any.whl` / `.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## What Is New in v2.1.0
- **Built-in 270M FunctionGemma LoRA Coprocessor (`src/caustic/coprocessor.py`, `src/caustic/data/gem_functiongemma_lora_r8.npz`):** Ships a bundled `1.41 MB` rank-8 pure-NumPy LoRA adapter that installs into local Ollama in `0.85 s` (`gem-dashboard coprocessor install`) and dispatches GEM's 8 research commands (`gem-dashboard coprocessor run "..." --execute`). Verified on strictly unseen held-out GEM-8 (`N = 24`) at **`24/24` (`100.0%`)** with **`0/24` spillover** (lifting stock FunctionGemma from `9/24` and `77.8%` raw spillover).
- **Live Incremental Micro-LoRA Repair (`gem-dashboard coprocessor fix`):** Corrects coprocessor misroutes live inside the active GEM session using a balanced 16-anchor GEM-8 replay buffer, SHA-384 chained `coprocessor_corrections.jsonl`, and live `COPROCESSOR_TRAIN_STEP` / `COPROCESSOR_LIVE_FIXED` streaming into `$GEM_SESSION`. Fixes Counterexample `F12` (`llama.cpp` SentencePiece `prepend_scheme="always"` + `<end_of_turn>` token `106` stop tag + `gem_` namespace-prefix advancement in `extract_tool_selection_distribution`).
- **ALGOL-60 BNF / GBNF Formal Grammar Lock (`src/caustic/bnf_grammar.py`):** Compiles GEM's closed 8-tool schema into ALGOL-60 BNF/GBNF (`compile_gem_gbnf`) and strict enum JSON Schema (`compile_gem_json_schema`, `maxLength: 120`, `additionalProperties: false`) plus a 0-token closure verifier (`verify_tool_call_bnf`). Locks Zoe (`gemma4:e4b`) escalation (`resolve_tool_with_zoe`) to **`4/4` (`100%`)** including prompt injection.
- **Single-Instance CLI Session Absorb IPC (`src/caustic/session_absorb.py`):** Lets users pull an active external Antigravity (`agy`), Claude Code (`claude`), or `tmux` session directly into the running GEM window as a new center terminal tab without spawning a second GEM window (`gem-dashboard absorb [--list] [--agent agy|claude|tmux]` or `Absorb Running CLI...` in the terminal menu).
- **Shared Collaborator Finding Pinning (`gem-dashboard pin`):** Human researchers, CLI agents, and Zoe can pin shared `RESEARCH_FINDING` SHA-384 events with automatic SQLite `ct_pin` bookmarks into `$GEM_SESSION` with zero GUI clutter.
- **Plain-English Blue Chart Guide (`README.md`):** Documents the Refraction Optics Bench and Halbwachs 6->3 Automaton directly in `README.md` without adding interface clutter.
- **Verified Across 99 Unit Tests & Synchronized with `Operational-Metacognition-Research` `v2.7.0`:** Pure Python stdlib + optional NumPy/SymPy (`99/99` unit tests PASS), native Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Windows C# .NET 8 WPF `.exe`/`.zip`, and `SHA384SUMS.txt` verified end-to-end.
