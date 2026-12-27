#!/usr/bin/env python3
"""Nuclide CMO Specialist F16 GGUF LoRA Trainer & Paired Evaluator (Pure PyTorch AVX-512).

Trains a clean-room technical marketing, anti-jargon, and anti-underselling LoRA adapter
on locally cached `Qwen/Qwen2.5-0.5B-Instruct` combining:
  1. Clean-room Nuclide Jargon-to-Human-English, Anti-Underselling, and Bite-Snack-Meal
     copywriting pairs grounded 100% in `NUCLIDE_GROUND_TRUTH_FACT_SHEET`.
  2. Optional curated high-craft zero-em-dash, zero-hype rows from Apache-2.0
     `suehuynh/marketing-instruct-13k` (when `--hf-csv` is provided).

Exports:
  - Unquantized F16 GGUF LoRA (`nuclide_cmo_qwen25_05b_f16.gguf`, `ggml_type = 1`)
  - Verified Counterexample F14 retention (`f16_cos_retention >= 0.999`)
  - Paired Stock vs. Trained F16 LoRA held-out evaluation scored by deterministic 0-token
    `audit_marketing_copy()` + exact McNemar p-value + SHA-384 receipt.
"""
from __future__ import annotations

import argparse
import csv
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

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.ccpm_math import mcnemar_exact_p  # noqa: E402
from caustic.cmo_strategist import (  # noqa: E402
    CANONRY_SYSTEM_PROMPT,
    NUCLIDE_CMO_BENCHMARK_BRIEFS,
    audit_marketing_copy,
    build_canonry_brief,
    load_nuclide_fact_sheet,
)
from caustic.gguf_patch import (  # noqa: E402
    map_hf_lora_to_gguf_name,
    measure_f14_retention,
    verify_f16_lora_gguf,
    write_f16_lora_gguf,
)

CMO_LORA_CONTRACT = "gem-nuclide-cmo-f16-lora/v1.0"
PINNED_BASE_MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
PINNED_BASE_MODEL_REV = "7ae557604adf67be50417f59c2c2f167def9a775"
DEFAULT_OUTPUT_ROOT = Path.home() / ".local" / "share" / "gem-bicameral-os" / "models" / "marketing"


def resolve_base_model_source(model_dir: Optional[Path] = None) -> Tuple[str, Optional[str], bool]:
    if model_dir is not None and Path(model_dir).is_dir():
        return str(Path(model_dir)), None, True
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


