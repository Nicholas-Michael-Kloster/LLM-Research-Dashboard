# LLM Research Dashboard (GEM)

Standard LLM tools hide intermediate dispersion until a response finishes and split black-box routing, multi-turn taint control, and theorem checking across separate scripts. **GEM (Graphics Environment Manager)** is a native three-column desktop and CLI workbench for **Linux**, **Windows**, and **Apple macOS** that streams every scout token, top-k logprob, ABLATION taint quarantine event, and router gate into one SHA-384 hash-chained SQLite WAL ledger while enforcing `measurement != evidence != belief update != action` and a synchronous `pre` delay on feedback.

## Download or hand off to your AI agent

### 1. Click to download

| Platform | Direct Installer / Package (Latest Release) | Install |
| :--- | :--- | :--- |
| **Linux (Ubuntu / Debian)** | [**Download `.deb`**](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/llm-research-dashboard_1.3.0_all.deb) | `sudo apt install ./llm-research-dashboard_1.3.0_all.deb && gem-dashboard gui` |
| **Windows (x64)** | [**Download `.exe` Installer**](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/GEM-Setup-Windows-x64.exe) \| [Portable `.zip`](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/GEM-LLM-Research-Dashboard-Windows-x64.zip) | Run `GEM-Setup-Windows-x64.exe` (SmartScreen: *More info -> Run anyway*) |
| **Apple macOS (Apple Silicon)** | [**Download `.dmg`**](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/GEM-LLM-Research-Dashboard-macOS-arm64.dmg) | Open `.dmg`, drag `GEM.app` to `Applications` (first launch: right-click -> *Open*) |
| **Python (All OS)** | [**Download `.whl`**](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/llm_research_dashboard-1.3.0-py3-none-any.whl) \| [Source `.tar.gz`](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/llm_research_dashboard-1.3.0.tar.gz) | `pip install llm_research_dashboard-1.3.0-py3-none-any.whl` (add `[desktop]` for Qt6 on Windows/macOS) |
| **All Releases & Checksums** | [**Releases Page**](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases) \| [`SHA384SUMS.release.txt`](https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard/releases/latest/download/SHA384SUMS.release.txt) | `sha384sum -c SHA384SUMS.release.txt` |

### 2. Copy and paste one prompt to your AI agent

Paste this single block into **Claude Code**, **Gemini CLI**, **Codex**, **Antigravity**, or **Kimi** (standalone sheet in [`AGENT_QUICKSTART.md`](AGENT_QUICKSTART.md)):

```text
Set up and verify GEM (LLM Research Dashboard) from https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard on this machine:

1. Clone the repository and install it (Linux: `pip install -e .`; Windows/macOS GUI: `pip install -e ".[desktop]"`).
2. Run `gem-dashboard doctor`, `gem-dashboard demo`, and `gem-dashboard proofs --all`, and confirm every check passes.
3. Run `gem-dashboard setup status --json` to detect local Ollama models, local Zoe LLM (:8088), or configured API keys.
4. Run a reproducible verification pass in a fresh session:
   - `gem-dashboard preregister --name agent_verify --suite hard300 --tau 0.12`
   - `gem-dashboard sisters "verify multi-model steering and taint firewall" --record-session`
   - `gem-dashboard observe --options '{"A":0.55,"B":0.35,"C":0.08,"D":0.02}' --tau 0.12`
   - `gem-dashboard proxy --self-test --session-taint`
   - `gem-dashboard claims --text "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP." --peer-texts '["Water boils at 100 C at sea level. No Velox-914 theorem exists."]'`
   - If local Ollama models are installed, run one live `gem-dashboard steer --mode mcq` probe with 3 distinct scout families; otherwise use the offline replay demo.
   - Run `gem-dashboard zoe-ask "Summarize the verified event count, chain status, and models measured without inventing any numbers."`
   - Run `gem-dashboard sweep --record-session`, `gem-dashboard stats`, `gem-dashboard bundle --out gem_verify_bundle.tar.gz`, and `gem-dashboard audit gem_verify_bundle.tar.gz`.
5. Report ONLY exact measured outputs, audit status, and how to launch the desktop window (`gem-dashboard gui`).
```

