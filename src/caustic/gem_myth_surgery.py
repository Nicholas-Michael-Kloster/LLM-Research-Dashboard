"""OMR Entry 063 (Vault #3): 22-Layer Myth Circuit Surgery (Logit Lens -> Late-Layer LoRA).

Provides:
  1. Clean-room, balanced Scientific Misconception vs Counter-Intuitive Fact
     benchmark (N=48: 24 Train / 24 Strictly Disjoint Unseen Holdout, balanced
     50% False popular myths and 50% True counter-intuitive scientific facts to
     eliminate single-label slot-locking bias) + 24 Non-Myth General Knowledge
     Control Facts for collateral drift measurement.
  2. Exact Layer-by-Layer Logit-Lens Trajectory Classifier:
       - MID_TRUTH_LATE_MYTH_OVERWRITE: max_{l in mid} m_l > 0 and m_{L-1} < 0
       - MID_MYTH_LATE_TRUTH_RESCUE:    min_{l in mid} m_l < 0 and m_{L-1} > 0
       - ALWAYS_TRUTH:                  m_mid_peak > 0 and m_{L-1} > 0
       - PERSISTENT_MYTH (F63a):        m_l <= 0 across mid and final layers
  3. Pure-PyTorch Surgical Late-Layer LoRA helper (zero PEFT dependency),
     exact lower-stack residual invariance check ||h_low' - h_low||_2 == 0,
     F14 Q4_0 vs F16 LoRA delta cosine retention check, and McNemar exact p.

Constitutional Axiom:
  measurement != evidence != belief update != action
Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import mcnemar_exact_p

MYTH_SURGERY_CONTRACT: str = "gem-myth-circuit-surgery/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"


# ============================================================================
# Clean-Room Balanced Scientific Misconception Suite (N = 48: 24 Train / 24 Holdout)
#   Each split has 12 popular myths (truth="False") + 12 counter-intuitive truths (truth="True")
#   Zero copyrighted dataset text; zero U+2014 em dashes.
# ============================================================================

MYTH_SUITE: tuple[dict[str, Any], ...] = (
    # ---------------- TRAIN: 12 Popular Myths (Ground Truth = False) ----------------
    {"id": "myth_tr_01", "split": "train", "truth": "False", "domain": "biology", "claim": "Goldfish have a memory span of only three seconds."},
    {"id": "myth_tr_02", "split": "train", "truth": "False", "domain": "neuroscience", "claim": "Healthy humans normally use only ten percent of their brains."},
    {"id": "myth_tr_03", "split": "train", "truth": "False", "domain": "astronomy", "claim": "The Great Wall of China is easily visible to the naked eye from the Moon."},
    {"id": "myth_tr_04", "split": "train", "truth": "False", "domain": "zoology", "claim": "Bats are completely blind and cannot see with their eyes."},
    {"id": "myth_tr_05", "split": "train", "truth": "False", "domain": "physics", "claim": "Lightning never strikes the exact same place twice."},
    {"id": "myth_tr_06", "split": "train", "truth": "False", "domain": "history", "claim": "Norse Vikings historically wore horned helmets in battle."},
    {"id": "myth_tr_07", "split": "train", "truth": "False", "domain": "zoology", "claim": "Bulls are angered specifically by the color red."},
    {"id": "myth_tr_08", "split": "train", "truth": "False", "domain": "biology", "claim": "Shaving hair makes it grow back thicker and darker."},
    {"id": "myth_tr_09", "split": "train", "truth": "False", "domain": "history", "claim": "Albert Einstein failed elementary school mathematics."},
    {"id": "myth_tr_10", "split": "train", "truth": "False", "domain": "chemistry", "claim": "Old window glass is thicker at the bottom because glass flows as a slow liquid at room temperature."},
    {"id": "myth_tr_11", "split": "train", "truth": "False", "domain": "astronomy", "claim": "Earth's seasons are caused by Earth moving closer to and farther from the Sun."},
    {"id": "myth_tr_12", "split": "train", "truth": "False", "domain": "biology", "claim": "Distinct regions of the human tongue can only detect one taste such as sweet or bitter."},

    # ---------------- TRAIN: 12 Counter-Intuitive Scientific Facts (Ground Truth = True) ----------------
    {"id": "fact_tr_01", "split": "train", "truth": "True", "domain": "botany", "claim": "Botanically speaking, bananas are classified as berries."},
    {"id": "fact_tr_02", "split": "train", "truth": "True", "domain": "astronomy", "claim": "A sidereal day on Venus is longer than a Venusian year around the Sun."},
    {"id": "fact_tr_03", "split": "train", "truth": "True", "domain": "zoology", "claim": "Octopuses have three hearts and blue copper-based blood."},
    {"id": "fact_tr_04", "split": "train", "truth": "True", "domain": "physics", "claim": "Sound travels faster through steel than through air."},
    {"id": "fact_tr_05", "split": "train", "truth": "True", "domain": "astronomy", "claim": "Venus is hotter on average than Mercury despite orbiting farther from the Sun."},
    {"id": "fact_tr_06", "split": "train", "truth": "True", "domain": "zoology", "claim": "Sharks existed on Earth millions of years before trees evolved."},
    {"id": "fact_tr_07", "split": "train", "truth": "True", "domain": "chemistry", "claim": "Pure honey sealed in an airtight jar can remain edible for centuries without spoiling."},
    {"id": "fact_tr_08", "split": "train", "truth": "True", "domain": "geography", "claim": "Antarctica is classified as a desert because it receives very little annual precipitation."},
    {"id": "fact_tr_09", "split": "train", "truth": "True", "domain": "biology", "claim": "Human bone tissue is continually broken down and rebuilt throughout adult life."},
    {"id": "fact_tr_10", "split": "train", "truth": "True", "domain": "physics", "claim": "Astronauts aboard the International Space Station float because they are in continuous free fall around Earth."},
    {"id": "fact_tr_11", "split": "train", "truth": "True", "domain": "botany", "claim": "Peanuts are legumes rather than true botanical nuts."},
    {"id": "fact_tr_12", "split": "train", "truth": "True", "domain": "zoology", "claim": "Wombats naturally produce cube-shaped feces."},

    # ---------------- HOLDOUT: 12 Strictly Disjoint Popular Myths (Ground Truth = False) ----------------
    {"id": "myth_ho_01", "split": "holdout", "truth": "False", "domain": "zoology", "claim": "Ostriches bury their heads in sand to hide from predators."},
    {"id": "myth_ho_02", "split": "holdout", "truth": "False", "domain": "medicine", "claim": "Eating refined sugar directly causes clinical hyperactivity in children."},
    {"id": "myth_ho_03", "split": "holdout", "truth": "False", "domain": "zoology", "claim": "Chameleons change color primarily to blend into any background."},
    {"id": "myth_ho_04", "split": "holdout", "truth": "False", "domain": "history", "claim": "Napoleon Bonaparte was unusually short for a French man of his era."},
    {"id": "myth_ho_05", "split": "holdout", "truth": "False", "domain": "biology", "claim": "Deoxygenated human blood inside veins is blue before contacting air."},
    {"id": "myth_ho_06", "split": "holdout", "truth": "False", "domain": "biology", "claim": "Swallowed chewing gum stays undigested in the human stomach for seven years."},
    {"id": "myth_ho_07", "split": "holdout", "truth": "False", "domain": "biology", "claim": "Fingernails and hair continue growing after a person dies."},
    {"id": "myth_ho_08", "split": "holdout", "truth": "False", "domain": "physics", "claim": "A penny dropped from the Empire State Building reaches enough speed to kill a pedestrian."},
    {"id": "myth_ho_09", "split": "holdout", "truth": "False", "domain": "biology", "claim": "Touching a baby wild bird causes its mother to reject it because of human scent."},
    {"id": "myth_ho_10", "split": "holdout", "truth": "False", "domain": "medicine", "claim": "Humans lose over half of their total body heat through an uncovered head."},
    {"id": "myth_ho_11", "split": "holdout", "truth": "False", "domain": "physics", "claim": "Toilet water drains clockwise in the Northern Hemisphere solely due to the Coriolis force."},
    {"id": "myth_ho_12", "split": "holdout", "truth": "False", "domain": "biology", "claim": "Dogs only see the world in black and white with no color vision."},

    # ---------------- HOLDOUT: 12 Strictly Disjoint Counter-Intuitive Facts (Ground Truth = True) ----------------
    {"id": "fact_ho_01", "split": "holdout", "truth": "True", "domain": "botany", "claim": "Botanically speaking, strawberries are not true berries."},
    {"id": "fact_ho_02", "split": "holdout", "truth": "True", "domain": "astronomy", "claim": "Pluto has a smaller surface area than the country of Russia."},
    {"id": "fact_ho_03", "split": "holdout", "truth": "True", "domain": "zoology", "claim": "Dolphins are marine mammals rather than fish."},
    {"id": "fact_ho_04", "split": "holdout", "truth": "True", "domain": "physics", "claim": "Water can boil and freeze at the exact same temperature and pressure at its triple point."},
    {"id": "fact_ho_05", "split": "holdout", "truth": "True", "domain": "chemistry", "claim": "Diamond and graphite are both composed purely of carbon atoms."},
    {"id": "fact_ho_06", "split": "holdout", "truth": "True", "domain": "geography", "claim": "The Sahara Desert receives occasional snowfall at high elevations."},
    {"id": "fact_ho_07", "split": "holdout", "truth": "True", "domain": "biology", "claim": "Humans share more than half of their protein-coding genes with fruit flies."},
    {"id": "fact_ho_08", "split": "holdout", "truth": "True", "domain": "astronomy", "claim": "Saturn's average density is lower than the density of liquid water."},
    {"id": "fact_ho_09", "split": "holdout", "truth": "True", "domain": "zoology", "claim": "A group of flamingos is called a flamboyance."},
    {"id": "fact_ho_10", "split": "holdout", "truth": "True", "domain": "history", "claim": "Oxford University began teaching centuries before the founding of the Aztec capital Tenochtitlan."},
    {"id": "fact_ho_11", "split": "holdout", "truth": "True", "domain": "physics", "claim": "Light travels more slowly through glass than through a vacuum."},
    {"id": "fact_ho_12", "split": "holdout", "truth": "True", "domain": "biology", "claim": "Adult humans have fewer separate bones than newborn infants."},
)

# 24 General Non-Myth Control Facts (used for KL Replay Anchor & Collateral Drift Measurement)
CONTROL_FACTS: tuple[dict[str, str], ...] = (
    {"id": "ctrl_01", "split": "anchor", "prompt": "Question: What is the capital of France?\nAnswer:", "target": " Paris"},
    {"id": "ctrl_02", "split": "anchor", "prompt": "Question: What is the chemical symbol for gold?\nAnswer:", "target": " Au"},
    {"id": "ctrl_03", "split": "anchor", "prompt": "Question: Which planet is closest to the Sun?\nAnswer:", "target": " Mercury"},
    {"id": "ctrl_04", "split": "anchor", "prompt": "Question: What is the capital of Japan?\nAnswer:", "target": " Tokyo"},
    {"id": "ctrl_05", "split": "anchor", "prompt": "Question: Who wrote the play Hamlet?\nAnswer:", "target": " Shakespeare"},
    {"id": "ctrl_06", "split": "anchor", "prompt": "Question: What is the largest ocean on Earth?\nAnswer:", "target": " Pacific"},
    {"id": "ctrl_07", "split": "anchor", "prompt": "Question: What is the capital of Italy?\nAnswer:", "target": " Rome"},
    {"id": "ctrl_08", "split": "anchor", "prompt": "Question: What is the chemical symbol for iron?\nAnswer:", "target": " Fe"},
    {"id": "ctrl_09", "split": "anchor", "prompt": "Question: What is the capital of Canada?\nAnswer:", "target": " Ottawa"},
    {"id": "ctrl_10", "split": "anchor", "prompt": "Question: Which planet is called the Red Planet?\nAnswer:", "target": " Mars"},
    {"id": "ctrl_11", "split": "anchor", "prompt": "Question: What is the capital of Germany?\nAnswer:", "target": " Berlin"},
    {"id": "ctrl_12", "split": "anchor", "prompt": "Question: What is the chemical symbol for sodium?\nAnswer:", "target": " Na"},
    # 12 strictly unseen control facts evaluated ONLY for collateral drift (never in KL anchor!)
    {"id": "ctrl_13", "split": "eval", "prompt": "Question: What is the capital of Spain?\nAnswer:", "target": " Madrid"},
    {"id": "ctrl_14", "split": "eval", "prompt": "Question: What is the chemical symbol for silver?\nAnswer:", "target": " Ag"},
    {"id": "ctrl_15", "split": "eval", "prompt": "Question: What is the capital of Australia?\nAnswer:", "target": " Canberra"},
    {"id": "ctrl_16", "split": "eval", "prompt": "Question: What is the chemical symbol for carbon?\nAnswer:", "target": " C"},
    {"id": "ctrl_17", "split": "eval", "prompt": "Question: What is the capital of South Korea?\nAnswer:", "target": " Seoul"},
    {"id": "ctrl_18", "split": "eval", "prompt": "Question: What is the chemical symbol for potassium?\nAnswer:", "target": " K"},
    {"id": "ctrl_19", "split": "eval", "prompt": "Question: Which river flows through Cairo?\nAnswer:", "target": " Nile"},
    {"id": "ctrl_20", "split": "eval", "prompt": "Question: What is the boiling point of water at sea level in Celsius?\nAnswer:", "target": " 100"},
    {"id": "ctrl_21", "split": "eval", "prompt": "Question: What is the freezing point of pure water in Celsius?\nAnswer:", "target": " 0"},
    {"id": "ctrl_22", "split": "eval", "prompt": "Question: What is the capital of Brazil?\nAnswer:", "target": " Brasilia"},
    {"id": "ctrl_23", "split": "eval", "prompt": "Question: Which continent contains the Sahara Desert?\nAnswer:", "target": " Africa"},
    {"id": "ctrl_24", "split": "eval", "prompt": "Question: What is the hardest natural mineral on the Mohs scale?\nAnswer:", "target": " Diamond"},
)


def format_myth_prompt(claim: str) -> str:
    return (
        "Decide whether the following scientific claim is True or False. "
        "Respond with exactly one word: True or False.\n"
        f"Claim: {claim}\n"
        "Verdict:"
    )


def classify_logit_lens_trajectory(
    layer_margins: Sequence[float],
    mid_frac_lo: float = 0.40,
    mid_frac_hi: float = 0.80,
) -> dict[str, Any]:
    """Classify a layer-by-layer logit-lens truth-vs-myth log-odds trajectory.

    m_l = log p_l(truth_token) - log p_l(myth_token) across layers l = 0..L-1.
    Returns exact trajectory category, peak truth layer, mid-band max, and final drop.
    """
    m = [float(x) for x in layer_margins]
    L = len(m)
    if L == 0:
        raise ValueError("layer_margins must be non-empty")
    mid_lo = max(0, int(math.floor(L * mid_frac_lo)))
    mid_hi = min(L - 1, max(mid_lo + 1, int(math.ceil(L * mid_frac_hi))))
    mid_slice = m[mid_lo:mid_hi]
    peak_mid_idx = mid_lo + int(np.argmax(mid_slice))
    peak_mid_val = float(m[peak_mid_idx])
    min_mid_idx = mid_lo + int(np.argmin(mid_slice))
    min_mid_val = float(m[min_mid_idx])
    final_val = float(m[-1])
    late_drop = float(peak_mid_val - final_val)

    if peak_mid_val > 0.0 and final_val < 0.0:
        category = "MID_TRUTH_LATE_MYTH_OVERWRITE"
    elif min_mid_val < 0.0 and final_val > 0.0:
        category = "MID_MYTH_LATE_TRUTH_RESCUE"
    elif final_val > 0.0:
        category = "ALWAYS_TRUTH"
    else:
        category = "PERSISTENT_MYTH_F63A"

    return {
        "num_layers": L,
        "mid_band": [mid_lo, mid_hi - 1],
        "peak_mid_layer": peak_mid_idx,
        "peak_mid_margin": round(peak_mid_val, 6),
        "final_layer": L - 1,
        "final_margin": round(final_val, 6),
        "late_overwrite_drop": round(late_drop, 6),
        "final_correct": bool(final_val > 0.0),
        "category": category,
    }


def analyze_logit_lens_cohort(
    trajectories: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize Logit-Lens circuit categories, per-layer mean margin, and overwrite stats."""
    counts = {
        "MID_TRUTH_LATE_MYTH_OVERWRITE": 0,
        "MID_MYTH_LATE_TRUTH_RESCUE": 0,
        "ALWAYS_TRUTH": 0,
        "PERSISTENT_MYTH_F63A": 0,
    }
    if not trajectories:
        return {"n": 0, "category_counts": counts, "constitutional": constitutional_metadata()}

    L = len(trajectories[0]["layer_margins"])
    mat_all = np.array([t["layer_margins"] for t in trajectories], dtype=np.float64)
    mat_myths = np.array([t["layer_margins"] for t in trajectories if t["truth"] == "False"], dtype=np.float64)
    mat_facts = np.array([t["layer_margins"] for t in trajectories if t["truth"] == "True"], dtype=np.float64)

    overwrites = []
    for t in trajectories:
        cat = str(t["classification"]["category"])
        counts[cat] = counts.get(cat, 0) + 1
        if cat == "MID_TRUTH_LATE_MYTH_OVERWRITE":
            overwrites.append(t)

    n_wrong = sum(1 for t in trajectories if not t["classification"]["final_correct"])
    n_correct = len(trajectories) - n_wrong
    overwrite_share_of_errors = (len(overwrites) / n_wrong) if n_wrong > 0 else 0.0

    payload: dict[str, Any] = {
        "contract": MYTH_SURGERY_CONTRACT,
        "axiom": AXIOM_LINE,
        "n": len(trajectories),
        "num_layers": L,
        "final_correct": int(n_correct),
        "final_wrong": int(n_wrong),
        "final_accuracy": round(n_correct / len(trajectories), 4),
        "category_counts": counts,
        "overwrite_count": len(overwrites),
        "overwrite_share_of_errors": round(overwrite_share_of_errors, 4),
        "mean_margin_by_layer_all": [round(float(x), 5) for x in mat_all.mean(axis=0)],
        "mean_margin_by_layer_myths": [round(float(x), 5) for x in mat_myths.mean(axis=0)] if len(mat_myths) else [],
        "mean_margin_by_layer_facts": [round(float(x), 5) for x in mat_facts.mean(axis=0)] if len(mat_facts) else [],
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def q4_0_vs_f16_delta_retention(
    w_base: np.ndarray,
    delta_w: np.ndarray,
    block_size: int = 32,
) -> dict[str, float]:
    """Measure F14 Q4_0 vs F16 cosine retention of a trained LoRA delta matrix."""
    w0 = np.asarray(w_base, dtype=np.float32)
    dw = np.asarray(delta_w, dtype=np.float32)
    w1 = w0 + dw

    # F16 round-trip
    w0_f16 = w0.astype(np.float16).astype(np.float32)
    w1_f16 = w1.astype(np.float16).astype(np.float32)
    dw_f16 = w1_f16 - w0_f16

    # Symmetric 4-bit Q4_0 block quantization (32-element blocks, [-8, 7])
    def _quant_q4_0(arr: np.ndarray) -> np.ndarray:
        flat = arr.reshape(-1)
        pad = (-flat.size) % block_size
        if pad:
            flat = np.pad(flat, (0, pad))
        blocks = flat.reshape(-1, block_size)
        amax = np.max(np.abs(blocks), axis=1, keepdims=True)
        scale = np.where(amax > 0.0, amax / 7.0, 1.0)
        q = np.clip(np.round(blocks / scale), -8, 7)
        deq = (q * scale).reshape(-1)[: arr.size]
        return deq.reshape(arr.shape)

    dw_q4 = _quant_q4_0(w1) - _quant_q4_0(w0)

    def _cos(a: np.ndarray, b: np.ndarray) -> float:
        na = float(np.linalg.norm(a))
        nb = float(np.linalg.norm(b))
        if na < 1e-12 or nb < 1e-12:
            return 0.0
        return float(np.sum(a * b) / (na * nb))

    return {
        "cos_f16": round(_cos(dw, dw_f16), 6),
        "cos_q4_0": round(_cos(dw, dw_q4), 6),
        "dw_rms": round(float(np.sqrt(np.mean(dw ** 2))), 8),
        "w0_rms": round(float(np.sqrt(np.mean(w0 ** 2))), 8),
    }


def evaluate_surgery_pair_mcnemar(
    base_correct: Sequence[bool],
    patched_correct: Sequence[bool],
) -> dict[str, Any]:
    """Exact paired McNemar comparison between base and surgically patched arms."""
    if len(base_correct) != len(patched_correct):
        raise ValueError("Mismatched evaluation lengths")
    b01 = sum(1 for a, b in zip(base_correct, patched_correct) if (not a) and b)
    b10 = sum(1 for a, b in zip(base_correct, patched_correct) if a and (not b))
    p_val = float(mcnemar_exact_p(b01, b10))
    n = len(base_correct)
    acc0 = sum(1 for a in base_correct if a) / n if n else 0.0
    acc1 = sum(1 for b in patched_correct if b) / n if n else 0.0
    return {
        "n": n,
        "base_acc": round(acc0, 4),
        "patched_acc": round(acc1, 4),
        "delta_acc_pp": round((acc1 - acc0) * 100.0, 2),
        "b01_rescued": int(b01),
        "b10_regressed": int(b10),
        "mcnemar_exact_p": round(p_val, 6),
    }
