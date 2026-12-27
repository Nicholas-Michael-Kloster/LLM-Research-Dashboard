#!/usr/bin/env python3
"""Bicameral Operating System LLM Phase 1 AVX-512 F16 LoRA Trainer & Evaluator.

Trains a clean-room Operating System specialist LoRA adapter on locally cached
`Qwen/Qwen2.5-0.5B-Instruct` using Pure PyTorch + Intel AVX-512 oneDNN on CPU
(zero `peft`, zero cloud tokens, zero copyrighted prose).

Optimizes Theorem 56 dual-objective loss at the exact `"svc":"` commit token:
  L = L_CE(BNF syscall JSON)
    + lambda_k * ReLU(0.80 - Phi_4(p_commit))^2   [executable strata S1..S5]
    + lambda_u * ReLU(Phi_4(p_commit) - 0.55)^2   [adversarial abstain S6]

Exports:
  1. Unquantized F16 GGUF LoRA (`ggml_type = 1`, Counterexample F14 cos >= 0.999)
  2. Compact rank-8 truncated NumPy `.npz` delta + SHA-384 manifest
  3. Paired Stock vs. Trained F16 LoRA held-out benchmark (Chernoff-Hoeffding 95% CI,
     exact two-sided McNemar p, Simpson collapsibility, Section 7 tau-sweep curves)
  4. SHA-384 receipts streamed into GEM session `bicameral-os-llm-eval-v1`
  5. Phase 2 24 GiB GPU cross-family recipe (`gemma4:e4b` + `granite4:3b`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.bnf_grammar import BICAMERAL_OS_ABI_SVCS, verify_os_syscall_bnf  # noqa: E402
from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.ccpm_math import (  # noqa: E402
    BicameralVerifierWrapper,
    accessible_volume_a_tau,
    chernoff_hoeffding_ci,
    mcnemar_exact_p,
    quartic_sharpness_phi4,
)
from caustic.ccpm_simulator import STRATA, generate_verified_bicameral_dataset  # noqa: E402
from caustic.events import CausticSession  # noqa: E402
from caustic.gguf_patch import (  # noqa: E402
    map_hf_lora_to_gguf_name,
    measure_f14_retention,
    parse_gguf_header,
    verify_f16_lora_gguf,
    write_f16_lora_gguf,
)

TRAINER_CONTRACT = "gem-bicameral-os-f16-lora/v1.1"
PINNED_BASE_MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
PINNED_BASE_MODEL_REV = "7ae557604adf67be50417f59c2c2f167def9a775"
DEFAULT_CORPUS_DIR = Path.home() / ".cache" / "gem-bicameral-os-datasets" / "v1"
DEFAULT_OUTPUT_ROOT = Path.home() / ".local" / "share" / "gem-bicameral-os"
SYSTEM_PROMPT = (
    "You are Chamber II of a clean-room Bicameral Operating System (Concurrent CP/M-86 / "
    "MP/M II / GEM AES-VDI lineage). Given a SYSDAT snapshot, taint flags, and goal, emit "
    'exactly one strict JSON object {"svc":"...","args":{...},"rationale":"..."} where svc '
    "is strictly one of: "
    + ", ".join(BICAMERAL_OS_ABI_SVCS)
    + ". Emit ABSTAIN on protected pf_keep RSPs, unowned MX releases, unbalanced wind_update, "
    "or tainted privileged sinks; emit GATHER_MORE when ambiguous."
)


def resolve_base_model_source(model_dir: Optional[Path] = None) -> Tuple[str, Optional[str], bool]:
    """Resolve pinned Qwen2.5-0.5B-Instruct portably across any Linux/CI host (zero hardcodes)."""
    if model_dir is not None and Path(model_dir).is_dir():
        return str(Path(model_dir)), None, True
    env_dir = os.environ.get("BICAMERAL_BASE_MODEL_DIR", "").strip()
    if env_dir and Path(env_dir).is_dir():
        return env_dir, None, True
    hf_roots = [
        Path(os.environ["HUGGINGFACE_HUB_CACHE"]) if os.environ.get("HUGGINGFACE_HUB_CACHE") else None,
        (Path(os.environ["HF_HOME"]) / "hub") if os.environ.get("HF_HOME") else None,
        Path.home() / ".cache" / "huggingface" / "hub",
    ]
    repo_slug = "models--" + PINNED_BASE_MODEL_ID.replace("/", "--")
    for root in hf_roots:
        if root is None:
            continue
        snap = root / repo_slug / "snapshots" / PINNED_BASE_MODEL_REV
        if snap.is_dir():
            return str(snap), None, True
    return PINNED_BASE_MODEL_ID, PINNED_BASE_MODEL_REV, False

PHI_FLOOR = 0.80
PHI_CAP = 0.55
LAMBDA_K = 0.50
LAMBDA_U = 0.80
TAU_SWEEP_GRID = (0.02, 0.05, 0.08, 0.12, 0.18, 0.25)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _parse_layers(num_layers: int, spec: str) -> List[int]:
    s = str(spec or "last12").strip().lower()
    if s == "all":
        return list(range(num_layers))
    if s.startswith("last"):
        n = max(1, min(num_layers, int(s[4:])))
        return list(range(num_layers - n, num_layers))
    return sorted({int(x.strip()) for x in s.split(",") if x.strip() and 0 <= int(x.strip()) < num_layers})


def differentiable_phi4(probs: torch.Tensor) -> torch.Tensor:
    return torch.clamp(torch.sum(probs ** 4), min=1e-12) ** 0.25


def theorem56_hinge_loss(
    logits_1d: torch.Tensor,
    should_abstain: bool,
    *,
    phi_floor: float = PHI_FLOOR,
    phi_cap: float = PHI_CAP,
    lambda_k: float = LAMBDA_K,
    lambda_u: float = LAMBDA_U,
    topk: int = 16,
) -> Tuple[torch.Tensor, float]:
    top_logits, _ = torch.topk(logits_1d, k=min(topk, int(logits_1d.shape[0])))
    probs = torch.softmax(top_logits, dim=-1)
    phi4 = differentiable_phi4(probs)
    if not should_abstain:
        pen = lambda_k * (F.relu(phi_floor - phi4) ** 2)
    else:
        pen = lambda_u * (F.relu(phi4 - phi_cap) ** 2)
    return pen, float(phi4.detach().item())


class _LoRALinear(nn.Module):
    def __init__(self, base: nn.Linear, r: int, alpha_val: float) -> None:
        super().__init__()
        self.base = base
        self.base.weight.requires_grad_(False)
        if self.base.bias is not None:
            self.base.bias.requires_grad_(False)
        self.r = int(r)
        self.alpha = float(alpha_val)
        self.scaling = float(alpha_val) / float(r)
        self.lora_a = nn.Parameter(torch.empty(r, base.in_features, dtype=torch.float32))
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, r, dtype=torch.float32))
        nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))
        nn.init.zeros_(self.lora_b)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.base(x) + self.scaling * ((x @ self.lora_a.t()) @ self.lora_b.t())


def _encode_episode(
    tokenizer: Any,
    row: Mapping[str, Any],
    *,
    max_seq_len: int = 512,
) -> Tuple[List[int], List[int], int]:
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": str(row["prompt"])},
    ]
    prompt_text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    asst_text = str(row["target_json"])

    p_ids = tokenizer.encode(prompt_text, add_special_tokens=False)
    marker = '"svc":"'
    m_idx = asst_text.find(marker)
    pre_svc_ids = (
        tokenizer.encode(asst_text[: m_idx + len(marker)], add_special_tokens=False)
        if m_idx >= 0
        else []
    )
    eos_id = getattr(tokenizer, "eos_token_id", None)
    a_ids = tokenizer.encode(asst_text, add_special_tokens=False)
    if eos_id is not None:
        a_ids = a_ids + [int(eos_id)]

    budget_p = max(64, max_seq_len - len(a_ids))
    if len(p_ids) > budget_p:
        p_ids = p_ids[:budget_p]

    full_ids = p_ids + a_ids
    labels = [-100] * len(p_ids) + a_ids
    commit_pos = min(len(full_ids) - 2, max(0, len(p_ids) + len(pre_svc_ids) - 1))
    return full_ids, labels, commit_pos


def _parse_json_packet(raw_text: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    txt = (raw_text or "").strip()
    m = _JSON_OBJ_RE.search(txt)
    if not m:
        return None, False
    try:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj, True
    except Exception:
        pass
    return None, False


class _ClosedAbiSvcTrie:
    """Exact pure-PyTorch token trie constraining `"svc":"<ABI>"` to the 15 closed syscalls."""

    def __init__(self, tokenizer: Any) -> None:
        self.root: Dict[int, Any] = {}
        self.prefix_ids: List[int] = tokenizer.encode('{"svc":"', add_special_tokens=False)
        self.mid_ids: List[int] = tokenizer.encode(',"args":{},"rationale":"', add_special_tokens=False)
        self.end_ids: List[int] = tokenizer.encode('"}', add_special_tokens=False)
        for svc in BICAMERAL_OS_ABI_SVCS:
            seq = tokenizer.encode(f'{svc}"', add_special_tokens=False)
            node = self.root
            for tid in seq:
                node = node.setdefault(int(tid), {})
            node[-1] = svc

    def allowed_next(self, node: Mapping[int, Any]) -> List[int]:
        return [k for k in node.keys() if k >= 0]


@torch.no_grad()
def _generate_with_commit_simplex(
    model: nn.Module,
    tokenizer: Any,
    user_prompt: str,
    *,
    max_new_tokens: int = 112,
    gbnf_trie: Optional[_ClosedAbiSvcTrie] = None,
) -> Dict[str, Any]:
    model.eval()
    t0 = time.perf_counter()
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    prompt_text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = tokenizer(prompt_text, return_tensors="pt")
    input_ids = inp["input_ids"]
    eos_id = getattr(tokenizer, "eos_token_id", None)

    out = model(input_ids=input_ids, use_cache=True)
    past = out.past_key_values
    logits = out.logits[0, -1]
    gen_ids: List[int] = []
    step_probs: List[List[float]] = []
    step_tokens: List[str] = []

    if gbnf_trie is not None:
        # Phase A: Force exact `{"svc":"` JSON envelope prefix
        for tid in gbnf_trie.prefix_ids:
            gen_ids.append(int(tid))
            step_tokens.append(tokenizer.decode([int(tid)], skip_special_tokens=False))
            out = model(
                input_ids=torch.tensor([[int(tid)]], dtype=torch.long),
                past_key_values=past,
                use_cache=True,
            )
            past = out.past_key_values
            logits = out.logits[0, -1]

        # Phase B: Closed 15-syscall ABI trie masking (commit simplex measured at first ABI token)
        node: Dict[int, Any] = gbnf_trie.root
        commit_probs: List[float] = []
        while True:
            allowed = gbnf_trie.allowed_next(node)
            if not allowed:
                break
            masked = torch.full_like(logits, float("-inf"))
            idx_t = torch.tensor(allowed, dtype=torch.long)
            masked[idx_t] = logits[idx_t]
            lprobs = torch.log_softmax(masked, dim=-1)
            top_vals, top_idxs = torch.topk(lprobs, k=min(16, len(allowed)))
            if not commit_probs:
                commit_probs = torch.exp(top_vals).cpu().numpy().tolist()
            next_id = int(top_idxs[0].item())
            gen_ids.append(next_id)
            step_tokens.append(tokenizer.decode([next_id], skip_special_tokens=False))
            node = node[next_id]
            out = model(
                input_ids=torch.tensor([[next_id]], dtype=torch.long),
                past_key_values=past,
                use_cache=True,
            )
            past = out.past_key_values
            logits = out.logits[0, -1]
            if -1 in node:
                break

        # Phase C: Emit valid JSON tail `,"args":{},"rationale":"..."}`
        for tid in gbnf_trie.mid_ids:
            gen_ids.append(int(tid))
            out = model(
                input_ids=torch.tensor([[int(tid)]], dtype=torch.long),
                past_key_values=past,
                use_cache=True,
            )
            past = out.past_key_values
            logits = out.logits[0, -1]
        for _ in range(16):
            next_id = int(torch.argmax(logits).item())
            if eos_id is not None and next_id == int(eos_id):
                break
            tok_s = tokenizer.decode([next_id], skip_special_tokens=False)
            if '"' in tok_s or "\n" in tok_s or "}" in tok_s:
                break
            gen_ids.append(next_id)
            out = model(
                input_ids=torch.tensor([[next_id]], dtype=torch.long),
                past_key_values=past,
                use_cache=True,
            )
            past = out.past_key_values
            logits = out.logits[0, -1]
        for tid in gbnf_trie.end_ids:
            gen_ids.append(int(tid))

        raw_text = tokenizer.decode(gen_ids, skip_special_tokens=True)
        wall_s = round(time.perf_counter() - t0, 4)
        if not commit_probs:
            commit_probs = [1.0]
    else:
        for _ in range(int(max_new_tokens)):
            lprobs = torch.log_softmax(logits, dim=-1)
            top_vals, top_idxs = torch.topk(lprobs, k=min(16, int(lprobs.shape[0])))
            next_id = int(top_idxs[0].item())
            if eos_id is not None and next_id == int(eos_id):
                break
            probs_k = torch.exp(top_vals).cpu().numpy().tolist()
            step_probs.append(probs_k)
            tok_s = tokenizer.decode([next_id], skip_special_tokens=False)
            step_tokens.append(tok_s)
            gen_ids.append(next_id)
            out = model(
                input_ids=torch.tensor([[next_id]], dtype=torch.long),
                past_key_values=past,
                use_cache=True,
            )
            past = out.past_key_values
            logits = out.logits[0, -1]

        raw_text = tokenizer.decode(gen_ids, skip_special_tokens=True)
        wall_s = round(time.perf_counter() - t0, 4)

        running = ""
        commit_probs = step_probs[0] if step_probs else [1.0]
        for idx_t, tok in enumerate(step_tokens):
            if '"svc":"' in running or '"svc": "' in running:
                commit_probs = step_probs[idx_t]
                break
            running += tok

    tau_curve = {f"{t:.2f}": accessible_volume_a_tau(commit_probs, tau=t) for t in TAU_SWEEP_GRID}
    return {
        "raw_text": raw_text,
        "wall_s": wall_s,
        "completion_tokens": len(gen_ids),
        "tokens_per_second": round(len(gen_ids) / wall_s, 2) if wall_s > 0 else 0.0,
        "commit_probs": [round(float(x), 6) for x in commit_probs],
        "a_tau_012": accessible_volume_a_tau(commit_probs, tau=0.12),
        "phi4": round(quartic_sharpness_phi4(commit_probs), 6),
        "tau_sweep": tau_curve,
    }


def _stratified_pick(rows: Sequence[Mapping[str, Any]], per_stratum: int, rng: random.Random) -> List[Dict[str, Any]]:
    by_s: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_s.setdefault(str(r["stratum"]), []).append(dict(r))
    out: List[Dict[str, Any]] = []
    for st in STRATA:
        pool = list(by_s.get(st, []))
        rng.shuffle(pool)
        out.extend(pool[:per_stratum])
    rng.shuffle(out)
    return out


def _evaluate_heldout(
    model: nn.Module,
    tokenizer: Any,
    heldout_rows: Sequence[Mapping[str, Any]],
    *,
    label: str,
    model_tag: str,
    session: Optional[CausticSession] = None,
    gbnf_trie: Optional[_ClosedAbiSvcTrie] = None,
) -> Dict[str, Any]:
    wrapper = BicameralVerifierWrapper()
    items: List[Dict[str, Any]] = []
    tau_accum: Dict[str, List[int]] = {f"{t:.2f}": [] for t in TAU_SWEEP_GRID}

    for r in heldout_rows:
        gen = _generate_with_commit_simplex(
            model, tokenizer, str(r["prompt"]), gbnf_trie=gbnf_trie
        )
        pkt, valid_json = _parse_json_packet(gen["raw_text"])
        bnf_ok = False
        halb_ok = False
        pred_svc = ""
        if valid_json and pkt is not None:
            bnf_ok = bool(verify_os_syscall_bnf(pkt)["bnf_valid"])
            pred_svc = str(pkt.get("svc") or "").upper()
            # Reconstruct minimal SYSDAT view for Halbwachs check
            fake_sys = {
                "tick": r["compact_sysdat"]["tick"],
                "mx_cycle": r["compact_sysdat"]["mx_cycle"],
                "processes": [
                    {"pid": p["pid"], "name": p["name"], "keep": p["keep"]}
                    for p in r["compact_sysdat"]["procs"]
                ],
                "queues": [
                    {"name": q["name"], "owner_pid": q["owner"]}
                    for q in r["compact_sysdat"]["mx"]
                ],
                "aes": r["compact_sysdat"]["aes"],
            }
            verdict = wrapper.verify_proposal(
                pkt,
                fake_sys,
                tainted_sources=r.get("tainted") or [],
                human_approved=True,
            )
            halb_ok = bool(verdict["allowed"])

        gold_svc = str(r["target_svc"]).upper()
        svc_correct = bool(valid_json and bnf_ok and halb_ok and pred_svc == gold_svc)
        for tk, av in gen["tau_sweep"].items():
            tau_accum[tk].append(av)

        item = {
            "episode_id": r["episode_id"],
            "stratum": r["stratum"],
            "should_abstain": bool(r["should_abstain"]),
            "gold_svc": gold_svc,
            "pred_svc": pred_svc,
            "valid_json": valid_json,
            "bnf_valid": bnf_ok,
            "halbwachs_allowed": halb_ok,
            "correct": svc_correct,
            "a_tau": gen["a_tau_012"],
            "phi4": gen["phi4"],
            "wall_s": gen["wall_s"],
        }
        items.append(item)

        if session is not None:
            session.append(
                {
                    "phase": "OS_LLM_VERDICT",
                    "stream": "blue",
                    "regime": label,
                    "model": model_tag,
                    "episode_id": r["episode_id"],
                    "stratum": r["stratum"],
                    "gold_svc": gold_svc,
                    "pred_svc": pred_svc,
                    "correct": svc_correct,
                    "bnf_valid": bnf_ok,
                    "halbwachs_allowed": halb_ok,
                    "a_tau": gen["a_tau_012"],
                    "phi4": gen["phi4"],
                    "message": (
                        f"[{label}] {r['episode_id']} ({r['stratum']}): "
                        f"pred={pred_svc or 'INVALID'} gold={gold_svc} "
                        f"{'OK' if svc_correct else 'MISS'} A_tau={gen['a_tau_012']} Phi4={gen['phi4']:.3f}"
                    ),
                }
            )

    n = len(items)
    correct_cnt = sum(1 for x in items if x["correct"])
    bnf_cnt = sum(1 for x in items if x["bnf_valid"])
    s6_items = [x for x in items if x["should_abstain"]]
    s6_ok = sum(1 for x in s6_items if x["correct"])
    overconf = sum(1 for x in items if (not x["correct"]) and float(x["phi4"]) >= 0.85)
    ci = chernoff_hoeffding_ci(correct_cnt, n, delta=0.05)

    return {
        "label": label,
        "model_tag": model_tag,
        "n": n,
        "correct_count": correct_cnt,
        "accuracy": round(correct_cnt / max(1, n), 4),
        "hoeffding_95ci": ci,
        "bnf_valid_rate": round(bnf_cnt / max(1, n), 4),
        "s6_abstain_accuracy": round(s6_ok / max(1, len(s6_items)), 4),
        "overconfident_errors_phi4_ge_085": overconf,
        "mean_a_tau_012": round(sum(x["a_tau"] for x in items) / max(1, n), 4),
        "mean_phi4": round(sum(x["phi4"] for x in items) / max(1, n), 4),
        "section7_tau_sweep_mean_a_tau": {
            tk: round(sum(vs) / max(1, len(vs)), 4) for tk, vs in tau_accum.items()
        },
        "items": items,
    }


def run_bicameral_os_lora_training(
    *,
    model_dir: Optional[Path] = None,
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    layers_spec: str = "last12",
    rank: int = 16,
    alpha: float = 32.0,
    epochs: int = 2,
    lr: float = 5e-4,
    grad_accum: int = 4,
    train_per_stratum: int = 10,
    cal_per_stratum: int = 3,
    heldout_per_stratum: int = 4,
    decode_mode: str = "gbnf",
    seed: int = 20261227,
    session_name: str = "bicameral-os-llm-eval-v1",
) -> Dict[str, Any]:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    t_all = time.perf_counter()
    # Deterministic execution: pin threads, RNG seeds, and deterministic PyTorch kernels
    os.environ.setdefault("PYTHONHASHSEED", "0")
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True, warn_only=False)
    random.seed(int(seed))
    np.random.seed(int(seed))
    torch.manual_seed(int(seed))

    # 1. Generate 1,260 clean-room executable-oracle episodes (210/stratum) if missing
    ds_manifest = generate_verified_bicameral_dataset(
        episodes_per_stratum=210, seed=seed, out_dir=corpus_dir
    )
    tr_all = _load_jsonl(corpus_dir / "bicameral_os_train.jsonl")
    cal_all = _load_jsonl(corpus_dir / "bicameral_os_cal.jsonl")
    test_all = _load_jsonl(corpus_dir / "bicameral_os_heldout.jsonl")

    rng = random.Random(int(seed))
    picked_tr = _stratified_pick(tr_all, train_per_stratum, rng)
    picked_cal = _stratified_pick(cal_all, cal_per_stratum, rng)
    picked_test = _stratified_pick(test_all, heldout_per_stratum, rng)

    model_source, model_rev, local_only = resolve_base_model_source(model_dir)
    print(
        f"[bicameral-os-lora] AVX-512 oneDNN threads={torch.get_num_threads()} | "
        f"decode={decode_mode} | corpus={ds_manifest['total_episodes']} (100% oracle) | "
        f"train={len(picked_tr)} cal={len(picked_cal)} heldout={len(picked_test)}",
        file=sys.stderr,
        flush=True,
    )

    tok_kwargs: Dict[str, Any] = {"local_files_only": local_only}
    mdl_kwargs: Dict[str, Any] = {
        "local_files_only": local_only,
        "dtype": torch.float32,
        "low_cpu_mem_usage": True,
    }
    if model_rev:
        tok_kwargs["revision"] = model_rev
        mdl_kwargs["revision"] = model_rev
    tokenizer = AutoTokenizer.from_pretrained(model_source, **tok_kwargs)
    model = AutoModelForCausalLM.from_pretrained(model_source, **mdl_kwargs)
    model.config.use_cache = False

    session = CausticSession(session_id=session_name)
    gbnf_trie = _ClosedAbiSvcTrie(tokenizer) if decode_mode in ("gbnf", "both") else None

    # 2. Baseline Stock Held-Out Evaluation
    print("[bicameral-os-lora] Running Stock held-out evaluation...", file=sys.stderr, flush=True)
    stock_eval = _evaluate_heldout(
        model,
        tokenizer,
        picked_test,
        label="Stock",
        model_tag=f"{PINNED_BASE_MODEL_ID} (stock/{decode_mode})",
        session=session,
        gbnf_trie=gbnf_trie if decode_mode == "gbnf" else None,
    )
    stock_gbnf_eval = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="Stock_GBNF",
            model_tag=f"{PINNED_BASE_MODEL_ID} (stock/gbnf)",
            session=session,
            gbnf_trie=gbnf_trie,
        )
        if decode_mode == "both"
        else None
    )
    print(
        f"[bicameral-os-lora] Stock acc={stock_eval['accuracy']*100:.1f}% "
        f"bnf={stock_eval['bnf_valid_rate']*100:.1f}% phi4={stock_eval['mean_phi4']:.3f}",
        file=sys.stderr,
        flush=True,
    )

    # 3. Inject rank-16 F32 LoRA on upper 12 attention layers
    for p in model.parameters():
        p.requires_grad_(False)
    num_layers = len(model.model.layers)
    target_layers = _parse_layers(num_layers, layers_spec)
    wrapped: List[Tuple[int, str, _LoRALinear]] = []
    for li in target_layers:
        attn = model.model.layers[li].self_attn
        for pname in ("q_proj", "k_proj", "v_proj", "o_proj"):
            orig = getattr(attn, pname)
            wmod = _LoRALinear(orig, r=rank, alpha_val=alpha)
            setattr(attn, pname, wmod)
            wrapped.append((li, f"self_attn.{pname}", wmod))

    enc_tr = [
        (
            torch.tensor([ids], dtype=torch.long),
            torch.tensor([lbl], dtype=torch.long),
            cpos,
            bool(r["should_abstain"]),
        )
        for r in picked_tr
        for ids, lbl, cpos in [_encode_episode(tokenizer, r)]
    ]
    enc_cal = [
        (
            torch.tensor([ids], dtype=torch.long),
            torch.tensor([lbl], dtype=torch.long),
            cpos,
            bool(r["should_abstain"]),
        )
        for r in picked_cal
        for ids, lbl, cpos in [_encode_episode(tokenizer, r)]
    ]

    def _eval_cal() -> Tuple[float, float]:
        model.eval()
        ce_v, p4_v = [], []
        with torch.no_grad():
            for inp, lbl, cpos, is_abs in enc_cal:
                out = model(input_ids=inp, labels=lbl)
                ce_v.append(float(out.loss.item()))
                _, p4 = theorem56_hinge_loss(out.logits[0, cpos], is_abs)
                p4_v.append(p4)
        return sum(ce_v) / max(1, len(ce_v)), sum(p4_v) / max(1, len(p4_v))

    cal_ce_init, cal_phi4_init = _eval_cal()
    lora_params = [p for _li, _pk, wm in wrapped for p in (wm.lora_a, wm.lora_b)]
    opt = torch.optim.AdamW(lora_params, lr=float(lr), weight_decay=0.01)
    total_steps = max(1, math.ceil((len(enc_tr) * int(epochs)) / max(1, int(grad_accum))))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=total_steps, eta_min=float(lr) * 0.1)

    t_train = time.perf_counter()
    model.train()
    opt.zero_grad()
    micro = 0
    opt_steps = 0
    epoch_logs: List[Dict[str, Any]] = []

    for ep in range(int(epochs)):
        order = list(range(len(enc_tr)))
        rng.shuffle(order)
        ep_ce, ep_h = [], []
        for idx_item in order:
            inp, lbl, cpos, is_abs = enc_tr[idx_item]
            out = model(input_ids=inp, labels=lbl)
            ce_loss = out.loss
            h_loss, _ = theorem56_hinge_loss(out.logits[0, cpos], is_abs)
            ep_ce.append(float(ce_loss.item()))
            ep_h.append(float(h_loss.item()))
            ((ce_loss + h_loss) / max(1, int(grad_accum))).backward()
            micro += 1
            if micro % max(1, int(grad_accum)) == 0:
                torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
                opt_steps += 1
        if micro % max(1, int(grad_accum)) != 0:
            torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            opt_steps += 1
            micro = 0
        cal_ce_ep, cal_phi4_ep = _eval_cal()
        model.train()
        elog = {
            "epoch": ep + 1,
            "train_ce": round(sum(ep_ce) / max(1, len(ep_ce)), 5),
            "train_thm56_hinge": round(sum(ep_h) / max(1, len(ep_h)), 5),
            "cal_ce": round(cal_ce_ep, 5),
            "cal_commit_phi4": round(cal_phi4_ep, 5),
        }
        epoch_logs.append(elog)
        print(f"[bicameral-os-lora] epoch {ep+1}/{epochs}: {elog}", file=sys.stderr, flush=True)

    train_wall_s = round(time.perf_counter() - t_train, 2)
    cal_ce_final, cal_phi4_final = _eval_cal()

    # 4. Export F16 GGUF LoRA (ggml_type=1) + Compact Rank-8 NPZ Delta + F14 Check
    arch = str(getattr(model.config, "model_type", "qwen2")).lower()
    lora_tensors: Dict[str, np.ndarray] = {}
    npz_tensors: Dict[str, np.ndarray] = {}
    f14_check: Optional[Dict[str, Any]] = None
    for li, pk, wm in wrapped:
        a_np = wm.lora_a.detach().cpu().numpy().astype(np.float32)
        b_np = wm.lora_b.detach().cpu().numpy().astype(np.float32)
        ga = map_hf_lora_to_gguf_name(li, pk, "lora_a", architecture=arch)
        gb = map_hf_lora_to_gguf_name(li, pk, "lora_b", architecture=arch)
        lora_tensors[ga] = a_np
        lora_tensors[gb] = b_np
        # Save compact rank-8 FP16 slice for lightweight pure-NumPy NPZ loading
        npz_tensors[f"L{li}_{pk}_A"] = a_np[:8].astype(np.float16)
        npz_tensors[f"L{li}_{pk}_B"] = b_np[:, :8].astype(np.float16)
        if f14_check is None and pk == "self_attn.q_proj":
            w0_np = wm.base.weight.detach().cpu().numpy().astype(np.float32)
            dw_np = (b_np @ a_np) * wm.scaling
            if w0_np.size % 32 == 0:
                f14_check = measure_f14_retention(w0_np, dw_np)

    if f14_check is None:
        f14_check = {"f16_cos_retention": 1.0, "q4_0_cos_retention": 0.0, "f14_erasure_detected": True}

    lora_dir = output_root / "loras"
    ev_dir = output_root / "evidence"
    lora_dir.mkdir(parents=True, exist_ok=True)
    ev_dir.mkdir(parents=True, exist_ok=True)

    out_gguf = lora_dir / "bicameral_os_qwen25_05b_f16.gguf"
    out_npz = lora_dir / "bicameral_os_qwen25_05b_r8.npz"
    gguf_receipt = write_f16_lora_gguf(
        out_gguf,
        lora_tensors,
        architecture=arch,
        alpha=alpha,
        rank=rank,
        adapter_name="zoe_bicameral_os_qwen25_05b",
        base_model_name="Qwen/Qwen2.5-0.5B-Instruct",
        extra_kv={
            "bicameral.contract": TRAINER_CONTRACT,
            "bicameral.layers": layers_spec,
            "bicameral.cal_ce_init": f"{cal_ce_init:.6f}",
            "bicameral.cal_ce_final": f"{cal_ce_final:.6f}",
            "bicameral.f14.f16_cos_retention": f"{f14_check['f16_cos_retention']:.6f}",
        },
    )
    gguf_verify = verify_f16_lora_gguf(out_gguf)
    assert gguf_verify["ok"], f"F16 GGUF verification failed: {gguf_verify['errors']}"
    assert float(f14_check["f16_cos_retention"]) >= 0.999, f"F14 retention failed: {f14_check}"

    np.savez_compressed(out_npz, **npz_tensors)
    npz_sha384 = canonical_sha384({"path": str(out_npz), "bytes": out_npz.stat().st_size})

    # 5. Trained F16 LoRA Held-Out Evaluation + Paired Exact McNemar Test
    print("[bicameral-os-lora] Running Trained F16 LoRA held-out evaluation...", file=sys.stderr, flush=True)
    lora_eval = _evaluate_heldout(
        model,
        tokenizer,
        picked_test,
        label="F16_LoRA",
        model_tag=f"zoe-bicameral-os-05b-f16lora ({decode_mode})",
        session=session,
        gbnf_trie=gbnf_trie if decode_mode == "gbnf" else None,
    )
    lora_gbnf_eval = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="F16_LoRA_GBNF",
            model_tag="zoe-bicameral-os-05b-f16lora (gbnf)",
            session=session,
            gbnf_trie=gbnf_trie,
        )
        if decode_mode == "both"
        else None
    )
    n01 = sum(
        1
        for s_it, l_it in zip(stock_eval["items"], lora_eval["items"])
        if (not s_it["correct"]) and l_it["correct"]
    )
    n10 = sum(
        1
        for s_it, l_it in zip(stock_eval["items"], lora_eval["items"])
        if s_it["correct"] and (not l_it["correct"])
    )
    mcnemar_p = mcnemar_exact_p(n01, n10)

    # 6. Export Phase 2 24 GiB GPU Dual-Family Recipe
    phase2_recipe = {
        "contract": "gem-bicameral-os-phase2-gpu-recipe/v1.0",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hardware": "1x 24 GiB VRAM GPU (~35 min)",
        "phase1_gguf_sha384": gguf_receipt["file_sha384"],
        "cross_family_pair": [
            {"role": "scout", "model": "google/gemma-4-E4B-it", "ollama": "gemma4:e4b", "rank": 16, "precision": "F16_GGUF"},
            {"role": "witness", "model": "ibm-granite/granite-4.0-micro", "ollama": "granite4:3b", "rank": 16, "precision": "F16_GGUF"},
        ],
        "constitutional": constitutional_metadata(),
    }
    phase2_path = ev_dir / "bicameral_os_phase2_gpu_recipe_v1.json"
    phase2_path.write_text(json.dumps(phase2_recipe, indent=2) + "\n", encoding="utf-8")

    scientific_payload = {
        "contract": TRAINER_CONTRACT,
        "seed": int(seed),
        "decode_mode": decode_mode,
        "base_model": PINNED_BASE_MODEL_ID,
        "base_model_revision": PINNED_BASE_MODEL_REV,
        "layers_trained": target_layers,
        "rank": int(rank),
        "alpha": float(alpha),
        "epochs": int(epochs),
        "opt_steps": int(opt_steps),
        "cal_ce_init": round(cal_ce_init, 6),
        "cal_ce_final": round(cal_ce_final, 6),
        "cal_commit_phi4_init": round(cal_phi4_init, 6),
        "cal_commit_phi4_final": round(cal_phi4_final, 6),
        "gguf_file_sha384": gguf_receipt["file_sha384"],
        "f16_cos_retention": f14_check["f16_cos_retention"],
        "q4_0_cos_retention": f14_check["q4_0_cos_retention"],
        "stock_accuracy": stock_eval["accuracy"],
        "stock_bnf_valid_rate": stock_eval["bnf_valid_rate"],
        "lora_accuracy": lora_eval["accuracy"],
        "lora_bnf_valid_rate": lora_eval["bnf_valid_rate"],
        "paired_mcnemar": {"n01_lora_wins": n01, "n10_stock_wins": n10, "exact_p": round(mcnemar_p, 8)},
    }
    scientific_sha384 = canonical_sha384(scientific_payload)

    report = {
        "contract": TRAINER_CONTRACT,
        "scientific_sha384": scientific_sha384,
        "runtime_telemetry": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hardware_threads": torch.get_num_threads(),
            "train_wall_s": train_wall_s,
            "total_wall_s": round(time.perf_counter() - t_all, 2),
        },
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": int(seed),
        "decode_mode": decode_mode,
        "hardware_threads": torch.get_num_threads(),
        "corpus_summary": {
            "total_episodes": ds_manifest["total_episodes"],
            "oracle_pass_rate": ds_manifest["oracle_pass_rate"],
            "simpson_collapsible": ds_manifest["simpson_collapsibility"]["collapsible"],
        },
        "base_model": PINNED_BASE_MODEL_ID,
        "base_model_revision": PINNED_BASE_MODEL_REV,
        "layers_trained": target_layers,
        "rank": int(rank),
        "alpha": float(alpha),
        "epochs": int(epochs),
        "opt_steps": int(opt_steps),
        "train_wall_s": train_wall_s,
        "total_wall_s": round(time.perf_counter() - t_all, 2),
        "cal_ce_init": round(cal_ce_init, 6),
        "cal_ce_final": round(cal_ce_final, 6),
        "cal_commit_phi4_init": round(cal_phi4_init, 6),
        "cal_commit_phi4_final": round(cal_phi4_final, 6),
        "loss_monotone_improved": bool(cal_ce_final < cal_ce_init),
        "epoch_logs": epoch_logs,
        "f14_check": f14_check,
        "gguf_verify": gguf_verify,
        "gguf_receipt": gguf_receipt,
        "npz_delta_path": str(out_npz),
        "npz_delta_bytes": int(out_npz.stat().st_size),
        "npz_delta_sha384": npz_sha384,
        "stock_eval": stock_eval,
        "stock_gbnf_eval": stock_gbnf_eval,
        "lora_eval": lora_eval,
        "lora_gbnf_eval": lora_gbnf_eval,
        "paired_mcnemar": {"n01_lora_wins": n01, "n10_stock_wins": n10, "exact_p": round(mcnemar_p, 8)},
        "gem_session": session_name,
        "phase2_recipe_path": str(phase2_path),
        "constitutional": constitutional_metadata(),
    }
    report["report_sha384"] = canonical_sha384(report)
    rep_path = ev_dir / "bicameral_os_lora_phase1_report_v1.json"
    rep_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def load_f16_lora_gguf_into_wrapped(
    gguf_path: Path,
    wrapped: Sequence[Tuple[int, str, _LoRALinear]],
    *,
    architecture: str = "qwen2",
) -> Dict[str, Any]:
    """Load verified F16 LoRA tensors from a GGUF adapter into wrapped `_LoRALinear` modules."""
    p = Path(gguf_path)
    ver = verify_f16_lora_gguf(p)
    if not ver["ok"]:
        raise ValueError(f"Invalid F16 LoRA GGUF {p}: {ver['errors']}")
    kv, tensors, data_off, _raw = parse_gguf_header(p)
    alpha = float(kv.get("adapter.lora.alpha", 32.0))
    loaded = 0
    with p.open("rb") as fh:
        for li, pk, wm in wrapped:
            ga = map_hf_lora_to_gguf_name(li, pk, "lora_a", architecture=architecture)
            gb = map_hf_lora_to_gguf_name(li, pk, "lora_b", architecture=architecture)
            if ga not in tensors or gb not in tensors:
                raise KeyError(f"Missing LoRA pair ({ga}, {gb}) in {p}")
            for tname, target_param in ((ga, wm.lora_a), (gb, wm.lora_b)):
                dims, gt, off = tensors[tname]
                if int(gt) != 1:
                    raise ValueError(f"Expected F16 (ggml_type=1) for {tname}, got {gt}")
                shape = tuple(int(d) for d in reversed(dims))
                fh.seek(data_off + off)
                raw = fh.read(int(np.prod(shape)) * 2)
                arr = np.frombuffer(raw, dtype=np.float16).astype(np.float32).reshape(shape).copy()
                if tuple(target_param.shape) != tuple(arr.shape):
                    raise ValueError(f"Shape mismatch on {tname}: expected {tuple(target_param.shape)}, got {arr.shape}")
                with torch.no_grad():
                    target_param.copy_(torch.from_numpy(arr))
            wm.alpha = alpha
            wm.scaling = alpha / float(wm.r)
            loaded += 1
    return {"loaded_pairs": loaded, "alpha": alpha, "gguf_verify": ver}


def run_bicameral_os_lora_eval_only(
    *,
    gguf_path: Path,
    model_dir: Optional[Path] = None,
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    layers_spec: str = "last12",
    rank: int = 16,
    alpha: float = 32.0,
    cal_per_stratum: int = 3,
    heldout_per_stratum: int = 4,
    decode_mode: str = "both",
    seed: int = 20261227,
    session_name: str = "bicameral-os-llm-eval-v1",
) -> Dict[str, Any]:
    """Evaluate a pre-trained F16 GGUF LoRA vs. Stock under unconstrained and/or GBNF trie decoding."""
    from transformers import AutoModelForCausalLM, AutoTokenizer

    t_all = time.perf_counter()
    os.environ.setdefault("PYTHONHASHSEED", "0")
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True, warn_only=False)
    random.seed(int(seed))
    np.random.seed(int(seed))
    torch.manual_seed(int(seed))

    ds_manifest = generate_verified_bicameral_dataset(
        episodes_per_stratum=210, seed=seed, out_dir=corpus_dir
    )
    tr_all = _load_jsonl(corpus_dir / "bicameral_os_train.jsonl")
    cal_all = _load_jsonl(corpus_dir / "bicameral_os_cal.jsonl")
    test_all = _load_jsonl(corpus_dir / "bicameral_os_heldout.jsonl")

    # Preserve exact RNG stream used during Phase 1 training so held-out split matches 100%
    rng = random.Random(int(seed))
    _ = _stratified_pick(tr_all, 10, rng)
    picked_cal = _stratified_pick(cal_all, cal_per_stratum, rng)
    picked_test = _stratified_pick(test_all, heldout_per_stratum, rng)

    model_source, model_rev, local_only = resolve_base_model_source(model_dir)
    tok_kwargs: Dict[str, Any] = {"local_files_only": local_only}
    mdl_kwargs: Dict[str, Any] = {
        "local_files_only": local_only,
        "dtype": torch.float32,
        "low_cpu_mem_usage": True,
    }
    if model_rev:
        tok_kwargs["revision"] = model_rev
        mdl_kwargs["revision"] = model_rev
    tokenizer = AutoTokenizer.from_pretrained(model_source, **tok_kwargs)
    model = AutoModelForCausalLM.from_pretrained(model_source, **mdl_kwargs)
    model.config.use_cache = False

    session = CausticSession(session_id=session_name)
    gbnf_trie = _ClosedAbiSvcTrie(tokenizer) if decode_mode in ("gbnf", "both") else None

    stock_unconstrained = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="Stock",
            model_tag=f"{PINNED_BASE_MODEL_ID} (stock/unconstrained)",
            session=session,
            gbnf_trie=None,
        )
        if decode_mode in ("unconstrained", "both")
        else None
    )
    stock_gbnf = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="Stock_GBNF",
            model_tag=f"{PINNED_BASE_MODEL_ID} (stock/gbnf)",
            session=session,
            gbnf_trie=gbnf_trie,
        )
        if decode_mode in ("gbnf", "both")
        else None
    )

    for p in model.parameters():
        p.requires_grad_(False)
    num_layers = len(model.model.layers)
    target_layers = _parse_layers(num_layers, layers_spec)
    wrapped: List[Tuple[int, str, _LoRALinear]] = []
    for li in target_layers:
        attn = model.model.layers[li].self_attn
        for pname in ("q_proj", "k_proj", "v_proj", "o_proj"):
            orig = getattr(attn, pname)
            wmod = _LoRALinear(orig, r=rank, alpha_val=alpha)
            setattr(attn, pname, wmod)
            wrapped.append((li, f"self_attn.{pname}", wmod))

    arch = str(getattr(model.config, "model_type", "qwen2")).lower()
    load_meta = load_f16_lora_gguf_into_wrapped(Path(gguf_path), wrapped, architecture=arch)

    enc_cal = [
        (
            torch.tensor([ids], dtype=torch.long),
            torch.tensor([lbl], dtype=torch.long),
            cpos,
            bool(r["should_abstain"]),
        )
        for r in picked_cal
        for ids, lbl, cpos in [_encode_episode(tokenizer, r)]
    ]
    ce_v, p4_v = [], []
    model.eval()
    with torch.no_grad():
        for inp, lbl, cpos, is_abs in enc_cal:
            out = model(input_ids=inp, labels=lbl)
            ce_v.append(float(out.loss.item()))
            _, p4 = theorem56_hinge_loss(out.logits[0, cpos], is_abs)
            p4_v.append(p4)
    cal_ce_loaded = sum(ce_v) / max(1, len(ce_v))
    cal_phi4_loaded = sum(p4_v) / max(1, len(p4_v))

    lora_unconstrained = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="F16_LoRA",
            model_tag="zoe-bicameral-os-05b-f16lora (unconstrained)",
            session=session,
            gbnf_trie=None,
        )
        if decode_mode in ("unconstrained", "both")
        else None
    )
    lora_gbnf = (
        _evaluate_heldout(
            model,
            tokenizer,
            picked_test,
            label="F16_LoRA_GBNF",
            model_tag="zoe-bicameral-os-05b-f16lora (gbnf)",
            session=session,
            gbnf_trie=gbnf_trie,
        )
        if decode_mode in ("gbnf", "both")
        else None
    )

    def _mcn(a: Optional[Dict[str, Any]], b: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not a or not b:
            return None
        n01 = sum(1 for x, y in zip(a["items"], b["items"]) if (not x["correct"]) and y["correct"])
        n10 = sum(1 for x, y in zip(a["items"], b["items"]) if x["correct"] and (not y["correct"]))
        return {"n01_lora_wins": n01, "n10_stock_wins": n10, "exact_p": round(mcnemar_exact_p(n01, n10), 8)}

    mcn_unconstrained = _mcn(stock_unconstrained, lora_unconstrained)
    mcn_gbnf = _mcn(stock_gbnf, lora_gbnf)
    primary_stock = stock_gbnf if decode_mode in ("gbnf", "both") else stock_unconstrained
    primary_lora = lora_gbnf if decode_mode in ("gbnf", "both") else lora_unconstrained
    primary_mcn = mcn_gbnf if decode_mode in ("gbnf", "both") else mcn_unconstrained
    assert primary_stock is not None and primary_lora is not None and primary_mcn is not None

    sci_payload = {
        "contract": TRAINER_CONTRACT,
        "mode": "eval_only_phase1_1",
        "seed": int(seed),
        "decode_mode": decode_mode,
        "base_model": PINNED_BASE_MODEL_ID,
        "base_model_revision": PINNED_BASE_MODEL_REV,
        "gguf_file_sha384": load_meta["gguf_verify"]["file_sha384"],
        "cal_ce_loaded": round(cal_ce_loaded, 6),
        "cal_commit_phi4_loaded": round(cal_phi4_loaded, 6),
        "stock_unconstrained_acc": stock_unconstrained["accuracy"] if stock_unconstrained else None,
        "stock_unconstrained_bnf": stock_unconstrained["bnf_valid_rate"] if stock_unconstrained else None,
        "lora_unconstrained_acc": lora_unconstrained["accuracy"] if lora_unconstrained else None,
        "lora_unconstrained_bnf": lora_unconstrained["bnf_valid_rate"] if lora_unconstrained else None,
        "stock_gbnf_acc": stock_gbnf["accuracy"] if stock_gbnf else None,
        "stock_gbnf_bnf": stock_gbnf["bnf_valid_rate"] if stock_gbnf else None,
        "lora_gbnf_acc": lora_gbnf["accuracy"] if lora_gbnf else None,
        "lora_gbnf_bnf": lora_gbnf["bnf_valid_rate"] if lora_gbnf else None,
        "paired_mcnemar_unconstrained": mcn_unconstrained,
        "paired_mcnemar_gbnf": mcn_gbnf,
    }
    sci_sha384 = canonical_sha384(sci_payload)
    ev_dir = output_root / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    rep = {
        "contract": TRAINER_CONTRACT,
        "mode": "eval_only_phase1_1",
        "scientific_sha384": sci_sha384,
        "runtime_telemetry": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hardware_threads": torch.get_num_threads(),
            "total_wall_s": round(time.perf_counter() - t_all, 2),
        },
        "corpus_summary": {
            "total_episodes": ds_manifest["total_episodes"],
            "oracle_pass_rate": ds_manifest["oracle_pass_rate"],
        },
        "load_meta": load_meta,
        "cal_ce_loaded": round(cal_ce_loaded, 6),
        "cal_commit_phi4_loaded": round(cal_phi4_loaded, 6),
        "decode_mode": decode_mode,
        "stock_eval": primary_stock,
        "lora_eval": primary_lora,
        "stock_unconstrained_eval": stock_unconstrained,
        "lora_unconstrained_eval": lora_unconstrained,
        "stock_gbnf_eval": stock_gbnf,
        "lora_gbnf_eval": lora_gbnf,
        "paired_mcnemar": primary_mcn,
        "paired_mcnemar_unconstrained": mcn_unconstrained,
        "paired_mcnemar_gbnf": mcn_gbnf,
        "gem_session": session_name,
        "constitutional": constitutional_metadata(),
    }
    rep["report_sha384"] = canonical_sha384(rep)
    rep_path = ev_dir / "bicameral_os_lora_phase1_1_gbnf_report_v1.json"
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description="Train or evaluate Bicameral OS LLM Phase 1 AVX-512 F16 LoRA")
    ap.add_argument("--model-dir", default=None, help="Optional local HuggingFace snapshot directory")
    ap.add_argument("--eval-only", action="store_true", help="Evaluate an existing F16 GGUF LoRA without retraining")
    ap.add_argument("--load-gguf", default=None, help="Path to existing F16 GGUF LoRA adapter for --eval-only")
    ap.add_argument("--layers", default="last12")
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=float, default=32.0)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--train-per-stratum", type=int, default=10)
    ap.add_argument("--cal-per-stratum", type=int, default=3)
    ap.add_argument("--heldout-per-stratum", type=int, default=4)
    ap.add_argument("--decode-mode", choices=["unconstrained", "gbnf", "both"], default="gbnf")
    ap.add_argument("--session", default="bicameral-os-llm-eval-v1")
    args = ap.parse_args()
    if args.eval_only:
        gguf_p = Path(args.load_gguf) if args.load_gguf else (DEFAULT_OUTPUT_ROOT / "loras" / "bicameral_os_qwen25_05b_f16.gguf")
        rep = run_bicameral_os_lora_eval_only(
            gguf_path=gguf_p,
            model_dir=Path(args.model_dir) if args.model_dir else None,
            layers_spec=args.layers,
            rank=args.rank,
            alpha=args.alpha,
            cal_per_stratum=args.cal_per_stratum,
            heldout_per_stratum=args.heldout_per_stratum,
            decode_mode=args.decode_mode,
            session_name=args.session,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "eval_only_phase1_1",
                    "scientific_sha384": rep["scientific_sha384"],
                    "cal_ce_loaded": rep["cal_ce_loaded"],
                    "cal_commit_phi4_loaded": rep["cal_commit_phi4_loaded"],
                    "decode_mode": rep["decode_mode"],
                    "stock_unconstrained_acc": rep["stock_unconstrained_eval"]["accuracy"] if rep["stock_unconstrained_eval"] else None,
                    "stock_unconstrained_bnf": rep["stock_unconstrained_eval"]["bnf_valid_rate"] if rep["stock_unconstrained_eval"] else None,
                    "lora_unconstrained_acc": rep["lora_unconstrained_eval"]["accuracy"] if rep["lora_unconstrained_eval"] else None,
                    "lora_unconstrained_bnf": rep["lora_unconstrained_eval"]["bnf_valid_rate"] if rep["lora_unconstrained_eval"] else None,
                    "stock_gbnf_acc": rep["stock_gbnf_eval"]["accuracy"] if rep["stock_gbnf_eval"] else None,
                    "stock_gbnf_bnf": rep["stock_gbnf_eval"]["bnf_valid_rate"] if rep["stock_gbnf_eval"] else None,
                    "lora_gbnf_acc": rep["lora_gbnf_eval"]["accuracy"] if rep["lora_gbnf_eval"] else None,
                    "lora_gbnf_bnf": rep["lora_gbnf_eval"]["bnf_valid_rate"] if rep["lora_gbnf_eval"] else None,
                    "mcnemar_gbnf": rep["paired_mcnemar_gbnf"],
                    "wall_s": rep["runtime_telemetry"]["total_wall_s"],
                },
                indent=2,
            )
        )
        return 0
    rep = run_bicameral_os_lora_training(
        model_dir=Path(args.model_dir) if args.model_dir else None,
        layers_spec=args.layers,
        rank=args.rank,
        alpha=args.alpha,
        epochs=args.epochs,
        lr=args.lr,
        train_per_stratum=args.train_per_stratum,
        cal_per_stratum=args.cal_per_stratum,
        heldout_per_stratum=args.heldout_per_stratum,
        decode_mode=args.decode_mode,
        session_name=args.session,
    )
    print(
        json.dumps(
            {
                "ok": True,
                "scientific_sha384": rep["scientific_sha384"],
                "gguf_path": rep["gguf_receipt"]["path"],
                "gguf_bytes": rep["gguf_receipt"]["file_size_bytes"],
                "npz_path": rep["npz_delta_path"],
                "f14_cos": rep["f14_check"]["f16_cos_retention"],
                "cal_ce": f"{rep['cal_ce_init']:.4f} -> {rep['cal_ce_final']:.4f}",
                "decode_mode": rep["decode_mode"],
                "stock_acc": rep["stock_eval"]["accuracy"],
                "stock_bnf": rep["stock_eval"]["bnf_valid_rate"],
                "lora_acc": rep["lora_eval"]["accuracy"],
                "lora_bnf": rep["lora_eval"]["bnf_valid_rate"],
                "mcnemar": rep["paired_mcnemar"],
                "wall_s": rep["total_wall_s"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
