# One-Prompt AI Agent Installation, Safety Test & Optimization Handoff (GEM)

Copy and paste the single prompt below into **Claude Code**, **Gemini CLI**, **Codex**, **Antigravity**, **Kimi**, or any coding agent with terminal access (also published as standalone [`INSTALL_PROMPT.md`](INSTALL_PROMPT.md)). It checks host hardware, downloads GEM, verifies `SHA384SUMS.txt`, pulls a RAM-matched 3-family starter model kit, runs every safety/security/proof test, executes `gem-dashboard optimize`, and audits the resulting SHA-384 reproducibility bundle.

```text
Install, verify, safety-test, and optimize GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine. Follow every step in order, do not skip failed checks, do not invent metrics, and never commit API keys or secrets into git.

1. Preflight: Detect OS (Linux/Windows/macOS), Python (>= 3.10), available RAM, free disk, GPU/CPU, and Ollama (http://127.0.0.1:11434). Confirm before using elevated system package managers.
2. Download, Verify & Install: Clone the repository, verify every file against `SHA384SUMS.txt` (`sha384sum -c SHA384SUMS.txt` on Linux/macOS or a Python `hashlib.sha384` check on Windows), then install (`pip install -e .` + `gem-dashboard install-desktop` on Linux; `pip install -e ".[desktop]"` on Windows/macOS).
3. Hardware-Matched Starter Models: Run `gem-dashboard guides --kits --json` and `gem-dashboard doctor --json`. If Ollama is running and RAM/disk fit, pull the recommended 3-family starter kit (`Full OMR ~15 GB` for >=16 GB RAM/20 GB disk, `Compact Laptop ~6.5 GB` for >=8 GB RAM/10 GB disk, or `Zero-Download Replay 0 GB`), and confirm via `gem-dashboard setup status --json`.
4. Full Safety, Security & Mathematical Verification:
   - Confirm `gem-dashboard doctor --json` exits 0 (`halbwachs_all_safe=true`, `creds_file_perms_ok=true`, `gui_ready=true`).
   - Run `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -q`.
   - Run headless GUI self-test (`gem-dashboard gui --self-test` on Linux; `QT_QPA_PLATFORM=offscreen gem-dashboard gui --backend qt --self-test` on Windows/macOS).
   - Run `gem-dashboard proofs --all` (all 14 zero-residual proofs).
   - Run `gem-dashboard preregister --name install_safety_verify --suite hard300 --tau 0.12`, `gem-dashboard demo`, `gem-dashboard proxy --self-test --session-taint`, and `gem-dashboard claims --text "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP." --peer-texts '["Water boils at 100 C at sea level. No Velox-914 theorem exists."]'`.
   - Verify sandboxed AST code checks: pass `gem-dashboard code-check --fn add --code "def add(a, b): return a + b" --tests '[{"args":[2,3],"expected":5}]'` and confirm unsafe import rejection (`ast_ok=False`) on `gem-dashboard code-check --fn bad --code "import os\ndef bad(): return os.getcwd()" --tests '[{"args":[],"expected":""}]'`.
   - Export and cold-verify: `gem-dashboard bundle --out gem_install_verify_bundle.tar.gz && gem-dashboard audit gem_install_verify_bundle.tar.gz`.
5. System & Session Optimizations:
   - Run `gem-dashboard optimize --apply-kit --record-session --json` (SQLite WAL `PRAGMA optimize` + truncate checkpoint + rotating backup, Python bytecode warmup, RAM/kit fit, and bounded multi-writer + crash-recovery + OLS stress check).
   - If starter Ollama models are installed, run one live 3-family `gem-dashboard steer --mode mcq` probe; otherwise run `gem-dashboard sweep --record-session`.
   - Run `gem-dashboard zoe-ask "Summarize the verified event count, SHA-384 chain status, and models measured without inventing any numbers."` (add `--offline` if no local model is running).
6. Report ONLY exact measured results, audit status, optimizer numbers, and how to launch the desktop workbench (`gem-dashboard gui`).
```

## Notes for Agent Operators

- **Built-in Starter Kits & 10 Prompt-Powered FAQ Guides:** Run `gem-dashboard guides --kits` to check host RAM fit (`Zero-Download Instant Replay 0 GB`, `Compact 3-Family Laptop Kit ~6.5 GB`, `Full OMR Research Kit ~15 GB`) or `gem-dashboard guides --id <id>` (including `install_safety_optimize`) to print any walkthrough prompt. All 10 prompts are also accessible in `Model Rack -> + Setup / Add... -> Starter Kits & Guides`.
- **Zero API keys required to verify:** Steps 4 and 5 (`doctor`, unit tests, `proofs`, `demo`, `proxy`, `claims`, `code-check`, `optimize`, `bundle`, `audit`) run completely locally without cloud credentials.
- **Credentials stay private:** Adding endpoints via `gem-dashboard setup add` writes to `~/.config/caustic/custom_models.json` (`0600` on Linux/macOS) or `%APPDATA%\GEM\custom_models.json` (Windows), outside git and excluded from `.tar.gz` bundles.
- **Advisory research framing:** `advisory_only=True`, `clinical_action_authorized=False`, `sentience_claimed=False`.