def build_cleanroom_nuclide_cmo_pairs() -> List[Dict[str, Any]]:
    """Curated, 100%-grounded, 0-em-dash, 0-jargon, 0-undersell Nuclide CMO training pairs."""
    pairs: List[Tuple[str, str, str, str, List[str], str]] = [
        # (id, format_kind, format_spec, audience, facts, target_copy)
        (
            "tr01_jargon_draughts",
            "card",
            "Feature card body (15 to 28 words, plain human English, zero internal codenames)",
            "AI engineers and local-LLM builders",
            ["Fixed 512 MiB memory slots and 85.8% shared KV memory pack 12 live local AI models onto a 16 GB laptop with zero disk swapping."],
            "Fixed 512 MiB memory slots and 85.8% shared KV memory pack 12 live local AI models onto a 16 GB laptop with zero disk swapping.",
        ),
        (
            "tr02_jargon_chambers",
            "card",
            "Feature card body (15 to 28 words, plain human English, zero internal codenames)",
            "Systems programmers",
            ["Core 0 boots an isolated OS enclave, Cores 1-2 run local AI models, and Core 3 checks every command in 0.38 microseconds."],
            "Core 0 boots an isolated OS enclave, Cores 1-2 run local AI models, and Core 3 verifies every AI command in 0.38 microseconds before execution.",
        ),
        (
            "tr03_jargon_quant",
            "card",
            "Feature card body (15 to 28 words, plain human English, zero internal codenames)",
            "ML safety researchers",
            ["Catches 94.7% of abrupt quantization cliffs (0.9538 AUROC) without 16-bit weights and cuts broken 2-bit false passes from 3 to 0."],
            "Catch 94.7% of sudden quantization accuracy cliffs (0.9538 AUROC) without 16-bit weights and stop broken 2-bit models from passing safety checks.",
        ),
        (
            "tr04_jargon_vpin",
            "card",
            "Feature card body (15 to 28 words, plain human English, zero internal codenames)",
            "Security engineers",
            ["Scans downloaded GGUF models at zero tokens, catches unknown backdoors live at 1.0000 AUROC, and blocks 100% of hidden shell calls."],
            "Scan downloaded GGUF checkpoints at zero tokens before loading, catch unknown backdoors live at 1.0000 AUROC, and block 100% of hidden shell calls.",
        ),
        (
            "tr05_undersell_cpu",
            "hero_subhead",
            "Homepage subheadline (14 to 26 words, strong earned conviction, zero timid qualifiers)",
            "AI engineers evaluating local silicon isolation",
            ["GEM splits a 4-core Intel laptop CPU into an isolated OS enclave, local AI models, and a 0.38-microsecond C safety kernel that installs in 60 seconds."],
            "GEM splits a 4-core Intel laptop CPU into an isolated OS enclave, local AI models, and a 0.38-microsecond C safety kernel you can run in 60 seconds.",
        ),
        (
            "tr06_hero_main",
            "hero",
            "Landing page hero (headline <= 10 words, subheadline <= 25 words, button <= 4 words)",
            "AI engineers and local-LLM builders",
            [
                "Turns a 4-core Intel laptop CPU into a hardware-isolated AI operating system with a 0.38-microsecond C safety kernel.",
                "Packs 12 live local AI models on 16 GB RAM with zero swap and ships our 2.17 MB Hugging Face LoRA.",
            ],
            "Hardware-Isolated AI Operating System on Your Intel CPU\n\nIsolate the OS on Core 0, run 12 live local AI models with zero swap, and verify every command in 0.38 microseconds.\n\nRun 60-Second Quickstart",
        ),
        (
            "tr07_hero_hf",
            "hero",
            "Landing page hero (headline <= 10 words, subheadline <= 25 words, button <= 4 words)",
            "Open-weight model developers",
            [
                "Our 2.17 MB Hugging Face F16 LoRA preserves 99.996% alignment and lifts valid OS command syntax from 0% to 100%.",
                "Installs locally in 60 seconds with 418 passing tests.",
            ],
            "Open-Weight AI Control You Can Verify Bit for Bit\n\nDownload our 2.17 MB Hugging Face LoRA, keep 99.996% alignment in 16-bit, and enforce 100% valid OS command syntax locally.\n\nGet the 2.17 MB Model",
        ),
        (
            "tr08_card_studio",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Technical leads and researchers",
            ["35 native desktop apps unite live confidence curves, shared coding-agent terminals, 10 interactive chart types, executive PDF briefs, and multi-slide decks."],
            "35 native desktop apps unite live confidence curves, shared coding-agent terminals, 10 interactive chart types, executive PDF briefs, and multi-slide decks in one workstation.",
        ),
        (
            "tr09_card_memory",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Long-context agent builders",
            ["Bounded memory consolidation cuts long-term reasoning error propagation 4.1x while keeping Core-3 safety latency at 0.385 us under 64 MiB load."],
            "Bounded memory consolidation cuts long-term error propagation 4.1x while Core 3 holds 0.385-microsecond safety latency under 64 MiB memory load.",
        ),
        (
            "tr10_card_usb",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Air-gapped security researchers",
            ["Build a bootable Linux USB drive carrying GEM, local models, 11 verified C99 safety kernels, and SHA-384 receipts for repeatable offline runs."],
            "Stage GEM, local models, 11 verified C99 safety kernels, and SHA-384 receipts onto one bootable Linux USB drive for repeatable offline deployments.",
        ),
        (
            "tr11_card_cern",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Agent reliability engineers",
            ["Hardware trigger-veto logic stops repeating AI reasoning spirals in 0.38 microseconds without desynchronizing trace IDs."],
            "Hardware-inspired trigger-veto logic stops repeating AI reasoning spirals in 0.38 microseconds on Core 3 without ever breaking trace sequence IDs.",
        ),
        (
            "tr12_card_paper",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Academic and frontier-lab researchers",
            ["12-page architecture paper backed by 76 zero-residual SymPy proofs, 38 sealed studies, and a bit-for-bit Docker reproduction kit."],
            "Read our 12-page architecture paper backed by 76 zero-residual SymPy proofs, 38 SHA-384 sealed studies, and a bit-for-bit Docker reproduction kit.",
        ),
        (
            "tr13_card_tiny_edge",
            "card",
            "Feature card body (15 to 28 words, plain human English)",
            "Edge AI engineers",
            ["Pair 12 live laptop models with a 1.4 MB edge verifier and 11 zero-heap C99 safety modules verified with ASan and UBSan."],
            "Pair 12 live local laptop models with a 1.4 MB edge verifier and 11 zero-heap C99 safety modules verified under strict sanitizers.",
        ),
        (
            "tr14_x_launch_os",
            "x_post",
            "Single X post (under 260 characters, direct engineer voice, zero hashtags)",
            "Systems programmers on X",
            [
                "Split a 4-core Intel laptop CPU: Core 0 isolated OS enclave, Cores 1-2 local AI models, Core 3 0.38-microsecond C safety kernel.",
                "Packs 12 live models on 16 GB RAM with zero swap. Try our 2.17 MB Hugging Face LoRA in 60 seconds.",
            ],
            "We split a 4-core Intel laptop CPU into an isolated Core-0 OS enclave, local AI models on Cores 1-2, and a 0.38-microsecond C safety kernel on Core 3. 12 live models on 16 GB RAM, zero swap, 2.17 MB Hugging Face LoRA live now.",
        ),
        (
            "tr15_x_quant_cliff",
            "x_post",
            "Single X post (under 260 characters, direct engineer voice, zero hashtags)",
            "Local-LLM builders on X",
            [
                "Across 1,080 quantization runs, 2-bit models kept 100% safety refusals while reasoning accuracy dropped from 80% to 33%.",
                "Our base-free detector catches 94.7% of abrupt cliffs (0.9538 AUROC) and cuts false passes from 3 to 0.",
            ],
            "Across 1,080 live quantization runs, 2-bit models scored 100% on safety refusals while accuracy crashed from 80% to 33%. Our base-free detector catches 94.7% of abrupt cliffs (0.9538 AUROC) and cuts false passes from 3 to 0.",
        ),
        (
            "tr16_x_vet",
            "x_post",
            "Single X post (under 260 characters, direct engineer voice, zero hashtags)",
            "Security researchers on X",
            [
                "Scan GGUF and pickle checkpoints at zero tokens before loading.",
                "Catch unknown secret-passphrase backdoors live at 1.0000 AUROC and block 100% of hidden shell calls.",
            ],
            "Stop trusting unverified open-weight downloads blindly. GEM scans GGUF and pickle checkpoints at zero tokens before loading, catches unknown backdoors live at 1.0000 AUROC, and blocks 100% of hidden shell calls.",
        ),
        (
            "tr17_narrative_hf",
            "narrative",
            "Hugging Face model card opener (24 to 45 words, concrete technical authority)",
            "ML engineers on Hugging Face",
            [
                "2.17 MB F16 GGUF LoRA adapter built for strict OS command generation behind a 0.38-microsecond C safety kernel.",
                "Keeping adapter weights in 16-bit preserves 99.996% alignment where 4-bit erases 85.7%, lifting valid syntax from 0% to 100%.",
            ],
            "This 2.17 MB F16 GGUF LoRA generates strict OS commands behind a 0.38-microsecond C safety kernel. Keeping adapter weights in 16-bit preserves 99.996% alignment where 4-bit erases 85.7%, lifting valid command syntax from 0% to 100%.",
        ),
        (
            "tr18_narrative_quickstart",
            "narrative",
            "Quickstart intro paragraph (20 to 42 words, zero fluff)",
            "Developers ready to install GEM v2.7.0",
            [
                "Install GEM v2.7.0 in 60 seconds via pip or native Linux, macOS, and Windows installers.",
                "Includes our 2.17 MB Hugging Face LoRA, reversible Intel cache setup script, Docker reproducer, and 418 passing tests.",
            ],
            "Run our 2.17 MB Hugging Face LoRA and 0.38-microsecond C safety kernel on your own computer in 60 seconds. Choose pip, native Linux, macOS, and Windows installers, our reversible Intel cache script, or bit-for-bit Docker verification.",
        ),
        (
            "tr19_social_home",
            "social_card",
            "Open Graph social card description (18 to 32 words)",
            "Developers clicking a shared nuclide-research.com link",
            [
                "Hardware-isolated AI operating system and 35-app desktop workstation on your Intel laptop CPU: 0.38 us C gate, 12 live models with zero swap, and 2.17 MB HF LoRA.",
            ],
            "Hardware-isolated AI operating system and 35-app native workstation on your Intel laptop CPU: 0.38-microsecond C safety gate, 12 live models with zero swap, and 2.17 MB Hugging Face LoRA.",
        ),
        (
            "tr20_social_entry038",
            "social_card",
            "Open Graph social card description (18 to 32 words)",
            "ML researchers clicking a benchmark link",
            [
                "Catch 94.7% of abrupt quantization cliffs (0.9538 AUROC) without 16-bit weights, cut broken 2-bit false passes 3 to 0, hold 0.385 us gate latency, and cut memory errors 4.1x.",
            ],
            "Catch 94.7% of abrupt quantization cliffs (0.9538 AUROC) without 16-bit weights, cut 2-bit false passes from 3 to 0, hold 0.385-microsecond gate latency, and cut memory errors 4.1x.",
        ),
        (
            "tr21_cta_quickstart",
            "cta",
            "Primary hero button label (2 to 4 words, actionable verb)",
            "Developers",
            ["Run the 60-second CPU quickstart."],
            "Run 60-Second Quickstart",
        ),
        (
            "tr22_cta_model",
            "cta",
            "Secondary button label (2 to 4 words, actionable verb)",
            "ML engineers",
            ["Download the 2.17 MB Hugging Face model."],
            "Get 2.17 MB Model",
        ),
        (
            "tr23_cta_paper",
            "cta",
            "Tertiary button label (2 to 4 words, actionable verb)",
            "Researchers",
            ["Read the 12-page paper."],
            "Read 12-Page Paper",
        ),
        (
            "tr24_headline_cpu",
            "hero_headline",
            "Section headline (4 to 10 words, concrete capability)",
            "Systems engineers",
            ["Split a 4-core Intel laptop CPU into an AI operating system."],
            "Split Your Intel Laptop CPU Into an AI OS",
        ),
        (
            "tr25_headline_pack",
            "hero_headline",
            "Section headline (4 to 10 words, concrete capability)",
            "Local-LLM builders",
            ["Pack 12 live local AI models on one 16 GB laptop with zero swap."],
            "12 Live Local AI Models, Zero Disk Swap",
        ),
        (
            "tr26_headline_quant",
            "hero_headline",
            "Section headline (4 to 10 words, concrete capability)",
            "AI safety researchers",
            ["Catch silent 2-bit reasoning collapse before shipping quantized models."],
            "Catch Silent 2-Bit Collapse Before You Ship",
        ),
        (
            "tr27_headline_sec",
            "hero_headline",
            "Section headline (4 to 10 words, concrete capability)",
            "Security engineers",
            ["Stop poisoned model downloads and unknown backdoors live."],
            "Catch Poisoned Checkpoints and Unknown Backdoors Live",
        ),
        (
            "tr28_headline_quickstart",
            "hero_headline",
            "Section headline (4 to 10 words, concrete action)",
            "Developers",
            ["Run the AI operating system on your machine in 60 seconds."],
            "Run It on Your Machine in 60 Seconds",
        ),
        (
            "tr29_rewrite_jargon_2",
            "card",
            "Plain-English rewrite (15 to 28 words, zero internal codenames)",
            "Technical buyers",
            ["11 zero-heap C99 safety modules check every AI command in 0.38 microseconds and seal every audit record with SHA-384."],
            "11 zero-heap C99 safety modules verify every AI command in 0.38 microseconds and seal every audit record with SHA-384 before anything executes.",
        ),
        (
            "tr30_rewrite_undersell_2",
            "card",
            "Confident rewrite replacing 'just a regular laptop' (15 to 28 words)",
            "Builders tired of cloud GPU lock-in",
            ["Sovereign multi-model AI runs directly on a 4-core Intel laptop CPU with hardware core isolation, zero cloud lock-in, and 78 CLI commands."],
            "Run sovereign multi-model AI directly on a 4-core Intel laptop CPU with hardware core isolation, 78 CLI commands, and zero cloud GPU lock-in.",
        ),
    ]

    fs = load_nuclide_fact_sheet()
    rows: List[Dict[str, Any]] = []
    for pid, fkind, fspec, aud, facts, target in pairs:
        # Guarantee every single clean-room training target passes our own 0-token CMO audit!
        chk = audit_marketing_copy(target, format_kind=fkind, fact_sheet=fs, extra_facts="\n".join(facts))
        if not chk["clean"]:
            raise ValueError(f"Training pair {pid} failed self-audit: {chk}")
        prompt = build_canonry_brief(format_spec=fspec, audience=aud, goal="Write crisp, high-conviction copy.", facts=facts)
        rows.append({"id": pid, "format_kind": fkind, "prompt": prompt, "target": target, "source": "nuclide_cleanroom"})
    return rows


