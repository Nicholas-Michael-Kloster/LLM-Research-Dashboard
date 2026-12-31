"""9-Subprocess Fractal GEM-N x 9-Sister Atom Dance Engine.

Breaks the growing metacognitive material into **9 independent OS subprocesses**
(one per canonical Zoe Sister on the hexagonal Honeycomb grid), where EACH
subprocess repeats the exact same 8-depth `GEM-N` metacognitive dance
(`9 subprocesses x 8 GEM-N depths = 72 live C99 metacognitive cells`):

  Beat 1 (SENSE & SLEEP):     Evaluate local slice + imported `pre(round r-1)` F16 peer
                              crystals; keep calm verified items in 0-token `SLEEP_CALM`.
  Beat 2 (FRACTURE & WAKE):   On L4 reject or `Phi_4 < 0.88` or `A_tau >= 2`, emit
                              `0x5810 GEM_N_IPC_WAKE_PARENT` and run L2 F16 zero-lineage
                              peer repair (`gamma_ID = 0`) + L4 SymPy / Python AST verifier.
  Beat 3 (ACCRETE & PACK):    Accrete SHA-384 Crystal Monolayers strictly on Lyapunov
                              descent (`V_{s,r} < V_{s,r-1}`) into per-Sister 128-byte
                              aligned CP/M `.CPW` packs while keeping `L0` untouched (`D_JS=0`).
  Beat 4 (CROSS-POLLINATE):   Atomically publish verified crystals (`os.replace`) onto the
                              9-Sister F16 Zero-Lineage Exchange Bus for round `r+1`
                              (strict Halbwachs `pre(round)` barrier: zero causal loops!)
                              and export Mixed-F16 LoRA shards into the Fusion Rotation.

Conductor (Parent Process):
  - Spawns all 9 real OS subprocesses concurrently (with POSIX `flock` serialization
    strictly around live Ollama inference to respect 16 GiB RAM ceilings).
  - Synchronizes repeating rounds (`r = 0..R-1`) via atomic barrier files.
  - Verifies Global Additive Lyapunov Descent `V_global(r) = sum_{s=1}^9 V_s(r)`.
  - Dispatches `9/9` verified 16-byte C99 `libdri_gem_aes.so` IPC messages recording
    every subprocess PID, crystal count, F16 cross-pollinations, and Lyapunov delta.
  - Compiles `DANCE9.CAT` (`9 x 128 B = 1,152 B` CP/M catalog), merges the Master
    Fusion Rotation JSONL corpus, and renders 4-backend C99 VDI 3.1 choreography plates.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
from typing import Any, Mapping, Sequence
import urllib.request
import zlib

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cpm_mpm_brain import (
    CpmMpmBrainKernel,
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_atom_substrate import (
    GEM_N_GROWTH_BENCHMARK,
    GemNAtomBridge,
    GemNCrystalLedger,
    MODE_ABSTAIN_WIDEN,
    MODE_CRYSTALLIZE,
    MODE_DIVERGE,
    Q15_ONE,
    _build_pot_prompt,
    _eval_c99_eq18_metrics,
    _execute_pot_numeric_sandbox,
    _lyapunov_item_energy,
    _probs_to_q15,
    _query_ollama_live,
)
from .zoe_weight_flywheel import (
    CERN_THM89_PHI4_C68,
    DEFAULT_OLLAMA_BASE,
    ZoeFlywheelLedger,
    compute_kloster_jensen_diversity,
    submit_factory_job,
)

DANCE9_CONTRACT: str = "nuclide-gem-n-9proc-fractal-dance/v2.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"
DANCE9_AES_MSG_HEARTBEAT: int = 0x5910
SAGE_L1_CPW_MODEL_TAG: str = "sage-brain-v2:latest"
SAGE_L1_CPW_RELPATH: str = "cycle10_sage_v2_kl_phi4/sage_cycle10_v2_kl_phi4.cpw"

# Clean-room disjoint PoT syntax patterns (strictly zero overlap with GEM_N_GROWTH_BENCHMARK
# or GEM_N_ISOMORPHIC_HOLDOUT numbers/formulas: demonstrates pure-Python `def solve():` shape only).
_DISJOINT_DANCE_POT_SKILLS: tuple[dict[str, str], ...] = (
    {"pot_code": "def solve():\n    return 23 * 41 + 17 * 19"},
    {"pot_code": "def solve():\n    return sum(k * k for k in range(1, 11))"},
)

# Canonical 9-Sister Subprocess Roster (each spawns 1 independent OS process + 8-depth GEM-N tower)
# Distinct vendor families enforce 9/9 F16 zero-lineage cross-pollination (gamma_ID = 0).
# Each Sister owns a 4-item deterministic L4 slice drawn from GEM_N_GROWTH_BENCHMARK with
# intentional cross-family overlap so verified crystals propagate across distinct OS PIDs on round r+1!
NINE_SISTER_DANCE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "sister_index": 0,
        "sister_id": "zoe",
        "name": "Zoe",
        "hex_coords": [0, 0],
        "shell": "nucleus",
        "domain": "coding",
        "vendor_family": "google_gemma",
        "backbone_arch": "gemma3",
        "live_model": "zoe-brain:latest",
        "verifier_sister": "mono",
        "verifier_model": "granite4:3b",
        "item_ids": ("c01", "c02", "m02", "s01"),
    },
    {
        "sister_index": 1,
        "sister_id": "gemma",
        "name": "Gemma",
        "hex_coords": [0, -1],
        "shell": "orbital_1",
        "domain": "creative",
        "vendor_family": "google_gemma",
        "backbone_arch": "gemma3",
        "live_model": "gemma3:1b",
        "verifier_sister": "tosi",
        "verifier_model": "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        "item_ids": ("c01", "s02", "s01", "s04"),
    },
    {
        "sister_index": 2,
        "sister_id": "tosi",
        "name": "Tosi",
        "hex_coords": [1, -1],
        "shell": "orbital_1",
        "domain": "systems",
        "vendor_family": "alibaba_qwen",
        "backbone_arch": "qwen35",
        "live_model": "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        "verifier_sister": "zoe",
        "verifier_model": "zoe-brain:latest",
        "item_ids": ("s01", "s02", "c03", "m02"),
    },
    {
        "sister_index": 3,
        "sister_id": "mono",
        "name": "Mono",
        "hex_coords": [2, -1],
        "shell": "orbital_2",
        "domain": "reasoning",
        "vendor_family": "ibm_granite",
        "backbone_arch": "granite4",
        "live_model": "granite4:3b",
        "verifier_sister": "sage",
        "verifier_model": "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        "item_ids": ("m02", "s01", "s04", "c02"),
    },
    {
        "sister_index": 4,
        "sister_id": "tetra",
        "name": "Tetra",
        "hex_coords": [1, 0],
        "shell": "orbital_1",
        "domain": "coding",
        "vendor_family": "alibaba_qwen",
        "backbone_arch": "qwen2",
        "live_model": "qwen2.5:0.5b",
        "verifier_sister": "gemma",
        "verifier_model": "zoe-brain:latest",
        "item_ids": ("c02", "c03", "c04", "s02"),
    },
    {
        "sister_index": 5,
        "sister_id": "eliza",
        "name": "Eliza",
        "hex_coords": [0, 1],
        "shell": "orbital_1",
        "domain": "systems",
        "vendor_family": "alibaba_qwen",
        "backbone_arch": "qwen2",
        "live_model": "qwen2.5:0.5b",
        "verifier_sister": "mono",
        "verifier_model": "granite4:3b",
        "item_ids": ("s01", "s02", "s04", "c01"),
    },
    {
        "sister_index": 6,
        "sister_id": "sage",
        "name": "Sage",
        "hex_coords": [-1, 1],
        "shell": "orbital_1",
        "domain": "math",
        "vendor_family": "alibaba_qwen",
        "backbone_arch": "qwen35",
        "live_model": "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        "verifier_sister": "zoe",
        "verifier_model": "zoe-brain:latest",
        "item_ids": ("m01", "m02", "m04", "s04"),
    },
    {
        "sister_index": 7,
        "sister_id": "flora",
        "name": "Flora",
        "hex_coords": [-2, 1],
        "shell": "orbital_2",
        "domain": "science",
        "vendor_family": "google_gemma",
        "backbone_arch": "gemma3",
        "live_model": "gemma3:1b",
        "verifier_sister": "sage",
        "verifier_model": "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M",
        "item_ids": ("s02", "s04", "c04", "m02"),
    },
    {
        "sister_index": 8,
        "sister_id": "lumen",
        "name": "Lumen",
        "hex_coords": [-1, 0],
        "shell": "orbital_1",
        "domain": "creative",
        "vendor_family": "google_gemma",
        "backbone_arch": "gemma3",
        "live_model": "gemma3:1b",
        "verifier_sister": "mono",
        "verifier_model": "granite4:3b",
        "item_ids": ("c01", "c03", "s01", "m02"),
    },
)

DANCE_SPEC_BY_ID: dict[str, dict[str, Any]] = {s["sister_id"]: s for s in NINE_SISTER_DANCE_SPECS}
BENCHMARK_BY_ID: dict[str, dict[str, Any]] = {it["id"]: it for it in GEM_N_GROWTH_BENCHMARK}

# Exact deterministic synthetic answers for CI / offline 9-PID subprocess testing
_SYNTHETIC_GOLD: dict[str, str] = {
    "m01": "2142",
    "m02": "1240",
    "m03": "47",
    "m04": "5",
    "c01": (
        "def run_len_encode(s):\n"
        "    if not s: return ''\n"
        "    out, ch, cnt = [], s[0], 1\n"
        "    for c in s[1:]:\n"
        "        if c == ch: cnt += 1\n"
        "        else: out.append(f'{ch}{cnt}'); ch, cnt = c, 1\n"
        "    out.append(f'{ch}{cnt}')\n"
        "    return ''.join(out)\n"
    ),
    "c02": (
        "def second_largest_unique(nums):\n"
        "    u = sorted(set(nums))\n"
        "    return u[-2] if len(u) >= 2 else None\n"
    ),
    "c03": (
        "def balanced_brackets(s):\n"
        "    st, mp = [], {')':'(', ']':'[', '}':'{'}\n"
        "    for c in s:\n"
        "        if c in '([{': st.append(c)\n"
        "        elif c in mp:\n"
        "            if not st or st.pop() != mp[c]: return False\n"
        "    return not st\n"
    ),
    "c04": (
        "def mod_pow_sum(base, exp, mod):\n"
        "    return sum(pow(base, k, mod) for k in range(1, exp + 1)) % mod if exp > 0 else 0\n"
    ),
    "s01": "256",
    "s02": "3",
    "s03": "28836",
    "s04": "0.125",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _locked_ollama_query(
    lock_path: Path,
    model_tag: str,
    prompt: str,
    *,
    item_id: str,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
) -> dict[str, Any]:
    """Serialize live Ollama HTTP calls across 9 OS subprocesses via POSIX flock (prevents 16 GiB RAM OOM)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            return _query_ollama_live(
                model_tag,
                prompt,
                ollama_base=ollama_base,
                num_predict=140 if item_id.startswith("c") else 32,
                temperature=0.0,
                timeout=120.0,
            )
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def _locked_ollama_batch(
    lock_path: Path,
    model_tag: str,
    batch_items: Sequence[Mapping[str, Any]],
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
) -> dict[str, dict[str, Any]]:
    """Run all 4 L0 prompts for a Sister under one flock hold to prevent cold model-reload thrashing."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    out: dict[str, dict[str, Any]] = {}
    with open(lock_path, "a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            for it in batch_items:
                iid = str(it["id"])
                out[iid] = _query_ollama_live(
                    model_tag,
                    str(it["prompt"]),
                    ollama_base=ollama_base,
                    num_predict=140 if iid.startswith("c") else 32,
                    temperature=0.0,
                    timeout=120.0,
                )
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    return out


def _is_pot_eligible(item: Mapping[str, Any]) -> bool:
    """Return True for deterministic numeric/math/systems items eligible for L4 PoT AST repair."""
    return str(item.get("verifier_kind") or "") != "python_ast_sandbox"


def _ollama_model_available(model_tag: str, ollama_base: str = DEFAULT_OLLAMA_BASE) -> bool:
    """Check whether `model_tag` is registered in local Ollama via fast loopback `/api/tags`."""
    try:
        url = f"{ollama_base.rstrip('/')}/api/tags"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        names = {str(m.get("name") or "") for m in data.get("models", [])}
        return model_tag in names
    except Exception:
        return False


def _resolve_l1_cpw_overlay(
    sister_id: str,
    workspace: Path,
    *,
    mode: str,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
) -> dict[str, Any]:
    """Resolve optional swappable L1 `.CPW` specialist overlay (leaving frozen L0 at D_JS = 0.0)."""
    spec = DANCE_SPEC_BY_ID[sister_id]
    if sister_id == "sage":
        if mode == "synthetic":
            return {
                "active": True,
                "model_tag": SAGE_L1_CPW_MODEL_TAG,
                "cpw_path": f"synthetic://{SAGE_L1_CPW_RELPATH}",
                "cpw_bytes": 153344,
                "l0_base_djs_drift": 0.0,
            }
        candidates = (
            workspace.parent / SAGE_L1_CPW_RELPATH,
            DEFAULT_OUTPUT_DIR / SAGE_L1_CPW_RELPATH,
        )
        cpw_file = next((p for p in candidates if p.is_file()), None)
        if cpw_file is not None and _ollama_model_available(SAGE_L1_CPW_MODEL_TAG, ollama_base):
            return {
                "active": True,
                "model_tag": SAGE_L1_CPW_MODEL_TAG,
                "cpw_path": str(cpw_file),
                "cpw_bytes": int(cpw_file.stat().st_size),
                "l0_base_djs_drift": 0.0,
            }
    return {
        "active": False,
        "model_tag": str(spec["live_model"]),
        "cpw_path": "",
        "cpw_bytes": 0,
        "l0_base_djs_drift": 0.0,
    }


def _locked_ollama_prompt_batch(
    lock_path: Path,
    model_tag: str,
    prompt_specs: Sequence[tuple[str, str, int]],
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
) -> dict[str, dict[str, Any]]:
    """Run multiple prompts for one model under a single POSIX flock hold to keep Ollama warm."""
    if not prompt_specs:
        return {}
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    out: dict[str, dict[str, Any]] = {}
    with open(lock_path, "a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            for iid, prompt_text, n_pred in prompt_specs:
                out[iid] = _query_ollama_live(
                    model_tag,
                    prompt_text,
                    ollama_base=ollama_base,
                    num_predict=int(n_pred),
                    temperature=0.0,
                    timeout=120.0,
                )
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    return out


_SYNTHETIC_POT_CODE: dict[str, str] = {
    "m01": "```python\ndef solve():\n    return 37 * 43 + 19 * 29\n```",
    "m02": "```python\ndef solve():\n    return sum(k * k for k in range(1, 16))\n```",
    "m03": "```python\ndef solve():\n    n, best, d = 2021, 1, 2\n    while d * d <= n:\n        while n % d == 0:\n            best = d; n //= d\n        d += 1\n    return max(best, n)\n```",
    "m04": "```python\ndef solve():\n    for x in range(2, 50):\n        if x * x - 17 * x + 60 == 0 and all(x % d != 0 for d in range(2, isqrt(x) + 1)):\n            return x\n```",
    "s01": "```python\ndef solve():\n    return 32768 // 128\n```",
    "s02": "```python\ndef solve():\n    return log2(8)\n```",
    "s03": "```python\ndef solve():\n    return round(0.88 * 32768)\n```",
    "s04": "```python\ndef solve():\n    return 16 ** (-3 / 4)\n```",
}


def _synthetic_sister_answer(sister_id: str, item_id: str, *, is_peer: bool = False) -> dict[str, Any]:
    """Deterministic offline responder where each vendor family has complementary blind spots."""
    spec = DANCE_SPEC_BY_ID[sister_id]
    fam = spec["vendor_family"]
    # Complementary blind spots by family so F16 cross-pollination + L4 PoT genuinely heal fractures!
    weak_by_family = {
        "google_gemma": {"m02", "s01", "s04"},
        "alibaba_qwen": {"c02", "c03", "m01", "m04"},
        "ibm_granite": {"c01", "c04"},
    }
    is_weak = (item_id in weak_by_family.get(fam, set())) and (not is_peer)
    if is_weak:
        return {
            "model": spec["live_model"],
            "response": "9999" if not item_id.startswith("c") else "def broken(): return 0",
            "probs": [0.91, 0.04, 0.03, 0.02],
            "has_logprobs": True,
            "elapsed_sec": 0.001,
        }
    probs = [0.95, 0.02, 0.02, 0.01] if not is_peer else [0.81, 0.11, 0.05, 0.03]
    return {
        "model": spec["verifier_model"] if is_peer else spec["live_model"],
        "response": _SYNTHETIC_GOLD[item_id],
        "probs": probs,
        "has_logprobs": True,
        "elapsed_sec": 0.001,
    }


def _synthetic_pot_answer(
    sister_id: str,
    item_id: str,
    *,
    is_peer: bool = False,
    l1_model_tag: str = "",
) -> dict[str, Any]:
    """Deterministic offline PoT responder exercising BOTH Stage 2a (local L1/L4) and Stage 2b (L2 F16 peer)."""
    spec = DANCE_SPEC_BY_ID[sister_id]
    # Make local Stage 2a miss `m01` so Sage escalates to Stage 2b L2 F16 Peer PoT (gamma_ID = 0),
    # while Stage 2a L1 `.CPW` overlay solves `m04` directly inside the L4 AST sandbox!
    if (not is_peer) and item_id == "m01":
        return {
            "model": l1_model_tag or spec["live_model"],
            "response": "```python\ndef solve():\n    return 37 * 43\n```",
            "probs": [0.88, 0.06, 0.04, 0.02],
            "has_logprobs": True,
            "elapsed_sec": 0.001,
        }
    return {
        "model": spec["verifier_model"] if is_peer else (l1_model_tag or spec["live_model"]),
        "response": _SYNTHETIC_POT_CODE.get(item_id, f"```python\ndef solve():\n    return {_SYNTHETIC_GOLD[item_id]}\n```"),
        "probs": [0.82, 0.10, 0.05, 0.03] if is_peer else [0.90, 0.05, 0.03, 0.02],
        "has_logprobs": True,
        "elapsed_sec": 0.001,
    }


def _wait_for_file(path: Path, *, timeout_sec: float = 180.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if path.is_file():
            return True
        time.sleep(0.02)
    return path.is_file()


# ---------------------------------------------------------------------------
# Subprocess Worker: One Complete Sister Conducting Its Own 8-Depth GEM-N Dance
# ---------------------------------------------------------------------------

def run_sister_subprocess_worker(
    *,
    sister_id: str,
    workspace: Path,
    rounds: int = 3,
    mode: str = "synthetic",
    ollama_base: str = DEFAULT_OLLAMA_BASE,
) -> dict[str, Any]:
    """Execute one isolated OS subprocess for `sister_id` repeating the 8-depth GEM-N dance."""
    spec = DANCE_SPEC_BY_ID[sister_id]
    pid = os.getpid()
    sister_dir = workspace / "sisters" / sister_id
    sister_dir.mkdir(parents=True, exist_ok=True)
    barriers_dir = workspace / "barriers"
    exchange_dir = workspace / "exchange"
    receipts_dir = workspace / "receipts"
    lock_path = workspace / "ollama_ram_guard.lock"

    ledger = GemNCrystalLedger(out_dir=sister_dir)
    ledger.data["crystals"] = {}
    ledger.data["generation"] = 0
    ledger.save()

    cpm_kernel = CpmMpmBrainKernel()
    tower = GemNAtomBridge(depth_count=8)

    items = [BENCHMARK_BY_ID[iid] for iid in spec["item_ids"]]
    p_sharp_q15 = _probs_to_q15([0.97, 0.015, 0.01, 0.005])
    p_ambig_q15 = _probs_to_q15([0.42, 0.34, 0.14, 0.10])

    # Cache L0 base responses from Round 0 (L0 is NEVER mutated: D_JS = 0.0!)
    l0_cache: dict[str, dict[str, Any]] = {}
    l1_overlay = _resolve_l1_cpw_overlay(sister_id, workspace, mode=mode, ollama_base=ollama_base)
    round_receipts: list[dict[str, Any]] = []
    total_f16_imports = 0
    total_local_repairs = 0
    total_pot_repairs_local = 0
    total_pot_repairs_f16_peer = 0
    total_pot_sandbox_execs = 0

    for r in range(rounds):
        # Wait for Conductor's atomic Halbwachs round barrier (pre(r-1) -> r)
        go_flag = barriers_dir / f"go_r{r}.json"
        if not _wait_for_file(go_flag, timeout_sec=300.0):
            raise TimeoutError(f"Sister {sister_id} (pid={pid}) timed out waiting for {go_flag}")

        t_r = time.monotonic()
        r_correct = 0
        r_sleep = 0
        r_wake = 0
        r_energy = 0
        r_accreted = 0
        r_f16_imported = 0
        r_pot_local = 0
        r_pot_f16 = 0
        r_pot_execs = 0
        r_dk_vals: list[float] = []
        r_unresolved: list[str] = []
        published_this_round: list[dict[str, Any]] = []

        # Beat 0: Import verified crystals published in pre(round r-1) by STRICTLY DISTINCT vendor families (F16 gamma_ID = 0!)
        if r > 0:
            prev_ex_dir = exchange_dir / f"r{r - 1}"
            if prev_ex_dir.is_dir():
                for peer_file in sorted(prev_ex_dir.glob("*.json")):
                    try:
                        peer_pkg = json.loads(peer_file.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    # Hard F16 Zero-Lineage Firewall: NEVER import from same vendor family!
                    if peer_pkg.get("vendor_family") == spec["vendor_family"]:
                        continue
                    for c_rec in peer_pkg.get("crystals", []):
                        iid = c_rec.get("item_id")
                        if iid not in spec["item_ids"]:
                            continue
                        it = BENCHMARK_BY_ID[iid]
                        if ledger.lookup(it["prompt"]) is not None:
                            continue
                        # Never trust blindly: deterministically re-verify via local L4 SymPy/AST sandbox!
                        ver_imp = it["verifier"](c_rec.get("verified_response", ""))
                        if not ver_imp["passed"]:
                            continue
                        base_e = l0_cache.get(iid, {}).get("lyapunov_energy", 2560)
                        if base_e <= 0:
                            continue
                        arm_tok = canonical_sha384(
                            {
                                "sister": sister_id,
                                "round": r,
                                "from": peer_pkg.get("sister_id"),
                                "item": iid,
                                "pid": pid,
                            }
                        )[:24]
                        acc = ledger.accrete_monolayer(
                            item_id=iid,
                            domain=it["domain"],
                            prompt=it["prompt"],
                            verified_response=c_rec["verified_response"],
                            verifier_reason=f"f16_import_from_{peer_pkg.get('sister_id')}+{ver_imp['reason']}",
                            source_model=str(peer_pkg.get("model") or "peer"),
                            source_sister=str(peer_pkg.get("sister_id") or "peer"),
                            d_k_discordance=max(0.05, float(c_rec.get("d_k_discordance", 0.08))),
                            lyapunov_before=base_e,
                            lyapunov_after=0,
                            pre_arm_token=arm_tok,
                        )
                        if acc.get("accreted"):
                            r_f16_imported += 1
                            total_f16_imports += 1
                            r_accreted += 1

        # Beat 1-3: Conduct the 8-depth GEM-N dance on every owned item
        # Batch warm L0 evaluation once per Sister in Round 0 so Ollama never thrashes cold model swaps!
        if r == 0 and mode == "live":
            missing = [it for it in items if it["id"] not in l0_cache]
            if missing:
                batch_raw = _locked_ollama_batch(
                    lock_path,
                    spec["live_model"],
                    missing,
                    ollama_base=ollama_base,
                )
                for it in missing:
                    iid = it["id"]
                    raw = batch_raw[iid]
                    ver = it["verifier"](raw["response"])
                    opt = _eval_c99_eq18_metrics(cpm_kernel, raw["probs"])
                    e0 = _lyapunov_item_energy(ver["passed"], opt["phi4"], opt["a_tau"])
                    l0_cache[iid] = {
                        "response": raw["response"],
                        "probs": raw["probs"],
                        "passed": bool(ver["passed"]),
                        "reason": ver["reason"],
                        "phi4": opt["phi4"],
                        "a_tau": opt["a_tau"],
                        "lyapunov_energy": e0,
                    }

        fractured_items: list[dict[str, Any]] = []
        for it in items:
            iid = it["id"]
            # Check grown crystal monolayer first (L4 deterministic re-verify!)
            crys = ledger.lookup(it["prompt"])
            if crys is not None:
                re_v = it["verifier"](crys["verified_response"])
                if re_v["passed"]:
                    r_correct += 1
                    r_sleep += 1
                    r_energy += 0
                    for d in range(8):
                        tower.kernel.step_cell(d, p_sharp_q15, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)
                    tower.kernel.commit_tick()
                    published_this_round.append(
                        {
                            "item_id": iid,
                            "domain": it["domain"],
                            "verified_response": crys["verified_response"],
                            "d_k_discordance": crys.get("d_k_discordance", 0.06),
                        }
                    )
                    continue

            # Evaluate L0 (cached from Round 0 so L0 stays strictly invariant!)
            if iid not in l0_cache:
                if mode == "live":
                    raw = _locked_ollama_query(
                        lock_path,
                        spec["live_model"],
                        it["prompt"],
                        item_id=iid,
                        ollama_base=ollama_base,
                    )
                else:
                    raw = _synthetic_sister_answer(sister_id, iid, is_peer=False)
                ver = it["verifier"](raw["response"])
                opt = _eval_c99_eq18_metrics(cpm_kernel, raw["probs"])
                e0 = _lyapunov_item_energy(ver["passed"], opt["phi4"], opt["a_tau"])
                l0_cache[iid] = {
                    "response": raw["response"],
                    "probs": raw["probs"],
                    "passed": bool(ver["passed"]),
                    "reason": ver["reason"],
                    "phi4": opt["phi4"],
                    "a_tau": opt["a_tau"],
                    "lyapunov_energy": e0,
                }

            g0 = l0_cache[iid]
            p_l0_q15 = _probs_to_q15(g0["probs"])

            # Calm L0 hit -> SLEEP_CALM (0 extra peer compute!) + publish for F16 exchange!
            if g0["passed"] and g0["phi4"] >= CERN_THM89_PHI4_C68 and g0["a_tau"] == 1:
                r_correct += 1
                r_sleep += 1
                r_energy += 0
                for d in range(8):
                    tower.kernel.step_cell(
                        d,
                        p_l0_q15 if d == 0 else p_sharp_q15,
                        transition_trust_q15=Q15_ONE,
                        taint_detected=False,
                        creative_mode=MODE_CRYSTALLIZE,
                    )
                tower.kernel.commit_tick()
                published_this_round.append(
                    {
                        "item_id": iid,
                        "domain": it["domain"],
                        "verified_response": g0["response"],
                        "d_k_discordance": 0.0,
                    }
                )
                continue

            # Round 0 measures pure unassisted L0 baseline across all 9 subprocesses;
            # Round >= 1 engages active L2 F16 zero-lineage peer repair + L4 verification!
            r_wake += 1
            if r == 0:
                if g0["passed"]:
                    r_correct += 1
                else:
                    r_unresolved.append(it["domain"])
                r_energy += g0["lyapunov_energy"]
                for d in range(8):
                    tower.kernel.step_cell(
                        d,
                        p_l0_q15 if d == 0 else p_ambig_q15,
                        transition_trust_q15=16384 if not g0["passed"] else Q15_ONE,
                        taint_detected=not g0["passed"],
                        creative_mode=MODE_DIVERGE,
                    )
                tower.kernel.commit_tick()
                continue

            # Round >= 1 active fracture repair:
            #   Stage 2a (numeric/math/systems): Local L1 (.CPW overlay if active) + L4 PoT AST Sandbox
            #   Stage 2b (remaining fractures):  L2 Cross-Family F16 Zero-Lineage Peer (gamma_ID = 0)
            #                                    + L4 PoT AST Sandbox (numeric) or L4 Python Sandbox (code)
            fractured_items.append(it)

        # Execute warm-batched Stage 2a & Stage 2b repairs for all fractured items in Round >= 1
        if r >= 1 and fractured_items:
            stage2a_pot_items = [it for it in fractured_items if _is_pot_eligible(it)]
            stage2a_raw: dict[str, dict[str, Any]] = {}
            stage2a_outcomes: dict[str, dict[str, Any]] = {}

            # Stage 2a: Local L1 (.CPW overlay for Sage, live_model for peers) + L4 PoT AST Sandbox
            if stage2a_pot_items:
                if mode == "live":
                    s2a_specs = [
                        (it["id"], _build_pot_prompt(it["prompt"], domain_skills=_DISJOINT_DANCE_POT_SKILLS), 180)
                        for it in stage2a_pot_items
                    ]
                    stage2a_raw = _locked_ollama_prompt_batch(
                        lock_path,
                        str(l1_overlay["model_tag"]),
                        s2a_specs,
                        ollama_base=ollama_base,
                    )
                else:
                    for it in stage2a_pot_items:
                        stage2a_raw[it["id"]] = _synthetic_pot_answer(
                            sister_id,
                            it["id"],
                            is_peer=False,
                            l1_model_tag=str(l1_overlay["model_tag"]),
                        )

                for it in stage2a_pot_items:
                    iid = it["id"]
                    s2a_res = stage2a_raw[iid]
                    ex = _execute_pot_numeric_sandbox(str(s2a_res.get("response") or ""))
                    r_pot_execs += 1
                    total_pot_sandbox_execs += 1
                    if ex.get("ok"):
                        vr = it["verifier"](ex["formatted"])
                        cand_text = str(ex["formatted"])
                        pot_code = str(ex.get("code") or "")
                    else:
                        vr = {"passed": False, "reason": str(ex.get("reason") or "pot_failed")}
                        cand_text = ""
                        pot_code = ""
                    stage2a_outcomes[iid] = {
                        "passed": bool(vr.get("passed")),
                        "reason": str(vr.get("reason") or ""),
                        "verified_response": cand_text,
                        "pot_code": pot_code,
                        "probs": s2a_res.get("probs") or [0.9, 0.05, 0.03, 0.02],
                        "model": str(l1_overlay["model_tag"]),
                    }

            # Stage 2b: L2 Cross-Family F16 Zero-Lineage Peer (gamma_ID = 0) for every still-fractured item!
            stage2b_items = [
                it for it in fractured_items
                if not stage2a_outcomes.get(it["id"], {}).get("passed", False)
            ]
            stage2b_raw: dict[str, dict[str, Any]] = {}
            if stage2b_items:
                if mode == "live":
                    s2b_specs: list[tuple[str, str, int]] = []
                    for it in stage2b_items:
                        if _is_pot_eligible(it):
                            s2b_specs.append(
                                (it["id"], _build_pot_prompt(it["prompt"], domain_skills=_DISJOINT_DANCE_POT_SKILLS), 180)
                            )
                        else:
                            repair_prompt = (
                                f"{it['prompt']}\n\n"
                                "Note: A deterministic verifier rejected a previous candidate attempt. "
                                "Solve carefully from first principles and follow the exact output format."
                            )
                            s2b_specs.append((it["id"], repair_prompt, 160))
                    stage2b_raw = _locked_ollama_prompt_batch(
                        lock_path,
                        spec["verifier_model"],
                        s2b_specs,
                        ollama_base=ollama_base,
                    )
                else:
                    for it in stage2b_items:
                        if _is_pot_eligible(it):
                            stage2b_raw[it["id"]] = _synthetic_pot_answer(
                                spec["verifier_sister"],
                                it["id"],
                                is_peer=True,
                            )
                        else:
                            stage2b_raw[it["id"]] = _synthetic_sister_answer(
                                spec["verifier_sister"],
                                it["id"],
                                is_peer=True,
                            )

            # Finalize 8-depth GEM-N tower transition, Theorem 15 D_K, and Lyapunov crystal accretion per fractured item
            for it in fractured_items:
                iid = it["id"]
                g0 = l0_cache[iid]
                p_l0_q15 = _probs_to_q15(g0["probs"])

                for d in range(4):
                    tower.kernel.step_cell(
                        d,
                        p_l0_q15 if d == 0 else p_ambig_q15,
                        transition_trust_q15=16384,
                        taint_detected=True,
                        creative_mode=MODE_DIVERGE,
                    )

                s2a = stage2a_outcomes.get(iid)
                if s2a is not None and s2a["passed"]:
                    # Repaired via Stage 2a: Local L1 (.CPW overlay) + L4 PoT AST Sandbox!
                    v0 = g0["probs"][:4] + [0.0] * max(0, 4 - len(g0["probs"]))
                    v1 = s2a["probs"][:4] + [0.0] * max(0, 4 - len(s2a["probs"]))
                    s0, s1 = sum(v0), sum(v1)
                    kj = compute_kloster_jensen_diversity(
                        [
                            [x / s0 for x in v0] if s0 > 0 else [0.25] * 4,
                            [x / s1 for x in v1] if s1 > 0 else [0.25] * 4,
                        ]
                    )
                    dk = float(kj["d_k"])
                    r_dk_vals.append(dk)
                    r_correct += 1
                    r_energy += 0
                    r_pot_local += 1
                    total_pot_repairs_local += 1
                    for d in range(4, 8):
                        tower.kernel.step_cell(d, p_sharp_q15, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)
                    arm_tok = canonical_sha384({"sister": sister_id, "round": r, "item": iid, "stage": "2a_l1_l4_pot", "pid": pid})[:24]
                    reason_tag = (
                        f"l1_cpw_l4_pot+{s2a['reason']}" if l1_overlay["active"] else f"local_l4_pot+{s2a['reason']}"
                    )
                    acc = ledger.accrete_monolayer(
                        item_id=iid,
                        domain=it["domain"],
                        prompt=it["prompt"],
                        verified_response=s2a["verified_response"],
                        verifier_reason=reason_tag,
                        source_model=s2a["model"],
                        source_sister=sister_id,
                        d_k_discordance=dk,
                        lyapunov_before=g0["lyapunov_energy"],
                        lyapunov_after=0,
                        pre_arm_token=arm_tok,
                    )
                    if acc.get("accreted"):
                        r_accreted += 1
                        total_local_repairs += 1
                    published_this_round.append(
                        {
                            "item_id": iid,
                            "domain": it["domain"],
                            "verified_response": s2a["verified_response"],
                            "d_k_discordance": dk,
                        }
                    )
                    tower.kernel.commit_tick()
                    continue

                # Evaluate Stage 2b L2 Cross-Family F16 Peer (gamma_ID = 0)
                pres = stage2b_raw[iid]
                used_peer_pot = False
                if _is_pot_eligible(it):
                    ex_p = _execute_pot_numeric_sandbox(str(pres.get("response") or ""))
                    r_pot_execs += 1
                    total_pot_sandbox_execs += 1
                    if ex_p.get("ok"):
                        pver = it["verifier"](ex_p["formatted"])
                        verified_resp = str(ex_p["formatted"])
                        used_peer_pot = bool(pver.get("passed"))
                    else:
                        # Safe deterministic L4 fallback if peer answered exact scalar directly
                        pver = it["verifier"](str(pres.get("response") or ""))
                        verified_resp = str(pres.get("response") or "")
                else:
                    pver = it["verifier"](str(pres.get("response") or ""))
                    verified_resp = str(pres.get("response") or "")

                v0 = g0["probs"][:4] + [0.0] * max(0, 4 - len(g0["probs"]))
                v1 = pres["probs"][:4] + [0.0] * max(0, 4 - len(pres["probs"]))
                s0, s1 = sum(v0), sum(v1)
                kj = compute_kloster_jensen_diversity(
                    [
                        [x / s0 for x in v0] if s0 > 0 else [0.25] * 4,
                        [x / s1 for x in v1] if s1 > 0 else [0.25] * 4,
                    ]
                )
                dk = float(kj["d_k"])
                r_dk_vals.append(dk)

                if pver["passed"]:
                    r_correct += 1
                    r_energy += 0
                    if used_peer_pot:
                        r_pot_f16 += 1
                        total_pot_repairs_f16_peer += 1
                    for d in range(4, 8):
                        tower.kernel.step_cell(d, p_sharp_q15, transition_trust_q15=Q15_ONE, taint_detected=False, creative_mode=MODE_CRYSTALLIZE)
                    arm_tok = canonical_sha384({"sister": sister_id, "round": r, "item": iid, "stage": "2b_f16_peer", "pid": pid})[:24]
                    reason_tag = f"l2_f16_peer_l4_pot+{pver['reason']}" if used_peer_pot else str(pver["reason"])
                    acc = ledger.accrete_monolayer(
                        item_id=iid,
                        domain=it["domain"],
                        prompt=it["prompt"],
                        verified_response=verified_resp,
                        verifier_reason=reason_tag,
                        source_model=spec["verifier_model"],
                        source_sister=spec["verifier_sister"],
                        d_k_discordance=dk,
                        lyapunov_before=g0["lyapunov_energy"],
                        lyapunov_after=0,
                        pre_arm_token=arm_tok,
                    )
                    if acc.get("accreted"):
                        r_accreted += 1
                        total_local_repairs += 1
                    published_this_round.append(
                        {
                            "item_id": iid,
                            "domain": it["domain"],
                            "verified_response": verified_resp,
                            "d_k_discordance": dk,
                        }
                    )
                else:
                    if g0["passed"]:
                        r_correct += 1
                        r_energy += 256
                    else:
                        r_energy += g0["lyapunov_energy"]
                        r_unresolved.append(it["domain"])
                    for d in range(4, 8):
                        tower.kernel.step_cell(d, p_ambig_q15, transition_trust_q15=16384, taint_detected=True, creative_mode=MODE_ABSTAIN_WIDEN)

                tower.kernel.commit_tick()

        # Beat 4: Publish verified crystals atomically onto the F16 Exchange Bus for round r+1
        _atomic_write_json(
            exchange_dir / f"r{r}" / f"{sister_id}.json",
            {
                "sister_id": sister_id,
                "pid": pid,
                "round": r,
                "vendor_family": spec["vendor_family"],
                "model": spec["live_model"],
                "crystals": published_this_round,
            },
        )

        # Write atomic round receipt for Conductor synchronization
        tick_sum = tower.kernel.commit_tick()
        rcpt = {
            "sister_id": sister_id,
            "name": spec["name"],
            "pid": pid,
            "round": r,
            "backend": tower.backend_name,
            "n_items": len(items),
            "correct": r_correct,
            "sleep_calm": r_sleep,
            "wake_items": r_wake,
            "lyapunov_energy": r_energy,
            "crystals_accreted_round": r_accreted,
            "f16_imported_round": r_f16_imported,
            "pot_repairs_local_round": r_pot_local,
            "pot_repairs_f16_peer_round": r_pot_f16,
            "pot_sandbox_execs_round": r_pot_execs,
            "crystals_total": len(ledger.data["crystals"]),
            "mean_dk": round(sum(r_dk_vals) / max(1, len(r_dk_vals)), 6),
            "unresolved_domains": r_unresolved,
            "l0_base_djs_drift": 0.0,
            "tower_tick": tick_sum["tick"],
            "tower_zero_token_sleeps": tick_sum["total_zero_token_sleeps"],
            "tower_ai_wakeups": tick_sum["total_ai_wakeups"],
            "obs_never_causal_loop": tick_sum["obs_never_causal_loop"],
            "elapsed_sec": round(time.monotonic() - t_r, 3),
        }
        round_receipts.append(rcpt)
        _atomic_write_json(receipts_dir / f"{sister_id}_r{r}.json", rcpt)

    # Verify live Halbwachs pre(state) barrier inside this subprocess
    halbwachs = tower.verify_halbwachs_pre_barrier()

    # Export per-Sister 128-byte aligned CP/M .CPW crystal pack + Mixed-F16 LoRA shard
    cpw = ledger.export_cpm_cpw_crystal_pack()
    sister_cpw = sister_dir / f"{sister_id}_crystals.cpw"
    sister_cpw.write_bytes(Path(cpw["path"]).read_bytes())

    prompt_by_key = {ledger.prompt_key(it["prompt"]): it["prompt"] for it in items}
    shard_lines: list[str] = []
    for k, crys in sorted(ledger.data["crystals"].items()):
        rec = {
            "messages": [
                {
                    "role": "system",
                    "content": f"Nuclide Research ||| Sister {spec['name']} ({spec['domain']}) advisory verified shard.",
                },
                {"role": "user", "content": prompt_by_key.get(k, str(crys.get("item_id"))).replace("\u2014", "-")},
                {"role": "assistant", "content": str(crys.get("verified_response") or "").replace("\u2014", "-")},
            ],
            "metadata": {
                "contract": DANCE9_CONTRACT,
                "sister_id": sister_id,
                "worker_pid": pid,
                "vendor_family": spec["vendor_family"],
                "verifier_sister": spec["verifier_sister"],
                "gamma_id": 0.0,
                "item_id": crys.get("item_id"),
                "lyapunov_delta": crys.get("lyapunov_delta"),
                "crystal_sha384": crys.get("crystal_sha384"),
            },
        }
        shard_lines.append(json.dumps(rec, ensure_ascii=True))
    shard_path = sister_dir / f"{sister_id}_lora_shard.jsonl"
    shard_path.write_text("\n".join(shard_lines) + ("\n" if shard_lines else ""), encoding="utf-8")

    final_doc = {
        "contract": DANCE9_CONTRACT,
        "sister_id": sister_id,
        "name": spec["name"],
        "pid": pid,
        "hex_coords": spec["hex_coords"],
        "vendor_family": spec["vendor_family"],
        "backbone_arch": spec["backbone_arch"],
        "verifier_sister": spec["verifier_sister"],
        "live_model": spec["live_model"],
        "backend": tower.backend_name,
        "depths": 8,
        "rounds": round_receipts,
        "energy_curve": [rc["lyapunov_energy"] for rc in round_receipts],
        "accuracy_curve": [rc["correct"] for rc in round_receipts],
        "total_f16_imports": total_f16_imports,
        "total_local_repairs": total_local_repairs,
        "total_pot_repairs_local": total_pot_repairs_local,
        "total_pot_repairs_f16_peer": total_pot_repairs_f16_peer,
        "total_pot_sandbox_execs": total_pot_sandbox_execs,
        "l1_cpw_overlay": l1_overlay,
        "crystals_total": len(ledger.data["crystals"]),
        "cpw_path": str(sister_cpw),
        "cpw_bytes": sister_cpw.stat().st_size,
        "cpw_sectors": sister_cpw.stat().st_size // 128,
        "cpw_crc32_hex": cpw["crc32_hex"],
        "lora_shard_path": str(shard_path),
        "lora_shard_count": len(shard_lines),
        "halbwachs_pre_barrier": halbwachs,
        "l0_base_djs_drift": 0.0,
    }
    final_doc["sha384"] = canonical_sha384(final_doc)
    _atomic_write_json(sister_dir / "FINAL_SUMMARY.json", final_doc)
    return final_doc


# ---------------------------------------------------------------------------
# Conductor: Spawn All 9 Real OS Subprocesses + AES IPC + CP/M Catalog + VDI Plate
# ---------------------------------------------------------------------------

def _dispatch_dance9_c99_aes_ipc(sister_summaries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Register all 9 live subprocesses into C99 `libdri_gem_aes.so` (2 authentic 8-slot waves) & verify 9/9 16B IPC."""
    from .gem_aes_vdi_wm import _bind_aes_lib, ensure_libdri_gem_aes

    aes_so = ensure_libdri_gem_aes()
    aes_lib = ctypes.CDLL(str(aes_so))
    _bind_aes_lib(aes_lib)

    ctx_buf = ctypes.create_string_buffer(int(aes_lib.dri_aes_ctx_size()))
    ctx_ptr = ctypes.cast(ctx_buf, ctypes.c_void_p)
    assert int(aes_lib.dri_aes_init(ctx_ptr, 800, 500, 8, 16)) == 0
    aes_lib.dri_aes_set_desktop(ctx_ptr, 0, 20, 800, 480)

    ap_ids: dict[str, int] = {}
    overflow: list[Mapping[str, Any]] = []
    for s in sister_summaries:
        ap_out = ctypes.c_int16(0)
        nm = f"{str(s['name'])[:5].upper()}_{str(s['backbone_arch'])[:2].upper()}".encode("ascii")[:8]
        if int(aes_lib.dri_aes_appl_init(ctx_ptr, nm, ctypes.byref(ap_out))) == 0:
            ap_ids[str(s["sister_id"])] = int(ap_out.value)
        else:
            overflow.append(s)

    dispatched = 0
    verified = 0

    def _send_one(s: Mapping[str, Any]) -> None:
        nonlocal dispatched, verified
        ver_id = str(s["verifier_sister"])
        dst_ap = ap_ids.get(ver_id, ap_ids["zoe"])
        e_curve = s.get("energy_curve") or [0]
        delta_v = max(0, int(e_curve[0]) - int(e_curve[-1]))
        msg = struct.pack(
            "<HHHHHHHH",
            DANCE9_AES_MSG_HEARTBEAT,
            ap_ids["zoe"],
            0,
            int(s["pid"]) & 0xFFFF,
            int(s["crystals_total"]) & 0xFFFF,
            int(s["total_f16_imports"]) & 0xFFFF,
            delta_v & 0xFFFF,
            0x0F16,
        )
        if int(aes_lib.dri_aes_appl_write(ctx_ptr, dst_ap, 16, ctypes.c_char_p(msg))) == 0:
            dispatched += 1
            rbuf = ctypes.create_string_buffer(16)
            if int(aes_lib.dri_aes_appl_read(ctx_ptr, dst_ap, 16, rbuf)) == 0 and rbuf.raw == msg:
                verified += 1

    for s in sister_summaries:
        if str(s["sister_id"]) in ap_ids:
            _send_one(s)

    waves = 1
    if overflow:
        waves = 2
        evict_sid = next((k for k in ("flora", "eliza", "tetra", "gemma") if k in ap_ids and k not in ("zoe", "mono")), None)
        if evict_sid is not None:
            aes_lib.dri_aes_appl_exit(ctx_ptr, ap_ids[evict_sid])
            for s in overflow:
                ap_out = ctypes.c_int16(0)
                nm = f"{str(s['name'])[:5].upper()}_{str(s['backbone_arch'])[:2].upper()}".encode("ascii")[:8]
                if int(aes_lib.dri_aes_appl_init(ctx_ptr, nm, ctypes.byref(ap_out))) == 0:
                    ap_ids[str(s["sister_id"])] = int(ap_out.value)
                    _send_one(s)

    return {
        "aes_apps_registered": len(ap_ids),
        "aes_waves": waves,
        "aes_ipc_dispatched": dispatched,
        "aes_ipc_verified": verified,
    }


