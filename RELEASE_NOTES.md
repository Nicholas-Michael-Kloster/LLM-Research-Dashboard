# GEM (LLM Research Dashboard) v2.6.2 (Unified 3-OS Version Parity, Live Gemini 4 Telemetry, Tri-Plane GEM Web Engine, Baobab Sunburst & Right-Click AI Explain)

Unified native three-OS release built directly in each operating system's native UI stack (zero Electron, zero Wine, zero PyInstaller desktop wrappers), bringing full `v2.6.2` version parity across Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Microsoft Windows C# .NET 8 WPF `.exe`/`.zip`, Python `.whl`/`.tar.gz`, Homebrew Cask, Scoop, and WinGet alongside every feature shipped since `v2.6.0`:

- **Live Hosted `agy.real` Stream Telemetry & Cross-Boundary Peer Bridge (`src/caustic/agy_telemetry.py`, `gem-dashboard agy`):** Sweeps hosted reasoning-budget trajectories across effort settings (`gamma_id_weights = 0`, `logprobs_available = false`, `hidden_cot_text_exposed = false`) side-by-side against paired local white-box peers (`top_logprobs = 16`, `A_tau`, `Phi_4`) in one SHA-384 ledger.
- **Tri-Plane GEM Web Engine, Phase 2 Honeycomb Petals/Roundtable & Phase 3 Co-Pilot Glass (`src/caustic/web_compiler.py`, `src/caustic/web_workspaces.py`, `src/caustic/web_copilot.py`, `gem-dashboard web`):** Machine-native tri-plane web compiler, parallel `A_tau`/`Phi_4` wavefront evaluation, Merkle DOM diffs, gateway wire pipe, 9-Sister Honeycomb Petals/Roundtable diffing, and SHA-384 audit macros inside the Blue/Black/Pink browser workbench.
- **Two-Lane Browser Onboarding & Live Brave Pilot (`src/caustic/browser_onboarding.py`, `src/caustic/gem_browser.py`, `gem-dashboard browser`):** Seamlessly connects to the user's running Brave session over loopback CDP (`127.0.0.1:9222`) or imports strictly non-secret bookmarks/metadata into the isolated WebKit2GTK sandbox while blocking credential/cookie/keychain files by design.
- **Baobab Sunburst, Right-Click & Highlight AI Explain, and GEMZ / Rome OS Integration (`src/caustic/sunburst_canvas.py`, `src/caustic/gtk_app.py`):** Interactive Baobab-style Sunburst telemetry explorer, universal right-click + O'Reilly-style highlight-to-ask AI Explain across every panel, and isolated `SUNBURST.APP` / `GUARD.ACC` / `CANARY.ACC` / `FRONTIER.KVM` defensive OS bridge.
- **Burp-Style 50/50 Master-Detail Workbench, Dual-Monitor Pop-Out `[|||] GEM CLI`, Open-Weight Backdoor Vetter (`gem-dashboard vet`) & Mid-Thought Preemption (`gem-dashboard preempt`):** Full NVIDIA `garak` Fuzzer, live proxy intercept (`:8790`), Burp Repeater, 4-layer supply-chain vetting (Entry 029), and 5-state Halbwachs synchronous preemption (Entry 030).

## Native Downloads (`v2.6.2`)

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.6.2_all.deb` (`sudo apt install ./llm-research-dashboard_2.6.2_all.deb && gem-dashboard install-desktop && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` or Homebrew Cask |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or portable `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` or Scoop / WinGet |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + bundled `1.41 MB` `.npz` LoRA | `llm_research_dashboard-2.6.2-py3-none-any.whl` / `llm_research_dashboard-2.6.2.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## Verification & Honesty Guardrails
- Verified across `46` CLI subcommands, `215/215` unit/GTK/Web-Engine/stress tests passing, native Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Windows C# .NET 8 WPF `.exe`/`.zip`, Python `.whl`/`.tar.gz`, and `SHA384SUMS.txt` end-to-end.
- Non-clinical computational research tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`). Raw hosted model weights remain non-identifiable through an API (Theorem 1, `gamma_ID = 0`).
