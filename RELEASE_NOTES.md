# GEM (LLM Research Dashboard) v2.6.3 (Zero-Corruption Single-Session Integrity & Real-Time `garak` Telemetry)

Safety, session-integrity, and live-observability patch across Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Microsoft Windows C# .NET 8 WPF `.exe`/`.zip`, and Python `.whl`/`.tar.gz` (zero Electron, zero Wine, zero PyInstaller desktop wrappers).

## What Was Fixed in `v2.6.3`

- **Removed Split-Brain `"Absorb Running CLI..."` Menu (Zero Cross-Session Bleed):** Removed the competing CLI-session merger menu from the terminal toolbar and context menu (`src/caustic/terminal_pane.py`, `src/caustic/gtk_app.py`) so GEM exposes strictly one clear session ledger (`Summary -> Sessions`). Every active process locks onto one immutable concrete SHA-384 chained session directory (`fcntl.flock` + `prev_sha384 -> event_sha384`), preventing mid-run cross-session contamination while keeping past sessions read-only Replay targets.
- **Fixed `AgyTranscriptTap` Session-Switch EOF Freeze & Active-Tab Tracking (`src/caustic/agy_transcript_tap.py`):** `reset_for_session()` now clears cached conversation pointers and byte offsets while keeping duplicate-key guards intact, and `resolve_target()` inspects the active terminal tab first so live P15.2 turn metadata (`gamma_id_weights = 0`, `logprobs_available = false`) immediately resumes on session switches without duplicates.
- **Eliminated 3-to-6-Minute `garak` Telemetry Blackouts (`src/caustic/garak_eval.py`, `src/caustic/stream_format.py`):** Replaced blocking `subprocess.run()` waiting with immediate `PROBE_START` heartbeats, zero-perturbation per-prompt `_OllamaGarakLoopbackRelay` turn streaming (`TURN_CAPTURED`, token count, latency, and `EMPTY_RESPONSE_UNVERIFIED` checks), graceful `BrokenPipeError` client-disconnect handling, `0.5s` incremental `.report.jsonl` tailing, and per-probe resume.

## Core Workbench Capabilities Included (`v2.6.0` - `v2.6.3`)

- **Live Hosted `agy.real` Stream Telemetry & Cross-Boundary Peer Bridge (`src/caustic/agy_telemetry.py`, `gem-dashboard agy`):** Traces hosted reasoning-budget trajectories (`gamma_id_weights = 0`, `logprobs_available = false`, `hidden_cot_text_exposed = false`) side-by-side against paired local white-box peers (`top_logprobs = 16`, `A_tau`, `Phi_4`) in one SHA-384 ledger.
- **Tri-Plane GEM Web Engine, Honeycomb Petals/Roundtable & Co-Pilot Glass (`src/caustic/web_compiler.py`, `src/caustic/web_workspaces.py`, `src/caustic/web_copilot.py`, `gem-dashboard web`):** Machine-native tri-plane web compiler, parallel `A_tau`/`Phi_4` wavefront evaluation, Merkle DOM diffs, gateway wire pipe, and SHA-384 audit macros.
- **Baobab Sunburst, Right-Click & Highlight AI Explain, and Defensive Workbench (`src/caustic/sunburst_canvas.py`, `src/caustic/burp_engines.py`):** Interactive Baobab-style Sunburst telemetry explorer, universal right-click + highlight-to-ask AI Explain, Burp-style 50/50 Master-Detail workbench, dual-monitor pop-out `[|||] GEM CLI`, NVIDIA `garak` Fuzzer, live proxy intercept (`:8790`), 4-layer open-weight backdoor vetting (`gem-dashboard vet`, Entry 029), and 5-state Halbwachs preemption (`gem-dashboard preempt`, Entry 030).

## Native Downloads (`v2.6.3`)

| Platform | Native Stack | Direct Download / One-Line Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | **GTK3 + VTE 2.91 + Cairo** | `llm-research-dashboard_2.6.3_all.deb` (`sudo apt install ./llm-research-dashboard_2.6.3_all.deb && gem-dashboard install-desktop && gem-dashboard gui`) |
| **Apple macOS (Universal `arm64 + x86_64`)** | **Swift + SwiftUI + AppKit + Darwin `forkpty`** | `GEM-LLM-Research-Dashboard-macOS-Universal.dmg` or `curl -fsSL https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_macos.sh \| bash` or Homebrew Cask |
| **Microsoft Windows (x64)** | **C# .NET 8 WPF + Win32 ConPTY + DWM Dark/Light** | `GEM-Setup-Windows-x64.exe` (or portable `GEM-LLM-Research-Dashboard-Windows-x64.zip`) or `irm https://raw.githubusercontent.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/main/scripts/install_windows.ps1 \| iex` or Scoop / WinGet |
| **Python CLI & Proof Suite (All OS)** | Pure Python stdlib + bundled `1.41 MB` `.npz` LoRA | `llm_research_dashboard-2.6.3-py3-none-any.whl` / `llm_research_dashboard-2.6.3.tar.gz` |
| **Checksums** | SHA-384 & SHA-256 | `SHA384SUMS.release.txt` and `SHA256SUMS.release.txt` |

### Unsigned Open-Source Binary Notes
- **macOS:** `scripts/install_macos.sh` verifies SHA-384, copies `GEM.app` into `/Applications`, clears Gatekeeper quarantine, and runs `GEM --self-test`. For manual `.dmg` drags, right-click `GEM.app` -> **Open** once.
- **Windows:** `scripts/install_windows.ps1` verifies SHA-384 via `Get-FileHash`, unblocks the installer, runs silent per-user install, and runs `GEM.exe --self-test`. For manual `.exe` runs, click **More info -> Run anyway** if SmartScreen prompts.

## Verification & Honesty Guardrails
- Verified across `47` CLI subcommands, full unit + GTK3 + real-time streaming + zero-corruption session isolation test suites, native Linux GTK3 `.deb`, Apple macOS Universal Swift `.dmg`, Windows C# .NET 8 WPF `.exe`/`.zip`, Python `.whl`/`.tar.gz`, and `SHA384SUMS.txt` end-to-end.
- Non-clinical computational research tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`). Raw hosted model weights remain non-identifiable through an API (Theorem 1, `gamma_ID = 0`).
