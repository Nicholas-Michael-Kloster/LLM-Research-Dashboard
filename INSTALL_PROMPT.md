# AI Agent Installation, Safety Test, and Optimization Prompt (GEM)

Copy and paste the single prompt below into **Claude Code**, **Gemini CLI**, **Codex**, **Antigravity**, **Kimi**, or **Cursor**. Your AI agent will inspect your computer, download GEM (`LLM-Research-Dashboard`), verify every file against `SHA384SUMS.txt`, download a hardware-matched local starter model kit, run the full safety/security/proof test suite, apply deterministic SQLite WAL and startup optimizations, and report exact measured results.

```text
Install, verify, safety-test, and optimize GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine. Follow every step in order, do not skip failed checks, do not invent metrics, and never commit API keys or secrets into git.

Phase 1: Hardware & OS Preflight
1. Detect OS (Linux, Windows, or macOS), CPU architecture, Python version (>= 3.10 required), available RAM, free disk space, GPU/CPU, and whether Ollama is installed and reachable at http://127.0.0.1:11434.
2. Confirm before using sudo or elevated system package managers if any OS package is missing.

Phase 2: Download, Verify Integrity & Install
1. Clone https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard.git (or pull latest main if already cloned) and enter the directory.
2. Verify every tracked file against SHA384SUMS.txt BEFORE running code:
   - Linux/macOS: `sha384sum -c SHA384SUMS.txt` (or `shasum -a 384 -c SHA384SUMS.txt`).
   - Windows/all-OS fallback: run a Python `hashlib.sha384` verifier over every line in `SHA384SUMS.txt` and stop immediately on any mismatch.
3. Install in editable mode:
   - Linux: `pip install -e .` and register the desktop launcher/icon with `gem-dashboard install-desktop`.
   - Windows/macOS: `pip install -e ".[desktop]"` (installs native Qt6 desktop backend).

Phase 3: Download Hardware-Matched Starter Models
1. Run `gem-dashboard guides --kits --json` and `gem-dashboard doctor --json`.
2. Match this host's RAM and free disk space to the recommended starter kit:
   - >= 16 GB RAM & >= 20 GB free disk: Full OMR Research Kit (~15 GB: `gemma4:e2b`, `qwen3.5:4b`, `nemotron-3-nano:4b`, `ministral-3:8b`).
   - >= 8 GB RAM & >= 10 GB free disk: Compact 3-Family Laptop Kit (~6.5 GB: `gemma4:e2b`, `qwen3.5:4b`, `granite4:3b`).
   - Constrained RAM/disk or no Ollama: Zero-Download Instant Replay (0 GB).
3. If Ollama is running and disk/RAM fit the chosen kit, pull the missing Ollama tags (`ollama pull <tag>`) and verify with `gem-dashboard setup status --json`. If Ollama is not installed, give me the official Ollama install link for my OS and continue verification in offline mode.

Phase 4: Run Full Safety, Security & Mathematical Verification Tests
1. Confirm `gem-dashboard doctor --json` exits 0 (`halbwachs_all_safe == true`, `creds_file_perms_ok == true`, `gui_ready == true`).
2. Run the full unit test suite: `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -q`.
3. Run the headless GUI self-test:
   - Linux: `gem-dashboard gui --self-test`
   - Windows/macOS: `QT_QPA_PLATFORM=offscreen gem-dashboard gui --backend qt --self-test`
4. Run all 14 bundled zero-residual mathematical and Halbwachs kernel proofs: `gem-dashboard proofs --all`.
5. Run runtime safety and adversarial checks in a fresh session:
   - `gem-dashboard preregister --name install_safety_verify --suite hard300 --tau 0.12`
   - `gem-dashboard demo` (all 5 offline Operational Metacognition replay demos + SHA-384 chain verify)
   - `gem-dashboard proxy --self-test --session-taint` (ABLATION dominator CLR taint firewall)
   - Frontier AI Lab suite (offline fixtures): `gem-dashboard frontier diff --demo --json`, `gem-dashboard frontier redteam --demo --json`, `gem-dashboard frontier tool-taint --demo --json` (confirm `BLOCK_EXFIL`), `gem-dashboard frontier cot-audit --demo --json` (confirm `UNFAITHFUL_COT`), and `gem-dashboard frontier whitebox-ingest --demo --json`
   - `gem-dashboard claims --text "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP." --peer-texts '["Water boils at 100 C at sea level. No Velox-914 theorem exists."]'` (verify fake claim stripped: `kept=1/2, stripped=1`)
   - `gem-dashboard code-check --fn add --code "def add(a, b): return a + b" --tests '[{"args":[2,3],"expected":5}]'` (verify `ast_ok=True, pass@1=True`)
   - Negative AST sandbox test: `gem-dashboard code-check --fn bad --code "import os\ndef bad(): return os.getcwd()" --tests '[{"args":[],"expected":""}]'` (confirm `ast_ok=False` blocks unsafe import)
   - `gem-dashboard bundle --out gem_install_verify_bundle.tar.gz` and `gem-dashboard audit gem_install_verify_bundle.tar.gz` (confirm cold cryptographic + SQLite parity audit passes).

Phase 5: Run System & Session Optimizations
1. Run `gem-dashboard optimize --apply-kit --record-session --json` to run SQLite WAL `PRAGMA optimize` + truncate checkpoint + rotating `.bak1` backup, pre-compile Python bytecode, apply the hardware-matched starter kit, check for oversized local models, and verify multi-writer throughput (`ev/s`), O(1) lookup p95 latency, mid-write crash recovery, and exact OLS backpressure (`ols_max_err < 1e-9`).
2. If local Ollama models from the starter kit are ready, run one live 3-family `gem-dashboard steer --mode mcq` smoke check; otherwise run `gem-dashboard sweep --record-session`.
3. Run `gem-dashboard zoe-ask "Summarize the verified event count, SHA-384 chain status, and models measured without inventing any numbers."` (pass `--offline` if no local model is running).
4. Verify `git status` is clean (zero untracked secrets or credentials inside the repository).

Phase 6: Grounded Report & Launch
Report ONLY exact measured outputs in a concise table (OS/RAM/disk, SHA-384 manifest status, unit tests passed, proofs passed, safety/taint/AST checks, optimizer throughput & lookup p95, installed starter kit, bundle audit status) and show me the exact command to open the desktop window (`gem-dashboard gui`).
```

## Notes

- **Also built into GEM:** Run `gem-dashboard guides --id install_safety_optimize` or open **Model Rack -> + Setup / Add... -> Starter Kits & Guides** inside GEM on Linux, Windows, or macOS.
- **Advisory research framing:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`.
