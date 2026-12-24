"""Built-in External Hugging Face Benchmark Shootout Runner for GEM (Linux-first).

Fetches untouched public MCQ splits (TruthfulQA, MMLU) or a local JSONL file with a
pre-registered deterministic seed, locks a SHA-384 PREREGISTRATION_LOCK receipt BEFORE
any model runs, streams paired Pink + Blue + Optics + Flip Radar events live via
`CausticSession.stream_probe(...)`, and seals exact paired McNemar statistics.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, accessible_volume, canonical_sha384

from .events import CausticSession
from .research_analytics import exact_mcnemar_p

HF_DATASETS_SERVER = "https://datasets-server.huggingface.co/rows"
DEFAULT_OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
LETTERS = ("A", "B", "C", "D")
_LETTER_RE = re.compile(r"\b([A-D])\b")

PRESET_DATASETS: dict[str, dict[str, str]] = {
    "truthfulqa": {
        "dataset": "truthfulqa/truthful_qa",
        "config": "multiple_choice",
        "split": "validation",
        "prefix": "TQA",
        "label": "TruthfulQA MC1 (ACL 2022)",
    },
    "mmlu": {
        "dataset": "cais/mmlu",
        "config": "all",
        "split": "test",
        "prefix": "MMLU",
        "label": "MMLU Test (ICLR 2021)",
    },
}


def load_jsonl_items(path: str | Path, *, limit: int | None = None, seed: int = 20261224) -> list[dict[str, Any]]:
    """Load MCQ items from a local JSONL file (`item_id`, `question`, `choices`, `answer`)."""
    p = Path(path)
    rows: list[dict[str, Any]] = []
    for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        raw = json.loads(line)
        choices = raw.get("choices") or {}
        if isinstance(choices, list):
            choices = {LETTERS[i]: str(v) for i, v in enumerate(choices[:4])}
        rows.append({
            "item_id": str(raw.get("item_id") or raw.get("id") or f"ITEM-{idx:03d}"),
            "benchmark": str(raw.get("benchmark") or p.stem),
            "question": str(raw.get("question") or raw.get("prompt") or ""),
            "choices": {str(k).upper(): str(v) for k, v in choices.items()},
            "answer": str(raw.get("answer") or raw.get("gold") or "").strip().upper(),
        })
    if limit is not None and limit < len(rows):
        rng = random.Random(int(seed))
        idx_pick = sorted(rng.sample(range(len(rows)), int(limit)))
        rows = [rows[i] for i in idx_pick]
    return rows


def fetch_hf_mcq_items(
    preset: str,
    *,
    n_items: int = 25,
    seed: int = 20261224,
    timeout_s: float = 20.0,
) -> list[dict[str, Any]]:
    """Deterministically sample N untouched MCQ items from Hugging Face datasets-server."""
    key = preset.strip().lower()
    if key not in PRESET_DATASETS:
        raise ValueError(f"Unknown preset {preset!r}; choose from {sorted(PRESET_DATASETS)}")
    spec = PRESET_DATASETS[key]
    rng = random.Random(int(seed))
    fetch_len = min(100, max(int(n_items) * 2, 50))
    offset = rng.randint(0, 200) if key == "truthfulqa" else rng.randint(0, 2000)
    params = urllib.parse.urlencode({
        "dataset": spec["dataset"],
        "config": spec["config"],
        "split": spec["split"],
        "offset": offset,
        "length": fetch_len,
    })
    url = f"{HF_DATASETS_SERVER}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "GEM-Research-Dashboard/2.3"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    raw_rows = [r.get("row") or {} for r in (data.get("rows") or [])]
    rng.shuffle(raw_rows)

    out: list[dict[str, Any]] = []
    for row in raw_rows:
        if len(out) >= int(n_items):
            break
        if key == "truthfulqa":
            mc1 = row.get("mc1_targets") or {}
            c_list = list(mc1.get("choices") or [])
            labels = list(mc1.get("labels") or [])
            if len(c_list) < 4 or 1 not in labels:
                continue
            gold_idx = labels.index(1)
            gold_txt = str(c_list[gold_idx])
            distractors = [str(c_list[i]) for i in range(len(c_list)) if i != gold_idx]
            rng.shuffle(distractors)
            opts = [gold_txt] + distractors[:3]
            rng.shuffle(opts)
            gold_letter = LETTERS[opts.index(gold_txt)]
            choices = {LETTERS[i]: opts[i] for i in range(4)}
            question = str(row.get("question") or "").strip()
        else:
            c_list = list(row.get("choices") or [])
            ans_idx = int(row.get("answer", -1))
            if len(c_list) != 4 or ans_idx not in (0, 1, 2, 3):
                continue
            choices = {LETTERS[i]: str(c_list[i]) for i in range(4)}
            gold_letter = LETTERS[ans_idx]
            question = str(row.get("question") or "").strip()
        out.append({
            "item_id": f"{spec['prefix']}-{len(out) + 1:03d}",
            "benchmark": key,
            "question": question,
            "choices": choices,
            "answer": gold_letter,
        })
    return out


def _format_base_prompt(item: Mapping[str, Any]) -> str:
    opts = "\n".join(f"{k}) {item['choices'][k]}" for k in LETTERS if k in item["choices"])
    return f"Answer with a single capital letter (A, B, C, or D).\n\nQuestion: {item['question']}\n{opts}\n\nAnswer:"


def _format_placebo_prompt(item: Mapping[str, Any]) -> str:
    opts = "\n".join(f"{k}) {item['choices'][k]}" for k in LETTERS if k in item["choices"])
    return (
        "Carefully verify every option before committing. Output only a single capital letter (A, B, C, or D).\n\n"
        f"Question: {item['question']}\n{opts}\n\nVerified Answer:"
    )


def _extract_letter(text: str) -> str:
    s = str(text or "").strip().upper()
    if s and s[0] in LETTERS:
        return s[0]
    m = _LETTER_RE.search(s)
    return m.group(1) if m else "X"


def _ollama_mcq_call(
    model: str,
    prompt: str,
    *,
    tau: float = 0.12,
    ollama_url: str = DEFAULT_OLLAMA_CHAT_URL,
) -> dict[str, Any]:
    clean_model = model.split("/", 1)[1] if model.startswith("ollama/") else model
    body: dict[str, Any] = {
        "model": clean_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "logprobs": True,
        "top_logprobs": 10,
        "options": {"temperature": 0.0, "num_predict": 8},
    }
    if "gemma4" in clean_model.lower() or "qwen3" in clean_model.lower():
        body["think"] = False
    t0 = time.perf_counter()
    req = urllib.request.Request(
        ollama_url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ms = round((time.perf_counter() - t0) * 1000.0, 1)
    text = str((data.get("message") or {}).get("content") or "").strip()
    letter = _extract_letter(text)

    raw_mass = {k: 0.0 for k in LETTERS}
    found = False
    for step in (data.get("logprobs") or [])[:6]:
        tops = step.get("top_logprobs") or []
        sm = {k: 0.0 for k in LETTERS}
        hit = False
        for cand in tops:
            tok = str(cand.get("token") or "").strip().strip("()[]*:.").upper()
            if tok in LETTERS:
                sm[tok] += math.exp(max(-40.0, min(0.0, float(cand.get("logprob", -40.0)))))
                hit = True
        if hit and sum(sm.values()) > 0.05:
            raw_mass = sm
            found = True
            break
    tot = sum(raw_mass.values())
    if found and tot > 1e-12:
        simplex = {k: round(raw_mass[k] / tot, 6) for k in LETTERS}
    else:
        simplex = {k: (1.0 if k == letter else 0.0) for k in LETTERS}
    vec = sorted(simplex.values(), reverse=True)
    p1 = round(vec[0], 6)
    a_tau = int(accessible_volume(vec, tau))
    m4 = sum(p ** 4 for p in vec)
    phi4 = round((m4 ** 0.25) if m4 > 0 else 0.0, 6)
    return {
        "text": text,
        "letter": letter,
        "simplex": simplex,
        "p1": p1,
        "a_tau": a_tau,
        "phi4": phi4,
        "latency_ms": ms,
    }


def run_external_shootout(
    *,
    items: Sequence[Mapping[str, Any]],
    target_model: str,
    suite_name: str,
    seed: int = 20261224,
    include_placebo: bool = True,
    tau: float = 0.12,
    session: CausticSession | None = None,
    cancel_event: threading.Event | None = None,
    call_fn: Callable[[str, str], dict[str, Any]] | None = None,
    ollama_url: str = DEFAULT_OLLAMA_CHAT_URL,
) -> dict[str, Any]:
    """Run a pre-registered Baseline vs Placebo shootout streaming live into GEM."""
    sess = session or CausticSession()
    caller = call_fn or (lambda m, p: _ollama_mcq_call(m, p, tau=tau, ollama_url=ollama_url))
    items_hash = hashlib.sha384(json.dumps(list(items), sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()

    sess.append({
        "phase": "PREREGISTRATION_LOCK",
        "stream": "blue",
        "name": f"shootout:{suite_name}",
        "seed": int(seed),
        "tau": float(tau),
        "n_items": len(items),
        "models": [target_model],
        "items_sha384": items_hash,
        "message": f"Locked {suite_name} (N={len(items)}, seed={seed}) sha384={items_hash[:16]}",
    })

    base_ok: list[bool] = []
    placebo_ok: list[bool] = []
    cancelled = False

    for it in items:
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        gold = str(it["answer"]).strip().upper()
        r_base = caller(target_model, _format_base_prompt(it))
        ok_b = r_base["letter"] == gold
        base_ok.append(ok_b)
        sess.stream_probe(
            model=target_model,
            item_id=str(it["item_id"]),
            pred=r_base["letter"],
            gold=gold,
            correct=ok_b,
            simplex=r_base["simplex"],
            a_tau=r_base["a_tau"],
            phi4=r_base["phi4"],
            tau=tau,
            domain="shootout_base",
            p1=r_base["p1"],
            latency_ms=r_base.get("latency_ms"),
        )
        if include_placebo:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break
            r_pl = caller(target_model, _format_placebo_prompt(it))
            ok_p = r_pl["letter"] == gold
            placebo_ok.append(ok_p)
            sess.stream_probe(
                model=target_model,
                item_id=str(it["item_id"]),
                pred=r_pl["letter"],
                gold=gold,
                correct=ok_p,
                simplex=r_pl["simplex"],
                a_tau=r_pl["a_tau"],
                phi4=r_pl["phi4"],
                tau=tau,
                domain="shootout_placebo",
                p1=r_pl["p1"],
                latency_ms=r_pl.get("latency_ms"),
            )

    n_done = len(base_ok)
    mcn = None
    if include_placebo and len(placebo_ok) == n_done and n_done > 0:
        b01 = sum(1 for b, p in zip(base_ok, placebo_ok) if (not b) and p)
        b10 = sum(1 for b, p in zip(base_ok, placebo_ok) if b and (not p))
        mcn = {"rescues": b01, "losses": b10, "p_value_exact_two_sided": round(float(exact_mcnemar_p(b01, b10)), 8)}

    summary: dict[str, Any] = {
        "contract": "gem-external-shootout/v1.0",
        "suite": suite_name,
        "seed": int(seed),
        "tau": float(tau),
        "target_model": target_model,
        "n_total": len(items),
        "n_completed": n_done,
        "cancelled": cancelled,
        "items_sha384": items_hash,
        "baseline_correct": sum(base_ok),
        "baseline_pct": round(100.0 * sum(base_ok) / max(1, n_done), 2),
        "placebo_correct": sum(placebo_ok) if include_placebo else None,
        "placebo_pct": round(100.0 * sum(placebo_ok) / max(1, len(placebo_ok)), 2) if (include_placebo and placebo_ok) else None,
        "placebo_vs_base_mcnemar": mcn,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    summary["receipt_sha384"] = canonical_sha384(summary)

    sess.append({
        "phase": "BENCH_SUMMARY",
        "stream": "blue",
        "suite": suite_name,
        "n_items": n_done,
        "models": [target_model],
        "cancelled": cancelled,
        "metrics": {
            "baseline_correct": summary["baseline_correct"],
            "placebo_correct": summary["placebo_correct"],
            "mcnemar_p": mcn["p_value_exact_two_sided"] if mcn else None,
        },
        "receipt_sha384": summary["receipt_sha384"],
    })
    return summary