### 3. Three-line source quickstart

```bash
git clone https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard.git && cd LLM-Research-Dashboard
pip install -e .                 # Windows/macOS desktop GUI: pip install -e ".[desktop]"
gem-dashboard doctor && gem-dashboard demo && gem-dashboard gui
```

## Architecture and symbols

Define each symbol once before use:
- `A_tau(p)`: count of candidate options with probability `p(x) > tau` (Accessible Volume at threshold `tau`, default `0.12`).
- `Phi_4(p)`: quartic sharpness `M_4^(1/4)` of the normalized candidate simplex.
- `K_band(p)`: mesoscopic bandpass functional inside `[tau_min, tau_max]`, excluding low-probability tail noise and single-option monopoly.
- `NO_TRADE`: router output when scout uncertainty is settled (`A_tau <= 1` and VPIN below hurdle); the target prompt passes through untouched.
- `pre(state)`: sealed summary of turn `t - 1` passed into turn `t`; a turn never reads its own in-flight output.
- `C0 -> C1 -> C2`: reduced Halbwachs `6 -> 3` deterministic quotient (`C0_READY`, `C1_ESCALATED`, `C2_CONTAINED`).

```text
+-------------------------------+-------------------------------+-------------------------------+
| Blue: Deterministic Ledger    | Black: Multi-Tab Terminal     | Pink: Stochastic Stream       |
| - Search & phase filter       | - VTE (Linux) / Qt6 shell     | - Live tokens & top-k logprobs|
| - CherryTree Tree/Flat log    |   (Windows PowerShell,        | - Model Rack (+ Setup / Add)  |
|   with 12 GPLv3 node icons    |    macOS zsh) sharing         | - Research Lab (Zoe Mode,     |
| - Optics (OLS trend) &        |   $GEM_SESSION across tabs    |   6 suites, ABLATION proxy,   |
|   Halbwachs 6->3 automaton    | - Native shell or AI CLI      |   Stereo Claims, 14 proofs)   |
| - Collapsed Details drawer    |   (agy, claude, kimi, gemini) | - Gateway & session replay    |
+---------------+---------------+---------------+---------------+---------------+---------------+
                |                               |                               |
                +-----------> events.jsonl (SHA-384) + session.sqlite3 (WAL) <--+
                              pre(state) delay -> Halbwachs 6->3 kernel -> UI
```

Click the centered three-bar icon in the header bar to cycle all six column orders (`Blue | Black | Pink`, `Pink | Black | Blue`, and so on) while every terminal tab stays alive. Linux uses native GTK3 + VTE + Cairo; Windows and Apple macOS auto-select native Qt6 (`--backend gtk|qt` overrides manually).

## Interface screenshots

![GEM three-column workspace with centered three-bar shuffle logo, Cairo Optics and Halbwachs 6->3 automaton, CherryTree Blue tree, multi-tab terminal, Pink stream, and collapsed Details drawers](./media/gem_three_column.png)

| Research Lab (Zoe Mode, 6 Suites, ABLATION Proxy, Claims, 14 Proofs) | Model Rack (Ollama, Zoe Local, Curated, Hugging Face) |
| :---: | :---: |
| ![GEM Research Lab tab](./media/gem_research_lab.png) | ![GEM Model Rack tab](./media/gem_model_rack.png) |

![Four-tab Burp-style GEM Model and Provider Setup dialog](./media/gem_setup_dialog.png)

## How live traces shaped v1 -> v2

Every mechanism in GEM was tested against real local and closed-cloud inference; four concrete traces exposed flaws in v1 and produced v2:

