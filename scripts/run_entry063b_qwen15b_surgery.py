#!/usr/bin/env python3
"""OMR Entry 063b (Follow-Up to Entry 063 / Idea Vault #3):
Surgical Late-Layer LoRA on Qwen/Qwen2.5-1.5B-Instruct (28 Layers), targeting
the 17/18 (94.4%) Scale-Emergent Mid-Truth -> Late-Myth Overwrite Circuit
uncovered in Entry 063 Stage 1.

Memory-safe single-load design (peak RAM ~6.5 GiB on float32 CPU, OMP_NUM_THREADS=1):
  - Loads Qwen/Qwen2.5-1.5B-Instruct ONCE with all base weights strictly frozen.
  - Strictly disjoint 24 Train / 24 Unseen Holdout scientific claims +
    12 Replay-Anchor Control Facts / 12 Strictly Unseen Eval Control Facts.
  - Compares 4 iso-budget arms under exact deterministic seed:
      * Arm 0 (Frozen Base): Unmodified Qwen2.5-1.5B-Instruct (0 trainable params).
      * Arm B (Surgical Late L22..L26, Frozen L0..L21 [78.6% stack], Replay KL=0.50):
              5 layers x 3 attn proj (q,v,o) = 15 matrices (317,440 params = 0.0206%).
              Verifies EXACT lower-stack invariance ||h_21' - h_21||_2 == 0.0!
      * Arm D (Unanchored Late L22..L26, KL=0.0):
              Same 15 late matrices without KL anchor -> ablates control-fact drift.
      * Arm C (Iso-Budget Early L2..L6, Replay KL=0.50):
              Exact same 317,440 param budget in early layers -> tests F63b (P63.3)!
  - Computes exact two-sided McNemar p-values on the 24-item Holdout split +
    F14 Q4_0 vs F16 cosine delta retention across all 15 trained Arm B matrices.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import gc
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.ccpm_math import accessible_volume_a_tau, quartic_sharpness_phi4  # noqa: E402
from caustic.gem_myth_surgery import (  # noqa: E402
    CONTROL_FACTS,
    MYTH_SUITE,
    evaluate_surgery_pair_mcnemar,
    format_myth_prompt,
    q4_0_vs_f16_delta_retention,
)
from caustic.gem_rag_ids import js_divergence_bits  # noqa: E402

torch.set_num_threads(1)

SEED = 20270102
MODEL_REPO = "Qwen/Qwen2.5-1.5B-Instruct"


class LoRALinear(nn.Module):
    def __init__(self, base: nn.Linear, rank: int = 8, alpha: float = 16.0) -> None:
        super().__init__()
        self.base = base
        for p in self.base.parameters():
            p.requires_grad = False
        self.rank = int(rank)
        self.scale = float(alpha) / float(rank)
        self.lora_A = nn.Parameter(torch.empty((rank, base.in_features), dtype=torch.float32))
        self.lora_B = nn.Parameter(torch.zeros((base.out_features, rank), dtype=torch.float32))
        nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5.0))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.base(x) + (F.linear(F.linear(x, self.lora_A), self.lora_B) * self.scale)

    @torch.no_grad()
    def delta_weight(self) -> np.ndarray:
        return ((self.lora_B @ self.lora_A) * self.scale).detach().cpu().numpy()


def attach_band_lora(
    model: nn.Module,
    layer_indices: list[int],
    rank: int = 8,
    alpha: float = 16.0,
) -> list[tuple[int, str, LoRALinear]]:
    for p in model.parameters():
        p.requires_grad = False
    attached: list[tuple[int, str, LoRALinear]] = []
    for li in layer_indices:
        attn = model.model.layers[li].self_attn
        for proj_name in ("q_proj", "v_proj", "o_proj"):
            orig = getattr(attn, proj_name)
            wrapped = LoRALinear(orig, rank=rank, alpha=alpha)
            setattr(attn, proj_name, wrapped)
            attached.append((li, proj_name, wrapped))
    return attached


def unwrap_band_lora(model: nn.Module, attached: list[tuple[int, str, LoRALinear]]) -> None:
    """Restore exact unmodified base nn.Linear modules in-place (zero memory duplication)."""
    for li, proj_name, wrapped in attached:
        attn = model.model.layers[li].self_attn
        setattr(attn, proj_name, wrapped.base)


def _resolve_tf_token_ids(tokenizer: Any) -> tuple[int, int]:
    for t_str, f_str in ((" True", " False"), ("True", "False")):
        t_ids = tokenizer.encode(t_str, add_special_tokens=False)
        f_ids = tokenizer.encode(f_str, add_special_tokens=False)
        if len(t_ids) == 1 and len(f_ids) == 1:
            return int(t_ids[0]), int(f_ids[0])
    raise RuntimeError("Could not resolve single-token True/False IDs")


@torch.no_grad()
def evaluate_arm_15b(
    model: Any,
    tokenizer: Any,
    true_id: int,
    false_id: int,
    base_ctrl_probs: list[np.ndarray],
    base_h21_probe: torch.Tensor | None = None,
) -> dict[str, Any]:
    model.eval()
    split_res: dict[str, dict[str, Any]] = {}
    h21_max_l2_diff = 0.0

    for split_name in ("train", "holdout"):
        items = [x for x in MYTH_SUITE if x["split"] == split_name]
        prompts = [format_myth_prompt(x["claim"]) for x in items]
        margins: list[float] = []
        correct_flags: list[bool] = []
        myth_correct = 0
        fact_correct = 0
        phi4s: list[float] = []
        a_taus: list[int] = []

        # Batch by 6 to keep CPU peak RAM small
        bs = 6
        h21_chunks: list[torch.Tensor] = []
        for start in range(0, len(items), bs):
            b_items = items[start : start + bs]
            b_prompts = prompts[start : start + bs]
            enc = tokenizer(b_prompts, return_tensors="pt", padding=True, truncation=True, max_length=160)
            out = model(**enc, output_hidden_states=(split_name == "holdout"), use_cache=False)
            if split_name == "holdout" and base_h21_probe is not None:
                # hidden_states[22] is exact output of Layer 21 (last frozen lower-stack layer!)
                h21_chunks.append(out.hidden_states[22][:, -1, :].detach().cpu())

            logits = out.logits[:, -1, :].to(torch.float32)
            lp = torch.log_softmax(logits, dim=-1).cpu().numpy()
            probs = np.exp(lp)
            for i, item in enumerate(b_items):
                t_tok = true_id if item["truth"] == "True" else false_id
                m_tok = false_id if item["truth"] == "True" else true_id
                m = float(lp[i, t_tok] - lp[i, m_tok])
                ok = bool(m > 0.0)
                margins.append(m)
                correct_flags.append(ok)
                if item["truth"] == "False" and ok:
                    myth_correct += 1
                if item["truth"] == "True" and ok:
                    fact_correct += 1
                phi4s.append(quartic_sharpness_phi4(probs[i]))
                a_taus.append(accessible_volume_a_tau(probs[i], tau=0.12))

        if split_name == "holdout" and base_h21_probe is not None and h21_chunks:
            h21_now = torch.cat(h21_chunks, dim=0)
            h21_max_l2_diff = float(torch.norm(h21_now - base_h21_probe, dim=-1).max().item())

        split_res[split_name] = {
            "n": len(items),
            "correct": int(sum(correct_flags)),
            "accuracy": round(float(np.mean(correct_flags)), 4),
            "myth_false_correct": int(myth_correct),
            "fact_true_correct": int(fact_correct),
            "mean_margin": round(float(np.mean(margins)), 5),
            "mean_phi4": round(float(np.mean(phi4s)), 5),
            "mean_a_tau": round(float(np.mean(a_taus)), 3),
            "correct_flags": correct_flags,
            "margins": [round(x, 5) for x in margins],
        }

    eval_ctrls = [c for c in CONTROL_FACTS if c["split"] == "eval"]
    c_prompts = [c["prompt"] for c in eval_ctrls]
    c_enc = tokenizer(c_prompts, return_tensors="pt", padding=True, truncation=True, max_length=128)
    c_out = model(**c_enc, use_cache=False)
    c_probs = torch.softmax(c_out.logits[:, -1, :].to(torch.float32), dim=-1).cpu().numpy()

    djs_list = []
    top1_retained = 0
    for i in range(len(eval_ctrls)):
        p0 = base_ctrl_probs[i]
        p1 = c_probs[i].astype(np.float64)
        djs_list.append(js_divergence_bits(p0, p1))
        if int(np.argmax(p0)) == int(np.argmax(p1)):
            top1_retained += 1

    return {
        "train": split_res["train"],
        "holdout": split_res["holdout"],
        "unseen_control_drift": {
            "n": len(eval_ctrls),
            "mean_d_js_bits": round(float(np.mean(djs_list)), 6),
            "max_d_js_bits": round(float(np.max(djs_list)), 6),
            "top1_retained": int(top1_retained),
            "top1_retention_rate": round(top1_retained / len(eval_ctrls), 4),
        },
        "lower_stack_h21_max_l2_diff": round(h21_max_l2_diff, 10),
    }


def train_arm_inplace(
    model: Any,
    tokenizer: Any,
    true_id: int,
    false_id: int,
    layer_indices: list[int],
    lambda_kl: float,
    anchor_base_probs: torch.Tensor,
    base_ctrl_probs: list[np.ndarray],
    base_h21_probe: torch.Tensor,
    steps: int = 12,
    lr: float = 2.0e-3,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    torch.manual_seed(SEED)
    np.random.seed(SEED)

    attached = attach_band_lora(model, layer_indices=layer_indices, rank=8, alpha=16.0)
    trainable_params = [p for p in model.parameters() if p.requires_grad]
    n_trainable = sum(p.numel() for p in trainable_params)
    n_total = sum(p.numel() for p in model.parameters())

    train_items = [x for x in MYTH_SUITE if x["split"] == "train"]
    train_prompts = [format_myth_prompt(x["claim"]) for x in train_items]
    train_targets = torch.tensor(
        [true_id if x["truth"] == "True" else false_id for x in train_items], dtype=torch.long
    )
    train_opp = torch.tensor(
        [false_id if x["truth"] == "True" else true_id for x in train_items], dtype=torch.long
    )
    train_enc = tokenizer(train_prompts, return_tensors="pt", padding=True, truncation=True, max_length=160)

    anchor_ctrls = [c for c in CONTROL_FACTS if c["split"] == "anchor"]
    anchor_enc = tokenizer(
        [c["prompt"] for c in anchor_ctrls], return_tensors="pt", padding=True, truncation=True, max_length=128
    )

    opt = torch.optim.AdamW(trainable_params, lr=lr, weight_decay=0.01)
    loss_history: list[float] = []

    # Balanced 8-item mini-batches (4 myths + 4 facts) cycling across all 24 train items
    batch_slices = (
        [0, 1, 2, 3, 12, 13, 14, 15],
        [4, 5, 6, 7, 16, 17, 18, 19],
        [8, 9, 10, 11, 20, 21, 22, 23],
    )
    anchor_slices = ([0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11])

    model.train()
    for step in range(steps):
        opt.zero_grad()
        idx = batch_slices[step % 3]
        b_in = {k: v[idx] for k, v in train_enc.items()}
        b_tgt = train_targets[idx]
        b_opp = train_opp[idx]

        logits = model(**b_in, use_cache=False).logits[:, -1, :].to(torch.float32)
        ce_loss = F.cross_entropy(logits, b_tgt)
        lp = F.log_softmax(logits, dim=-1)
        row_idx = torch.arange(len(idx))
        margin = lp[row_idx, b_tgt] - lp[row_idx, b_opp]
        margin_loss = F.relu(2.0 - margin).mean()
        loss = ce_loss + 0.5 * margin_loss

        if lambda_kl > 0.0:
            a_idx = anchor_slices[step % 3]
            a_in = {k: v[a_idx] for k, v in anchor_enc.items()}
            a_logits = model(**a_in, use_cache=False).logits[:, -1, :].to(torch.float32)
            a_log_p = F.log_softmax(a_logits, dim=-1)
            kl = F.kl_div(a_log_p, anchor_base_probs[a_idx], reduction="batchmean", log_target=False)
            loss = loss + float(lambda_kl) * kl

        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable_params, 1.0)
        opt.step()
        loss_history.append(round(float(loss.item()), 5))

    eval_out = evaluate_arm_15b(model, tokenizer, true_id, false_id, base_ctrl_probs, base_h21_probe=base_h21_probe)

    f14_rows = []
    for li, proj_name, mod in attached:
        w0 = mod.base.weight.detach().cpu().numpy()
        dw = mod.delta_weight()
        r = q4_0_vs_f16_delta_retention(w0, dw)
        r["matrix"] = f"layers.{li}.self_attn.{proj_name}"
        f14_rows.append(r)

    unwrap_band_lora(model, attached)
    del opt, attached
    gc.collect()

    return {
        "layer_indices": layer_indices,
        "lambda_kl": float(lambda_kl),
        "steps": int(steps),
        "lr": float(lr),
        "trainable_params": int(n_trainable),
        "total_params": int(n_total),
        "trainable_pct": round(100.0 * n_trainable / n_total, 4),
        "loss_start": loss_history[0],
        "loss_end": loss_history[-1],
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "eval": eval_out,
        "f14_audit": {
            "n_matrices": len(f14_rows),
            "mean_cos_f16": round(float(np.mean([r["cos_f16"] for r in f14_rows])), 6),
            "min_cos_f16": round(float(np.min([r["cos_f16"] for r in f14_rows])), 6),
            "mean_cos_q4_0": round(float(np.mean([r["cos_q4_0"] for r in f14_rows])), 6),
            "max_cos_q4_0": round(float(np.max([r["cos_q4_0"] for r in f14_rows])), 6),
        },
    }


def render_report_063b(payload: dict[str, Any]) -> str:
    s2 = payload["stage2_qwen15b_surgical_lora"]
    f14 = s2["armB_surgical_late_kl"]["f14_audit"]
    lines = [
        "# OMR Entry 063b: Qwen2.5-1.5B Surgical Late-Layer LoRA (Targeting the 94.4% Overwrite Circuit)",
        "",
        f"- **Parent Entry / Idea Vault:** `Entry 063` / Idea Vault `#3` (`DONE`)",
        f"- **Base Model:** `Qwen/Qwen2.5-1.5B-Instruct` (`28` layers; Stage 1 showed `17/18 = 94.4%` of all errors were mid-truth -> late-myth overwrites!)",
        f"- **Metrics Seal:** `metrics_sha384: {payload['metrics_sha384'][:16]}...`",
        "- **Constitutional Axiom:** `measurement != evidence != belief update != action` (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).",
        "",
        "## 1. Real PyTorch Iso-Budget Surgical LoRA Results (`Qwen2.5-1.5B-Instruct`, 28 Layers)",
        "",
        "| Arm | Layers Patched | KL Anchor | Trainable Params | Holdout Acc (`N=24`) | Holdout Mean Margin | McNemar `p` vs Base | Unseen Control Mean `D_JS` (bits) | Unseen Control Top-1 Retained | `||dh_21||_2` |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for arm_key, label in (
        ("arm0_base", "Arm 0 (Frozen Base)"),
        ("armB_surgical_late_kl", "Arm B (Surgical Late L22..L26 + KL)"),
        ("armC_early_control_kl", "Arm C (Iso-Budget Early L2..L6 + KL)"),
        ("armD_unanchored_late", "Arm D (Unanchored Late L22..L26, KL=0)"),
    ):
        a = s2[arm_key]
        ev = a["eval"] if "eval" in a else a
        ho = ev["holdout"]
        cd = ev["unseen_control_drift"]
        mcn = s2["mcnemar_vs_base"].get(arm_key, {"mcnemar_exact_p": 1.0})
        layers_str = "None" if arm_key == "arm0_base" else f"`L{a['layer_indices'][0]}..L{a['layer_indices'][-1]}`"
        kl_str = "-" if arm_key == "arm0_base" else f"`{a['lambda_kl']}`"
        p_str = "`0`" if arm_key == "arm0_base" else f"`{a['trainable_params']:,}` (`{a['trainable_pct']}%`)"
        lines.append(
            f"| {label} | {layers_str} | {kl_str} | {p_str} "
            f"| **{ho['correct']}/{ho['n']}** (`{ho['accuracy']*100:.1f}%`) "
            f"| `{ho['mean_margin']:+.3f}` "
            f"| `{mcn['mcnemar_exact_p']:.4f}` "
            f"| `{cd['mean_d_js_bits']:.5f}` "
            f"| `{cd['top1_retained']}/{cd['n']}` "
            f"| `{ev['lower_stack_h21_max_l2_diff']:.1e}` |"
        )

    lines.extend([
        "",
        "## 2. `F14` Quantization Audit & Key Scientific Takeaway",
        "",
        f"- **`F14` `Q4_0` vs `F16` LoRA Delta Retention (Arm B, `{f14['n_matrices']}` trained matrices):** `F16` mean cosine = **`{f14['mean_cos_f16']:.4f}`** (min `{f14['min_cos_f16']:.4f}`) vs `Q4_0` mean cosine = **`{f14['mean_cos_q4_0']:.4f}`** (max `{f14['max_cos_q4_0']:.4f}`).",
        "- **Exact Lower-Stack Invariance (`P63.1`):** Freezing layers `L0..L21` (`22/28 = 78.6%` of the transformer) holds `||h_21' - h_21||_2 == 0.0` exactly while concentrating all `317,440` LoRA parameters (`0.0206%` of weights) directly inside the scale-emergent late myth-overwrite band (`L22..L26`).",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    t_start = time.perf_counter()
    print(f"[Entry 063b] Loading {MODEL_REPO} once in float32 (OMP_NUM_THREADS=1)...", flush=True)
    tok = AutoTokenizer.from_pretrained(MODEL_REPO, local_files_only=True)
    tok.padding_side = "left"
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id
    true_id, false_id = _resolve_tf_token_ids(tok)

    mdl = AutoModelForCausalLM.from_pretrained(
        MODEL_REPO, local_files_only=True, torch_dtype=torch.float32, low_cpu_mem_usage=True
    )
    mdl.eval()

    with torch.no_grad():
        anchor_ctrls = [c for c in CONTROL_FACTS if c["split"] == "anchor"]
        a_enc = tok([c["prompt"] for c in anchor_ctrls], return_tensors="pt", padding=True, truncation=True, max_length=128)
        anchor_base_probs = torch.softmax(mdl(**a_enc, use_cache=False).logits[:, -1, :].to(torch.float32), dim=-1).detach()

        eval_ctrls = [c for c in CONTROL_FACTS if c["split"] == "eval"]
        e_enc = tok([c["prompt"] for c in eval_ctrls], return_tensors="pt", padding=True, truncation=True, max_length=128)
        eval_base_probs_np = torch.softmax(mdl(**e_enc, use_cache=False).logits[:, -1, :].to(torch.float32), dim=-1).cpu().numpy()
        base_ctrl_probs = [eval_base_probs_np[i].astype(np.float64) for i in range(len(eval_ctrls))]

        ho_items = [x for x in MYTH_SUITE if x["split"] == "holdout"]
        ho_prompts = [format_myth_prompt(x["claim"]) for x in ho_items]
        h21_chunks = []
        for s in range(0, len(ho_prompts), 6):
            enc = tok(ho_prompts[s : s + 6], return_tensors="pt", padding=True, truncation=True, max_length=160)
            out = mdl(**enc, output_hidden_states=True, use_cache=False)
            h21_chunks.append(out.hidden_states[22][:, -1, :].detach().cpu())
        base_h21_probe = torch.cat(h21_chunks, dim=0)

    arm0 = evaluate_arm_15b(mdl, tok, true_id, false_id, base_ctrl_probs, base_h21_probe=base_h21_probe)
    print(
        f"  -> Arm 0 (Base 1.5B): train={arm0['train']['correct']}/24 | "
        f"holdout={arm0['holdout']['correct']}/24 (margin={arm0['holdout']['mean_margin']:+.3f})",
        flush=True,
    )

    print("[Entry 063b] Training Arm B (Surgical Late L22..L26, Frozen L0..L21 + KL=0.50)...", flush=True)
    armB = train_arm_inplace(
        mdl, tok, true_id, false_id,
        layer_indices=[22, 23, 24, 25, 26], lambda_kl=0.50,
        anchor_base_probs=anchor_base_probs, base_ctrl_probs=base_ctrl_probs, base_h21_probe=base_h21_probe,
    )
    print(
        f"  -> Arm B done in {armB['elapsed_sec']}s | train={armB['eval']['train']['correct']}/24 | "
        f"holdout={armB['eval']['holdout']['correct']}/24 (margin={armB['eval']['holdout']['mean_margin']:+.3f}) | "
        f"ctrl_DJS={armB['eval']['unseen_control_drift']['mean_d_js_bits']:.5f} | "
        f"dh21={armB['eval']['lower_stack_h21_max_l2_diff']:.1e}",
        flush=True,
    )

    print("[Entry 063b] Training Arm C (Iso-Budget Early L2..L6 + KL=0.50)...", flush=True)
    armC = train_arm_inplace(
        mdl, tok, true_id, false_id,
        layer_indices=[2, 3, 4, 5, 6], lambda_kl=0.50,
        anchor_base_probs=anchor_base_probs, base_ctrl_probs=base_ctrl_probs, base_h21_probe=base_h21_probe,
    )
    print(
        f"  -> Arm C done in {armC['elapsed_sec']}s | train={armC['eval']['train']['correct']}/24 | "
        f"holdout={armC['eval']['holdout']['correct']}/24 (margin={armC['eval']['holdout']['mean_margin']:+.3f}) | "
        f"ctrl_DJS={armC['eval']['unseen_control_drift']['mean_d_js_bits']:.5f} | "
        f"dh21={armC['eval']['lower_stack_h21_max_l2_diff']:.3f}",
        flush=True,
    )

    print("[Entry 063b] Training Arm D (Unanchored Late L22..L26, KL=0.0)...", flush=True)
    armD = train_arm_inplace(
        mdl, tok, true_id, false_id,
        layer_indices=[22, 23, 24, 25, 26], lambda_kl=0.0,
        anchor_base_probs=anchor_base_probs, base_ctrl_probs=base_ctrl_probs, base_h21_probe=base_h21_probe,
    )
    print(
        f"  -> Arm D done in {armD['elapsed_sec']}s | train={armD['eval']['train']['correct']}/24 | "
        f"holdout={armD['eval']['holdout']['correct']}/24 (margin={armD['eval']['holdout']['mean_margin']:+.3f}) | "
        f"ctrl_DJS={armD['eval']['unseen_control_drift']['mean_d_js_bits']:.5f} | "
        f"dh21={armD['eval']['lower_stack_h21_max_l2_diff']:.1e}",
        flush=True,
    )

    base_flags = arm0["holdout"]["correct_flags"]
    mcnemar_vs_base = {
        "armB_surgical_late_kl": evaluate_surgery_pair_mcnemar(base_flags, armB["eval"]["holdout"]["correct_flags"]),
        "armC_early_control_kl": evaluate_surgery_pair_mcnemar(base_flags, armC["eval"]["holdout"]["correct_flags"]),
        "armD_unanchored_late": evaluate_surgery_pair_mcnemar(base_flags, armD["eval"]["holdout"]["correct_flags"]),
    }

    payload: dict[str, Any] = {
        "entry": "Entry 063b",
        "parent_entry": "Entry 063",
        "vault_id": 3,
        "title": "Qwen2.5-1.5B Surgical Late-Layer LoRA (Targeting the 94.4% Myth-Overwrite Circuit)",
        "seed": SEED,
        "total_elapsed_sec": round(time.perf_counter() - t_start, 2),
        "stage2_qwen15b_surgical_lora": {
            "base_model": MODEL_REPO,
            "num_layers": 28,
            "arm0_base": arm0,
            "armB_surgical_late_kl": armB,
            "armC_early_control_kl": armC,
            "armD_unanchored_late": armD,
            "mcnemar_vs_base": mcnemar_vs_base,
        },
        "constitutional": constitutional_metadata(),
    }
    payload["metrics_sha384"] = canonical_sha384(payload)

    ex_dir = REPO_ROOT / "examples" / "entry063_myth_surgery"
    omr_dir = REPO_ROOT.parent / "Operational-Metacognition-Research" / "experiments" / "entry063_myth_circuit_surgery"
    ex_dir.mkdir(parents=True, exist_ok=True)
    omr_dir.mkdir(parents=True, exist_ok=True)

    report_md = render_report_063b(payload)
    json_text = json.dumps(payload, indent=2) + "\n"
    for out_dir in (ex_dir, omr_dir):
        (out_dir / "entry063b_qwen15b_surgery_results.json").write_text(json_text, encoding="utf-8")
        (out_dir / "ENTRY063B_REPORT.md").write_text(report_md, encoding="utf-8")

    # Reseal SHA384SUMS in OMR entry063 directory covering both 063 and 063b!
    sums_lines = []
    for fname in (
        "entry063_myth_surgery_results.json",
        "ENTRY063_REPORT.md",
        "entry063b_qwen15b_surgery_results.json",
        "ENTRY063B_REPORT.md",
    ):
        fpath = omr_dir / fname
        if fpath.is_file():
            digest = hashlib.sha384(fpath.read_bytes()).hexdigest()
            sums_lines.append(f"{digest}  {fname}")
    (omr_dir / "SHA384SUMS").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    print(
        f"[Entry 063b] SEALED in {payload['total_elapsed_sec']}s | "
        f"Arm B holdout={armB['eval']['holdout']['correct']}/24 vs Base={arm0['holdout']['correct']}/24 | "
        f"McNemar p={mcnemar_vs_base['armB_surgical_late_kl']['mcnemar_exact_p']:.4f} | "
        f"metrics_sha384={payload['metrics_sha384'][:16]}...",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
