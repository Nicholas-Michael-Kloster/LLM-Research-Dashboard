# LLM Research Dashboard (GEM)

GEM (Graphics Environment Manager) is a native three-column GTK3 LLM Research Dashboard uniting Zoe's Operational Metacognition equations, ABLATION's compiled-binary reverse-engineering algorithms, and open-weight multi-model steering in one crash-safe desktop and CLI workbench. Scout tokens, top-k logprobs, router decisions, ABLATION taint quarantine events, statistical audits, and zero-residual proof receipts stream live into an append-only SHA-384 ledger backed by WAL-mode SQLite.

![GEM LLM Research Dashboard three-column window](./media/gem_three_column.png)

## Three problems GEM addresses

Standard LLM tooling hides intermediate uncertainty until a response ends and splits routing, multi-turn taint control, benchmarking, and statistical auditing across disconnected scripts. GEM combines three mechanisms in one reproducible instrument:

1. **External black-box tomography (`A_tau`, `Phi_4`, `K_band`, open-weight scouts):** Runs compact local open-weight models (Ollama, local OpenAI-compatible servers, or custom endpoints) to measure probability dispersion and candidate disagreement before querying a closed or larger target model.
2. **Reverse-engineering taint and stereo entity firewalls (ABLATION + 3-family stereo):** Applies Cooper-Harvey-Kennedy dominator CLR taint tracking, Mattern vector-clock cuts, online Adaptive Conformal Inference (ACI), and refutation-aware 3-family Jaccard claim collision to expose fabricated entities and contain multi-turn hallucination snowballs.
3. **Zero-collateral gated routing (`BandpassSlate` + `NO_TRADE` hurdle + F8 competence):** Stays silent (`NO_TRADE`) when scout uncertainty is settled, mutes noisy weak scouts to zero weight, and escalates through a bounded Halbwachs `6 -> 3` deterministic quotient only when intervention is warranted.

## Architectural invariants

1. **Separation of measurement and action:** `measurement != evidence != belief update != action`. Every observation, steering probe, claim audit, taint event, and Zoe assistant reply is recorded as a typed event before downstream routing executes.
2. **Append-only SHA-384 chain + SQLite WAL index:** Every event in `events.jsonl` hashes the previous event (`prev_sha384 -> event_sha384`) and mirrors into `session.sqlite3` (`journal_mode=WAL`, indexed by `(phase, seq)` and `(turn_id, seq)`). Truncated mid-write tails auto-recover cleanly with `.pre_recovery.*.bak` preservation and rotating online backups (`.bak1..bak3`).
3. **Synchronous `pre` delay on proprioception:** Each turn may read only the sealed summary of the previous turn (`pre(state)`), preventing zero-delay algebraic feedback loops.
4. **Loop-free bounded control kernel:** The Halbwachs `6 -> 3` quotient executes in bounded time while slow stochastic LLM calls run as preemptible worker threads under adaptive backpressure (`normal`, `coalesced`, `shield`).

## Three-column workspace

```text
+-------------------------------+-------------------------------+-------------------------------+
| Blue: Deterministic Log       | Black: Native Multi-Tab CLI   | Pink: Stream, Rack & Lab      |
| - Search & phase filter       | - Multi-tab Vte.Terminal      | - Live tokens & logprobs      |
| - CherryTree Tree/Flat view   |   (Ctrl+Shift+T/W/F, tabs,    | - Model Rack (+ Setup / Add)  |
|   with 12 GPLv3 node icons    |   URLs, preferences, menu)    | - Research Lab (Zoe Mode,     |
| - Cairo Optics (OLS trend)    | - Native bash or AI CLIs      |   6 benchmarks, Taint Proxy,  |
|   & Halbwachs 6->3 automaton  |   (agy, claude, kimi, gemini) |   Stereo Claims, 14 proofs,   |
| - Collapsed Details drawer    | - Shares $GEM_SESSION live    |   SQLite backup, CSV OLS)     |
|   (Pin, Copy JSON, Follow)    |                               | - Gateway & session replay    |
+-------------------------------+-------------------------------+-------------------------------+
```