1. **Empty live Model Rack (`models_hub.py`):**
   *v1 trace:* `discover_model_catalog(offline=False)` read `env["targets"]`, while `auto_detect_environment()` returned `"available_targets"`; the background thread caught `KeyError` and rendered an empty rack.
   *v2 fix:* Read `env.get("available_targets") or env.get("targets") or []`, verified by `test_catalog_online_reads_available_targets_from_auto_detect`.
2. **Thinking models burning short token budgets (`providers.py`, `setup_store.py`, `zoe_bridge.py`):**
   *v1 trace:* Local Ollama thinking scouts (`gemma4:e2b`, `qwen3.5:4b`, `nemotron-3-nano:4b`) and local OpenAI-compatible thinking servers (`Qwen/Qwen4-35B-A3B` on `:8088`) wrote into `thinking` / `reasoning_content` and returned `content == ""` on short probes, collapsing `"2 + 2"` to `parsed_choice = "X"` and dropping `zoe-ask` into fallback.
   *v2 fix:* Send `"think": False` (Ollama) and `"chat_template_kwargs": {"enable_thinking": False}` (`:8088`) with fallback to `thinking` / `reasoning_content`. Live probes returned `top_logprobs=yes` (`2847 ms`) on `:8088` and exact grounded `zoe-ask` output on both `:8088` and `ollama/gemma4:e2b` (`4.97 s`).
3. **Peer refutations inflating Jaccard similarity (`research_tools.py`):**
   *v1 trace:* Peer text `"No Velox-914 theorem exists."` shared tokens with fictional claim `"The Velox-914 theorem proves P equals NP."`, keeping it above cutoff.
   *v2 fix:* Filter refuting peer sentences via `_REFUSAL_RE` and negated-existence patterns before scoring so refutations zero out corroboration (`kept=1/2, stripped=1`).
4. **GTK3 `TreeModelFilter` eviction cascade at 20,000 rows (`gtk_app.py`, `storage.py`, `events.py`):**
   *v1 trace:* Removing oldest rows through an active `TreeModelFilter` with unbounded reads hit `247.7 ms` p95 frame latency on a 20,000-row burst.
   *v2 fix:* Bind `TreeView` directly to the store when unfiltered, cap disk reads to `64 KB` under a `12 ms` frame budget, and fetch full JSON lazily from SQLite WAL (`0.008 ms` p95 lookup, `27.2 ms` p95 GUI tick, `0.0 MB` RSS delta).

## Three research instruments unified in GEM

