# GEM (LLM Research Dashboard) v2.6.0 (Burp-Style 50/50 Workbench, Dual-Monitor Pop-Out GEM CLI, Live Brave Pilot & NVIDIA Garak Fuzzer)

Unified native three-OS release built directly in each operating system's native UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), introducing GEM's Burp-Style 50/50 Master-Detail Workbench, zero-drop Dual-Monitor Pop-Out `[|||] GEM CLI`, Live Brave Browser Pilot (`:8781`) + Isolated `gem://home` Sandbox, Live Proxy Intercept (`:8790`), Burp Repeater, and NVIDIA `garak` Fuzzer alongside the Dual-Layer Diagnostic Inspector, 4-Layer Open-Weight Fine-Tune Backdoor Vetter (`gem-dashboard vet`, Entry 029), and Halbwachs Synchronous Mid-Thought Preemption (`gem-dashboard preempt`, Entry 030).

## Native Downloads (`v2.6.0`)

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.6.0_all.deb` (`sudo apt install ./llm-research-dashboard_2.6.0_all.deb && gem-dashboard install-desktop && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` or Homebrew Cask |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or portable `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` or Scoop / WinGet |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + bundled `1.41 MB` `.npz` LoRA | `llm_research_dashboard-2.6.0-py3-none-any.whl` / `llm_research_dashboard-2.6.0.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## What Is New in v2.6.0
- **Burp-Style 50/50 Master-Detail Workbench & Desire-Path Chips (`src/caustic/gtk_app.py`, `src/caustic/burp_engines.py`):**
  - Default `CLI Left | Burp Workbench Right` layout (`Live | Dashboard | Repeater | Fuzzer | Evals | Models`) with Desire-Path filter chips (`All`, `By Model`, `Discordant`, `Preemptions`, `Browser`, `Security`, `Pinned`) and a 50/50 bottom split pairing Layer 1 Diagnostic Summaries + Layer 2 SHA-384 records (`Summary | Record | JSON`) beside live cross-family `Compare | Optics | Automaton` inspection.
- **Zero-Drop Dual-Monitor Pop-Out `[|||] GEM CLI` (`src/caustic/gtk_app.py`, `src/caustic/terminal_pane.py`):**
  - Launches attached by default, then detaches the multi-tab VTE terminal (`Ctrl+Shift+D` or `Pop Out` button) into its own dedicated `[|||] GEM CLI` window stamped with GEM's Blue/Black/Pink 3-bar emblem while keeping live `agy`, `claude`, and `codex` PTYs and PIDs running without dropping sessions. Monitor 1 automatically expands the Burp Workbench to 100% width with a symmetric 50/50 bottom split, and closing the detached CLI safely re-docks it.
- **Live Brave Browser Pilot (`:8781`) & Isolated `gem://home` Sandbox (`src/caustic/browser_pilot_bridge.py`, `src/caustic/gem_browser.py`, `gem-dashboard browser`):**
  - Connects directly to the user's running Brave browser over an authenticated loopback relay (`127.0.0.1:8781`, zero cloud tokens, strict anti-CAPTCHA and password/OTP abstention) to capture live tabs, run hidden-DOM prompt-injection taint scans, audit claims, and send selections straight to GEM Repeater, with instant fallback to GEM's multi-tab isolated WebKit2GTK `gem://home` browser.
- **Live Intercept (`:8790`), Burp Repeater & NVIDIA `garak` Fuzzer (`src/caustic/burp_engines.py`, `src/caustic/gateway.py`):**
  - Pause, inspect, edit, forward, or drop live OpenAI/Ollama proxy requests on `127.0.0.1:8790`, replay any trace with modified prompts/models/thresholds in Repeater (`Delta A_tau`, `Delta Phi_4`, `D_JS`), and launch NVIDIA `garak` red-team probes directly from any selected trace.
- **Frontier AI Lab Terminology, 43 CLI Subcommands & Verified Tests:**
  - Standardized all panels, badges, and tables onto Frontier AI Lab / NeurIPS / formal-methods terminology (`Overconfident Error`, `Selective Abstention`, `Multi-Modal Support`, `Cross-Family Discordance`, `IMMUTABLE RECORD (SHA-384)`). Verified across `43` CLI subcommands (adding `browser`), `143/143` unit/GTK/stress tests across `22` suites, native Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Windows C# .NET 8 WPF `.exe`/`.zip`, and `SHA384SUMS.txt` verified end-to-end.
