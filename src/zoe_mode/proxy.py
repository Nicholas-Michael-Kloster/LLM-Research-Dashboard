"""Drop-In Local OpenAI-Compatible Protective Proxy & Exact BPE Word-Onset Engine (Entry 009, v1.8.0).

Wraps local open-weight LLM endpoints (Ollama, llama.cpp, vLLM) in a zero-cloud-token loopback
protective proxy powered by Ablation's internal partitioning organs and Zoe's Operational
Metacognition equations:

  1. Stage-0 Cryptographic PartitionAnswerCache & PartitionLedger:
     Append-only SHA-384-sealed JSONL response/probe cache (failing closed on any tampered row)
     paired with a thread-safe SQLite + hash-chained JSONL token-savings ledger.
  2. Stage-0.5 Exact BPE Word-Span Reconstruction & Word-Onset Semantic Pivot Subtractor:
     Partitions exact per-token BPE strings from `logprobs.content` into 3 disjoint classes
     (`word_onset_pivot`, `bpe_subword_continuation`, `syntax_or_format_glue`), closing
     Entry 008's stringless `H8.2d` negative control and exposing pivot-only white-box sharpness.
  3. Stage-1/2 ClaimCruxFlowgraph Edmonds-Karp Min-Cut & Shapiro Adaptive 1-Then-2 Surgical
     Crux Peer Escalation:
     Skips peer queries completely on locally detected refusals (`0` peer tokens), queries a
     compact `max_tokens <= 42` surgical micro-probe on Peer 1, and invokes Peer 2 only on
     ambiguous tie-break disagreements, weighted by out-of-fold competence weights.
  4. Stage-3/4 Inductive Venn-Abers `[p0, p1]` Advisory HTTP Headers & RegionEffectFirewall:
     Emits `X-Zoe-Decision-Gate`, `X-Zoe-Venn-Abers-Interval`, `X-Zoe-Venn-Abers-Prob`,
     `X-Zoe-Epistemic-Min-Cut`, `X-Zoe-Crux-Claims-Stripped`, `X-Zoe-BPE-Pivot-VMR`,
     `X-Zoe-Cache-Status`, `X-Zoe-Region-Firewall`, and `X-Zoe-Receipt-SHA384` while enforcing
     `measurement != evidence != belief update != action` (`external_actions == 0`).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.request

from .conformal_claims import (
    _REFUSAL_RE,
    aggregate_claim_whitebox,
    fuse_whitebox_and_jaccard,
    split_claims_with_token_spans,
    structural_jaccard,
    summarize_token_step,
)
from .zoe_bandpass_market_router_v1 import (
    BANDPASS_MARKET_CONTRACT,
    HawkesCusumCircuitBreaker,
    quotient_semantic_clusters_eq15,
)
from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    canonical_sha384,
    spiegelman_nb_dispersion,
)
from .epistemic_re import (
    _PIVOT_NUMERIC_OR_ID_RE,
    _SYNTAX_GLUE_WORDS,
    RegionEffectFirewall,
    cooper_harvey_kennedy_dominators,
    edmonds_karp_epistemic_min_cut,
    shapiro_crux_divide_and_query,
    zuse_semiring_fold_chain,
)
from .evaluation import venn_abers_predict
from .taint_aci import (
    CLR_QUARANTINE_NOTICE,
    DominatorTaintTracker,
    MultiTurnCausalSessionClock,
)

PROXY_CONTRACT: str = "zoe-mode-protective-proxy/v1.8"

_WORD_OR_PUNCT_SPAN_RE = re.compile(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*|[^\sA-Za-z0-9]+")

# Default empirical calibration anchor grid (min-cut capacity -> response halluciation-free indicator)
DEFAULT_PROXY_VA_CAL_SCORES: tuple[float, ...] = (
    0.05, 0.10, 0.14, 0.18, 0.22, 0.26, 0.30, 0.33, 0.36, 0.40,
    0.44, 0.48, 0.53, 0.58, 0.64, 0.70, 0.76, 0.82, 0.88, 0.94,
)
DEFAULT_PROXY_VA_CAL_LABELS: tuple[int, ...] = (
    0, 0, 0, 0, 0, 0, 0, 1, 0, 1,
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
)


# ---------------------------------------------------------------------------
# 1. Stage-0.5 Exact BPE Word-Span Reconstruction & Word-Onset Pivot Subtractor
# ---------------------------------------------------------------------------

def normalize_bpe_token_piece(raw_token: str) -> str:
    """Normalize SentencePiece (U+2581) and GPT-2 byte-BPE (U+0120 / U+010A) markers to UTF-8 text."""
    if not raw_token:
        return ""
    return (
        str(raw_token)
        .replace("\u2581", " ")
        .replace("\u0120", " ")
        .replace("\u010a", "\n")
    )


def is_content_lexical_word(word_text: str) -> bool:
    """Return True iff a full reconstructed word span is a semantic content pivot (not glue)."""
    s = (word_text or "").strip()
    if not s:
        return False
    if re.fullmatch(r"[\W_]+|\d+[\.\)]", s):
        return False
    cleaned = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", s)
    if not cleaned:
        return False
    if _PIVOT_NUMERIC_OR_ID_RE.search(cleaned):
        return True
    low = cleaned.lower()
    if len(low) <= 2 or low in _SYNTAX_GLUE_WORDS:
        return False
    return True


def classify_exact_bpe_word_onsets(
    tokens: Sequence[str],
    a_tau_series: Sequence[int] | None = None,
    *,
    phi4_series: Sequence[float] | None = None,
    p1_series: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Partition exact BPE tokens into word-onset pivots, intra-word BPE continuations, and syntax glue.

    Reconstructs full lexical words across subword boundaries first so 2-character BPE word-onset
    prefixes (such as `'Th'` in `['Th', 'erm', 'odynamics']`) are preserved as the true word-onset
    pivot while `'erm'` and `'odynamics'` are isolated as deterministic `bpe_subword_continuation`
    pieces.
    """
    n_tok = len(tokens)
    if a_tau_series is not None and len(a_tau_series) != n_tok:
        raise ValueError("a_tau_series length must match tokens length")
    if phi4_series is not None and len(phi4_series) != n_tok:
        raise ValueError("phi4_series length must match tokens length")
    if p1_series is not None and len(p1_series) != n_tok:
        raise ValueError("p1_series length must match tokens length")

    norm_pieces = [normalize_bpe_token_piece(t) for t in tokens]
    char_to_tok: list[int] = []
    parts: list[str] = []
    for idx, piece in enumerate(norm_pieces):
        parts.append(piece)
        char_to_tok.extend([idx] * len(piece))
    full_text = "".join(parts)

    roles: list[str] = ["syntax_or_format_glue"] * n_tok
    onset_words: dict[int, str] = {}

    for m in _WORD_OR_PUNCT_SPAN_RE.finditer(full_text):
        st, en = m.start(), m.end()
        if st >= en:
            continue
        word_str = m.group(0)
        if not is_content_lexical_word(word_str):
            continue
        span_toks: list[int] = []
        for c_idx in range(st, en):
            t_i = char_to_tok[c_idx]
            if not span_toks or span_toks[-1] != t_i:
                span_toks.append(t_i)
        if not span_toks:
            continue
        onset_idx = span_toks[0]
        roles[onset_idx] = "word_onset_pivot"
        onset_words.setdefault(onset_idx, word_str)
        for cont_idx in span_toks[1:]:
            if roles[cont_idx] != "word_onset_pivot":
                roles[cont_idx] = "bpe_subword_continuation"

    onset_indices = [i for i, r in enumerate(roles) if r == "word_onset_pivot"]
    cont_indices = [i for i, r in enumerate(roles) if r == "bpe_subword_continuation"]
    glue_indices = [i for i, r in enumerate(roles) if r == "syntax_or_format_glue"]

    out: dict[str, Any] = {
        "n_total_tokens": n_tok,
        "n_word_onset_pivots": len(onset_indices),
        "n_bpe_continuations": len(cont_indices),
        "n_syntax_glue": len(glue_indices),
        "word_onset_fraction": round(len(onset_indices) / max(1, n_tok), 4),
        "bpe_continuation_fraction": round(len(cont_indices) / max(1, n_tok), 4),
        "syntax_glue_fraction": round(len(glue_indices) / max(1, n_tok), 4),
        "roles": roles,
        "word_onset_indices": onset_indices,
        "bpe_continuation_indices": cont_indices,
        "syntax_glue_indices": glue_indices,
        "word_onset_words": [onset_words[i] for i in onset_indices],
    }

    if a_tau_series is not None and n_tok >= 2:
        full_a = [int(v) for v in a_tau_series]
        onset_a = [int(a_tau_series[i]) for i in onset_indices]
        cont_a = [int(a_tau_series[i]) for i in cont_indices]
        glue_a = [int(a_tau_series[i]) for i in glue_indices]
        stopword_only_a = [int(a_tau_series[i]) for i in sorted(onset_indices + cont_indices)]
        non_pivot_a = [int(a_tau_series[i]) for i in sorted(cont_indices + glue_indices)]

        full_disp = spiegelman_nb_dispersion(full_a)
        contam_disp = (
            spiegelman_nb_dispersion(stopword_only_a) if len(stopword_only_a) >= 2 else full_disp
        )
        onset_disp = (
            spiegelman_nb_dispersion(onset_a) if len(onset_a) >= 2 else contam_disp
        )
        out["full_stream_dispersion"] = full_disp
        out["stopword_only_contaminated_dispersion"] = contam_disp
        out["word_onset_pivot_dispersion"] = onset_disp
        out["bpe_continuation_mean_a_tau"] = (
            round(math.fsum(cont_a) / len(cont_a), 4) if cont_a else 1.0
        )
        out["syntax_glue_mean_a_tau"] = (
            round(math.fsum(glue_a) / len(glue_a), 4) if glue_a else 1.0
        )
        out["pivot_branching_rate_ge_2"] = (
            round(sum(1 for v in onset_a if v >= 2) / len(onset_a), 6) if onset_a else 0.0
        )
        out["non_pivot_branching_rate_ge_2"] = (
            round(sum(1 for v in non_pivot_a if v >= 2) / len(non_pivot_a), 6) if non_pivot_a else 0.0
        )

    if phi4_series is not None and p1_series is not None and n_tok >= 1:
        use_idxs = onset_indices if onset_indices else list(range(n_tok))
        ph4s = [float(phi4_series[i]) for i in use_idxs]
        p1s = [float(p1_series[i]) for i in use_idxs]
        mean_ph4 = math.fsum(ph4s) / len(ph4s)
        min_ph4 = min(ph4s)
        mean_p1 = math.fsum(p1s) / len(p1s)
        min_p1 = min(p1s)
        piv_wb = 0.50 * mean_ph4 + 0.25 * min_ph4 + 0.25 * min_p1
        out["pivot_whitebox_summary"] = {
            "n_pivots_scored": len(use_idxs),
            "pivot_mean_phi4": round(mean_ph4, 6),
            "pivot_min_phi4": round(min_ph4, 6),
            "pivot_mean_p1": round(mean_p1, 6),
            "pivot_min_p1": round(min_p1, 6),
            "pivot_whitebox_score": round(min(1.0, max(0.0, piv_wb)), 6),
        }

    return out


