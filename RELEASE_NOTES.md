# GEM (LLM Research Dashboard) v2.5.0 (Native Three-OS Parity: Dual-Layer Inspector, 4-Layer Backdoor Vetting & Mid-Thought Preemption)

Unified native three-OS release built directly in each operating system's native UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), bringing **Apple macOS Swift** (`native/macos/`) and **Microsoft Windows C# .NET 8 WPF** (`native/windows/`) up to full `v2.5.0` feature parity with **Linux GTK3**: Dual-Layer Plain-English + Ground-Truth Inspector, Burp-style `Inspector / Comparer / JSON` tabs, Live HUD strip, 4-Layer Open-Weight Fine-Tune Backdoor Vetting (`gem-dashboard vet`, Entry 029), and Halbwachs Synchronous Mid-Thought Preemption (`gem-dashboard preempt`, Entry 030).

## Native Downloads (`v2.5.0`)

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.5.0_all.deb` (`sudo apt install ./llm-research-dashboard_2.5.0_all.deb && gem-dashboard install-desktop && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` or Homebrew Cask |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or portable `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` or Scoop / WinGet |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + bundled `1.41 MB` `.npz` LoRA | `llm_research_dashboard-2.5.0-py3-none-any.whl` / `llm_research_dashboard-2.5.0.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## What Is New in v2.5.0
- **Native macOS Swift & Windows C# WPF `v2.5.0` Parity (`native/macos/`, `native/windows/`):**
  - Added native `GemPlainInterpreter.swift` and `GemPlainInterpreter.cs` delivering Layer 1 Plain-English Summaries (verdict badges: `CLEAN PASS`, `CONFIDENT BLUFF`, `SAFETY STOP`, `BACKDOOR TRIGGERED`, `TEMPLATE INJECTION`, `EARLY COMMIT`, `SPIRAL ABORTED`) above immutable Layer 2 SHA-384 Ground Truth.
  - Added Burp-style `Inspector / Comparer / JSON` tabs with a live `Plain` toggle, Live HUD telemetry bar, `SUPPLY_CHAIN_VET` and `COT_PREEMPT` phase filters, `6` OMR Method Presets, `12` Prompt-Powered FAQ guides, and expanded native `--self-test` verification across both platforms.
- **4-Layer Open-Weight Fine-Tune Backdoor Vetting (`src/caustic/supply_chain_vet.py`, `gem-dashboard vet`, Entry 029):**
  - Audits untrusted GGUF checkpoints and community LoRA fine-tunes before execution: Layer 1 0-token static GGUF/Modelfile template scanner + pure-NumPy Q4_0/Q8_0/F16 SVD diff, Layer 2 counterfactual sleeper trigger fuzzer, Layer 3 zero-trigger-knowledge Cross-Family Tool-Call VPIN (`1.0000` AUROC on Entry 029 across 4 models / 336 runs, catching `9/9` unknown secret-nonce triggers with `0/107` benign FP), and Layer 4 ABLATION Dominator CLR + allowlist firewall (`100.0%` containment, `0` benign FP), while honestly documenting `F29` (equal-rank SVD overlap) and `F30` (pre-deploy fuzzer blind spot on unknown nonces).
- **Halbwachs Synchronous Mid-Thought Preemption (`src/caustic/cot_preempt.py`, `gem-dashboard preempt`, Entry 030):**
  - Implements the 5-state Halbwachs `TRAP`/`WATCHING` preemption kernel (`S0_THINKING -> S1_ARMED_COMMIT -> S2_COMMITTED | S3_ABORTED_SPIRAL | S4_FALLBACK_FULL`, weak-bisimulation quotient `5 -> 3` states, nilpotent `pre`-delay causality `A^n = 0`) over live `<think>` streams with forced-exit prefix probes (`A_tau`, `Phi_4`, base-2 `D_JS`) and Cross-Family `VPIN_k`, streaming `COT_PREEMPT` SHA-384 events live into GEM (`gem-dashboard preempt --demo` or live Ollama `--model`).
- **Dual-Layer Plain-English Inspector, Burp Comparer, Clickable Flip Radar & 0-Token Autopsy (`src/caustic/plain_interpreter.py`, `src/caustic/burp_inspector.py`, `src/caustic/hud.py`):**
  - Zero-token Plain-English interpretation above raw SHA-384 records, side-by-side sibling-arm `Comparer`, live HUD scoreboard, transparent OpenAI/Ollama gateway (`:8790`), and `gem-dashboard shootout`.
- **Verified Across 135 Unit Tests & 42 CLI Subcommands:** Pure Python stdlib + optional NumPy/SymPy (`135/135` PASS across `21` suites on idle CPU; `115/115` CI matrix), native Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Windows C# .NET 8 WPF `.exe`/`.zip`, Homebrew Cask, Scoop, WinGet `2.5.0`, and `SHA384SUMS.txt` verified end-to-end.