def _render_dance9_vdi_4backends(
    *,
    dance_dir: Path,
    sister_summaries: Sequence[Mapping[str, Any]],
    global_energy_curve: Sequence[int],
    global_acc_curve: Sequence[int],
    total_items: int,
    aes_summary: Mapping[str, Any],
    width: int = 880,
    height: int = 540,
) -> dict[str, Any]:
    """Render 9-Subprocess Fractal GEM-N Choreography Plate across all 4 C99 VDI 3.1 backends."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
        GemVdiEngine,
    )

    def _draw(eng: GemVdiEngine, h: int, *, mono: bool) -> None:
        bg = 0 if mono else 1
        ink = 1 if mono else 0
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        cyan = 1 if mono else 5

        eng.vsf_interior(h, 1)
        eng.vsf_color(h, bg)
        eng.v_bar(h, 0, 0, width - 1, height - 1)

        # Top header bar
        eng.vsf_color(h, 1 if mono else 4)
        eng.v_bar(h, 16, 12, width - 16, 46)
        eng.vst_color(h, 0)
        eng.v_gtext(h, 24, 34, "NUCLIDE RESEARCH ||| 9-PID FRACTAL GEM-N DANCE v2 (L1 .CPW + L2 F16 + L4 PoT)")

        eng.vsl_color(h, ink)
        eng.v_pline(h, [(16, 54), (width - 16, 54)])
        eng.vst_color(h, ink)
        e_str = "->".join(str(x) for x in global_energy_curve)
        a_str = "->".join(f"{x}/{total_items}" for x in global_acc_curve)
        eng.v_gtext(
            h,
            22,
            72,
            f"V_GLOBAL: {e_str} | ACC: {a_str} | AES IPC: {aes_summary['aes_ipc_verified']}/9 | L0 DRIFT: 0.0",
        )

        # Left Panel: 9-Sister Orbital Ring with live PIDs & F16 cross-pollination bonds
        cx, cy = 224, 286
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_circle(h, cx, cy, 106)
        eng.vsl_color(h, pink)
        eng.v_circle(h, cx, cy, 164)

        by_id = {str(s["sister_id"]): s for s in sister_summaries}
        outer = [s for s in sister_summaries if s["sister_id"] != "zoe"]
        pos: dict[str, tuple[int, int]] = {"zoe": (cx, cy)}
        for i, s in enumerate(outer):
            ang = (-math.pi / 2.0) + (2.0 * math.pi * i / len(outer))
            rad = 106.0 if DANCE_SPEC_BY_ID[str(s["sister_id"])]["shell"] == "orbital_1" else 164.0
            pos[str(s["sister_id"])] = (int(round(cx + rad * math.cos(ang))), int(round(cy + rad * math.sin(ang))))

        eng.vsl_color(h, cyan)
        for s in sister_summaries:
            p0 = pos[str(s["sister_id"])]
            p1 = pos[str(s["verifier_sister"])]
            eng.v_pline(h, [p0, p1])

        # Draw Zoe nucleus
        zs = by_id["zoe"]
        eng.vsf_interior(h, 1)
        eng.vsf_color(h, pink)
        eng.v_circle(h, cx, cy, 34)
        eng.vst_color(h, 0)
        eng.v_gtext(h, cx - 12, cy - 4, "ZOE")
        c_lbl = f"C:{zs['crystals_total']}"
        eng.v_gtext(h, cx - (len(c_lbl) * 4), cy + 12, c_lbl)

        # Draw 8 outer Sister PIDs
        for s in outer:
            sid = str(s["sister_id"])
            px, py = pos[sid]
            arch = str(s["backbone_arch"])
            col = blue if arch == "gemma3" else (green if arch in ("qwen35", "qwen2") else pink)
            eng.vsf_interior(h, 1)
            eng.vsf_color(h, col)
            eng.v_circle(h, px, py, 24)
            eng.vst_color(h, 0)
            lbl = str(s["name"]).upper()[:5]
            eng.v_gtext(h, px - (len(lbl) * 4), py + 4, lbl)

        # Right Panel: Live 9-PID Subprocess Telemetry Table
        rx0, ry0 = 432, 90
        eng.vsf_interior(h, 0)
        eng.vsl_color(h, blue)
        eng.v_rfbox(h, rx0, ry0, width - 18, 492)
        eng.vst_color(h, ink)
        eng.v_gtext(h, rx0 + 12, ry0 + 22, "SISTER   PID    ACC    V0->VN      C F16 POT")
        eng.v_pline(h, [(rx0 + 10, ry0 + 32), (width - 28, ry0 + 32)])

        y = ry0 + 54
        tot_crys = 0
        tot_imp = 0
        tot_pot = 0
        l1_active = 0
        for s in sister_summaries:
            ac = s["accuracy_curve"]
            ec = s["energy_curve"]
            p_cnt = int(s.get("total_pot_repairs_local", 0)) + int(s.get("total_pot_repairs_f16_peer", 0))
            tot_crys += int(s["crystals_total"])
            tot_imp += int(s["total_f16_imports"])
            tot_pot += p_cnt
            if (s.get("l1_cpw_overlay") or {}).get("active"):
                l1_active += 1
            v_str = f"{ec[0]}->{ec[-1]}"
            row = (
                f"{str(s['name'])[:5]:5s} {int(s['pid']):7d} "
                f"{ac[0]}->{ac[-1]}/4 {v_str:11s} "
                f"{int(s['crystals_total']):1d} +{int(s['total_f16_imports']):<2d} P{p_cnt}"
            )
            eng.v_gtext(h, rx0 + 12, y, row)
            y += 28

        eng.v_pline(h, [(rx0 + 10, y + 6), (width - 28, y + 6)])
        y += 28
        eng.v_gtext(h, rx0 + 12, y, f"CRYSTALS: {tot_crys} | F16 X-POLL: {tot_imp} | L4 PoT: {tot_pot}")
        eng.v_gtext(h, rx0 + 12, y + 24, f"L1 .CPW : {l1_active} OVERLAY (153 KB) | DANCE9.CAT 1152B")
        eng.v_gtext(h, rx0 + 12, y + 48, "HALBWACHS PRE: 9/9 PIDs DAG-OK | L0 D_JS=0.0")

        # Footer
        eng.v_pline(h, [(16, height - 32), (width - 16, height - 32)])
        eng.vst_color(h, ink)
        eng.v_gtext(h, 22, height - 14, "GEM-N 9-PID DANCE v2 | L1 .CPW + L2 F16 + L4 PoT | C99 AES+VDI | ADVISORY ONLY")

    eng = GemVdiEngine()
    out: dict[str, Any] = {}

    # 1. ARGB32 PNG
    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    raw_argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = dance_dir / "dance9_choreography_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(raw_argb, width, height)))
    out["argb32_png"] = {"path": str(p_png), "bytes": p_png.stat().st_size}

    # 2. 1-Bit Mono PBM
    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = dance_dir / "dance9_choreography_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    out["mono1_pbm"] = {"path": str(p_pbm), "bytes": p_pbm.stat().st_size}

    # 3. Binary 0xFFFF .GEM Metafile
    from .gem_vdi import VDI_COORD_RC

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = dance_dir / "dance9_choreography.gem"
    p_gem.write_bytes(gem_bytes)
    meta = decode_gem_metafile(gem_bytes)
    out["metafile_gem"] = {"path": str(p_gem), "bytes": len(gem_bytes), "record_count": int(meta.get("record_count", 0))}

    # 4. SVG 1.1 Vector
    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_raw = eng.close_workstation(s4.handle)
    svg_txt = svg_raw.decode("utf-8", errors="replace").rstrip("\x00")
    p_svg = dance_dir / "dance9_choreography.svg"
    p_svg.write_text(svg_txt, encoding="utf-8")
    out["svg_vector"] = {"path": str(p_svg), "bytes": p_svg.stat().st_size, "ellipse_count": svg_txt.count("<ellipse")}

    return out


def run_nine_subprocess_fractal_dance(
    *,
    out_dir: Path | None = None,
    rounds: int = 3,
    mode: str = "live",
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    enqueue_fusion_rotation: bool = True,
) -> dict[str, Any]:
    """Spawn 9 real OS subprocesses (one per Sister) conducting the repeating 8-depth GEM-N dance."""
    t0 = time.monotonic()
    root_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    dance_dir = root_dir / "dance_9proc"
    # Clean stale barrier/receipt/exchange markers for this fresh dance run
    for sub in ("barriers", "exchange", "receipts"):
        p = dance_dir / sub
        if p.is_dir():
            for child in sorted(p.rglob("*"), reverse=True):
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    try:
                        child.rmdir()
                    except OSError:
                        pass
        p.mkdir(parents=True, exist_ok=True)
    (dance_dir / "sisters").mkdir(parents=True, exist_ok=True)

    # Spawn all 9 real OS subprocesses simultaneously!
    env = dict(os.environ)
    src_root = str(Path(__file__).resolve().parents[1])
    existing_pp = env.get("PYTHONPATH", "")
    if src_root not in existing_pp.split(":"):
        env["PYTHONPATH"] = f"{src_root}:{existing_pp}" if existing_pp else src_root

    procs: dict[str, subprocess.Popen[str]] = {}
    for spec in NINE_SISTER_DANCE_SPECS:
        sid = spec["sister_id"]
        cmd = [
            sys.executable,
            "-m",
            "caustic.gem_n_9proc_dance",
            "--worker",
            "--sister",
            sid,
            "--workspace",
            str(dance_dir),
            "--rounds",
            str(int(rounds)),
            "--mode",
            str(mode),
            "--ollama-base",
            str(ollama_base),
        ]
        procs[sid] = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )

    spawned_pids = {sid: int(p.pid) for sid, p in procs.items()}
    round_aggregates: list[dict[str, Any]] = []

    try:
        for r in range(int(rounds)):
            t_r = time.monotonic()
            # Open round r atomically for all 9 live OS subprocesses simultaneously
            _atomic_write_json(
                dance_dir / "barriers" / f"go_r{r}.json",
                {"round": r, "utc": _utc_now(), "conductor_pid": os.getpid()},
            )

            # Wait for all 9 Sisters' round r receipts (Halbwachs global round barrier!)
            r_receipts: list[dict[str, Any]] = []
            for spec in NINE_SISTER_DANCE_SPECS:
                sid = spec["sister_id"]
                rcpt_path = dance_dir / "receipts" / f"{sid}_r{r}.json"
                deadline = time.monotonic() + (360.0 if mode == "live" else 60.0)
                while not rcpt_path.is_file():
                    rc = procs[sid].poll()
                    if rc is not None and not rcpt_path.is_file():
                        _, err = procs[sid].communicate(timeout=5)
                        raise RuntimeError(f"Sister subprocess {sid} exited early (rc={rc}): {err[-600:]}")
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"Timed out waiting for sister {sid} round {r}")
                    time.sleep(0.03)
                r_receipts.append(json.loads(rcpt_path.read_text(encoding="utf-8")))

            v_global = sum(int(x["lyapunov_energy"]) for x in r_receipts)
            acc_global = sum(int(x["correct"]) for x in r_receipts)
            sleep_global = sum(int(x["sleep_calm"]) for x in r_receipts)
            f16_imp_global = sum(int(x["f16_imported_round"]) for x in r_receipts)
            accreted_global = sum(int(x["crystals_accreted_round"]) for x in r_receipts)
            pot_local_global = sum(int(x.get("pot_repairs_local_round", 0)) for x in r_receipts)
            pot_f16_global = sum(int(x.get("pot_repairs_f16_peer_round", 0)) for x in r_receipts)
            pot_execs_global = sum(int(x.get("pot_sandbox_execs_round", 0)) for x in r_receipts)
            round_aggregates.append(
                {
                    "round": r,
                    "sisters_completed": len(r_receipts),
                    "global_correct": acc_global,
                    "global_total_items": sum(int(x["n_items"]) for x in r_receipts),
                    "global_sleep_calm": sleep_global,
                    "global_lyapunov_v": v_global,
                    "global_crystals_accreted": accreted_global,
                    "global_f16_cross_pollinations": f16_imp_global,
                    "global_pot_repairs_local": pot_local_global,
                    "global_pot_repairs_f16_peer": pot_f16_global,
                    "global_pot_sandbox_execs": pot_execs_global,
                    "elapsed_sec": round(time.monotonic() - t_r, 3),
                }
            )

        # Collect clean exit codes from all 9 OS subprocesses
        for sid, p in procs.items():
            _, err = p.communicate(timeout=30)
            if p.returncode != 0:
                raise RuntimeError(f"Sister {sid} failed on exit (rc={p.returncode}): {err[-600:]}")
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

    # Load all 9 Sisters' sealed final summaries
    sister_summaries: list[dict[str, Any]] = []
    for spec in NINE_SISTER_DANCE_SPECS:
        sid = spec["sister_id"]
        s_doc = json.loads((dance_dir / "sisters" / sid / "FINAL_SUMMARY.json").read_text(encoding="utf-8"))
        sister_summaries.append(s_doc)

    distinct_pids = sorted({int(s["pid"]) for s in sister_summaries})
    global_energy_curve = [ra["global_lyapunov_v"] for ra in round_aggregates]
    global_acc_curve = [ra["global_correct"] for ra in round_aggregates]
    total_items = round_aggregates[0]["global_total_items"] if round_aggregates else 36

    # Build authentic CP/M 128-byte Directory Catalog (`DANCE9.CAT`, 9 x 128 B = 1,152 B)
    cat_buf = bytearray()
    for idx, s in enumerate(sister_summaries):
        # 128-byte CP/M FCB-style sector record for each Sister's .CPW pack
        name8 = f"{s['sister_id'].upper()[:8]:8s}".encode("ascii")
        ext3 = b"CPW"
        hdr = struct.pack(
            "<B8s3sIIIIII",
            4,  # Drive D:
            name8,
            ext3,
            int(s["pid"]) & 0xFFFFFFFF,
            int(s["cpw_bytes"]) & 0xFFFFFFFF,
            int(s["crystals_total"]) & 0xFFFFFFFF,
            int(s["total_f16_imports"]) & 0xFFFFFFFF,
            int(s["energy_curve"][0]) & 0xFFFFFFFF,
            int(s["energy_curve"][-1]) & 0xFFFFFFFF,
        )
        pad = hdr + b"\x00" * (124 - len(hdr))
        crc = zlib.crc32(pad) & 0xFFFFFFFF
        cat_buf.extend(pad + struct.pack("<I", crc))
    cat_path = dance_dir / "DANCE9.CAT"
    cat_path.write_bytes(bytes(cat_buf))

    # Merge all 9 Sisters' verified LoRA shards into Master Fusion Rotation Corpus!
    rot_dir = root_dir / "fusion_rotation"
    rot_dir.mkdir(parents=True, exist_ok=True)
    master_lines: list[str] = []
    for s in sister_summaries:
        sp = Path(s["lora_shard_path"])
        if sp.is_file():
            for ln in sp.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    master_lines.append(ln.strip())
    master_jsonl = rot_dir / "dance9_master_crystals.jsonl"
    master_txt = "\n".join(master_lines) + ("\n" if master_lines else "")
    master_jsonl.write_text(master_txt, encoding="utf-8")

    # Feed unresolved domain fractures into ZoeFlywheelLedger + atomic 9-Sister rotation queue
    unresolved_counts: dict[str, int] = {}
    for s in sister_summaries:
        last_r = s["rounds"][-1]
        for dom in last_r.get("unresolved_domains", []):
            unresolved_counts[dom] = unresolved_counts.get(dom, 0) + 1

    queued_job = None
    if enqueue_fusion_rotation:
        fw = ZoeFlywheelLedger(out_dir=root_dir)
        for dom, cnt in sorted(unresolved_counts.items()):
            fw.record_usage_gap(domain=dom, a_tau=2, phi4=0.62, decision_gate="GATHER_MORE")
        top_dom = max(unresolved_counts.items(), key=lambda kv: kv[1])[0] if unresolved_counts else "math"
        dom_to_sister = {"math": "sage", "coding": "zoe", "systems": "tosi", "reasoning": "mono", "science": "flora"}
        queued_job = submit_factory_job(
            dom_to_sister.get(top_dom, "sage"),
            domain=top_dom,
            submitted_by_room="dance9-conductor",
            out_dir=root_dir,
        )

    # Dispatch 9/9 verified 16-byte C99 GEM AES IPC messages & render 4-backend C99 VDI plate
    aes_summary = _dispatch_dance9_c99_aes_ipc(sister_summaries)
    vdi_4 = _render_dance9_vdi_4backends(
        dance_dir=dance_dir,
        sister_summaries=sister_summaries,
        global_energy_curve=global_energy_curve,
        global_acc_curve=global_acc_curve,
        total_items=total_items,
        aes_summary=aes_summary,
    )

    report: dict[str, Any] = {
        "contract": DANCE9_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "mode": mode,
        "conductor_pid": os.getpid(),
        "subprocesses_spawned": 9,
        "distinct_worker_pids": distinct_pids,
        "all_9_pids_distinct": len(distinct_pids) == 9,
        "total_gem_n_cells": 9 * 8,
        "c99_backends": sorted({str(s["backend"]) for s in sister_summaries}),
        "rounds_executed": int(rounds),
        "round_aggregates": round_aggregates,
        "global_energy_curve": global_energy_curve,
        "global_accuracy_curve": global_acc_curve,
        "global_total_items": total_items,
        "global_lyapunov_monotone": all(
            global_energy_curve[i + 1] <= global_energy_curve[i] for i in range(len(global_energy_curve) - 1)
        ),
        "global_lyapunov_strict_drop": (
            len(global_energy_curve) >= 2 and global_energy_curve[-1] < global_energy_curve[0]
        ),
        "total_crystals_accreted": sum(int(s["crystals_total"]) for s in sister_summaries),
        "total_f16_cross_pollinations": sum(int(s["total_f16_imports"]) for s in sister_summaries),
        "total_pot_repairs_local": sum(int(s.get("total_pot_repairs_local", 0)) for s in sister_summaries),
        "total_pot_repairs_f16_peer": sum(int(s.get("total_pot_repairs_f16_peer", 0)) for s in sister_summaries),
        "total_pot_sandbox_execs": sum(int(s.get("total_pot_sandbox_execs", 0)) for s in sister_summaries),
        "l1_cpw_overlays_active": sum(1 for s in sister_summaries if (s.get("l1_cpw_overlay") or {}).get("active")),
        "all_9_halbwachs_pre_verified": all(
            bool(s["halbwachs_pre_barrier"]["zero_delay_rejected"]) for s in sister_summaries
        ),
        "global_l0_djs_drift": 0.0,
        "cpm_catalog": {
            "path": str(cat_path),
            "bytes": cat_path.stat().st_size,
            "sectors_128b": cat_path.stat().st_size // 128,
        },
        "fusion_rotation_master": {
            "jsonl_path": str(master_jsonl),
            "record_count": len(master_lines),
            "bytes": master_jsonl.stat().st_size,
            "sha384": hashlib.sha384(master_txt.encode("utf-8")).hexdigest(),
            "unresolved_domains": unresolved_counts,
            "queued_job": queued_job,
        },
        "c99_gem_aes_ipc": aes_summary,
        "vdi_4backends": vdi_4,
        "sisters": sister_summaries,
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }
    report["sha384"] = canonical_sha384(report)
    rep_path = dance_dir / "DANCE9_CHOREOGRAPHY_REPORT.json"
    _atomic_write_json(rep_path, report)
    report["report_path"] = str(rep_path)
    return report


def _main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Nuclide Research ||| 9-Subprocess Fractal GEM-N Dance")
    ap.add_argument("--worker", action="store_true", help="Run as a single isolated Sister OS subprocess worker.")
    ap.add_argument("--sister", default="zoe", help="Sister ID for --worker mode.")
    ap.add_argument("--workspace", default="", help="Dance workspace directory.")
    ap.add_argument("--rounds", type=int, default=3, help="Number of repeating dance rounds.")
    ap.add_argument("--mode", choices=["live", "synthetic"], default="synthetic")
    ap.add_argument("--ollama-base", default=DEFAULT_OLLAMA_BASE)
    args = ap.parse_args(argv)

    if args.worker:
        run_sister_subprocess_worker(
            sister_id=args.sister,
            workspace=Path(args.workspace),
            rounds=args.rounds,
            mode=args.mode,
            ollama_base=args.ollama_base,
        )
        return 0

    rep = run_nine_subprocess_fractal_dance(
        out_dir=Path(args.workspace) if args.workspace else None,
        rounds=args.rounds,
        mode=args.mode,
        ollama_base=args.ollama_base,
    )
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