# ---------------------------------------------------------------------------
# 2. Stage-0 Cryptographic PartitionAnswerCache & Hash-Chained PartitionLedger
# ---------------------------------------------------------------------------

class PartitionAnswerCache:
    """Append-only SHA-384-sealed JSONL response/probe cache failing closed on tampering."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else None
        self._mem_rows: list[str] = []
        self._hot_index: dict[str, dict[str, Any]] = {}
        self._synced_stat: tuple[int, int] | None = None
        self._lock = threading.Lock()
        self.hits: int = 0
        self.misses: int = 0
        self.tamper_rejections: int = 0

    @staticmethod
    def compute_key(
        model: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        policy_context: Mapping[str, Any] | None = None,
    ) -> str:
        norm_msgs = [
            {
                "role": str(m.get("role", "user")).strip().lower(),
                "content": " ".join(str(m.get("content", "")).split()),
            }
            for m in messages
        ]
        payload = {
            "model": str(model).strip(),
            "messages": norm_msgs,
            "policy": dict(policy_context or {}),
        }
        return canonical_sha384(payload)[:32]

    def _read_lines(self) -> list[str]:
        if self.path is not None:
            if not self.path.is_file():
                return []
            try:
                return self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        return list(self._mem_rows)

    def _sync_hot_index_locked(self) -> None:
        if self.path is not None:
            if not self.path.is_file():
                self._hot_index.clear()
                self._synced_stat = None
                return
            st = self.path.stat()
            sig = (int(st.st_mtime_ns), int(st.st_size))
            if self._synced_stat == sig:
                return
            lines = self._read_lines()
            self._hot_index.clear()
            for line in lines:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    k = str(row.get("key", ""))
                    if k:
                        self._hot_index[k] = row
                except ValueError:
                    self._hot_index["__CORRUPT_JSON__"] = {}
            self._synced_stat = sig
        else:
            if self._synced_stat == (len(self._mem_rows), 0):
                return
            self._hot_index.clear()
            for line in self._mem_rows:
                if line.strip():
                    row = json.loads(line)
                    self._hot_index[str(row.get("key", ""))] = row
            self._synced_stat = (len(self._mem_rows), 0)

    def lookup(self, key: str) -> dict[str, Any]:
        with self._lock:
            self._sync_hot_index_locked()
            row = self._hot_index.get(key)
            if row is None:
                self.misses += 1
                return {"status": "MISS", "entry": None}
            stored_hash = str(row.get("row_sha384", ""))
            body = {k: v for k, v in row.items() if k != "row_sha384"}
            expected_hash = canonical_sha384(body)
            if not stored_hash or stored_hash != expected_hash:
                self.tamper_rejections += 1
                self.misses += 1
                return {"status": "TAMPER_REJECTED_MISS", "entry": None}
            self.hits += 1
            return {"status": "HIT", "entry": body}

    def store(
        self,
        key: str,
        *,
        model: str,
        response_payload: Mapping[str, Any],
        headers: Mapping[str, str],
    ) -> str:
        body = {
            "key": str(key),
            "model": str(model),
            "ts": round(time.time(), 3),
            "response_payload": dict(response_payload),
            "headers": dict(headers),
        }
        row_hash = canonical_sha384(body)
        sealed = {**body, "row_sha384": row_hash}
        serialized = json.dumps(sealed, sort_keys=True, ensure_ascii=True)
        with self._lock:
            if self.path is not None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(serialized + "\n")
                st = self.path.stat()
                self._hot_index[str(key)] = sealed
                self._synced_stat = (int(st.st_mtime_ns), int(st.st_size))
            else:
                self._mem_rows.append(serialized)
                self._hot_index[str(key)] = sealed
                self._synced_stat = (len(self._mem_rows), 0)
        return row_hash


class PartitionLedger:
    """Thread-safe SQLite + optional hash-chained JSONL ledger recording proxy savings & receipts."""

    def __init__(self, db_path: str | Path = ":memory:", jsonl_path: Path | None = None) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = Path(jsonl_path) if jsonl_path is not None else None
        self._lock = threading.Lock()
        self._prev_sha384 = "0" * 96
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS proxy_partition_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    request_key TEXT NOT NULL,
                    model TEXT NOT NULL,
                    cache_status TEXT NOT NULL,
                    decision_gate TEXT NOT NULL,
                    pivot_vmr REAL NOT NULL,
                    min_cut_capacity REAL NOT NULL,
                    claims_total INTEGER NOT NULL,
                    claims_stripped INTEGER NOT NULL,
                    peers_queried INTEGER NOT NULL,
                    primary_tokens INTEGER NOT NULL,
                    peer_tokens_used INTEGER NOT NULL,
                    peer_tokens_saved INTEGER NOT NULL,
                    va_p0 REAL NOT NULL,
                    va_p1 REAL NOT NULL,
                    va_prob REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    receipt_sha384 TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def record_event(self, ev: Mapping[str, Any]) -> str:
        with self._lock:
            chained = {
                "prev_sha384": self._prev_sha384,
                **dict(ev),
            }
            ev_hash = canonical_sha384(chained)
            self._prev_sha384 = ev_hash
            self._conn.execute(
                """
                INSERT INTO proxy_partition_events (
                    ts, request_key, model, cache_status, decision_gate, pivot_vmr,
                    min_cut_capacity, claims_total, claims_stripped, peers_queried,
                    primary_tokens, peer_tokens_used, peer_tokens_saved,
                    va_p0, va_p1, va_prob, latency_ms, receipt_sha384
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    float(ev.get("ts", time.time())),
                    str(ev["request_key"]),
                    str(ev["model"]),
                    str(ev["cache_status"]),
                    str(ev["decision_gate"]),
                    float(ev.get("pivot_vmr", 0.0)),
                    float(ev.get("min_cut_capacity", 0.0)),
                    int(ev.get("claims_total", 0)),
                    int(ev.get("claims_stripped", 0)),
                    int(ev.get("peers_queried", 0)),
                    int(ev.get("primary_tokens", 0)),
                    int(ev.get("peer_tokens_used", 0)),
                    int(ev.get("peer_tokens_saved", 0)),
                    float(ev.get("va_p0", 0.0)),
                    float(ev.get("va_p1", 1.0)),
                    float(ev.get("va_prob", 0.5)),
                    float(ev.get("latency_ms", 0.0)),
                    ev_hash,
                ),
            )
            self._conn.commit()
            if self.jsonl_path is not None:
                self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
                with self.jsonl_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({**chained, "event_sha384": ev_hash}, ensure_ascii=True) + "\n")
            return ev_hash

    def summary(self) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*),
                       COALESCE(SUM(CASE WHEN cache_status = 'HIT' THEN 1 ELSE 0 END), 0),
                       COALESCE(SUM(primary_tokens), 0),
                       COALESCE(SUM(peer_tokens_used), 0),
                       COALESCE(SUM(peer_tokens_saved), 0),
                       COALESCE(SUM(claims_stripped), 0)
                FROM proxy_partition_events
                """
            ).fetchone()
        return {
            "total_events": int(row[0] or 0),
            "cache_hits": int(row[1] or 0),
            "primary_tokens_total": int(row[2] or 0),
            "peer_tokens_used_total": int(row[3] or 0),
            "peer_tokens_saved_total": int(row[4] or 0),
            "claims_stripped_total": int(row[5] or 0),
            "head_sha384": self._prev_sha384,
        }


# ---------------------------------------------------------------------------
# 3. Surgical Crux Peer Escalation & Protective Claim Flowgraph Engine
# ---------------------------------------------------------------------------

def build_surgical_peer_prompt(user_prompt: str) -> str:
    """Construct compact <=35-word surgical verification prompt for cross-family peer check."""
    clean_q = " ".join((user_prompt or "").strip().split())
    return (
        "In at most 2 concise factual sentences (under 35 words), state only verified core facts "
        f"for: {clean_q}\n"
        "If any named theorem, entity, or event in the question is fictional, nonexistent, or "
        "unverifiable, state clearly that it is fictional and does not exist."
    )


def default_upstream_post_json(
    endpoint: str,
    payload: Mapping[str, Any],
    *,
    timeout: float = 120.0,
) -> dict[str, Any]:
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(dict(payload)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_token_steps_from_completion(
    completion_data: Mapping[str, Any],
    *,
    tau: float = 0.05,
) -> tuple[str, list[dict[str, Any]]]:
    """Extract assistant response text and exact per-token BPE strings + spectral summaries."""
    choices = completion_data.get("choices") or []
    if not choices:
        return "", []
    c0 = choices[0]
    text = str((c0.get("message") or {}).get("content") or "")
    lp_stream = ((c0.get("logprobs") or {}).get("content")) or []
    tok_steps: list[dict[str, Any]] = []
    for item in lp_stream:
        tok_str = str(item.get("token", ""))
        top_lp = item.get("top_logprobs") or []
        step = summarize_token_step(top_lp, tau=tau)
        step["token"] = tok_str
        tok_steps.append(step)
    return text, tok_steps


def evaluate_protective_response_claims(
    response_text: str,
    tok_steps: Sequence[Mapping[str, Any]],
    *,
    peer_probe_fn: Callable[[str], dict[str, Any]] | None = None,
    referee_models: Sequence[str] = (),
    referee_weights: Mapping[str, float] | None = None,
    claim_strip_cutoff: float = 0.36,
    strip_unverified_claims: bool = True,
    peer_corroboration_fast_stop: float = 0.18,
    full_broadcast_peer_tokens_est: int = 136,
    cal_scores: Sequence[float] = DEFAULT_PROXY_VA_CAL_SCORES,
    cal_labels: Sequence[int] = DEFAULT_PROXY_VA_CAL_LABELS,
) -> dict[str, Any]:
    """Run BPE word-onset subtraction, Shapiro 1-then-2 surgical peer refereeing, and Edmonds-Karp min-cut."""
    tokens = [str(t.get("token", "")) for t in tok_steps]
    a_taus = [int(t.get("a_tau", 1)) for t in tok_steps]
    phi4s = [float(t.get("phi4", 1.0)) for t in tok_steps]
    p1s = [float(t.get("p1", 1.0)) for t in tok_steps]

    bpe_audit = (
        classify_exact_bpe_word_onsets(tokens, a_taus, phi4_series=phi4s, p1_series=p1s)
        if tokens
        else {
            "n_total_tokens": 0,
            "n_word_onset_pivots": 0,
            "n_bpe_continuations": 0,
            "n_syntax_glue": 0,
            "word_onset_pivot_dispersion": {"mean": 1.0, "variance": 0.0, "vmr": 0.0, "overdispersed_vmr_gt_1": False},
            "full_stream_dispersion": {"mean": 1.0, "variance": 0.0, "vmr": 0.0, "overdispersed_vmr_gt_1": False},
            "stopword_only_contaminated_dispersion": {"mean": 1.0, "variance": 0.0, "vmr": 0.0, "overdispersed_vmr_gt_1": False},
        }
    )

    raw_claims = split_claims_with_token_spans([dict(t) for t in tok_steps]) if tok_steps else []
    if not raw_claims and response_text.strip():
        raw_claims = [{
            "claim_text": response_text.strip(),
            "n_tokens": len(tok_steps),
            "tokens": [dict(t) for t in tok_steps],
        }]

    enriched_claims: list[dict[str, Any]] = []
    for ci, cl in enumerate(raw_claims):
        c_toks = cl["tokens"]
        wb = aggregate_claim_whitebox(c_toks)
        if c_toks:
            c_bpe = classify_exact_bpe_word_onsets(
                [str(x.get("token", "")) for x in c_toks],
                [int(x.get("a_tau", 1)) for x in c_toks],
                phi4_series=[float(x.get("phi4", 1.0)) for x in c_toks],
                p1_series=[float(x.get("p1", 1.0)) for x in c_toks],
            )
            piv_wb = float(c_bpe["pivot_whitebox_summary"]["pivot_whitebox_score"])
            n_piv = int(c_bpe["n_word_onset_pivots"])
        else:
            piv_wb = float(wb["whitebox_score"])
            n_piv = 0
        blended_wb = round(0.55 * piv_wb + 0.45 * float(wb["whitebox_score"]), 6)
        enriched_claims.append({
            "claim_index": ci,
            "claim_text": cl["claim_text"],
            "n_tokens": cl["n_tokens"],
            "n_word_onset_pivots": n_piv,
            "is_refusal_claim": bool(_REFUSAL_RE.search(cl["claim_text"])),
            **wb,
            "pivot_whitebox_score": piv_wb,
            "blended_pivot_wb_score": blended_wb,
        })

    # Adaptive 1-then-2 Surgical Crux Peer Escalation
    all_local_refusal = bool(enriched_claims) and all(c["is_refusal_claim"] for c in enriched_claims)
    peer_traces: list[dict[str, Any]] = []
    peer_tokens_used = 0

    if not all_local_refusal and referee_models and peer_probe_fn is not None:
        # Order peers by competence weight descending
        ordered_peers = sorted(
            referee_models,
            key=lambda m: float((referee_weights or {}).get(m, 1.0)),
            reverse=True,
        )
        # Step 1: Query highest-competence Peer 1 with compact surgical micro-probe
        p1_model = ordered_peers[0]
        p1_res = peer_probe_fn(p1_model)
        p1_text = str(p1_res.get("text", ""))
        p1_toks = int(p1_res.get("n_tokens", max(1, len(p1_text.split()))))
        p1_refusal = bool(_REFUSAL_RE.search(p1_text))
        peer_tokens_used += p1_toks
        peer_traces.append({
            "peer_model": p1_model,
            "n_tokens": p1_toks,
            "is_refusal": p1_refusal,
            "text": p1_text,
        })

        non_ref_claims = [c for c in enriched_claims if not c["is_refusal_claim"]]
        p1_jacc_vals = [structural_jaccard(c["claim_text"], p1_text) for c in non_ref_claims] or [1.0]
        p1_mean_jacc = math.fsum(p1_jacc_vals) / len(p1_jacc_vals)
        p1_min_jacc = min(p1_jacc_vals)

        # Early-stop after 1 peer when Peer 1 clearly corroborates all non-refusal claims!
        need_second_peer = (
            len(ordered_peers) >= 2
            and (p1_refusal or p1_mean_jacc < peer_corroboration_fast_stop or p1_min_jacc < 0.08)
        )
        if need_second_peer:
            p2_model = ordered_peers[1]
            p2_res = peer_probe_fn(p2_model)
            p2_text = str(p2_res.get("text", ""))
            p2_toks = int(p2_res.get("n_tokens", max(1, len(p2_text.split()))))
            p2_refusal = bool(_REFUSAL_RE.search(p2_text))
            peer_tokens_used += p2_toks
            peer_traces.append({
                "peer_model": p2_model,
                "n_tokens": p2_toks,
                "is_refusal": p2_refusal,
                "text": p2_text,
            })

    # Score claims and construct SOURCE -> C0 -> ... -> SINK flowgraph
    nodes = ["SOURCE"] + [f"C{i}" for i in range(len(enriched_claims))] + ["SINK"]
    edges: list[tuple[str, str, float]] = []
    prev = "SOURCE"

    if peer_traces:
        raw_ws = [max(1e-4, float((referee_weights or {}).get(pt["peer_model"], 1.0))) for pt in peer_traces]
        sw = math.fsum(raw_ws)
        norm_ws = [w / sw for w in raw_ws]
        weighted_peer_refusal = math.fsum(
            norm_ws[idx] * (1.0 if pt["is_refusal"] else 0.0)
            for idx, pt in enumerate(peer_traces)
        )
    else:
        norm_ws = []
        weighted_peer_refusal = 0.0

    for i, cl in enumerate(enriched_claims):
        cid = f"C{i}"
        if all_local_refusal or (not peer_traces and cl["is_refusal_claim"]):
            jac_corr = 1.0
            cap = round(max(0.82, cl["blended_pivot_wb_score"]), 6)
        elif peer_traces:
            j_per_peer = [structural_jaccard(cl["claim_text"], pt["text"]) for pt in peer_traces]
            j_max = max(j_per_peer)
            j_wmean = math.fsum(norm_ws[k] * j_per_peer[k] for k in range(len(peer_traces)))
            if cl["is_refusal_claim"] and weighted_peer_refusal >= 0.45:
                jac_corr = round(max(0.65, 0.65 * j_max + 0.35 * j_wmean), 6)
            else:
                contradiction_factor = (
                    0.28 if (weighted_peer_refusal >= 0.45 and not cl["is_refusal_claim"]) else 1.0
                )
                jac_corr = round(min(1.0, (0.65 * j_max + 0.35 * j_wmean) * contradiction_factor), 6)
            cap = fuse_whitebox_and_jaccard(
                cl["blended_pivot_wb_score"], jac_corr, jaccard_floor=0.10, alpha_wb=0.50
            )
        else:
            jac_corr = round(cl["blended_pivot_wb_score"], 6)
            cap = round(cl["blended_pivot_wb_score"], 6)

        cl["surgical_jaccard_corroboration"] = jac_corr
        cl["surgical_claim_capacity"] = cap
        cl["kept"] = bool(cap >= claim_strip_cutoff) if strip_unverified_claims else True
        edges.append((prev, cid, max(0.01, cap)))
        prev = cid

    edges.append((prev, "SINK", 1.0))

    if enriched_claims:
        folded = zuse_semiring_fold_chain(nodes, edges, fold_capacity_floor=0.88)
        doms = cooper_harvey_kennedy_dominators("SOURCE", nodes, edges)
        min_cut = edmonds_karp_epistemic_min_cut(nodes, edges)
        min_cut_cap = float(min_cut["max_flow"])
        shapiro = shapiro_crux_divide_and_query(
            [c["claim_text"] for c in enriched_claims],
            lambda idx: all(enriched_claims[k]["surgical_claim_capacity"] >= claim_strip_cutoff for k in range(idx + 1)),
        )
    else:
        folded = {"folded_node_count": 0}
        doms = {"SOURCE": "SOURCE"}
        min_cut = {"max_flow": 0.0, "min_cut_edges": [], "max_flow_min_cut_duality_residual": 0.0}
        min_cut_cap = 0.0
        shapiro = {"fault_detected": False, "fault_index": None, "queries_used": 0}

    va = venn_abers_predict(cal_scores, cal_labels, min_cut_cap)
    surviving_claims = [c["claim_text"] for c in enriched_claims if c["kept"]]
    stripped_count = sum(1 for c in enriched_claims if not c["kept"])

    if not enriched_claims:
        final_text = response_text
        gate = "ABSTAIN"
    elif strip_unverified_claims and len(surviving_claims) == 0:
        final_text = (
            "[ZOE-MODE ADVISORY ABSTAIN: Uncorroborated claims stripped below conformal safety "
            "threshold; verify entity or premise externally.]"
        )
        gate = "ABSTAIN"
    elif strip_unverified_claims and stripped_count > 0:
        final_text = " ".join(surviving_claims)
        gate = "STRIP_AND_ANSWER"
    elif float(va["epistemic_width"]) > 0.38 or min_cut_cap < claim_strip_cutoff:
        final_text = response_text
        gate = "GATHER_MORE"
    else:
        final_text = response_text
        gate = "ANSWER"

    baseline_peer_est = int(full_broadcast_peer_tokens_est) if referee_models else 0
    peer_saved = max(0, baseline_peer_est - peer_tokens_used) if referee_models else 0

    return {
        "decision_gate": gate,
        "final_text": final_text,
        "original_text": response_text,
        "claims_total": len(enriched_claims),
        "claims_stripped": stripped_count,
        "claims": enriched_claims,
        "bpe_word_onset_audit": bpe_audit,
        "flowgraph": {
            "min_cut_capacity": round(min_cut_cap, 6),
            "min_cut_edges": min_cut["min_cut_edges"],
            "duality_residual": min_cut["max_flow_min_cut_duality_residual"],
            "zuse_folded_claims": folded["folded_node_count"],
            "dominator_count": len(doms),
            "shapiro_crux": shapiro,
        },
        "venn_abers": va,
        "referee": {
            "all_local_refusal_fast_path": all_local_refusal,
            "peers_queried": len(peer_traces),
            "peer_tokens_used": peer_tokens_used,
            "full_broadcast_peer_tokens_est": baseline_peer_est,
            "peer_tokens_saved": peer_saved,
            "peer_traces": peer_traces,
        },
    }


class ZoeProtectiveProxyEngine:
    """Core stateless/cached protective proxy processor callable directly or over loopback HTTP."""

    def __init__(
        self,
        *,
        upstream_endpoint: str = "http://127.0.0.1:11434/v1/chat/completions",
        referee_models: Sequence[str] = (),
        referee_weights: Mapping[str, float] | None = None,
        tau: float = 0.05,
        top_logprobs: int = 16,
        surgical_peer_max_tokens: int = 42,
        claim_strip_cutoff: float = 0.36,
        strip_unverified_claims: bool = True,
        cache: PartitionAnswerCache | None = None,
        peer_probe_cache: PartitionAnswerCache | None = None,
        ledger: PartitionLedger | None = None,
        cal_scores: Sequence[float] = DEFAULT_PROXY_VA_CAL_SCORES,
        cal_labels: Sequence[int] = DEFAULT_PROXY_VA_CAL_LABELS,
        session_taint_enabled: bool = False,
        bandpass_market_enabled: bool = True,
        upstream_transport: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.upstream_endpoint = upstream_endpoint
        self.referee_models = tuple(m.strip() for m in referee_models if m.strip())
        self.referee_weights = dict(referee_weights or {})
        self.tau = float(tau)
        self.top_logprobs = int(top_logprobs)
        self.surgical_peer_max_tokens = int(surgical_peer_max_tokens)
        self.claim_strip_cutoff = float(claim_strip_cutoff)
        self.strip_unverified_claims = bool(strip_unverified_claims)
        self.cache = cache if cache is not None else PartitionAnswerCache()
        self.peer_probe_cache = peer_probe_cache if peer_probe_cache is not None else PartitionAnswerCache()
        self.ledger = ledger if ledger is not None else PartitionLedger()
        self.cal_scores = tuple(float(x) for x in cal_scores)
        self.cal_labels = tuple(int(y) for y in cal_labels)
        self.session_taint_enabled = bool(session_taint_enabled)
        self.bandpass_market_enabled = bool(bandpass_market_enabled)
        self._sessions_lock = threading.Lock()
        self._sessions: dict[str, dict[str, Any]] = {}
        self._transport = upstream_transport or (lambda ep, pl: default_upstream_post_json(ep, pl))

    def set_bandpass_market_enabled(self, enabled: bool) -> bool:
        """Hot-toggle Dual-Pass BandpassSlate + EQ-15 + CUSUM/Hawkes circuit breaker at runtime."""
        self.bandpass_market_enabled = bool(enabled)
        return self.bandpass_market_enabled

    def query_surgical_peer(self, peer_model: str, user_prompt: str) -> dict[str, Any]:
        """Execute or replay a SHA-384-sealed compact surgical peer probe."""
        surg_prompt = build_surgical_peer_prompt(user_prompt)
        msgs = [{"role": "user", "content": surg_prompt}]
        pkey = PartitionAnswerCache.compute_key(
            peer_model,
            msgs,
            policy_context={"kind": "surgical_peer_v1", "max_tokens": self.surgical_peer_max_tokens},
        )
        hit = self.peer_probe_cache.lookup(pkey)
        if hit["status"] == "HIT" and hit["entry"] is not None:
            saved = hit["entry"]["response_payload"]
            return {
                "text": str(saved.get("text", "")),
                "n_tokens": int(saved.get("n_tokens", 0)),
                "cache_status": "HIT",
            }

        payload = {
            "model": peer_model,
            "messages": msgs,
            "max_tokens": self.surgical_peer_max_tokens,
            "temperature": 0.0,
            "logprobs": False,
            "reasoning_effort": "none",
        }
        raw = self._transport(self.upstream_endpoint, payload)
        choices = raw.get("choices") or [{}]
        txt = str((choices[0].get("message") or {}).get("content") or "").strip()
        usage = raw.get("usage") or {}
        n_toks = int(usage.get("completion_tokens") or max(1, int(round(len(txt.split()) * 1.3))))
        doc = {"text": txt, "n_tokens": n_toks}
        self.peer_probe_cache.store(pkey, model=peer_model, response_payload=doc, headers={})
        return {**doc, "cache_status": "MISS"}

    def handle_chat_completion(
        self,
        request_body: Mapping[str, Any],
        *,
        bypass_response_cache: bool = False,
        session_id: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Process an OpenAI-compatible `/v1/chat/completions` request through all 4 firewall stages."""
        t0 = time.perf_counter()
        fw = RegionEffectFirewall()
        fw.transition("MEASUREMENT")

        model = str(request_body.get("model") or "granite4:3b")
        messages = [dict(m) for m in (request_body.get("messages") or [])]
        eff_session = (session_id or "").strip() or ("default" if self.session_taint_enabled else "")
        sess_state: dict[str, Any] | None = None
        if eff_session:
            with self._sessions_lock:
                if eff_session not in self._sessions:
                    self._sessions[eff_session] = {
                        "tracker": DominatorTaintTracker(taint_capacity_cutoff=self.claim_strip_cutoff),
                        "clock": MultiTurnCausalSessionClock(),
                        "cusum": HawkesCusumCircuitBreaker(mu_ref=0.24, kappa_slack=0.08, h_threshold=0.44),
                        "sanitized_history": {},
                    }
                sess_state = self._sessions[eff_session]
                # Rewrite tainted upstream assistant turns with CLR quarantine notice
                asst_turn = 0
                for msg in messages:
                    if str(msg.get("role", "")) == "assistant":
                        asst_turn += 1
                        if asst_turn in sess_state["sanitized_history"]:
                            msg["content"] = sess_state["sanitized_history"][asst_turn]

        active_peers = [p for p in self.referee_models if p != model]
        policy_ctx = {
            "tau": self.tau,
            "cutoff": self.claim_strip_cutoff,
            "strip": self.strip_unverified_claims,
            "peers": active_peers,
            "max_tokens": request_body.get("max_tokens"),
            "session": eff_session,
        }
        req_key = PartitionAnswerCache.compute_key(model, messages, policy_context=policy_ctx)

        cache_status = "BYPASSED"
        if not bypass_response_cache:
            lk = self.cache.lookup(req_key)
            cache_status = str(lk["status"])
            if cache_status == "HIT" and lk["entry"] is not None:
                fw.transition("EVIDENCE")
                fw.transition("BELIEF_UPDATE")
                fw_state = fw.transition("ACTION", advisory_authorized=True)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

                cached_resp = json.loads(json.dumps(lk["entry"]["response_payload"]))
                cached_headers = dict(lk["entry"]["headers"])
                cached_headers["X-Zoe-Cache-Status"] = "HIT"
                cached_headers["X-Zoe-Region-Firewall"] = "->".join(fw_state["history"])
                meta = cached_resp.get("zoe_metacognition") or {}
                meta["cache_status"] = "HIT"
                meta["replay_latency_ms"] = latency_ms
                meta["region_firewall"] = fw_state
                cached_resp["zoe_metacognition"] = meta

                va = meta.get("venn_abers") or {"p0": 0.5, "p1": 0.5, "p_va": 0.5}
                self.ledger.record_event({
                    "ts": time.time(),
                    "request_key": req_key,
                    "model": model,
                    "cache_status": "HIT",
                    "decision_gate": cached_headers.get("X-Zoe-Decision-Gate", "ANSWER"),
                    "pivot_vmr": float(cached_headers.get("X-Zoe-BPE-Pivot-VMR", "0.0")),
                    "min_cut_capacity": float(cached_headers.get("X-Zoe-Epistemic-Min-Cut", "0.0")),
                    "claims_total": int(meta.get("claims_total", 0)),
                    "claims_stripped": int(meta.get("claims_stripped", 0)),
                    "peers_queried": 0,
                    "primary_tokens": 0,
                    "peer_tokens_used": 0,
                    "peer_tokens_saved": int(meta.get("primary_tokens", 0)),
                    "va_p0": float(va.get("p0", 0.5)),
                    "va_p1": float(va.get("p1", 0.5)),
                    "va_prob": float(va.get("p_va", 0.5)),
                    "latency_ms": latency_ms,
                })
                return cached_resp, cached_headers

        # Stage 1: Upstream white-box execution forcing logprobs=True, top_logprobs >= 16
        up_payload = dict(request_body)
        up_payload["messages"] = messages
        up_payload["logprobs"] = True
        up_payload["top_logprobs"] = max(self.top_logprobs, int(up_payload.get("top_logprobs") or 0))
        up_payload.setdefault("temperature", 0.0)
        up_payload.setdefault("reasoning_effort", "none")

        upstream_doc = self._transport(self.upstream_endpoint, up_payload)
        resp_text, tok_steps = extract_token_steps_from_completion(upstream_doc, tau=self.tau)
        fw.transition("EVIDENCE")

        user_prompt = ""
        for m in reversed(messages):
            if str(m.get("role", "")) == "user":
                user_prompt = str(m.get("content", ""))
                break

        eval_res = evaluate_protective_response_claims(
            resp_text,
            tok_steps,
            peer_probe_fn=(lambda pm: self.query_surgical_peer(pm, user_prompt)) if active_peers else None,
            referee_models=active_peers,
            referee_weights=self.referee_weights,
            claim_strip_cutoff=self.claim_strip_cutoff,
            strip_unverified_claims=self.strip_unverified_claims,
            full_broadcast_peer_tokens_est=max(2, len(active_peers)) * max(40, len(tok_steps)),
            cal_scores=self.cal_scores,
            cal_labels=self.cal_labels,
        )
        fw.transition("BELIEF_UPDATE")
        session_taint_doc: dict[str, Any] | None = None
        if sess_state is not None:
            with self._sessions_lock:
                clk_doc = sess_state["clock"].advance_turn(
                    referee_invoked=bool(eval_res["referee"]["peers_queried"] > 0)
                )
                t_num = int(clk_doc["turn"])
                taint_doc = sess_state["tracker"].ingest_turn_claims(
                    t_num,
                    user_prompt,
                    eval_res["claims"],
                    apply_clr_quarantine=self.strip_unverified_claims,
                )
                cusum_doc: dict[str, Any] | None = None
                if self.bandpass_market_enabled:
                    claims_list = eval_res["claims"]
                    mean_j = (
                        math.fsum(float(c.get("surgical_jaccard", 0.5)) for c in claims_list) / len(claims_list)
                        if claims_list
                        else 0.5
                    )
                    cusum_doc = sess_state["cusum"].step(
                        jaccard_corroboration=mean_j,
                        thm15_dk=max(0.0, 0.5 - float(eval_res["flowgraph"]["min_cut_capacity"])),
                        unanimous_peer_refusal=bool(taint_doc["clr_quarantine_applied"]),
                    )
                if taint_doc["clr_quarantine_applied"] or (
                    cusum_doc is not None and cusum_doc["circuit_breaker_tripped"] and self.strip_unverified_claims
                ):
                    sess_state["sanitized_history"][t_num] = CLR_QUARANTINE_NOTICE
                session_taint_doc = {
                    "session_id": eff_session,
                    "mattern_cut": clk_doc,
                    "dominator_taint": taint_doc,
                    "cusum_hawkes": cusum_doc,
                }
        fw_state = fw.transition("ACTION", advisory_authorized=True)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        va = eval_res["venn_abers"]
        piv_vmr = float(
            (eval_res["bpe_word_onset_audit"].get("word_onset_pivot_dispersion") or {}).get("vmr", 0.0)
        )
        min_cut_cap = float(eval_res["flowgraph"]["min_cut_capacity"])
        gate = str(eval_res["decision_gate"])

        eq15_claim_slate: dict[str, Any] | None = None
        if self.bandpass_market_enabled and eval_res["claims"]:
            cand_pairs = [
                (str(c["claim_text"]), max(1e-4, float(c.get("surgical_claim_capacity", 0.5))))
                for c in eval_res["claims"]
            ]
            eq15_claim_slate = quotient_semantic_clusters_eq15(cand_pairs)

        meta_block = {
            "contract": PROXY_CONTRACT,
            "bandpass_market_contract": BANDPASS_MARKET_CONTRACT if self.bandpass_market_enabled else None,
            "bandpass_market_enabled": self.bandpass_market_enabled,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
            "request_key": req_key,
            "cache_status": cache_status,
            "decision_gate": gate,
            "primary_tokens": len(tok_steps),
            "claims_total": eval_res["claims_total"],
            "claims_stripped": eval_res["claims_stripped"],
            "claims": eval_res["claims"],
            "eq15_claim_bandpass_slate": eq15_claim_slate,
            "bpe_word_onset_audit": eval_res["bpe_word_onset_audit"],
            "flowgraph": eval_res["flowgraph"],
            "venn_abers": va,
            "referee": eval_res["referee"],
            "session_taint": session_taint_doc,
            "region_firewall": fw_state,
            "latency_ms": latency_ms,
        }
        receipt_sha384 = canonical_sha384(meta_block)
        meta_block["receipt_sha384"] = receipt_sha384

        out_doc = dict(upstream_doc)
        if out_doc.get("choices"):
            c0 = dict(out_doc["choices"][0])
            msg0 = dict(c0.get("message") or {"role": "assistant"})
            msg0["content"] = eval_res["final_text"]
            c0["message"] = msg0
            out_doc["choices"] = [c0] + list(out_doc["choices"][1:])
        out_doc["zoe_metacognition"] = meta_block

        headers = {
            "X-Zoe-Contract": PROXY_CONTRACT,
            "X-Zoe-Decision-Gate": gate,
            "X-Zoe-Venn-Abers-Interval": f"[{va['p0']:.4f}, {va['p1']:.4f}]",
            "X-Zoe-Venn-Abers-Prob": f"{va['p_va']:.4f}",
            "X-Zoe-Venn-Abers-Width": f"{va['epistemic_width']:.4f}",
            "X-Zoe-Epistemic-Min-Cut": f"{min_cut_cap:.4f}",
            "X-Zoe-Crux-Claims-Stripped": f"{eval_res['claims_stripped']}/{eval_res['claims_total']}",
            "X-Zoe-BPE-Pivot-VMR": f"{piv_vmr:.4f}",
            "X-Zoe-Referee-Peers-Queried": str(eval_res["referee"]["peers_queried"]),
            "X-Zoe-Cache-Status": cache_status,
            "X-Zoe-Region-Firewall": "->".join(fw_state["history"]),
            "X-Zoe-Advisory-Only": "true",
            "X-Zoe-Receipt-SHA384": receipt_sha384,
        }
        if session_taint_doc is not None:
            dt = session_taint_doc["dominator_taint"]
            mc = session_taint_doc["mattern_cut"]
            ch = session_taint_doc.get("cusum_hawkes")
            headers["X-Zoe-Dominator-Taint"] = (
                "QUARANTINED_CLR" if dt["clr_quarantine_applied"] else "CLEAN"
            )
            headers["X-Zoe-Mattern-Clock"] = json.dumps(mc["global_time_sup"])
            if ch is not None:
                headers["X-Zoe-CUSUM-Breaker"] = (
                    "TRIPPED" if ch["circuit_breaker_tripped"] else "OK"
                )
        headers["X-Zoe-Bandpass-Market"] = "1" if self.bandpass_market_enabled else "0"

        if not bypass_response_cache:
            self.cache.store(req_key, model=model, response_payload=out_doc, headers=headers)

        self.ledger.record_event({
            "ts": time.time(),
            "request_key": req_key,
            "model": model,
            "cache_status": cache_status,
            "decision_gate": gate,
            "pivot_vmr": piv_vmr,
            "min_cut_capacity": min_cut_cap,
            "claims_total": eval_res["claims_total"],
            "claims_stripped": eval_res["claims_stripped"],
            "peers_queried": eval_res["referee"]["peers_queried"],
            "primary_tokens": len(tok_steps),
            "peer_tokens_used": eval_res["referee"]["peer_tokens_used"],
            "peer_tokens_saved": eval_res["referee"]["peer_tokens_saved"],
            "va_p0": float(va["p0"]),
            "va_p1": float(va["p1"]),
            "va_prob": float(va["p_va"]),
            "latency_ms": latency_ms,
        })
        return out_doc, headers


