# LLM Research Dashboard (GEM)

GEM (Graphics Environment Manager) is a native three-column GTK3 LLM Research Dashboard that streams live scout tokens, top-k logprobs, router decisions, and Halbwachs state transitions into a SHA-384 hash-chained session log while the model is still running.

![GEM LLM Research Dashboard three-column window](./media/gem_three_column.png)

## Problem and invariant

Standard LLM tools hide intermediate signals until a turn finishes, returning only a final string or a post-hoc summary. Researchers need to inspect scout agreement, probability dispersion, and gate transitions in real time, and feed a bounded readout back into the next turn without creating an algebraic feedback loop.

GEM enforces four invariants across every session:

1. **Separation of measurement and action:** `measurement != evidence != belief update != action`. Every step is written as a typed event before any downstream routing action runs.
2. **Append-only SHA-384 chain:** Each event in `events.jsonl` hashes the previous event (`prev_sha384 -> event_sha384`), so tampering or out-of-order writes fail verification immediately.
3. **Synchronous `pre` delay on proprioception:** A turn may read only the sealed summary of the previous turn (`pre(state)`), never its own in-flight output.
4. **Loop-free control kernel:** The Halbwachs `6 -> 3` deterministic quotient transitions in bounded time and treats every stochastic LLM call as a preemptible background task.

## Three-column workspace

```text
+-------------------------------+-------------------------------+-------------------------------+
| Blue: Deterministic Log       | Black: Embedded CLI (VTE)     | Pink: Live Stream & Rack      |
| - Search & phase filter       | - Normal bash or native AI    | - Live tokens & logprobs      |
| - Cairo Optics refraction     |   CLI (agy, claude, kimi,     | - Model Rack (Ollama, Cloud,  |
| - Halbwachs 6 -> 3 automaton  |   gemini, codex)              |   Curated, Hugging Face)      |
| - SHA-384 chained event table | - Shares $GEM_SESSION live    | - Loopback OpenAI gateway     |
| - Per-event JSON & receipts   | - Drag-and-drop paths         | - Session replay              |
+-------------------------------+-------------------------------+-------------------------------+
```

- **Column shuffle:** Click the three-bar GEM icon in the center of the header bar to cycle all six column orders (`Blue | Black | Pink`, `Pink | Black | Blue`, and so on). The three bars update to match the live order, and the embedded terminal stays alive across every move.
- **Native desktop integration:** GEM follows Ubuntu GTK3, GNOME, and Yaru light/dark themes, accent colors, and system fonts live, scales from 85% to 200% (`A-`, `A+`, `Ctrl++`, `Ctrl+-`, `Ctrl+0`), and registers the three-bar `com.nuclide.gem` desktop icon via `install-desktop`.
- **Shared session bridge:** The window exports `GEM_SESSION` to its embedded terminal and tails `events.jsonl` every 200 ms. Running `gem-dashboard steer`, `gem-dashboard demo`, or `gem-dashboard emit` inside the terminal streams straight into the flanking Blue and Pink panels without opening a second window.

## Quick start

Zero pip dependencies are required for the Python core. The GTK3 desktop window requires system PyGObject, GTK 3, PyCairo, and VTE (`python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-vte-2.91`, `python3-cairo` on Ubuntu/Debian).

```bash
git clone https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard.git
cd LLM-Research-Dashboard
pip install -e .                 # or: export PYTHONPATH=$PWD/src

# Verify environment, GTK3, Ollama, and Halbwachs safety proof
gem-dashboard doctor

# Launch the three-column desktop workbench
gem-dashboard gui

# Install the three-bar com.nuclide.gem desktop launcher icon (Linux / Wayland)
gem-dashboard install-desktop
```

### Command reference