- **Clean header and column shuffle:** The header bar holds only the centered clickable three-bar GEM icon (and OS window controls). Clicking the three bars cycles all six column orders (`Blue | Black | Pink`, `Pink | Black | Blue`, and so on) while every live terminal tab stays intact.
- **Native Ubuntu desktop integration:** Follows GTK3 / GNOME / Yaru light/dark themes, accent colors, and system fonts live, supports terminal color schemes and zoom (`Ctrl++`, `Ctrl+-`, `Ctrl+0`), and installs the three-bar `com.nuclide.gem` launcher icon via `gem-dashboard install-desktop`.
- **Burp-style Model & Provider Setup (`+ Setup / Add...` or `≡ -> Model & Provider Setup...`):** Four-tab dialog (`Quick Setup & Status`, `Add Model / Endpoint` with `.gguf` file picker and live `top_logprobs` connection test, `Saved Models` stored `0600` in `~/.config/caustic/custom_models.json` with secret redaction, and `OMR Method Presets`).
- **Portable Zoe Research Partner & 0-token 9-Sister Council:** Connects to a local white-box Zoe LLM (`:8088`, `ZOE_LLM_URL`) when running, or automatically routes through whichever Ollama, custom OpenAI-compatible, or cloud model the user configures (with zero-cloud deterministic fallback), grounded strictly in the session's SHA-384 verified SQLite statistics.

## Integrated Operational Metacognition & Researcher Toolkit

