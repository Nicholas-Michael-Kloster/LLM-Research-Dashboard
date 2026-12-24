# One-Prompt AI Agent Handoff (GEM / LLM Research Dashboard)

Copy and paste the single prompt below into **Claude Code**, **Gemini CLI**, **Codex**, **Antigravity**, **Kimi**, or any coding agent with terminal access. It installs GEM, verifies every test and proof, detects your local or cloud models, runs a complete pre-registered Operational Metacognition + ABLATION taint + stereo claim verification session, and audits the resulting SHA-384 reproducibility bundle.

```text
Set up and verify GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine:

1. Clone the repository and install it in editable mode (Linux: `pip install -e .`; Windows/macOS desktop GUI: `pip install -e ".[desktop]"`).
2. Run `gem-dashboard doctor`, `gem-dashboard demo`, and `gem-dashboard proofs --all`, and confirm every check passes.
3. Run `gem-dashboard setup status --json` to detect local Ollama models, local Zoe LLM (:8088), or configured API keys.
4. Create a fresh session directory and run a complete reproducible verification pass:
   - `gem-dashboard preregister --name agent_verify --suite hard300 --tau 0.12`
   - `gem-dashboard sisters "verify multi-model steering and taint firewall" --record-session`
   - `gem-dashboard observe --options '{"A":0.55,"B":0.35,"C":0.08,"D":0.02}' --tau 0.12`
   - `gem-dashboard proxy --self-test --session-taint`
   - `gem-dashboard claims --text "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP." --peer-texts '["Water boils at 100 C at sea level. No Velox-914 theorem exists."]'`
   - If local Ollama models are installed, run one live `gem-dashboard steer --mode mcq` probe using 3 distinct local scout families; otherwise use the offline replay demo.
   - Run `gem-dashboard zoe-ask "Summarize the verified event count, chain status, and models measured without inventing any numbers."`
   - Run `gem-dashboard sweep --record-session`, `gem-dashboard stats`, `gem-dashboard bundle --out gem_verify_bundle.tar.gz`, and `gem-dashboard audit gem_verify_bundle.tar.gz`.
5. Report ONLY the exact measured results, audit status, and how to launch the desktop workbench (`gem-dashboard gui`). Do not fabricate any numbers or skip failed checks.
```

## Notes for Agent Operators

- **Zero API keys required to verify:** Steps 2, 4 (`observe`, `proxy`, `claims`, `sweep`, `stats`, `bundle`, `audit`), and the 5 offline replay demos run completely locally without cloud credentials.
- **Credentials stay private:** Adding endpoints via `gem-dashboard setup add` writes to `~/.config/caustic/custom_models.json` (`0600` on Linux/macOS) or `%APPDATA%\GEM\custom_models.json` (Windows), outside git and excluded from `.tar.gz` bundles.
- **Advisory research framing:** `advisory_only=True`, `clinical_action_authorized=False`, `sentience_claimed=False`.