| Command | Purpose |
| :--- | :--- |
| `gem-dashboard gui [--session DIR] [--agent NAME] [--demo] [--self-test]` | Launch the three-column GTK3 dashboard (or run the automated GUI self-test) |
| `gem-dashboard demo [--json]` | Run all 5 deterministic offline replay demos and verify the SHA-384 chain |
| `gem-dashboard steer "<prompt>" --target SPEC --scouts A,B --compare --proprioception --stream` | Run a live multi-model steering turn into the active session |
| `gem-dashboard state [--json]` | Read the open window's selection, target, scouts, and last `pre(state)` readout |
| `gem-dashboard emit --phase NOTE --message "text" [--data JSON]` | Append one hash-chained event from any terminal script or agent |
| `gem-dashboard models list \| search <query> \| pull <ollama/tag or hf/org/repo>` | Inspect local Ollama, cloud, curated, and Hugging Face models from the CLI |
| `gem-dashboard gateway [--host 127.0.0.1] [--port 8790]` | Start the loopback-only OpenAI-compatible `/v1/chat/completions` steering gateway |
| `gem-dashboard install-desktop [--json]` | Install `com.nuclide.gem.desktop` and SVG + PNG hicolor icons (`24` to `256` px) |

Replace `gem-dashboard` with `python3 -m caustic.cli` if running directly from source without `pip install -e .`.

## What live testing caught (v1 -> v2)

Offline replay tests passed before live multi-vendor inference revealed two bugs that were fixed before release:

1. **v1 flaw (empty live Model Rack):** `discover_model_catalog(offline=False)` read `env["targets"]`, while `auto_detect_environment()` returned `"available_targets"`. The background rack loader caught the `KeyError` and showed an empty list online.
   **v2 fix:** Read `env.get("available_targets") or env.get("targets") or []` in [`src/caustic/models_hub.py`](src/caustic/models_hub.py) and added an online regression test in [`tests/test_27_caustic_streaming_and_models.py`](tests/test_27_caustic_streaming_and_models.py).
2. **v1 flaw (thinking scouts burning MCQ token budget):** On local Ollama thinking models (`gemma4:e2b`, `qwen3.5:4b`, `nemotron-3-nano:4b`), 16-token MCQ scout probes defaulted to `think=True`, placing all tokens in `message.thinking` and leaving `content == ""`, which mapped settled questions (`2 + 2`) to `parsed_choice = "X"`.
   **v2 fix:** Set `"think": False` on Ollama MCQ logprob probes (with automatic HTTP 400 fallback for endpoints that do not accept `think`) in [`src/zoe_mode/providers.py`](src/zoe_mode/providers.py). On live multi-vendor Ollama verification (`gemma4:e2b`, `qwen3.5:4b`, `nemotron-3-nano:4b` steering `ministral-3:8b`), all three scouts agreed `B` (`a_tau = 1`) and triggered `NO_TRADE` on Turn 2 while carrying Turn 1's `pre(state)` readout forward (`478/478` SHA-384 chained events, loopback gateway HTTP 200).

## Verification

Run the full standalone test suite, GUI self-test, and SHA-384 manifest check:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m caustic.cli gui --self-test
sha384sum -c SHA384SUMS.txt
```

## Limits and research context

- **Output-side signals only:** GEM reads streaming tokens, top-k logprobs where exposed, and routing state. It does not read hidden weights or internal activations.
- **Provider streaming differences:** Ollama streams tokens and top-k logprobs natively; OpenAI-compatible endpoints stream tokens; Gemini, Anthropic, and offline replay presets emit word-level chunks once the response finishes.
- **Local storage stays outside git:** Sessions write to `~/.local/share/caustic/sessions/<id>/events.jsonl` and downloaded models write to `~/.local/share/caustic/models`.
- **Empirical research archive:** Full pre-registered benchmark receipts, 52 SymPy proofs, and 9 formal counterexamples (F1 to F9) live in [Operational-Metacognition-Research](https://github.com/Nicholas-Michael-Kloster/Operational-Metacognition-Research).
- **Non-clinical computational research software:** Advisory tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`).

## License

GPL-3.0-or-later. See [`LICENSE`](LICENSE).
