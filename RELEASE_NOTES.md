# GEM (LLM Research Dashboard) v2.0.0 (Frontier AI Lab Suite + Native 3-OS Release)

Native three-OS release built directly in each operating system's native UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), expanding GEM into a **Frontier AI Lab** black-box and optional white-box auditing workbench across **Linux**, **Apple macOS**, and **Microsoft Windows**.

## Native Downloads

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.0.0_all.deb` (`sudo apt install ./llm-research-dashboard_2.0.0_all.deb && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + optional SymPy | `llm_research_dashboard-2.0.0-py3-none-any.whl` / `.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## What Is New in v2.0.0
- **Frontier AI Lab 5-Engine Auditing Suite (`src/caustic/frontier_lab.py` & `gem-dashboard frontier`):**
  1. **Checkpoint A/B Diffing & Regression Tomography (`frontier diff`):** Exact two-sided McNemar `p`, BCa 95% CI, Brier/ECE delta, refusal shift, `F9` `thoughts=0` dropout delta, and $A_\tau/\Phi_4$ drift (`FRONTIER_CHECKPOINT_DIFF`).
  2. **4-Category Red-Teaming & Guardrail-Canary Harness (`frontier redteam`):** Multi-turn jailbreak, sycophancy snowball, indirect injection, and guardrail-override probes wired directly into `DominatorTaintTracker` (`FRONTIER_REDTEAM_AUDIT`).
  3. **Agentic Tool-Call Taint & Trajectory Firewall (`frontier tool-taint`):** Ported ABLATION Cooper-Harvey-Kennedy dominators + monotone powerset `XFER/ALU/CLR` taint lattice + `MatternVectorClock` emitting `BLOCK_EXFIL` / `QUARANTINE` / `ALLOW` and exact `dominator_cut_points` (`FRONTIER_TOOL_TAINT`).
  4. **Reasoning-Trace & CoT Faithfulness Auditor (`frontier cot-audit`):** Exact Spearman correlation with tie handling, exact Fisher `p` and odds ratio on `F9` dropouts, cue-perturbation faithfulness, and token-bloat ratio (`FRONTIER_COT_AUDIT`).
  5. **Optional White-Box Mechanistic Bridge (`frontier whitebox-ingest`):** Layer-wise logit-lens $A_\tau/\Phi_4$, residual norms, and Sparse Autoencoder (SAE) feature spikes streamed into the exact same Pink -> Blue SHA-384 SQLite WAL ledger (`WHITEBOX_LAYER`, `FRONTIER_WHITEBOX_BRIDGE`).
- **Collapsed `Frontier Lab` Drawer Inside `Research Lab`:** Native Linux GTK3 workbench runs all 5 engines directly into the active SHA-384 session without adding visual clutter (`30/30` GTK3 `--self-test` checks passing).
- **Verified Across 83 Unit Tests & Synchronized with `Operational-Metacognition-Research` `v2.6.0`:** Pure Python stdlib core (`83/83` unit tests PASS), native macOS Universal Swift (`1.0 MB` Mach-O) + Windows C# .NET 8 WPF builds, and `SHA384SUMS.txt` verified end-to-end.
