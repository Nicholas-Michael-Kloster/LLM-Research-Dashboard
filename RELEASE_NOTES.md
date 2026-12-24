# GEM (LLM Research Dashboard) v1.4.0 (True Native 3-OS Release)

Native three-OS release built directly in each operating system's native language and UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), uniting Zoe's Operational Metacognition equations, ABLATION's taint and stereo claim firewalls, and multi-model black-box steering across **Linux**, **Apple macOS**, and **Microsoft Windows**.

## Native Downloads

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_1.4.0_all.deb` (`sudo apt install ./llm-research-dashboard_1.4.0_all.deb && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + optional SymPy | `llm_research_dashboard-1.4.0-py3-none-any.whl` / `.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## What Is New in v1.4.0
- **True Native macOS App (`native/macos/`):** Pure Swift + SwiftUI + AppKit + CoreGraphics + CryptoKit SHA-384 + `libsqlite3` + Darwin `forkpty` (`/bin/zsh`), Universal `arm64 + x86_64` Mach-O binary following macOS Light/Dark appearance and System Accent Color, verified live by `GEM --self-test` on `macos-latest`.
- **True Native Windows App (`native/windows/`):** Pure C# .NET 8 WPF + Win32 ConPTY (`CreatePseudoConsole` PowerShell) + DWM native dark titlebar + `Microsoft.Data.Sqlite` WAL + `SHA384`, verified live by `GEM.exe --self-test` on `windows-latest`.
- **AI Agent Installation, Safety Test & Optimization Prompt (`INSTALL_PROMPT.md`):** 6-phase copy-paste prompt that downloads GEM, verifies `SHA384SUMS.txt`, pulls a RAM-matched 3-family starter kit, runs all safety/taint/AST/proof checks, and executes `gem-dashboard optimize`.
- **5-Tab Model Setup Dialog (`Starter Kits & Guides`):** 3 RAM-checked Starter Model Kits (`0 GB`, `~6.5 GB`, `~15 GB`) and 10 copy-paste Prompt-Powered FAQ guides built into Linux GTK3, macOS Swift, Windows C# WPF, and `gem-dashboard guides`.
- **Cross-Platform `gem-dashboard doctor` & Deterministic `gem-dashboard optimize`:** SQLite WAL `PRAGMA optimize` + truncate checkpoint + rotating `.bak1` backup, `0600` credential safety audit, bytecode warmup, RAM/kit fit, and bounded multi-writer + crash-recovery + OLS verification (`77/77` unit tests PASS).
