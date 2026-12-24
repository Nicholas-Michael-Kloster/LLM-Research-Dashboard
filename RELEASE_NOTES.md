# GEM (LLM Research Dashboard) v1.3.0

Native cross-platform release uniting Zoe's Operational Metacognition equations, ABLATION's compiled-binary reverse-engineering taint and stereo claim firewalls, and gated multi-model black-box steering across **Linux**, **Windows**, and **Apple macOS**.

## Downloads

| Platform | Installer / Package | Notes |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | `llm-research-dashboard_1.3.0_all.deb` | Native GTK3 + VTE 2.91 + Cairo workbench + `com.nuclide.gem` desktop icon (`sudo apt install ./llm-research-dashboard_1.3.0_all.deb`) |
| **Windows (x64)** | `GEM-Setup-Windows-x64.exe` (or portable `GEM-LLM-Research-Dashboard-Windows-x64.zip`) | Native Qt6 3-column workbench with 3-bar `.ico` icon and PowerShell multi-tab console |
| **Apple macOS (Apple Silicon arm64)** | `GEM-LLM-Research-Dashboard-macOS-arm64.dmg` | Drag `GEM.app` into `Applications`; native Qt6 workbench with 3-bar `.icns` icon and `zsh` multi-tab console |
| **Python (All Platforms)** | `llm_research_dashboard-1.3.0-py3-none-any.whl` / `.tar.gz` | Universal wheel (`pip install llm_research_dashboard-1.3.0-py3-none-any.whl`; add `[desktop]` on Windows/macOS for Qt6 GUI) |
| **Checksums** | `SHA384SUMS.release.txt` | Verify with `sha384sum -c SHA384SUMS.release.txt` |

### Unsigned Open-Source Installer Notes
- **Windows SmartScreen:** Click **More info -> Run anyway** if SmartScreen prompts on the unsigned `.exe` installer.
- **macOS Gatekeeper:** Right-click `GEM.app` -> **Open** (or run `xattr -cr /Applications/GEM.app`) on first launch.

## What Is Included
- **Three-column workbench** with centered clickable 3-bar column shuffle (`Blue | Black | Pink` and all 6 orders), collapsed quiet `> Details` drawers, and native OS light/dark theme following.
- **Burp-style 4-tab Model & Provider Setup Dialog** (`Quick Setup & Status`, `Add Model / Endpoint` with `.gguf` file picker and live `top_logprobs` test, `Saved Models` stored locally with secret redaction, and `OMR Method Presets`).
- **Portable Zoe Research Partner & 0-token 9-Sister Council** (`gem-dashboard zoe-status`, `zoe-ask`, `sisters`) grounded strictly in verified SHA-384 SQLite session statistics.
- **High-volume crash-safe SQLite WAL ledger + online OLS regression** verified at `63,766 ev/s` across `50,000` concurrent rows (`0.008 ms` p95 O(1) lookup) and `27.2 ms` p95 on `20,000`-row live GUI bursts.
- **Bundled OMR research kit:** All 6 pre-registered JSONL suites (`benchmarks/`), all 14 zero-residual proof scripts (`proofs/`), ABLATION Taint Firewall proxy, 3-family stereo claim audit, exact McNemar/BCa/Holm session comparison, pre-registration locks, offline `tau` sweeps, and SHA-384 reproducibility bundles.
