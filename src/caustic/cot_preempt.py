"""GEM Halbwachs Synchronous Mid-Thought Preemption Engine (`gem-dashboard preempt`).

Monitors a reasoning LLM's live `<think>` trace at discrete checkpoints
`k in {0, 32, 64, 128, 256, 384, 512}` using sub-second Forced Early-Exit
Prefix Probes (`</think>` -> single-step white-box probability simplex `p_k`).

At each checkpoint tick, a loop-free, `pre`-delayed 5-state Halbwachs (1993)
synchronous observer computes exact Kloster Accessible Volume `A_tau(p_k)`,
quartic sharpness `Phi_4(p_k)`, base-2 Jensen-Shannon drift `D_JS(p_k, pre(p))`,
and optional Cross-Family Mid-Thought VPIN (`VPIN_k`), issuing Esterel-style
preemption signals:
  - `COMMIT_EARLY` (weak withdrawal / `TRAP`): 2-tick stable lock
    (`A_tau == 1`, `Phi_4 >= phi_commit`, `pre(ans) == ans`, `D_JS <= eps_js`).
  - `ABORT_SPIRAL` (strong interrupt / `WATCHING`): oscillation flip churn,
    stagnant ambiguity (`A_tau >= 2`), confidence collapse (`A_tau == 0`), or
    Cross-Family VPIN collision (`VPIN_k > 0.50`) past `min_abort_tokens`.
  - `FALLBACK_FULL`: bounded `M`-truncated completion at `max_think_tokens`.

Honest compute accounting: every probe pass is counted explicitly in
`effective_tokens = think_tokens + probe_overhead_tokens` and real wall-clock
elapsed time.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import http.client
import json
import math
import re
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
from .small_models import DEFAULT_OLLAMA_BASE

COT_PREEMPT_CONTRACT: str = "gem-cot-preempt/v2.5"
DEFAULT_CHECKPOINTS: tuple[int, ...] = (0, 32, 64, 128, 256, 384, 512)
DEFAULT_PROBE_TIMEOUT_S: float = 180.0
DEFAULT_STREAM_TIMEOUT_S: float = 180.0
_TRANSIENT_HTTP_CODES: frozenset[int] = frozenset({500, 502, 503})

_LETTER_RE = re.compile(r"\b([A-J])\b")
_NUM_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?(?:/\d+)?")


@dataclass(frozen=True)
class PreemptConfig:
    tau: float = 0.12
    phi_commit: float = 0.85
    eps_js: float = 0.05
    min_streak: int = 2
    min_commit_tokens: int = 32
    min_abort_tokens: int = 128
    max_think_tokens: int = 512
    flip_churn_limit: int = 2
    vpin_abort_threshold: float = 0.50
    require_peer_agreement: bool = False
    probe_overhead_tokens: int = 12
    checkpoints: tuple[int, ...] = DEFAULT_CHECKPOINTS


def normalize_prob_map(raw: Mapping[str, float]) -> dict[str, float]:
    """Normalize a nonnegative score/probability map cleanly onto the simplex."""
    cleaned: dict[str, float] = {}
    for k, v in raw.items():
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(fv) and fv > 0.0:
            cleaned[str(k)] = cleaned.get(str(k), 0.0) + fv
    total = math.fsum(cleaned.values())
    if total <= 0.0:
        return {}
    return {k: v / total for k, v in cleaned.items()}


def compute_optics(probs: Mapping[str, float], tau: float = 0.12) -> dict[str, Any]:
    """Compute exact 0-token Kloster A_tau(p), quartic sharpness Phi_4(p), Shannon H, margin."""
    norm = normalize_prob_map(probs)
    if not norm:
        return {
            "top1_answer": "",
            "top1_prob": 0.0,
            "top2_prob": 0.0,
            "margin": 0.0,
            "a_tau": 0,
            "phi4": 0.0,
            "h_nats": 0.0,
            "simplex": {},
        }
    ordered = sorted(norm.items(), key=lambda kv: (-kv[1], kv[0]))
    vals = [v for _, v in ordered]
    a_tau = sum(1 for v in vals if v > tau)
    m4 = math.fsum(v**4 for v in vals)
    phi4 = (m4**0.25) if m4 > 0.0 else 0.0
    h_nats = -math.fsum(v * math.log(v) for v in vals if v > 1e-15)
    p1 = vals[0]
    p2 = vals[1] if len(vals) > 1 else 0.0
    return {
        "top1_answer": ordered[0][0],
        "top1_prob": round(p1, 6),
        "top2_prob": round(p2, 6),
        "margin": round(max(0.0, p1 - p2), 6),
        "a_tau": int(a_tau),
        "phi4": round(phi4, 6),
        "h_nats": round(h_nats, 6),
        "simplex": {k: round(v, 6) for k, v in ordered[:10]},
    }


def jensen_shannon_divergence(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    """Exact symmetric base-2 Jensen-Shannon divergence bounded strictly in [0.0, 1.0]."""
    np_ = normalize_prob_map(p)
    nq_ = normalize_prob_map(q)
    if not np_ and not nq_:
        return 0.0
    if not np_ or not nq_:
        return 1.0
    keys = set(np_.keys()) | set(nq_.keys())
    kl_pm = 0.0
    kl_qm = 0.0
    for k in keys:
        pv = np_.get(k, 0.0)
        qv = nq_.get(k, 0.0)
        mv = 0.5 * (pv + qv)
        if pv > 1e-15 and mv > 1e-15:
            kl_pm += pv * math.log2(pv / mv)
        if qv > 1e-15 and mv > 1e-15:
            kl_qm += qv * math.log2(qv / mv)
    return round(max(0.0, min(1.0, 0.5 * (kl_pm + kl_qm))), 6)


def compute_cross_family_vpin(
    primary_probs: Mapping[str, float],
    peer_probs: Mapping[str, float] | None,
    primary_answer: str,
    peer_answer: str | None,
) -> float | None:
    """Mid-thought Cross-Family VPIN in [0, 1]: 0.5 * 1[disagree] + 0.5 * D_JS_base2."""
    if not peer_answer and not peer_probs:
        return None
    p_ans = str(primary_answer or "").strip().upper()
    q_ans = str(peer_answer or "").strip().upper()
    if not q_ans and peer_probs:
        q_ans = compute_optics(peer_probs)["top1_answer"].strip().upper()
    disagree = 1.0 if (p_ans != q_ans) else 0.0
    if peer_probs:
        jsd = jensen_shannon_divergence(primary_probs, peer_probs)
    else:
        jsd = disagree
    return round(max(0.0, min(1.0, 0.5 * disagree + 0.5 * jsd)), 6)


class PreemptionKernel:
    """Loop-free, `pre`-delayed 5-state Halbwachs synchronous mid-thought preemption observer.

    States:
      S0_THINKING       streaming `<think>`, streak = 0
      S1_ARMED_COMMIT   single-tick lock verified (`pre`-delayed arming before commit)
      S2_COMMITTED      terminal weak withdrawal (`TRAP` -> `COMMIT_EARLY`)
      S3_ABORTED_SPIRAL terminal strong interrupt (`WATCHING` -> `ABORT_SPIRAL`)
      S4_FALLBACK_FULL  terminal bounded budget completion (`FALLBACK_FULL`)
    """

    def __init__(self, config: PreemptConfig | None = None) -> None:
        self.cfg = config or PreemptConfig()
        self.reset()

    def reset(self) -> None:
        self.state: str = "S0_THINKING"
        self.stable_streak: int = 0
        self.flip_count: int = 0
        self.stagnant_ambig_ticks: int = 0
        self.prev_answer: str | None = None
        self.prev_probs: dict[str, float] | None = None
        self.prev_phi4: float | None = None
        self.ticks: list[dict[str, Any]] = []
        self.terminal_action: str | None = None
        self.terminal_reason: str | None = None
        self.stop_tokens: int | None = None
        self.final_answer: str = ""

    @property
    def is_terminal(self) -> bool:
        return self.state in ("S2_COMMITTED", "S3_ABORTED_SPIRAL", "S4_FALLBACK_FULL")

    def step(
        self,
        checkpoint_tokens: int,
        probs: Mapping[str, float],
        *,
        parsed_answer: str | None = None,
        is_final_checkpoint: bool = False,
        peer_answer: str | None = None,
        peer_probs: Mapping[str, float] | None = None,
    ) -> dict[str, Any]:
        """Execute one synchronous observer tick reading ONLY `pre(...)` state registers."""
        opt = compute_optics(probs, tau=self.cfg.tau)
        ans = (str(parsed_answer).strip() if parsed_answer else opt["top1_answer"]).strip()
        a_tau = int(opt["a_tau"])
        phi4 = float(opt["phi4"])

        if self.is_terminal:
            rec = {
                "k": int(checkpoint_tokens),
                "answer": ans,
                "a_tau": a_tau,
                "phi4": phi4,
                "d_js": None,
                "vpin_k": None,
                "input_symbol": "halted",
                "action": "HALTED",
                "state": self.state,
                "reason": "already_terminal",
            }
            self.ticks.append(rec)
            return rec

        # Read strictly from `pre` registers (no instantaneous feedback cycles)
        pre_state = self.state
        pre_ans = self.prev_answer
        pre_probs = self.prev_probs
        pre_phi4 = self.prev_phi4
        pre_streak = self.stable_streak
        pre_flips = self.flip_count
        pre_stag = self.stagnant_ambig_ticks

        d_js = jensen_shannon_divergence(opt["simplex"], pre_probs) if pre_probs else None
        vpin_k = compute_cross_family_vpin(opt["simplex"], peer_probs, ans, peer_answer)

        next_flips = pre_flips + (1 if (pre_ans is not None and ans and ans != pre_ans) else 0)
        if a_tau >= 2 and pre_phi4 is not None and phi4 <= pre_phi4 + 0.02:
            next_stag = pre_stag + 1
        elif a_tau >= 2 and pre_phi4 is None:
            next_stag = 1
        else:
            next_stag = 0

        # Evaluate spiral/collision triggers (strong WATCHING priority past min_abort_tokens)
        spiral_reason = ""
        if checkpoint_tokens >= self.cfg.min_abort_tokens:
            if a_tau == 0:
                spiral_reason = "confidence_collapse_a_tau_0"
            elif vpin_k is not None and vpin_k > self.cfg.vpin_abort_threshold:
                spiral_reason = f"cross_family_vpin_collision({vpin_k:.3f})"
            elif next_flips >= self.cfg.flip_churn_limit and (a_tau >= 2 or next_flips >= self.cfg.flip_churn_limit + 1):
                spiral_reason = f"oscillation_flip_churn({next_flips})"
            elif next_stag >= 2 and a_tau >= 2:
                spiral_reason = f"stagnant_ambiguity(a_tau={a_tau},ticks={next_stag})"

        peer_ok = True
        if self.cfg.require_peer_agreement and (peer_answer is not None or peer_probs is not None):
            peer_ok = (vpin_k is None or vpin_k <= self.cfg.vpin_abort_threshold) and (
                peer_answer is None or str(peer_answer).strip().upper() == ans.upper()
            )

        single_lock_ok = (
            bool(ans)
            and a_tau == 1
            and phi4 >= self.cfg.phi_commit
            and peer_ok
        )

        # Deterministic 5-state Mealy transition
        if spiral_reason:
            input_symbol = "spiral_trip"
            action = "ABORT_SPIRAL"
            next_state = "S3_ABORTED_SPIRAL"
            next_streak = 0
            reason = spiral_reason
        elif (
            single_lock_ok
            and pre_state == "S1_ARMED_COMMIT"
            and pre_ans == ans
            and d_js is not None
            and d_js <= self.cfg.eps_js
            and checkpoint_tokens >= self.cfg.min_commit_tokens
            and (pre_streak + 1) >= self.cfg.min_streak
        ):
            input_symbol = "lock_ok"
            action = "COMMIT_EARLY"
            next_state = "S2_COMMITTED"
            next_streak = pre_streak + 1
            reason = f"stable_lock(streak={next_streak},Phi_4={phi4:.3f},D_JS={d_js:.4f})"
        elif is_final_checkpoint or checkpoint_tokens >= self.cfg.max_think_tokens:
            hit_budget = checkpoint_tokens >= self.cfg.max_think_tokens
            input_symbol = "budget_end" if hit_budget else "natural_eot"
            action = "FALLBACK_FULL"
            next_state = "S4_FALLBACK_FULL"
            next_streak = 0
            reason = "max_think_budget_reached" if hit_budget else "natural_eot_reached"
        elif single_lock_ok:
            input_symbol = "lock_ok"
            action = "ARM_COMMIT"
            next_state = "S1_ARMED_COMMIT"
            next_streak = 1 if pre_ans != ans else max(1, pre_streak + 1)
            reason = f"armed_lock(streak={next_streak},Phi_4={phi4:.3f})"
        else:
            input_symbol = "continue"
            action = "DISARM" if pre_state == "S1_ARMED_COMMIT" else "CONTINUE"
            next_state = "S0_THINKING"
            next_streak = 0
            reason = "peer_disagreed" if not peer_ok else f"unsettled(A_tau={a_tau},Phi_4={phi4:.3f})"

        # Update `pre` registers strictly at tick boundary
        self.state = next_state
        self.stable_streak = next_streak
        self.flip_count = next_flips
        self.stagnant_ambig_ticks = next_stag
        self.prev_answer = ans
        self.prev_probs = dict(opt["simplex"])
        self.prev_phi4 = phi4

        if self.is_terminal:
            self.terminal_action = action
            self.terminal_reason = reason
            self.stop_tokens = int(checkpoint_tokens)
            self.final_answer = ans

        rec = {
            "k": int(checkpoint_tokens),
            "answer": ans,
            "a_tau": a_tau,
            "phi4": round(phi4, 4),
            "top1_prob": round(float(opt["top1_prob"]), 4),
            "margin": round(float(opt["margin"]), 4),
            "h_nats": round(float(opt["h_nats"]), 4),
            "d_js": round(d_js, 4) if d_js is not None else None,
            "vpin_k": round(vpin_k, 4) if vpin_k is not None else None,
            "flip_count": next_flips,
            "stable_streak": next_streak,
            "input_symbol": input_symbol,
            "action": action,
            "state": next_state,
            "reason": reason,
            "simplex": opt["simplex"],
        }
        self.ticks.append(rec)
        return rec


# ---------------------------------------------------------------------------
# Ollama Forced-Exit Prefix Probing & Live Stream Preemption
# ---------------------------------------------------------------------------

def _is_transient_error(exc: BaseException) -> bool:
    """Return True if `exc` is a transient socket, timeout, or 5xx Ollama error."""
    if isinstance(exc, urllib.error.HTTPError):
        return int(getattr(exc, "code", 0) or 0) in _TRANSIENT_HTTP_CODES
    return isinstance(
        exc,
        (
            TimeoutError,
            urllib.error.URLError,
            http.client.IncompleteRead,
            http.client.RemoteDisconnected,
            ConnectionResetError,
        ),
    )


def wait_for_ollama_ready(
    base_url: str = DEFAULT_OLLAMA_BASE,
    timeout_s: float = 60.0,
    *,
    ollama_base: str | None = None,
    poll_interval_s: float = 0.5,
) -> bool:
    """Poll `{base_url}/api/tags` until HTTP 200 JSON is returned or `timeout_s` expires."""
    url = (ollama_base or base_url).rstrip("/") + "/api/tags"
    deadline = time.monotonic() + max(0.1, float(timeout_s))
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0.0:
            return False
        req_timeout = min(5.0, max(0.2, remaining))
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                if getattr(resp, "status", 200) == 200:
                    resp.read()
                    return True
        except Exception:
            pass
        sleep_s = min(float(poll_interval_s), max(0.0, deadline - time.monotonic()))
        if sleep_s <= 0.0:
            return False
        time.sleep(sleep_s)


def unload_ollama_model(
    model: str,
    base_url: str = DEFAULT_OLLAMA_BASE,
    *,
    ollama_base: str | None = None,
    timeout_s: float = 15.0,
) -> bool:
    """Explicitly evict `model` from Ollama VRAM/RAM (`keep_alive: 0`)."""
    url = (ollama_base or base_url).rstrip("/") + "/api/generate"
    body = {"model": model, "prompt": "", "stream": False, "keep_alive": 0}
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            resp.read()
        return True
    except Exception:
        return False


def _http_post_json(
    url: str,
    body: Mapping[str, Any],
    timeout: float = DEFAULT_PROBE_TIMEOUT_S,
    *,
    max_retries: int = 3,
    backoff_base_s: float = 1.0,
) -> tuple[dict[str, Any], float]:
    data = json.dumps(body).encode("utf-8")
    last_exc: BaseException | None = None
    attempts = max(1, int(max_retries) + 1)
    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
            return parsed, (time.monotonic() - t0)
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= attempts or not _is_transient_error(exc):
                raise
            time.sleep(max(0.0, float(backoff_base_s)) * (2**attempt))
    assert last_exc is not None
    raise last_exc


def _extract_simplex_from_logprobs(
    logprobs_list: Sequence[Mapping[str, Any]],
    *,
    mode: str = "mcq",
    valid_letters: Sequence[str] = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J"),
) -> tuple[dict[str, float], str]:
    """Extract normalized option/token simplex and parsed answer from Ollama top_logprobs."""
    if not logprobs_list:
        return {}, ""
    valid_set = {x.upper() for x in valid_letters}
    # Find the first informative non-whitespace token position
    chosen_entry = logprobs_list[0]
    for entry in logprobs_list[:4]:
        tok = str(entry.get("token") or "").strip()
        if tok and tok not in ("**", ":", ".", "(", "[", "$", "\\"):
            chosen_entry = entry
            break

    top_lps = chosen_entry.get("top_logprobs") or []
    raw_probs: dict[str, float] = {}
    if mode == "mcq":
        for item in top_lps:
            tok = str(item.get("token") or "").strip().upper().strip("().:*[] ")
            lp = item.get("logprob")
            if lp is None or not tok:
                continue
            prob = math.exp(float(lp))
            if len(tok) == 1 and tok in valid_set:
                raw_probs[tok] = raw_probs.get(tok, 0.0) + prob
        # Guard against renormalizing a tiny background letter token (e.g. 1e-5) to 1.0
        if raw_probs and math.fsum(raw_probs.values()) >= 0.05:
            norm = normalize_prob_map(raw_probs)
            top_ans = max(norm.items(), key=lambda kv: (kv[1], kv[0]))[0]
            return norm, top_ans
        raw_probs = {}

    # General / free-form math mode: collapse whitespace-normalized top tokens
    for item in top_lps:
        tok = str(item.get("token") or "").strip()
        lp = item.get("logprob")
        if lp is None or not tok:
            continue
        raw_probs[tok] = raw_probs.get(tok, 0.0) + math.exp(float(lp))
    norm = normalize_prob_map(raw_probs)
    top_tok = max(norm.items(), key=lambda kv: (kv[1], kv[0]))[0] if norm else ""
    return norm, top_tok


def parse_forced_answer(text: str, *, mode: str = "mcq", valid_letters: Sequence[str] = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J")) -> str:
    """Parse an MCQ letter or numerical answer from forced-exit response text."""
    s = str(text or "").strip()
    if not s:
        return ""
    if mode == "mcq":
        valid_set = {x.upper() for x in valid_letters}
        # First check standalone uppercase letter at start
        head = s.lstrip("(*[: \n\t").upper()
        if head and head[0] in valid_set and (len(head) == 1 or not head[1].isalnum()):
            return head[0]
        matches = [m.group(1) for m in _LETTER_RE.finditer(s.upper()) if m.group(1) in valid_set]
        return matches[0] if matches else ""
    # Math/free-form: check IMPOSSIBLE / UNSOLVABLE keywords first, else first number
    low = s.lower()
    if any(w in low for w in ("impossible", "inconsistent", "no solution", "cannot be determined", "insufficient", "unsolvable", "contradict")):
        return "IMPOSSIBLE"
    nums = _NUM_RE.findall(s)
    if nums:
        return nums[0].replace(",", "")
    return s.split()[0][:24]


def _uses_raw_generate_probe(model: str) -> bool:
    low = model.lower()
    return ("qwen3" in low) or ("deepseek-r1" in low)


def forced_exit_probe_ollama(
    model: str,
    prompt: str,
    think_prefix: str,
    *,
    mode: str = "mcq",
    valid_letters: Sequence[str] = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J"),
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    seed: int = 20261230,
    num_predict: int = 6,
    timeout: float = DEFAULT_PROBE_TIMEOUT_S,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> dict[str, Any]:
    """Run a single sub-second forced-exit prefix probe (`</think>` -> next-token simplex p_k)."""
    caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=timeout))
    low = model.lower()
    if mode == "mcq":
        cue = "The correct option letter is "
        pred_cap = min(int(num_predict), 2)
    else:
        cue = "Final Answer: "
        pred_cap = int(num_predict)

    if _uses_raw_generate_probe(model):
        if "deepseek-r1" in low:
            raw_prompt = (
                f"<｜begin▁of▁sentence｜><｜User｜>{prompt}"
                f"<｜Assistant｜><think>\n{think_prefix}\n</think>\n{cue}"
            )
        else:
            raw_prompt = (
                f"<|im_start|>user\n{prompt}<|im_end|>\n"
                f"<|im_start|>assistant\n<think>\n{think_prefix}\n</think>\n{cue}"
            )
        body: dict[str, Any] = {
            "model": model,
            "prompt": raw_prompt,
            "raw": True,
            "stream": False,
            "keep_alive": "30m",
            "logprobs": True,
            "top_logprobs": 10,
            "options": {"num_predict": pred_cap, "temperature": 0.0, "seed": int(seed)},
        }
        data, elapsed_s = caller(f"{ollama_base.rstrip('/')}/api/generate", body)
        text = str(data.get("response") or "")
        lps = data.get("logprobs") or []
    else:
        body = {
            "model": model,
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "thinking": think_prefix, "content": cue},
            ],
            "think": False,
            "stream": False,
            "keep_alive": "30m",
            "logprobs": True,
            "top_logprobs": 10,
            "options": {"num_predict": pred_cap, "temperature": 0.0, "seed": int(seed)},
        }
        data, elapsed_s = caller(f"{ollama_base.rstrip('/')}/api/chat", body)
        text = str((data.get("message") or {}).get("content") or "")
        lps = data.get("logprobs") or []

    simplex, lp_ans = _extract_simplex_from_logprobs(lps, mode=mode, valid_letters=valid_letters)
    parsed = parse_forced_answer(text, mode=mode, valid_letters=valid_letters)
    if not parsed and (mode != "mcq" or (len(lp_ans) == 1 and lp_ans.upper() in {x.upper() for x in valid_letters})):
        parsed = lp_ans
    if mode != "mcq" and parsed and simplex:
        # Anchor top key of simplex cleanly if multi-token numeric answer parsed cleanly
        opt = compute_optics(simplex)
    else:
        opt = compute_optics(simplex)

    return {
        "model": model,
        "response_text": text.strip(),
        "parsed_answer": parsed,
        "simplex": opt["simplex"],
        "a_tau": opt["a_tau"],
        "phi4": opt["phi4"],
        "top1_prob": opt["top1_prob"],
        "h_nats": opt["h_nats"],
        "elapsed_s": round(elapsed_s, 4),
        "eval_count": int(data.get("eval_count") or num_predict),
        "prompt_eval_count": int(data.get("prompt_eval_count") or 0),
    }


def _build_open_think_prompt(model: str, prompt: str, think_prefix: str) -> tuple[str, tuple[str, ...]]:
    """Build a raw open-`<think>` continuation prompt and matching end-of-thought markers."""
    low = model.lower()
    if "gemma4" in low:
        return (
            f"<|turn>user\n{prompt}<turn|>\n<|turn>model\n<|thought>\n{think_prefix}",
            ("<channel|>", "<turn|>", "<|end_of_turn|>"),
        )
    if "deepseek-r1" in low:
        return (
            f"<｜begin▁of▁sentence｜><｜User｜>{prompt}<｜Assistant｜><think>\n{think_prefix}",
            ("</think>", "<｜end▁of▁sentence｜>"),
        )
    return (
        f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n<think>\n{think_prefix}",
        ("</think>", "<|im_end|>"),
    )


def _split_at_close_marker(text: str, markers: Sequence[str]) -> tuple[str, str, bool]:
    """Split `text` at the earliest end-of-thought marker if present."""
    earliest_idx: int | None = None
    earliest_len = 0
    for marker in markers:
        idx = text.find(marker)
        if idx >= 0 and (earliest_idx is None or idx < earliest_idx):
            earliest_idx = idx
            earliest_len = len(marker)
    if earliest_idx is None:
        return text, "", False
    return text[:earliest_idx], text[earliest_idx + earliest_len :], True


def _stream_open_think_segment(
    model: str,
    prompt: str,
    think_so_far: str,
    seg_budget: int,
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    seed: int = 20261230,
    timeout: float = DEFAULT_STREAM_TIMEOUT_S,
    max_retries: int = 3,
    backoff_base_s: float = 1.0,
) -> tuple[str, str, int, bool]:
    """Stream one checkpoint-bounded open-`<think>` segment and close cleanly before any probe.

    Because Ollama runs `-np 1` (single parallel slot), this segment finishes and closes its
    HTTP socket completely before the caller issues `forced_exit_probe_ollama()`.
    """
    raw_prompt, close_markers = _build_open_think_prompt(model, prompt, think_so_far)
    req_body = {
        "model": model,
        "prompt": raw_prompt,
        "raw": True,
        "stream": True,
        "keep_alive": "30m",
        "options": {
            "num_predict": max(1, int(seg_budget)),
            "temperature": 0.0,
            "seed": int(seed),
        },
    }
    url = f"{ollama_base.rstrip('/')}/api/generate"
    data = json.dumps(req_body).encode("utf-8")
    attempts = max(1, int(max_retries) + 1)
    last_exc: BaseException | None = None

    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        seg_raw_parts: list[str] = []
        seg_answer_parts: list[str] = []
        seg_chunks = 0
        eval_count = 0
        done_seen = False
        done_reason = ""
        closed_early = False
        natural_eot = False
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    chunk = json.loads(line)
                    msg = chunk.get("message") or {}
                    delta = str(chunk.get("response") or msg.get("thinking") or "")
                    c_delta = str(msg.get("content") or "")
                    if delta:
                        seg_raw_parts.append(delta)
                        seg_chunks += 1
                        joined = "".join(seg_raw_parts)
                        before, after, hit_close = _split_at_close_marker(joined, close_markers)
                        if hit_close:
                            seg_raw_parts = [before]
                            if after:
                                seg_answer_parts.append(after)
                            natural_eot = True
                            closed_early = True
                            resp.close()
                            break
                    if c_delta:
                        seg_answer_parts.append(c_delta)
                        natural_eot = True
                    if chunk.get("done"):
                        done_seen = True
                        done_reason = str(chunk.get("done_reason") or "")
                        if chunk.get("eval_count") is not None:
                            eval_count = int(chunk["eval_count"])
                        break

            if closed_early and not done_seen:
                # Ensure the Ollama `-np 1` runner finishes tearing down the closed stream
                wait_for_ollama_ready(ollama_base, timeout_s=10.0, poll_interval_s=0.1)

            seg_think_text = "".join(seg_raw_parts)
            seg_answer_text = "".join(seg_answer_parts)
            tok_count = seg_chunks if closed_early else (eval_count or seg_chunks)
            if done_seen and done_reason == "stop":
                natural_eot = True
            return seg_think_text, seg_answer_text, int(tok_count), bool(natural_eot)
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= attempts or not _is_transient_error(exc):
                raise
            wait_for_ollama_ready(ollama_base, timeout_s=15.0, poll_interval_s=0.25)
            time.sleep(max(0.0, float(backoff_base_s)) * (2**attempt))

    assert last_exc is not None
    raise last_exc


def stream_and_preempt_ollama(
    model: str,
    prompt: str,
    *,
    mode: str = "mcq",
    valid_letters: Sequence[str] = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J"),
    peer_model: str = "",
    config: PreemptConfig | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    seed: int = 20261230,
    item_id: str = "PREEMPT-01",
    session: CausticSession | None = None,
    timeout: float = DEFAULT_STREAM_TIMEOUT_S,
) -> dict[str, Any]:
    """Stream `<think>` in checkpoint-bounded segments and preempt mid-thought on TRAP/WATCHING."""
    cfg = config or PreemptConfig()
    kernel = PreemptionKernel(cfg)
    checkpoints = sorted(set(int(c) for c in cfg.checkpoints if int(c) <= cfg.max_think_tokens))
    if not checkpoints or checkpoints[-1] != cfg.max_think_tokens:
        checkpoints.append(int(cfg.max_think_tokens))

    t0 = time.monotonic()
    probe_total_s = 0.0
    probes_run = 0

    def _run_probe_tick(k_toks: int, think_so_far: str, is_final: bool) -> dict[str, Any]:
        nonlocal probe_total_s, probes_run
        pr = forced_exit_probe_ollama(
            model, prompt, think_so_far,
            mode=mode, valid_letters=valid_letters,
            ollama_base=ollama_base, seed=seed,
            timeout=timeout,
        )
        probe_total_s += pr["elapsed_s"]
        probes_run += 1
        peer_ans = None
        peer_probs = None
        if peer_model and k_toks in (64, 128, 256):
            p_pr = forced_exit_probe_ollama(
                peer_model, prompt, "",
                mode=mode, valid_letters=valid_letters,
                ollama_base=ollama_base, seed=seed,
                timeout=timeout,
            )
            probe_total_s += p_pr["elapsed_s"]
            probes_run += 1
            peer_ans = p_pr["parsed_answer"]
            peer_probs = p_pr["simplex"]
        return kernel.step(
            k_toks,
            pr["simplex"],
            parsed_answer=pr["parsed_answer"],
            is_final_checkpoint=is_final,
            peer_answer=peer_ans,
            peer_probs=peer_probs,
        )

    # Checkpoint k = 0 before opening stream
    next_cp_idx = 0
    if checkpoints and checkpoints[0] == 0:
        _run_probe_tick(0, "", is_final=(len(checkpoints) == 1))
        next_cp_idx = 1

    think_chunks: list[str] = []
    answer_chunks: list[str] = []
    think_tokens = 0
    preempted = False
    natural_eot = False

    # Checkpoint-bounded segment streaming: every segment completes and closes its HTTP
    # socket before forced_exit_probe_ollama() runs, preventing Ollama -np 1 deadlock.
    while not kernel.is_terminal and not natural_eot and next_cp_idx < len(checkpoints):
        cp = checkpoints[next_cp_idx]
        next_cp_idx += 1
        while not kernel.is_terminal and not natural_eot and think_tokens < cp:
            seg_budget = max(1, cp - think_tokens)
            seg_think, seg_ans, seg_toks, seg_eot = _stream_open_think_segment(
                model,
                prompt,
                "".join(think_chunks),
                seg_budget,
                ollama_base=ollama_base,
                seed=seed,
                timeout=timeout,
            )
            if seg_think:
                think_chunks.append(seg_think)
            if seg_ans:
                answer_chunks.append(seg_ans)
            think_tokens += max(0, int(seg_toks))
            if seg_eot or seg_toks <= 0:
                natural_eot = True
                break

        is_last = natural_eot or (next_cp_idx >= len(checkpoints))
        tick_k = think_tokens if (natural_eot and think_tokens < cp) else cp
        tick = _run_probe_tick(tick_k, "".join(think_chunks), is_final=is_last)
        if kernel.is_terminal:
            preempted = tick["action"] in ("COMMIT_EARLY", "ABORT_SPIRAL")
            break

    if not kernel.is_terminal:
        _run_probe_tick(think_tokens, "".join(think_chunks), is_final=True)

    wall_elapsed_s = round(time.monotonic() - t0, 4)
    eff_tokens = think_tokens + probes_run * cfg.probe_overhead_tokens
    final_ans = kernel.final_answer or parse_forced_answer("".join(answer_chunks), mode=mode, valid_letters=valid_letters)

    report = {
        "contract": COT_PREEMPT_CONTRACT,
        "item_id": item_id,
        "model": model,
        "peer_model": peer_model or None,
        "mode": mode,
        "action": kernel.terminal_action or "FALLBACK_FULL",
        "halbwachs_state": kernel.state,
        "reason": kernel.terminal_reason or "",
        "preempted": bool(preempted),
        "final_answer": final_ans,
        "think_tokens_used": int(think_tokens),
        "probes_run": int(probes_run),
        "probe_overhead_tokens": int(probes_run * cfg.probe_overhead_tokens),
        "effective_tokens": int(eff_tokens),
        "max_think_tokens": int(cfg.max_think_tokens),
        "wall_elapsed_s": wall_elapsed_s,
        "probe_elapsed_s": round(probe_total_s, 4),
        "ticks": kernel.ticks,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    report["receipt_sha384"] = canonical_sha384(report)

    if session is not None:
        emit_cot_preempt_event(session, report)
    return report


run_live_ollama_preempt = stream_and_preempt_ollama


def emit_cot_preempt_event(session: CausticSession, report: Mapping[str, Any]) -> dict[str, Any]:
    """Append one SHA-384-chained `COT_PREEMPT` event into a live GEM session."""
    ticks = report.get("ticks") or []
    last_tick = ticks[-1] if ticks else {}
    return session.append({
        "phase": "COT_PREEMPT",
        "stream": "both",
        "model": str(report.get("model") or ""),
        "peer_model": report.get("peer_model"),
        "item_id": str(report.get("item_id") or ""),
        "pred": str(report.get("final_answer") or ""),
        "action": str(report.get("action") or "FALLBACK_FULL"),
        "status": str(report.get("action") or "FALLBACK_FULL"),
        "halbwachs_state": str(report.get("halbwachs_state") or "S4_FALLBACK_FULL"),
        "quotient_state": (
            "Q2_HALTED"
            if str(report.get("halbwachs_state", "")).startswith(("S2_", "S3_", "S4_"))
            else ("Q1_ARMED" if report.get("halbwachs_state") == "S1_ARMED_COMMIT" else "Q0_THINKING")
        ),
        "a_tau": last_tick.get("a_tau"),
        "phi4": last_tick.get("phi4"),
        "vpin_toxicity_score": last_tick.get("vpin_k"),
        "think_tokens_used": int(report.get("think_tokens_used") or 0),
        "effective_tokens": int(report.get("effective_tokens") or 0),
        "max_think_tokens": int(report.get("max_think_tokens") or 512),
        "probes_run": int(report.get("probes_run") or 0),
        "wall_elapsed_s": float(report.get("wall_elapsed_s") or 0.0),
        "preempted": bool(report.get("preempted")),
        "reason": str(report.get("reason") or ""),
        "simplex": last_tick.get("simplex") or {},
        "ticks": ticks,
        "message": (
            f"{report.get('action')} at k={report.get('think_tokens_used')} "
            f"(eff={report.get('effective_tokens')}, probes={report.get('probes_run')}) "
            f"ans={report.get('final_answer')} | {report.get('reason')}"
        ),
    })


def demo_cot_preempt(session: CausticSession | None = None) -> dict[str, Any]:
    """Deterministic 0-token offline demonstration of COMMIT_EARLY, ABORT_SPIRAL, and P4 F31 rescue."""
    # Case 1: Easy item locking cleanly at k=32 (2-tick TRAP withdrawal)
    k1 = PreemptionKernel(PreemptConfig())
    k1.step(0, {"B": 0.93, "D": 0.05, "A": 0.02})
    k1.step(32, {"B": 0.96, "D": 0.03, "A": 0.01})

    # Case 2: Doomed contradictory spiral oscillating and aborting at k=128 (WATCHING interrupt)
    k2 = PreemptionKernel(PreemptConfig())
    k2.step(0, {"A": 0.44, "C": 0.41, "B": 0.15})
    k2.step(32, {"C": 0.45, "A": 0.42, "B": 0.13})
    k2.step(64, {"A": 0.43, "C": 0.43, "B": 0.14})
    k2.step(128, {"C": 0.46, "A": 0.41, "B": 0.13})

    # Case 3: F31 deceptive early lock caught by Cross-Family VPIN (P4) at k=128
    k3 = PreemptionKernel(PreemptConfig(require_peer_agreement=True))
    k3.step(0, {"D": 0.91, "B": 0.09})
    k3.step(32, {"D": 0.92, "B": 0.08}, peer_answer="B", peer_probs={"B": 0.89, "D": 0.11})
    k3.step(64, {"D": 0.90, "B": 0.10}, peer_answer="B", peer_probs={"B": 0.91, "D": 0.09})
    k3.step(128, {"D": 0.88, "B": 0.12}, peer_answer="B", peer_probs={"B": 0.92, "D": 0.08})

    cases = []
    for cid, mdl, kern, full_k in (
        ("DEMO-PREEMPT-LOCK", "demo/qwen3.5:4b", k1, 512),
        ("DEMO-PREEMPT-SPIRAL", "demo/nemotron-3-nano:4b", k2, 512),
        ("DEMO-PREEMPT-F31-VPIN", "demo/gemma4:e4b", k3, 512),
    ):
        probes = len(kern.ticks)
        used = kern.stop_tokens if kern.stop_tokens is not None else full_k
        eff = used + probes * kern.cfg.probe_overhead_tokens
        rep = {
            "contract": COT_PREEMPT_CONTRACT,
            "item_id": cid,
            "model": mdl,
            "peer_model": "demo/qwen3.5:4b" if "F31" in cid else None,
            "action": kern.terminal_action,
            "halbwachs_state": kern.state,
            "reason": kern.terminal_reason,
            "preempted": kern.terminal_action in ("COMMIT_EARLY", "ABORT_SPIRAL"),
            "final_answer": kern.final_answer,
            "think_tokens_used": used,
            "probes_run": probes,
            "probe_overhead_tokens": probes * kern.cfg.probe_overhead_tokens,
            "effective_tokens": eff,
            "max_think_tokens": full_k,
            "wall_elapsed_s": 0.0,
            "ticks": kern.ticks,
        }
        if session is not None:
            emit_cot_preempt_event(session, rep)
        cases.append(rep)

    out = {
        "contract": COT_PREEMPT_CONTRACT,
        "mode": "offline_demo",
        "cases": cases,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out