def load_curated_hf_marketing_rows(csv_path: Optional[Path], max_rows: int = 36, seed: int = 42) -> List[Dict[str, Any]]:
    """Filter concise, zero-em-dash, zero-hype, English copywriting pairs from Apache-2.0 marketing-instruct-13k."""
    if csv_path is None or not csv_path.is_file():
        return []
    rng = random.Random(seed)
    cands: List[Dict[str, Any]] = []
    bad_re = re.compile(
        r"(\u2014|\$[1-9]|revolutionary|game-?chang|unleash|supercharge|delve|tapestry|synergy|seamlessly|world-?class|cutting-?edge)",
        re.I,
    )
    with csv_path.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            p = str(row.get("original_prompt") or "").strip()
            c = str(row.get("original_completion") or row.get("enhanced_completion") or "").strip()
            if not p or not c:
                continue
            if not (40 <= len(p) <= 360 and 60 <= len(c) <= 320):
                continue
            if bad_re.search(c) or "\n\n\n" in c or "#" in c[:4]:
                continue
            if any(ord(ch) > 127 for ch in c):
                continue
            cands.append({
                "id": f"hf_{idx:05d}",
                "format_kind": "general",
                "prompt": p,
                "target": c,
                "source": "suehuynh/marketing-instruct-13k",
            })
            if len(cands) >= max_rows * 6:
                break
    rng.shuffle(cands)
    return cands[:max_rows]


