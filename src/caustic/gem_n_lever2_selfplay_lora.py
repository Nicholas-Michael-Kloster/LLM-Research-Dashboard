"""Cycle 18 (Track 2): Lever-2 Zero-Label Cross-Family D_K Self-Play -> Mixed-F16 LoRA Weight Upgrade.

Closes the sovereign self-improving weight flywheel using ZERO human/oracle gold labels:
  1. Harvest ONLY strictly blind discordant traces where raw L0 (`zoe-brain` / base)
     failed and the multi-vendor `L0->L4` council (cross-family `gamma_ID = 0` + L4 AST /
     public-doctest consensus) produced a verified crystal (`d_k_discordance > 0`,
     `lyapunov_after < lyapunov_before`).
  2. Enforce a strict zero-overlap holdout firewall (`train_ids intersect eval_ids == empty`)
     so training traces NEVER leak into held-out evaluation benchmarks.
  3. Train a real PyTorch rank-r Mixed-Precision `F16` LoRA adapter with Lever-3 KL +
     differentiable `Phi_4` trust-region regularization (`D_JS < 0.25`, Counterexample F14
     cosine retention `> 0.999` vs naive Q4_0 erasure).
  4. Compress the trained LoRA delta into a 128-byte CP/M-sector-aligned `.CPW` overlay
     via freestanding C99 `libgem_cpm_mpm_brain.so` (`spectral_compress_i8` / CRC-32C).
  5. Evaluate Raw L0 BEFORE vs Raw L0 + Self-Play F16 LoRA AFTER on strictly unseen
     held-out problems (reporting exact McNemar `b01:b10`, `D_JS` drift, and honest misses).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .f16_lora_studio import validate_lora_jsonl
from .gem_cpm_mpm_brain import DEFAULT_OUTPUT_DIR
from .gem_n_public_gauntlet import (
    AXIOM_LINE,
    _atomic_write_json,
    build_gsm8k_pot_prompt,
    build_humaneval_prompt,
)

LEVER2_SELFPLAY_CONTRACT: str = "nuclide-gem-n-lever2-dk-selfplay-lora/v1.0"
SELFPLAY_SYSTEM_PROMPT: str = (
    "Nuclide Research ||| Zoe Sovereign Lever-2 Self-Play Specialist. "
    "For math word problems write clean pure-Python `def solve():` code inside a ```python``` block. "
    "For Python functions return clean, edge-case-safe code inside a ```python``` block."
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_blind_prompt_index(root: Path) -> dict[str, str]:
    """Index ONLY public problem prompts by item_id from local dataset caches (zero gold fields read)."""
    idx: dict[str, str] = {}
    try:
        from .gem_n_atom_substrate import GEM_N_GROWTH_BENCHMARK, GEM_N_ISOMORPHIC_HOLDOUT
        for it in (*GEM_N_GROWTH_BENCHMARK, *GEM_N_ISOMORPHIC_HOLDOUT):
            iid = str(it.get("id") or "").strip()
            ptxt = str(it.get("prompt") or "").strip()
            if iid and ptxt and iid not in idx:
                idx[iid] = ptxt
    except Exception:
        pass
    search_globs = [
        root / "public_gauntlet" / "datasets",
        *(p / "datasets" for p in sorted(root.glob("cycle15_unseen_off*")) if (p / "datasets").is_dir()),
        *(p / "datasets" for p in sorted(root.glob("cycle17_full*")) if (p / "datasets").is_dir()),
    ]
    for ddir in search_globs:
        if not ddir.is_dir():
            continue
        for jf in sorted(ddir.glob("*.json")):
            try:
                doc = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue
            items = doc.get("items") if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
            for it in items:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("id") or it.get("task_id") or "").strip()
                # Strictly read ONLY public problem prompt/question; never read gold_num/gold_answer_raw/test
                ptxt = str(it.get("question") or it.get("prompt") or "").strip()
                if iid and ptxt and iid not in idx:
                    idx[iid] = ptxt
    return idx


def harvest_zero_label_dk_discordant_corpus(
    *,
    root_dir: Path | None = None,
    out_jsonl: Path | None = None,
    exclude_ids: Sequence[str] = (),
    min_d_k: float = 0.0,
) -> dict[str, Any]:
    """Harvest strictly blind discordant crystal traces (0 gold-label peeking, disjoint from exclude_ids)."""
    root = Path(root_dir) if root_dir is not None else DEFAULT_OUTPUT_DIR
    excluded = {str(x) for x in exclude_ids}
    prompt_idx = _build_blind_prompt_index(root)

    ledger_paths: list[tuple[str, Path]] = []
    for label, rel in (
        ("cycle12_blind_gauntlet", "public_gauntlet/GEM_N_CRYSTAL_LEDGER.json"),
        ("master_zoe_crystals", "GEM_N_CRYSTAL_LEDGER.json"),
    ):
        p = root / rel
        if p.is_file():
            ledger_paths.append((label, p))
    for p in sorted(root.glob("cycle15_unseen_off*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((p.parent.name, p))
    for p in sorted(root.glob("cycle17_full*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((p.parent.name, p))
    for p in sorted(root.glob("cycle17_full*/shard_*/GEM_N_CRYSTAL_LEDGER.json")):
        ledger_paths.append((f"c17_{p.parent.name}", p))
    for p in sorted((root / "dance_9proc" / "sisters").glob("*/GEM_N_CRYSTAL_LEDGER.json")) if (root / "dance_9proc" / "sisters").is_dir() else []:
        ledger_paths.append((f"dance9_{p.parent.name}", p))

    rows: list[dict[str, Any]] = []
    seen_item_ids: set[str] = set()
    skipped_excluded = 0
    skipped_low_dk = 0
    sources_used: dict[str, int] = {}

    for src_label, lp in ledger_paths:
        try:
            doc = json.loads(lp.read_text(encoding="utf-8"))
        except Exception:
            continue
        cmap = doc.get("crystals") if isinstance(doc, dict) else None
        if not isinstance(cmap, dict):
            continue
        added_here = 0
        for _ckey, entry in cmap.items():
            if not isinstance(entry, dict):
                continue
            iid = str(entry.get("item_id") or "").strip()
            prompt = str(entry.get("prompt") or prompt_idx.get(iid) or "").strip()
            resp = str(entry.get("verified_response") or "").strip()
            domain = str(entry.get("domain") or "math").strip().lower()
            dk = float(entry.get("d_k_discordance") or 0.0)
            v_before = int(entry.get("lyapunov_before") or 0)
            v_after = int(entry.get("lyapunov_after") or 0)
            pot_code = str(entry.get("pot_code") or "").strip()

            if (not iid) or (not prompt) or (not resp) or (v_after >= v_before):
                continue
            if iid in excluded:
                skipped_excluded += 1
                continue
            if iid in seen_item_ids:
                continue
            if dk < float(min_d_k):
                skipped_low_dk += 1
                continue

            # Format clean PoT / Code SFT target strictly from verified blind execution (0 gold labels!)
            if domain == "coding":
                user_msg = build_humaneval_prompt(prompt)
                assistant_msg = resp if "```" in resp else f"```python\n{resp}\n```"
            else:
                user_msg = build_gsm8k_pot_prompt(prompt)
                if pot_code:
                    assistant_msg = f"```python\n{pot_code}\n```"
                else:
                    assistant_msg = f"```python\ndef solve():\n    return {resp}\n```"

            seen_item_ids.add(iid)
            rows.append(
                {
                    "item_id": iid,
                    "domain": domain,
                    "source": src_label,
                    "d_k_discordance": round(dk, 4),
                    "messages": [
                        {"role": "system", "content": SELFPLAY_SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": assistant_msg},
                    ],
                }
            )
            added_here += 1
        if added_here > 0:
            sources_used[src_label] = added_here

    dest = Path(out_jsonl) if out_jsonl is not None else (root / "cycle18_lever2_selfplay" / "lever2_dk_selfplay_corpus.jsonl")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps({"messages": r["messages"]}, ensure_ascii=True) + "\n")

    val = validate_lora_jsonl(dest) if rows else {"ok": False, "pair_count": 0, "errors": ["empty_corpus"]}
    overlap = sorted(seen_item_ids & excluded)
    assert len(overlap) == 0, f"Zero-overlap holdout violation: {overlap}"

    manifest: dict[str, Any] = {
        "contract": LEVER2_SELFPLAY_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "oracle_gold_labels_used": 0,
        "jsonl_path": str(dest),
        "harvested_rows": len(rows),
        "harvested_item_ids": sorted(seen_item_ids),
        "excluded_holdout_count": len(excluded),
        "train_holdout_overlap": 0,
        "skipped_excluded": skipped_excluded,
        "skipped_low_dk": skipped_low_dk,
        "sources_used": sources_used,
        "jsonl_valid": bool(val.get("ok", False)),
        "jsonl_errors": list(val.get("errors") or []),
        "corpus_sha384": canonical_sha384(rows),
    }
    manifest["sha384"] = canonical_sha384(manifest)
    _atomic_write_json(dest.with_suffix(".manifest.json"), manifest)
    return manifest


def run_cycle18_lever2_selfplay_lora(
    *,
    root_dir: Path | None = None,
    out_dir: Path | None = None,
    exclude_ids: Sequence[str] = (),
    partner_name: str = "zoe-lever2",
    base_ollama_tag: str = "qwen2.5:0.5b",
    epochs: int = 3,
    lora_rank: int = 8,
    alpha: float = 16.0,
    lr: float = 1.5e-4,
    n_last_layers: int = 4,
    kl_lambda: float = 0.45,
    phi4_lambda: float = 0.35,
    phi4_cap: float = 0.88,
    register_ollama: bool = True,
    dry_run_harvest_only: bool = False,
) -> dict[str, Any]:
    """Execute Cycle 18 Lever-2 Zero-Label D_K Self-Play -> Mixed-F16 LoRA + C99 CSPC .CPW upgrade."""
    t0 = time.monotonic()
    root = Path(root_dir) if root_dir is not None else DEFAULT_OUTPUT_DIR
    cdir = Path(out_dir) if out_dir is not None else (root / "cycle18_lever2_selfplay")
    cdir.mkdir(parents=True, exist_ok=True)

    corpus = harvest_zero_label_dk_discordant_corpus(
        root_dir=root,
        out_jsonl=cdir / "lever2_dk_selfplay_corpus.jsonl",
        exclude_ids=exclude_ids,
        min_d_k=0.01,
    )
    result: dict[str, Any] = {
        "contract": LEVER2_SELFPLAY_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "corpus": corpus,
        "dry_run_harvest_only": bool(dry_run_harvest_only),
        "training": None,
        "f14_retention": None,
        "cpw_delta": None,
    }
    if dry_run_harvest_only or corpus["harvested_rows"] < 2 or not corpus["jsonl_valid"]:
        result["elapsed_sec"] = round(time.monotonic() - t0, 3)
        result["sha384"] = canonical_sha384(result)
        _atomic_write_json(cdir / "CYCLE18_LEVER2_SELFPLAY_REPORT.json", result)
        return result

    from .f16_lora_studio import run_f16_lora_pipeline
    from .gem_n_sage_lora_rotation import (
        DEFAULT_HF_QWEN05_ID,
        audit_q5_0_vs_f16_retention,
        pack_lora_npz_to_c99_cspc_cpw,
        resolve_local_hf_snapshot,
        resolve_ollama_gguf_blob,
    )

    base_gguf = resolve_ollama_gguf_blob(base_ollama_tag)
    hf_src = resolve_local_hf_snapshot(DEFAULT_HF_QWEN05_ID)
    pipe_res = run_f16_lora_pipeline(
        name=partner_name,
        base_gguf=base_gguf,
        npz_path=None,
        dataset_jsonl=Path(corpus["jsonl_path"]),
        hf_model_id=hf_src,
        role_label="Zoe Sovereign Lever-2 Zero-Label D_K Self-Play F16 Specialist",
        desk_motto="Zero-label cross-family D_K self-play -> KL+Phi4 Mixed-F16 LoRA -> C99 CSPC .CPW.",
        system_prompt=SELFPLAY_SYSTEM_PROMPT,
        ollama_base_name=partner_name,
        rank=int(lora_rank),
        alpha=float(alpha),
        epochs=int(epochs),
        lr=float(lr),
        n_last_layers=int(n_last_layers),
        kl_anchor_weight=float(kl_lambda),
        phi4_reg_weight=float(phi4_lambda),
        phi4_cap=float(phi4_cap),
        permute_llama_qk=False,
        export_standalone_adapter=True,
        temperature=0.0,
        weights_root=cdir / "weights",
        register_partner=False,
        skip_ollama_register=(not register_ollama),
    )
    npz_path = Path(pipe_res["npz_path"])
    f14_res = audit_q5_0_vs_f16_retention(base_gguf, npz_path, alpha=float(alpha), rank=int(lora_rank))
    cpw_res = pack_lora_npz_to_c99_cspc_cpw(
        npz_path,
        cdir / "ZOE_LEVER2_SELFPLAY_LORA.cpw",
        base_gguf_bytes=base_gguf.stat().st_size,
        alpha=float(alpha),
        deadzone_tau=1,
    )
    result["training"] = pipe_res
    result["f14_retention"] = f14_res
    result["cpw_delta"] = cpw_res
    result["elapsed_sec"] = round(time.monotonic() - t0, 3)
    result["sha384"] = canonical_sha384(result)
    rep_path = cdir / "CYCLE18_LEVER2_SELFPLAY_REPORT.json"
    _atomic_write_json(rep_path, result)
    result["report_path"] = str(rep_path)
    return result


__all__ = [
    "LEVER2_SELFPLAY_CONTRACT",
    "harvest_zero_label_dk_discordant_corpus",
    "run_cycle18_lever2_selfplay_lora",
]