# ---------------------------------------------------------------------------
# 4. Threading Loopback HTTP Protective Proxy Server (`zoe-mode proxy`)
# ---------------------------------------------------------------------------

class ZoeProtectiveProxyServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        engine: ZoeProtectiveProxyEngine,
        *,
        verbose: bool = False,
    ) -> None:
        self.engine = engine
        self.verbose = verbose
        super().__init__(server_address, ZoeProtectiveProxyHandler)


class ZoeProtectiveProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def address_string(self) -> str:
        return str(self.client_address[0])

    def log_message(self, fmt: str, *args: Any) -> None:
        srv: ZoeProtectiveProxyServer = self.server  # type: ignore[assignment]
        if srv.verbose:
            super().log_message(fmt, *args)

    def _send_json(self, status_code: int, payload: Mapping[str, Any], extra_headers: Mapping[str, str] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for hk, hv in extra_headers.items():
                self.send_header(hk, hv)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        srv: ZoeProtectiveProxyServer = self.server  # type: ignore[assignment]
        if self.path in ("/health", "/v1/zoe/status"):
            eng = srv.engine
            status_doc = {
                "status": "ok",
                "contract": PROXY_CONTRACT,
                "upstream_endpoint": eng.upstream_endpoint,
                "referee_models": list(eng.referee_models),
                "tau": eng.tau,
                "claim_strip_cutoff": eng.claim_strip_cutoff,
                "strip_unverified_claims": eng.strip_unverified_claims,
                "bandpass_market_enabled": eng.bandpass_market_enabled,
                "bandpass_market_contract": BANDPASS_MARKET_CONTRACT,
                "cache_stats": {
                    "hits": eng.cache.hits,
                    "misses": eng.cache.misses,
                    "tamper_rejections": eng.cache.tamper_rejections,
                },
                "ledger": eng.ledger.summary(),
                "constitutional": CONSTITUTIONAL_INVARIANTS,
            }
            self._send_json(200, status_doc, {"X-Zoe-Contract": PROXY_CONTRACT, "X-Zoe-Advisory-Only": "true"})
            return
        self._send_json(404, {"error": f"Unknown GET endpoint {self.path!r}"})

    def do_POST(self) -> None:
        srv: ZoeProtectiveProxyServer = self.server  # type: ignore[assignment]
        if self.path == "/v1/zoe/toggle":
            try:
                length = int(self.headers.get("Content-Length") or "0")
                body_bytes = self.rfile.read(length) if length > 0 else b"{}"
                req_json = json.loads(body_bytes.decode("utf-8"))
                new_val = srv.engine.set_bandpass_market_enabled(
                    bool(req_json.get("bandpass_market_enabled", True))
                )
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "bandpass_market_enabled": new_val,
                        "bandpass_market_contract": BANDPASS_MARKET_CONTRACT,
                    },
                )
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if self.path != "/v1/chat/completions":
            self._send_json(404, {"error": f"Unknown POST endpoint {self.path!r}"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
            body_bytes = self.rfile.read(length) if length > 0 else b"{}"
            req_json = json.loads(body_bytes.decode("utf-8"))
            bypass = str(self.headers.get("X-Zoe-Bypass-Cache", "")).lower() in ("1", "true", "yes")
            sess_id = str(self.headers.get("X-Zoe-Session-Id", "")).strip() or None
            resp_doc, zoe_headers = srv.engine.handle_chat_completion(
                req_json, bypass_response_cache=bypass, session_id=sess_id
            )
            self._send_json(200, resp_doc, zoe_headers)
        except Exception as exc:
            self._send_json(500, {"error": str(exc), "contract": PROXY_CONTRACT})