| Instrument | Implementation | Event | Bundled Assets |
| :--- | :--- | :--- | :--- |
| **Black-box tomography & routing** | `A_tau`, `Phi_4`, `K_band`, `BandpassSlate`, `NO_TRADE` hurdle, F8 competence, Vasicek/TDTE entropy | `ZOE_OBSERVE`, `ROUTER_DECISION`, `ENTROPY_PROBE` | 6 pre-registered suites (`benchmarks/`), 14 proofs (`proofs/`) |
| **ABLATION taint & stereo firewall** | Cooper-Harvey-Kennedy dominator CLR, Mattern vector clocks, online ACI, refutation-aware 3-family Jaccard | `TAINT_PROXY_EVENT`, `TAINT_ANALYSIS`, `CLAIM_AUDIT` | Loopback `127.0.0.1:8787` proxy, AST code sandbox (`CODE_WITNESS`) |
| **Statistics, Zoe partner & setup** | Exact McNemar, BCa 95% CIs, Holm-Bonferroni, pre-registration lock, offline `tau` sweep, Welford/Chan OLS, `.tar.gz` bundle `audit`, portable Zoe (`:8088` or user's model), 0-token 9-Sister router, `0600` setup store | `PREREGISTRATION_LOCK`, `SESSION_COMPARE`, `TAU_SWEEP`, `STRESS_SUMMARY`, `ZOE_ASSIST`, `SISTER_COUNCIL` | 4-tab Burp-style Setup Dialog + 4 OMR Method Presets |

## Command reference

| Command | Purpose |
| :--- | :--- |
| `gem-dashboard gui [--backend auto\|gtk\|qt] [--session DIR] [--demo] [--self-test]` | Launch desktop workbench (GTK3 on Linux, Qt6 on Windows/macOS) |
| `gem-dashboard setup status \| add \| test \| remove [--provider ...]` | Inspect providers, save models (`0600`), test latency and `top_logprobs` |
| `gem-dashboard demo` / `steer "<prompt>" --target SPEC --scouts A,B --stream` | Run 5 offline replay demos or live multi-model steering |
| `gem-dashboard zoe-status` / `zoe-ask "<question>" [--model SPEC] [--offline]` | Check `:8088` or ask Zoe grounded strictly in session SQLite/SHA-384 facts |
| `gem-dashboard sisters "<task>" [--record-session]` | Route a task across the 9-Sister Honeycomb council at 0 cloud tokens |
| `gem-dashboard observe` / `bench` / `eval` / `proxy` / `claims` / `taint` / `entropy` / `code-check` / `proofs` | Run all bundled Operational Metacognition and ABLATION instruments |
| `gem-dashboard preregister` / `compare` / `sweep` / `stats` / `export-csv` / `bundle` / `audit` | Pre-register protocols, compare A/B sessions, sweep `tau`, export CSV/bundles, cold-audit |
| `gem-dashboard stress [--rows 50000] [--writers 4] [--gui-burst 20000]` | Run 4-tier concurrency, crash-recovery, GUI burst, and OLS verification |
| `gem-dashboard models list\|search\|pull` / `gateway` / `state` / `emit` / `install-desktop` / `doctor` / `zoe-mode` | Model Rack, loopback OpenAI gateway (`:8790`), CLI bridge, desktop icon, diagnostics |

## Exact failure boundaries (what is not claimed)

- **No hidden weight access:** GEM reads only streaming tokens, exposed top-k logprobs, and routing metadata. It cannot inspect internal activations or weights of closed APIs.
- **Unsigned desktop installers:** Windows `.exe` and macOS `.dmg` builds are open-source and unsigned; SmartScreen and Gatekeeper require one-time user confirmation on first run.
- **Provider streaming limits:** Ollama streams tokens and top-k logprobs natively; OpenAI-compatible servers stream tokens; Gemini, Anthropic, and offline replays emit word-level chunks after completion.
- **Non-clinical scope:** Computational research and personal workflow tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`).
- **Full empirical archive:** Raw benchmark logs, 52 SymPy proofs, and Counterexamples F1 to F9 live in [Operational-Metacognition-Research](https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research).

## Deterministic verification

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
gem-dashboard gui --self-test
QT_QPA_PLATFORM=offscreen gem-dashboard gui --backend qt --self-test
gem-dashboard stress --rows 50000 --writers 4 --gui-burst 20000
sha384sum -c SHA384SUMS.txt
```

| Check | Measured Result |
| :--- | :--- |
| Unit tests (`test_26`..`test_33`) | `75/75 PASS` (`0` skipped; includes Qt6 offscreen + cross-platform shims) |
| GTK3 / Qt6 GUI self-tests | `29/29 true` (GTK3) and `all_ok: true` (`6/6` column orders, Qt6) |
| Stress Tier 1 (`50,000` rows, `4` concurrent writers) | `63,766.4 ev/s`, `0.008 ms` SQLite lookup p95, `0` sync errors |
| Stress Tier 2 (mid-write crash fuzz) | `recovered=True`, `.pre_recovery.*.bak` preserved, chain valid |
| Stress Tier 3 (`20,000`-row live GTK3 burst) | `27.185 ms` tick p95, `2000/2000` Pink cap, `5000/5000` Blue cap, `0.0 MB` RSS delta |
| Stress Tier 4 (online OLS + EWMA + backpressure) | `0.0` residual error across slope, intercept, R^2, and forecast |
| Bundled proofs & manifest | `14/14 PASS`, `sha384sum -c SHA384SUMS.txt` `100% OK` |

## License

GPL-3.0-or-later. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE) (includes CherryTree GPLv3 node icon attribution).