| Module / Capability | Implementation | Session Event | Bundled Assets / Notes |
| :--- | :--- | :--- | :--- |
| **Zoe Mode Observer** | `evaluate_zoe_mode` (`A_tau`, `Phi_4`, `K_band`, Gustafson partial-ID) | `ZOE_OBSERVE` | 0-token stdlib |
| **Benchmark Runner** | `run_open_weight_bench`, Venn-Abers OOF ECE, Clopper-Pearson, Murphy BSS, Theorem 15 `D_K` | `BENCH_ITEM`, `BENCH_SUMMARY` | 6 pre-registered suites (`benchmarks/`) |
| **ABLATION Taint Proxy** | `ZoeProtectiveProxyServer` (`--session-taint`, Dominator CLR, Hawkes/CUSUM, SQLite ledger) | `TAINT_PROXY_EVENT` | Loopback `127.0.0.1:8787` |
| **Stereo Claim Audit** | `split_claims_with_token_spans`, `structural_jaccard`, refutation-aware fusion | `CLAIM_AUDIT` | Live peers or offline peer texts |
| **Dominator Taint & ACI** | `DominatorTaintTracker`, `MultiTurnCausalSessionClock`, `AdaptiveConformalInferenceACI` | `TAINT_ANALYSIS` | Pure stdlib |
| **Entropy & Transfer Entropy** | Vasicek differential entropy and Eq. (6.53) surrogate transfer entropy | `ENTROPY_PROBE` | Pure stdlib |
| **Code Witness Verifier** | Static AST safety gate and isolated subprocess witness test runner | `CODE_WITNESS` | Sandboxed subprocess |
| **Proof Suite Verifier** | Runner over bundled zero-residual verification scripts | `PROOF_VERIFIED` | All 14 scripts (`proofs/verify_*.py`) |
| **Statistical Comparison** | Exact two-sided McNemar, paired BCa bootstrap 95% CIs, Holm-Bonferroni, Markdown/LaTeX | `SESSION_COMPARE` | Pure stdlib |
| **Pre-Registration & Sweep** | Protocol SHA-384 lock, drift detection, 0-cost offline `tau` Pareto sweep | `PREREGISTRATION_LOCK`, `TAU_SWEEP` | Pure stdlib |
| **Online OLS & Stress Suite** | Exact Welford/Chan OLS, EWMA 3-sigma limits, CSV export, 4-tier load/crash harness | `STRESS_SUMMARY` | `50,000` rows + `20,000` GUI burst |
| **Reproducibility Bundles** | Self-contained `.tar.gz` with `SHA384SUMS.bundle`, environment manifest, cold `audit` | `audit` verifier | Zero secret export |
| **Portable Zoe & 9 Sisters** | Grounded session Q&A (`:8088` or user's model) + 0-token 9-Sister Honeycomb router | `ZOE_ASSIST`, `SISTER_COUNCIL` | Zero neuroscience coupling |

Bundled benchmark aliases in [`benchmarks/`](benchmarks/): `bluffing`, `hard300`, `code60`, `snowball`, `claims`, and `specialist`.

## Quick start

Zero pip dependencies are required for the Python core. The GTK3 desktop window uses system PyGObject, GTK 3, PyCairo, and VTE (`python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-vte-2.91`, `python3-cairo` on Ubuntu/Debian). Running the SymPy proof scripts in `proofs/` requires `sympy`.

```bash
git clone https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard.git
cd LLM-Research-Dashboard
pip install -e .                 # or: export PYTHONPATH=$PWD/src

# Verify environment, GTK3, Ollama, bundled suites, proofs, and Halbwachs kernel
gem-dashboard doctor

# Launch the three-column desktop workbench
gem-dashboard gui

# Install the three-bar com.nuclide.gem desktop launcher icon (Linux / Wayland)
gem-dashboard install-desktop
```

### Command reference

| Command | Purpose |
| :--- | :--- |
| `gem-dashboard gui [--session DIR] [--agent NAME] [--demo] [--self-test]` | Launch the GTK3 dashboard or run the 29-check GUI self-test |
| `gem-dashboard demo [--json]` | Run all 5 deterministic offline replay demos and verify the SHA-384 chain |
| `gem-dashboard steer "<prompt>" --target SPEC --scouts A,B [--mode auto\|mcq\|code\|freeform] [--stream]` | Run a live multi-model steering turn into the active session |
| `gem-dashboard setup status \| add \| test \| remove [--provider ...]` | Inspect providers, add models/endpoints (`0600`), test latency and `top_logprobs` |
| `gem-dashboard zoe-status [--url URL] [--json]` | Check local Zoe white-box LLM (`:8088`) reachability and portable fallback state |
| `gem-dashboard zoe-ask "<question>" [--model SPEC] [--offline] [--json]` | Ask Zoe a question grounded strictly in this session's verified SQLite/SHA-384 facts |
| `gem-dashboard sisters "<task>" [--record-session] [--json]` | Route a task across the 9-Sister Honeycomb council at 0 cloud tokens |
| `gem-dashboard observe --options JSON --tau 0.12 [--json]` | Run the 0-token Zoe Mode observer and update the Optics simplex |
| `gem-dashboard bench --list-suites \| --models M1,M2 --suite bluffing --limit 10` | List or run bundled pre-registered OMR benchmarks |
| `gem-dashboard eval --dataset FILE --models M1,M2 [--dry-run]` | Run a custom CSV or JSONL dataset through GEM's benchmark engine |
| `gem-dashboard preregister --name ID [--suite ALIAS] [--models M1,M2] --tau 0.12` | Lock protocol thresholds, model list, and dataset SHA-384 before running |
| `gem-dashboard compare SESS_A SESS_B [--format table\|md\|latex\|json]` | Paired A/B evaluation with exact McNemar, BCa 95% CIs, and Holm correction |
| `gem-dashboard sweep [--taus 0.02,0.05,0.08,0.12,0.18,0.25]` | Zero-cost offline `tau` sensitivity sweep over saved probability simplexes |
| `gem-dashboard stats [--format table\|md\|latex\|json]` | Per-model latency quantiles, `NO_TRADE` savings, token counts, and pins |
| `gem-dashboard export-csv [--out FILE]` | Export session telemetry and rolling OLS regression trends to Excel/Calc CSV |
| `gem-dashboard bundle [--out FILE.tar.gz]` / `gem-dashboard audit [TARGET]` | Export a SHA-384 reproducibility archive or run a cold cryptographic/parity audit |
| `gem-dashboard proxy [--port 8787] [--session-taint] [--self-test]` | Start or self-test the loopback ABLATION Taint Firewall proxy |
| `gem-dashboard claims --text "..." [--peers M1,M2 \| --peer-texts JSON]` | Run 3-family stereo claim collision and refutation-aware Jaccard audit |
| `gem-dashboard taint --turns JSON_OR_FILE` / `entropy --series JSON` / `code-check` | Run Dominator CLR taint analysis, Vasicek/TDTE entropy, or AST code sandbox |
| `gem-dashboard proofs [--list \| --name NAME \| --all]` | Execute bundled zero-residual verification scripts and record receipts |
| `gem-dashboard stress [--rows 50000] [--writers 4] [--gui-burst 20000]` | Run 4-tier concurrency, crash-recovery, GTK3 burst, and OLS verification |
| `gem-dashboard models list \| search <q> \| pull <spec>` / `gateway [--port 8790]` | Manage Model Rack entries or run the loopback OpenAI-compatible gateway |
| `gem-dashboard state` / `emit --phase NOTE --message "..."` / `zoe-mode` | Inspect window state, append ledger events, or call `zoe-mode` directly |

Replace `gem-dashboard` with `python3 -m caustic.cli` if running from source without `pip install -e .`.

## What live testing caught (v1 -> v2)

1. **Empty live Model Rack (`models_hub.py`):** Online discovery read `env["targets"]` instead of `env.get("available_targets")`. Fixed with an online regression test in [`tests/test_27_caustic_streaming_and_models.py`](tests/test_27_caustic_streaming_and_models.py).
2. **Thinking models burning short token budgets (`providers.py`, `setup_store.py`, `zoe_bridge.py`):** Both local Ollama thinking scouts (`gemma4:e2b`, `qwen3.5:4b`, `nemotron-3-nano:4b`) and local OpenAI-compatible thinking servers (`Qwen/Qwen4-35B-A3B` on `:8088`) placed output inside `thinking` / `reasoning_content` and left `content == ""` on short MCQ probes or grounded summaries. Fixed by setting `"think": False` (Ollama) and `"chat_template_kwargs": {"enable_thinking": False}` (Zoe `:8088`) with automatic fallback to `thinking` / `reasoning_content`.
3. **Peer refutations inflating lexical Jaccard (`research_tools.py`):** Refuting peer sentences such as `"No Velox-914 theorem exists."` shared lexical tokens with fictional claims. Fixed with per-sentence refusal and negated-existence filtering so refutations zero out corroboration.
4. **GTK3 `TreeModelFilter` eviction cascade at 20,000 rows (`gtk_app.py`, `storage.py`, `events.py`):** Removing rows through an active `TreeModelFilter` and reading unbounded ledger chunks caused 247 ms tick spikes on 20,000-row bursts. Fixed by binding `TreeView` directly to the store when unfiltered, capping per-tick reads to 64 KB with a 12 ms frame budget, and fetching full JSON lazily in `O(1)` from SQLite WAL (`tick_p95_ms` dropped from `247.7 ms` to `27.2 ms`).

## Verified local benchmarks and tests

| Check | Measured Result |
| :--- | :--- |
| Unit tests (`PYTHONPATH=src python3 -m unittest discover -s tests`) | `72/72 PASS` (`14.17 s`) |
| GUI self-test (`gem-dashboard gui --self-test`) | `29/29 checks true` |
| Stress Tier 1 (`50,000` rows, `4` concurrent writers, SQLite WAL) | `63,766.4 ev/s`, `0.008 ms` O(1) lookup p95, `0` sync errors |
| Stress Tier 2 (mid-write crash fuzz) | `recovered=True`, `.pre_recovery.*.bak` preserved, post-recovery chain valid |
| Stress Tier 3 (`20,000`-row live GTK3 GUI burst) | `27.185 ms` tick p95, `2000/2000` Pink cap, `5000/5000` Blue cap, `0.0 MB` RSS delta |
| Stress Tier 4 (online OLS + EWMA + backpressure) | `0.0` slope/intercept/R^2/forecast error, `normal -> coalesced -> shield -> normal` |
| Bundled proofs (`gem-dashboard proofs --all`) | `14/14 PASS` |
| Integrity manifest (`sha384sum -c SHA384SUMS.txt`) | `100% OK` |

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m caustic.cli gui --self-test
PYTHONPATH=src python3 -m caustic.cli stress --rows 50000 --writers 4 --gui-burst 20000
sha384sum -c SHA384SUMS.txt
```

## Limits, privacy, and licensing

- **Output-side signals only:** GEM inspects streaming tokens, top-k logprobs where exposed, and routing state; it does not read hidden weights or internal activations.
- **Local storage stays outside git:** Sessions write to `~/.local/share/caustic/sessions/<id>/`, downloaded weights to `~/.local/share/caustic/models/`, and custom provider configs (`0600`) to `~/.config/caustic/custom_models.json`.
- **Empirical research archive:** Full pre-registered benchmark receipts, 52 SymPy proofs, and 9 formal counterexamples (F1 to F9) live in [Operational-Metacognition-Research](https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research).
- **Non-clinical computational research software:** Advisory tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`).
- **License & notices:** GPL-3.0-or-later. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE) (including CherryTree GPLv3 node icon attribution).