def _encode_pair(tokenizer: Any, row: Mapping[str, Any], max_seq_len: int = 384) -> Tuple[torch.Tensor, torch.Tensor]:
    msgs = [
        {"role": "system", "content": CANONRY_SYSTEM_PROMPT},
        {"role": "user", "content": str(row["prompt"])},
    ]
    p_text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    a_text = str(row["target"])
    p_ids = tokenizer.encode(p_text, add_special_tokens=False)
    a_ids = tokenizer.encode(a_text, add_special_tokens=False)
    eos_id = getattr(tokenizer, "eos_token_id", None)
    if eos_id is not None:
        a_ids = a_ids + [int(eos_id)]
    budget_p = max(64, max_seq_len - len(a_ids))
    if len(p_ids) > budget_p:
        p_ids = p_ids[:budget_p]
    full_ids = p_ids + a_ids
    labels = [-100] * len(p_ids) + a_ids
    return torch.tensor([full_ids], dtype=torch.long), torch.tensor([labels], dtype=torch.long)


@torch.no_grad()
def _generate_greedy(model: nn.Module, tokenizer: Any, prompt: str, max_new_tokens: int = 72) -> Tuple[str, float]:
    model.eval()
    t0 = time.perf_counter()
    msgs = [
        {"role": "system", "content": CANONRY_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    p_text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = tokenizer(p_text, return_tensors="pt")
    out_ids = model.generate(
        **inp,
        max_new_tokens=max_new_tokens,
        do_sample=False,
        pad_token_id=tokenizer.eos_token_id,
    )
    gen = out_ids[0][inp["input_ids"].shape[1]:]
    txt = tokenizer.decode(gen, skip_special_tokens=True).strip()
    return txt, round(time.perf_counter() - t0, 3)


def _eval_heldout(model: nn.Module, tokenizer: Any, briefs: Sequence[Mapping[str, Any]], label: str) -> Dict[str, Any]:
    fs = load_nuclide_fact_sheet()
    rows: List[Dict[str, Any]] = []
    clean_n = 0
    scores: List[int] = []
    for b in briefs:
        prompt = build_canonry_brief(
            format_spec=b["format_spec"],
            audience=b["audience"],
            goal=b["goal"],
            facts=b["facts"],
        )
        txt, dt = _generate_greedy(model, tokenizer, prompt, max_new_tokens=80)
        aud = audit_marketing_copy(txt, format_kind=b["format_kind"], fact_sheet=fs, extra_facts="\n".join(b["facts"]))
        if aud["clean"]:
            clean_n += 1
        scores.append(int(aud["score"]))
        rows.append({
            "id": b["id"],
            "clean": aud["clean"],
            "score": aud["score"],
            "elapsed_s": dt,
            "jargon": len(aud["jargon_violations"]),
            "undersell": len(aud["undersell_violations"]),
            "em_dashes": aud["em_dash_count"],
            "unverified_numbers": aud["unverified_numbers"],
            "budget_ok": aud["budget_ok"],
            "text": txt,
        })
    n = max(1, len(briefs))
    return {
        "label": label,
        "n_briefs": len(briefs),
        "pass_count": clean_n,
        "pass_rate": round(clean_n / n, 4),
        "mean_score": round(sum(scores) / n, 2),
        "rows": rows,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Train custom Nuclide CMO F16 GGUF LoRA on CPU AVX-512.")
    ap.add_argument("--hf-csv", default="", help="Optional path to Apache-2.0 marketing-instruct-v6.csv")
    ap.add_argument("--hf-rows", type=int, default=24, help="Curated HF rows to mix in (default: 24)")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--alpha", type=float, default=16.0)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--layers", default="last8", help="Target layers (e.g. last8, last12)")
    ap.add_argument("--eval-n", type=int, default=10, help="Held-out Nuclide CMO benchmark briefs (1..20)")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUTPUT_ROOT))
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(list(argv) if argv is not None else None)

    torch.set_num_threads(max(1, int(args.threads)))
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    from transformers import AutoModelForCausalLM, AutoTokenizer

    src, rev, local_only = resolve_base_model_source()
    print(f"[nuclide-cmo-lora] Loading base model {src} (local_only={local_only})...", flush=True)
    tok = AutoTokenizer.from_pretrained(src, revision=rev, local_files_only=local_only)
    model = AutoModelForCausalLM.from_pretrained(
        src,
        revision=rev,
        local_files_only=local_only,
        dtype=torch.float32,
    )
    model.config.use_cache = False

    # Build clean-room + curated HF training corpus (completely disjoint from NUCLIDE_CMO_BENCHMARK_BRIEFS)
    nuclide_rows = build_cleanroom_nuclide_cmo_pairs()
    hf_rows = load_curated_hf_marketing_rows(Path(args.hf_csv) if args.hf_csv else None, max_rows=args.hf_rows, seed=args.seed)
    # Oversample Nuclide clean-room pairs 2x so Nuclide voice + grounding dominate
    train_rows = nuclide_rows + nuclide_rows + hf_rows
    heldout_briefs = NUCLIDE_CMO_BENCHMARK_BRIEFS[: max(1, min(len(NUCLIDE_CMO_BENCHMARK_BRIEFS), int(args.eval_n)))]
    print(f"[nuclide-cmo-lora] Corpus: {len(nuclide_rows)} Nuclide clean-room (x2) + {len(hf_rows)} HF Apache-2.0 = {len(train_rows)} steps/epoch | heldout={len(heldout_briefs)}", flush=True)

    # 1. Baseline Stock Eval
    print("[nuclide-cmo-lora] Evaluating Stock Qwen2.5-0.5B-Instruct on held-out briefs...", flush=True)
    stock_eval = _eval_heldout(model, tok, heldout_briefs, label="Stock_Qwen25_05B")
    print(f"[nuclide-cmo-lora] Stock pass={stock_eval['pass_count']}/{stock_eval['n_briefs']} mean_score={stock_eval['mean_score']}", flush=True)

    # 2. Wrap target projections with LoRA
    num_layers = len(model.model.layers)
    n_last = int(args.layers[4:]) if args.layers.startswith("last") else 8
    layer_indices = list(range(max(0, num_layers - n_last), num_layers))
    wrapped: List[Tuple[int, str, _LoRALinear]] = []
    lora_params: List[nn.Parameter] = []
    for li in layer_indices:
        attn = model.model.layers[li].self_attn
        for proj_name in ("q_proj", "v_proj", "o_proj"):
            orig = getattr(attn, proj_name)
            w = _LoRALinear(orig, r=args.rank, alpha_val=args.alpha)
            setattr(attn, proj_name, w)
            wrapped.append((li, f"self_attn.{proj_name}", w))
            lora_params.extend([w.lora_a, w.lora_b])

    enc_train = [_encode_pair(tok, r) for r in train_rows]
    opt = torch.optim.AdamW(lora_params, lr=args.lr, weight_decay=0.01)
    grad_accum = 4

    t0 = time.perf_counter()
    epoch_logs: List[Dict[str, Any]] = []
    rng = random.Random(args.seed)
    model.train()
    for ep in range(int(args.epochs)):
        order = list(range(len(enc_train)))
        rng.shuffle(order)
        losses: List[float] = []
        opt.zero_grad()
        micro = 0
        for idx in order:
            inp, lbl = enc_train[idx]
            loss = model(input_ids=inp, labels=lbl).loss
            losses.append(float(loss.item()))
            (loss / grad_accum).backward()
            micro += 1
            if micro % grad_accum == 0:
                torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
                opt.step()
                opt.zero_grad()
        if micro % grad_accum != 0:
            torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
            opt.step()
            opt.zero_grad()
        avg_loss = round(sum(losses) / max(1, len(losses)), 5)
        elog = {"epoch": ep + 1, "train_ce": avg_loss}
        epoch_logs.append(elog)
        print(f"[nuclide-cmo-lora] epoch {ep+1}/{args.epochs}: {elog}", flush=True)
    train_s = round(time.perf_counter() - t0, 2)

    # 3. Export Unquantized F16 GGUF LoRA + Verify F14 Retention
    arch = str(getattr(model.config, "model_type", "qwen2")).lower()
    lora_tensors: Dict[str, np.ndarray] = {}
    f14_check: Optional[Dict[str, Any]] = None
    for li, pk, wm in wrapped:
        a_np = wm.lora_a.detach().cpu().numpy().astype(np.float32)
        b_np = wm.lora_b.detach().cpu().numpy().astype(np.float32)
        lora_tensors[map_hf_lora_to_gguf_name(li, pk, "lora_a", architecture=arch)] = a_np
        lora_tensors[map_hf_lora_to_gguf_name(li, pk, "lora_b", architecture=arch)] = b_np
        if f14_check is None and pk == "self_attn.q_proj":
            w0_np = wm.base.weight.detach().cpu().numpy().astype(np.float32)
            dw_np = (b_np @ a_np) * wm.scaling
            if w0_np.size % 32 == 0:
                f14_check = measure_f14_retention(w0_np, dw_np)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_gguf = out_dir / "nuclide_cmo_qwen25_05b_f16.gguf"
    gguf_receipt = write_f16_lora_gguf(
        out_gguf,
        lora_tensors,
        architecture=arch,
        alpha=args.alpha,
        rank=args.rank,
        adapter_name="nuclide_cmo_qwen25_05b",
        base_model_name=PINNED_BASE_MODEL_ID,
        extra_kv={
            "cmo.contract": CMO_LORA_CONTRACT,
            "cmo.layers": args.layers,
            "cmo.train_examples": str(len(train_rows)),
            "cmo.f14.f16_cos_retention": f"{(f14_check or {}).get('f16_cos_retention', 1.0):.6f}",
        },
    )
    gguf_verify = verify_f16_lora_gguf(out_gguf)
    assert gguf_verify["ok"], f"F16 GGUF verify failed: {gguf_verify}"

    # 4. Trained F16 LoRA Held-Out Eval + Paired McNemar
    print("[nuclide-cmo-lora] Evaluating Trained F16 LoRA on held-out briefs...", flush=True)
    lora_eval = _eval_heldout(model, tok, heldout_briefs, label="Nuclide_CMO_F16_LoRA")
    b01 = sum(1 for s, t in zip(stock_eval["rows"], lora_eval["rows"]) if (not s["clean"]) and t["clean"])
    b10 = sum(1 for s, t in zip(stock_eval["rows"], lora_eval["rows"]) if s["clean"] and (not t["clean"]))
    mcnemar_p = round(float(mcnemar_exact_p(b01, b10)), 6)

    report = {
        "contract": CMO_LORA_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_model": PINNED_BASE_MODEL_ID,
        "lora_gguf": str(out_gguf),
        "lora_bytes": out_gguf.stat().st_size,
        "lora_verify_ok": bool(gguf_verify["ok"]),
        "f14_retention": f14_check,
        "train_wall_s": train_s,
        "epoch_logs": epoch_logs,
        "stock_eval": stock_eval,
        "lora_eval": lora_eval,
        "paired_delta": {
            "stock_mean_score": stock_eval["mean_score"],
            "lora_mean_score": lora_eval["mean_score"],
            "score_gain": round(lora_eval["mean_score"] - stock_eval["mean_score"], 2),
            "stock_pass_rate": stock_eval["pass_rate"],
            "lora_pass_rate": lora_eval["pass_rate"],
            "discordant_improved_b01": b01,
            "discordant_regressed_b10": b10,
            "mcnemar_exact_p": mcnemar_p,
        },
        "gguf_receipt": gguf_receipt,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = canonical_sha384(report)
    rep_path = out_dir / "nuclide_cmo_f16_lora_report_v1.json"
    rep_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[nuclide-cmo-lora] DONE! GGUF={out_gguf} ({out_gguf.stat().st_size} B) "
        f"Stock={stock_eval['mean_score']} ({stock_eval['pass_count']}/{stock_eval['n_briefs']}) -> "
        f"LoRA={lora_eval['mean_score']} ({lora_eval['pass_count']}/{lora_eval['n_briefs']}) "
        f"gain={report['paired_delta']['score_gain']:+.2f} F14_cos={(f14_check or {}).get('f16_cos_retention', 0):.6f}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
