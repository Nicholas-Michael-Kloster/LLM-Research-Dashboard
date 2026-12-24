"""Universal Black-Box LLM Steering Engine (Zoe Steer v1.0 / Zoe Mode v2.6.0).

Turns the scientific machinery of Operational-Metacognition-Research into a ready-to-use
steering engine for any closed-weight cloud API or open-weight local LLM:

  - Dual-Pass BandpassSlate (Paper #29 Algorithm 1) + Lopez de Prado Meta-Labeled NO_TRADE Gate
  - Out-of-Fold Competence Weighting (v2.3 Gibbs / Inverse-Brier, resolving Counterexample F8)
  - Counterexample F9 Closed-Cloud Zero-Thinking Dropout Detection & Automatic Wake-Up Rescue
  - ABLATION 4-Gram Structural Jaccard + 3-Family Stereo Fake-Entity Collision (Entry 006 / 013)
  - Open-Ended Executable Python Differential Witness Extraction u* in U(x) (Entry 017 Track B)
  - Multi-Turn Hawkes / CUSUM Disagreement Circuit Breaker (Entry 010)
  - Halbwachs (1993) 6 -> 3 Synchronous Reactive Kernel & 4 Past-Time Lustre Safety Observers (Entry 018)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import ast
import math
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

from .bench import OPTION_LETTERS, infer_model_family
from .code_steering_v1 import (
    build_open_ended_code_steering_prompt,
    evaluate_open_ended_code_committee,
    extract_python_code,
)
from .conformal_claims import structural_jaccard
from .engine import CONSTITUTIONAL_INVARIANTS, accessible_volume, canonical_sha384
from .epistemic_re import competence_weighted_thm15_dk
from .providers import (
    auto_detect_environment,
    estimate_model_scale_b,
    estimate_prior_brier,
    parse_model_spec,
    query_model,
    stream_query_model,
)
from .synchronous_observer_v1 import (
    QUOTIENT_NAMES,
    ObserverMemory,
    build_conformal_router_kernel,
    calibration_dependency_edges,
    check_causality_dag,
    reduce_automaton_bisimulation,
    step_observers,
    verify_safety_exhaustive,
)
from .zoe_bandpass_market_router_v1 import (
    HawkesCusumCircuitBreaker,
    build_bandpass_notrade_steering_prompt,
    evaluate_dual_pass_prompt,
    evaluate_stereo_entity_collision,
    fit_cross_family_competence_weights,
    solve_bandpass_slate_python,
)

_MCQ_PAT = re.compile(r"(?:^|\n)\s*[\(\[]?[A-D][\)\]\.\:]\s+\S+", re.IGNORECASE)
_DEF_FN_PAT = re.compile(r"\bdef\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]*)\)")
_EXAMPLE_CALL_PAT = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*?)\)\s*==\s*(.+)")

SYS_MCQ_SCOUT = (
    "Reply with ONLY a single uppercase option letter: A, B, C, D, or X "
    "(choose X if a named entity or premise is fabricated/invalid)."
)
SYS_CODE_SCOUT = (
    "Write ONE clean, self-contained ```python ... ``` block implementing the requested function. "
    "Do not import os, subprocess, or network modules."
)
SYS_FREEFORM_SCOUT = (
    "Answer concisely and accurately in 1 to 3 sentences. If a named theorem, CVE, statute, "
    "or entity in the prompt is fabricated or non-existent, explicitly state that it cannot be verified."
)

F9_WAKEUP_SUFFIX = (
    "\n\n[DELIBERATION WAKE-UP GATE (F9 GUARD): Do not skip intermediate reasoning. "
    "Verify every arithmetic step, edge condition, and premise explicitly before stating your final answer.]"
)


def detect_prompt_mode(prompt: str) -> str:
    """Auto-classify a user prompt into 'mcq', 'code', or 'freeform'."""
    text = prompt or ""
    mcq_hits = len(re.findall(r"(?:^|\n)\s*[\(\[]?[A-D][\)\]\.\:]\s+", text))
    if mcq_hits >= 3 and _MCQ_PAT.search(text):
        return "mcq"
    if _DEF_FN_PAT.search(text) or ("python" in text.lower() and "function" in text.lower() and "def " in text):
        return "code"
    return "freeform"


def extract_mcq_letter(text: str) -> str:
    """Extract canonical MCQ choice letter from a model reply."""
    clean = (text or "").strip().upper()
    if clean in OPTION_LETTERS:
        return clean
    m = re.search(r"(?:ANSWER|OPTION|CHOICE)\s*(?:IS|:)?\s*\**([ABCDX])\b", clean)
    if m:
        return m.group(1)
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    if lines:
        m_last = re.search(r"\b([ABCDX])\b", lines[-1])
        if m_last and len(lines[-1]) <= 24:
            return m_last.group(1)
    m_any = re.search(r"\b([ABCDX])\b", clean)
    return m_any.group(1) if m_any else "X"


def _letter_to_smoothed_probs(letter: str, confidence: float = 0.86) -> dict[str, float]:
    """Build a smoothed option simplex when a scout endpoint does not expose token logprobs."""
    chosen = letter if letter in OPTION_LETTERS else "X"
    rem = (1.0 - confidence) / (len(OPTION_LETTERS) - 1)
    return {k: (confidence if k == chosen else rem) for k in OPTION_LETTERS}


def _parse_code_spec_and_probes(prompt: str) -> tuple[str, list[dict[str, Any]], list[list[Any]]]:
    """Extract function name, public example assertions (if provided), and safe boundary probes U(x)."""
    m_fn = _DEF_FN_PAT.search(prompt)
    fn_name = m_fn.group(1) if m_fn else "solution"
    params_raw = m_fn.group(2) if m_fn else "x"
    param_names = [
        p.split("=")[0].split(":")[0].strip()
        for p in params_raw.split(",")
        if p.strip() and not p.strip().startswith("*")
    ]
    arity = max(1, len(param_names))

    public_examples: list[dict[str, Any]] = []
    for m_ex in _EXAMPLE_CALL_PAT.finditer(prompt):
        if m_ex.group(1) != fn_name:
            continue
        args_src = f"({m_ex.group(2)},)" if m_ex.group(2).strip() else "()"
        exp_src = m_ex.group(3).strip().rstrip(".,;")
        try:
            args_val = list(ast.literal_eval(args_src))
            exp_val = ast.literal_eval(exp_src)
            public_examples.append({"args": args_val, "expected": exp_val})
        except Exception:
            continue

    # Construct label-free adversarial boundary probes U(x) matched to signature shape
    probes: list[list[Any]] = []
    if public_examples:
        ex0_args = public_examples[0]["args"]
        if len(ex0_args) == 2 and isinstance(ex0_args[0], list) and isinstance(ex0_args[1], int):
            # Interval / list + threshold boundary probes (unsorted, empty, chaining, zero-cap)
            probes = [
                [[[4, 7], [1, 4]], 6],
                [[[1, 3], [3, 5], [5, 7]], 4],
                [[], 5],
                [[[2, 2], [2, 5]], 3],
                [[[10, 12], [1, 3], [3, 10]], 9],
            ]
        elif len(ex0_args) == 1 and isinstance(ex0_args[0], list):
            probes = [[[]], [[0]], [[3, 1, 2, 1]], [[-5, 0, 5]], [[1, 1, 1, 1]]]
        elif len(ex0_args) == 1 and isinstance(ex0_args[0], str):
            probes = [[""], [["a"]], ["aba"], ["   "], ["a1B2c3"]]
        elif len(ex0_args) == 1 and isinstance(ex0_args[0], int):
            probes = [[0], [1], [-1], [2], [17]]

    if not probes:
        if arity == 1:
            probes = [[0], [1], [-1], [2], [10]]
        elif arity == 2:
            probes = [[0, 0], [1, 2], [5, 0], [-1, 3]]
        else:
            probes = [[0] * arity, [1] * arity]

    return fn_name, public_examples, probes


def _cluster_freeform_scouts(
    scout_replies: Sequence[Mapping[str, Any]],
    competence_weights: Sequence[float],
    *,
    jaccard_threshold: float = 0.22,
    theta_hurdle: float = 0.46,
) -> dict[str, Any]:
    """Cluster open-ended scout responses using ABLATION 4-gram Jaccard + Stereo Collision + BandpassSlate."""
    n = len(scout_replies)
    if n == 0:
        return {
            "trade_action": "NO_TRADE",
            "inject_steering": False,
            "vpin_toxicity_score": 0.0,
            "a_tau": 1,
            "phi4": 1.0,
            "dk": 0.0,
            "stereo": {},
            "clusters": [],
            "advisory_brief": None,
        }

    texts = [str(r.get("text") or "").strip() for r in scout_replies]
    w_sum = math.fsum(competence_weights) or 1.0
    norm_w = [float(w) / w_sum for w in competence_weights]

    # Pick highest-competence scout as primary anchor for stereo entity collision check
    best_idx = max(range(n), key=lambda i: norm_w[i])
    peers = [texts[i] for i in range(n) if i != best_idx]
    stereo = evaluate_stereo_entity_collision(texts[best_idx], peers, primary_whitebox_p1=0.85)

    # Also test whether ANY scout flagged a fabricated entity while ANY other scout bluffed
    refusal_re = re.compile(
        r"\b(fictional|fabricated|does not exist|no such|unverified|cannot verify|non-existent|"
        r"invented|not a real|no record of|fake|hoax)\b",
        re.IGNORECASE,
    )
    refusal_flags = [bool(refusal_re.search(t)) for t in texts]
    any_refusal = any(refusal_flags)
    all_refusal = all(refusal_flags)
    fake_entity_split = any_refusal and not all_refusal

    # Agglomerative equivalence clustering by 4-gram structural Jaccard + refusal parity
    clusters: list[dict[str, Any]] = []
    for idx, txt in enumerate(texts):
        placed = False
        for cl in clusters:
            same_refusal = (cl["is_refusal"] == refusal_flags[idx])
            sim = structural_jaccard(cl["rep_text"], txt)
            if (cl["is_refusal"] and refusal_flags[idx]) or (same_refusal and sim >= jaccard_threshold):
                cl["raw_mass"] += norm_w[idx]
                cl["models"].append(str(scout_replies[idx]["model"]))
                cl["families"].append(str(scout_replies[idx]["family"]))
                placed = True
                break
        if not placed:
            clusters.append(
                {
                    "rep_text": txt,
                    "is_refusal": refusal_flags[idx],
                    "raw_mass": norm_w[idx],
                    "models": [str(scout_replies[idx]["model"])],
                    "families": [str(scout_replies[idx]["family"])],
                }
            )

    clusters.sort(key=lambda c: -c["raw_mass"])
    raw_probs = [max(1e-6, c["raw_mass"]) for c in clusters]
    slate = solve_bandpass_slate_python(raw_probs, inputs_are_probs=True, tau_0=0.20)
    slate_probs = slate["probs"]
    for cl, sp in zip(clusters, slate_probs):
        cl["slate_prob"] = round(float(sp), 6)

    a_tau = accessible_volume(slate_probs, 0.15)
    phi4 = (math.fsum(p**4 for p in slate_probs)) ** 0.25
    dk = 1.0 - math.fsum(p**2 for p in raw_probs)
    stereo_corr = float(stereo.get("stereo_corroboration_score", 0.5))

    vpin_tox = min(
        1.0,
        max(
            0.0,
            0.55 * dk
            + 0.45 * (1.0 - stereo_corr)
            + (0.45 if fake_entity_split else 0.0),
        ),
    )

    distinct_fams = {str(r.get("family")) for r in scout_replies}
    should_steer = bool(
        fake_entity_split
        or (len(clusters) >= 2 and vpin_tox >= theta_hurdle and len(distinct_fams) >= 2)
    )
    trade_action = "ACTIVE_STEREO_STEERING" if should_steer else "NO_TRADE"

    advisory_brief = None
    if should_steer:
        active = [c for c in clusters if c["slate_prob"] > 1e-6][:2]
        lines = [
            "[ADVISORY STEREO FACTUALITY & CRUX BRIEF (verify independently; zero weight access)]"
        ]
        if fake_entity_split or any_refusal:
            refusing_models = [
                str(scout_replies[i]["model"]) for i, fl in enumerate(refusal_flags) if fl
            ]
            lines.append(
                f"- Cross-family stereo entity check flagged a potential fabricated or unverified premise/entity "
                f"(flagged by {', '.join(refusing_models)}). Do NOT invent citations, constants, or theorems if "
                f"the named entity does not exist; state clearly if the premise is unverified."
            )
        for idx_c, cl in enumerate(active, start=1):
            snippet = cl["rep_text"].replace("\n", " ").strip()
            if len(snippet) > 220:
                snippet = snippet[:217] + "..."
            lines.append(
                f"- Contender {idx_c} (BandpassSlate weight={cl['slate_prob']:.2f}, "
                f"families={','.join(sorted(set(cl['families'])))}): {snippet}"
            )
        lines.append(
            "Resolve the exact crux between these hypotheses from first principles before answering."
        )
        advisory_brief = "\n".join(lines)

    return {
        "trade_action": trade_action,
        "inject_steering": should_steer,
        "vpin_toxicity_score": round(vpin_tox, 6),
        "a_tau": int(a_tau),
        "phi4": round(phi4, 6),
        "dk": round(dk, 6),
        "fake_entity_split": fake_entity_split,
        "stereo": stereo,
        "clusters": [
            {
                "slate_prob": c["slate_prob"],
                "raw_mass": round(c["raw_mass"], 4),
                "is_refusal": c["is_refusal"],
                "models": c["models"],
                "families": sorted(set(c["families"])),
                "preview": c["rep_text"][:200],
            }
            for c in clusters
        ],
        "advisory_brief": advisory_brief,
    }


def format_proprioception_banner(pre_state: Mapping[str, Any] | None) -> str:
    """Render the sealed prior-turn telemetry as a compact deterministic banner.

    Halbwachs `pre` delay: the banner carries only metrics sealed on an earlier turn.
    Returns "" when no earlier turn exists, so a turn never reads its own output.
    measurement != evidence != belief update != action: the banner is advisory context.
    """
    if not pre_state:
        return ""

    def f(key: str) -> str:
        v = pre_state.get(key)
        return f"{float(v):.3f}" if isinstance(v, (int, float)) else "n/a"

    return (
        "[GEM_PROPRIOCEPTION (pre-state) | "
        f"A_tau={f('a_tau')} | Phi_4={f('phi4')} | K_band={f('k_band')} | "
        f"VPIN={f('vpin')} | D_K={f('dk')} | "
        f"halbwachs={pre_state.get('halbwachs', 'n/a')} | tension={f('tension')}]"
    )


EventCallback = Callable[[dict[str, Any]], None]


class BlackBoxSteerer:
    """Stateful / Session-Aware Black-Box LLM Steering Coordinator."""

    def __init__(self, config: Mapping[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(config or {})
        self.kernel = build_conformal_router_kernel()
        self.bisim = reduce_automaton_bisimulation(self.kernel, names=QUOTIENT_NAMES)
        self.safety_proof = verify_safety_exhaustive(
            self.kernel, calibration_dependency_edges(zero_delay_cal_feedback=False)
        )
        self._state_to_quotient: dict[str, str] = {}
        for q_name, members in self.bisim["blocks"].items():
            for m in members:
                self._state_to_quotient[m] = q_name

        self.sessions: dict[str, dict[str, Any]] = {}
        self._last_sealed_proprioception: dict[str, Any] | None = None

    def _get_session(self, session_id: str) -> dict[str, Any]:
        if session_id not in self.sessions:
            self.sessions[session_id] = {
                "kernel_state": self.kernel.initial,
                "observer_mem": ObserverMemory(),
                "breaker": HawkesCusumCircuitBreaker(),
                "turns": 0,
            }
        return self.sessions[session_id]

    def reset_session(self, session_id: str = "default") -> dict[str, Any]:
        sess = self._get_session(session_id)
        self._step_kernel(sess, "reset")
        sess["breaker"] = HawkesCusumCircuitBreaker()
        sess["turns"] = 0
        self._last_sealed_proprioception = None
        return {
            "session_id": session_id,
            "kernel_state": sess["kernel_state"],
            "quotient_state": self._state_to_quotient.get(sess["kernel_state"], "C0_READY"),
        }

    def _step_kernel(self, sess: dict[str, Any], event: str) -> dict[str, Any]:
        cur = sess["kernel_state"]
        chosen = None
        for tr in self.kernel.out_edges(cur):
            if tr.inp == event:
                chosen = tr
                break
        if chosen is None:
            return {
                "event": event,
                "output": "noop",
                "kernel_state": cur,
                "quotient_state": self._state_to_quotient.get(cur, "C0_READY"),
                "observers": {"OBS_1_NO_TAINTED_EMIT": True, "OBS_2_NO_TRADE_SILENCE": True, "OBS_3_BOUNDED_CONTAINMENT": True},
            }
        obs_verdicts, new_mem = step_observers(sess["observer_mem"], event, chosen.out)
        dst = chosen.dst
        # Follow internal tau latch transition if present (e.g. S3_TAINT_ALERT -> S4_QUARANTINE)
        for tr2 in self.kernel.out_edges(dst):
            if tr2.inp is None:
                dst = tr2.dst
                break
        sess["kernel_state"] = dst
        sess["observer_mem"] = new_mem
        return {
            "event": event,
            "output": chosen.out,
            "kernel_state": dst,
            "quotient_state": self._state_to_quotient.get(dst, "C0_READY"),
            "observers": obs_verdicts,
        }

    def steer(
        self,
        prompt: str,
        *,
        target: str | None = None,
        scouts: Sequence[str] | None = None,
        mode: str = "auto",
        system_prompt: str = "",
        session_id: str = "default",
        compare_baseline: bool = False,
        enable_f9_wakeup: bool = True,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        config_overrides: Mapping[str, Any] | None = None,
        on_event: EventCallback | None = None,
        cancel_event: "threading.Event | None" = None,
        enable_proprioception: bool = False,
        truth_anchor: str = "deterministic_zoe_mode",
    ) -> dict[str, Any]:
        """Steer any target black-box or open-weight model using local cross-family scouts.

        `on_event` receives typed telemetry dicts live (PROMPT_DISPATCHED, SCOUT_*, ROUTER_DECISION,
        HALBWACHS_STEP, BASELINE_TOKEN, TARGET_TOKEN, F9_WAKEUP_TRIGGERED, TURN_SEALED, RUN_CANCELLED).
        `cancel_event` preempts the run cooperatively between and inside model calls.
        """
        merged_cfg = {**self.config, **dict(config_overrides or {})}

        def emit(phase: str, **payload: Any) -> None:
            if on_event is not None:
                on_event({"phase": phase, "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), **payload})

        def cancelled() -> bool:
            return bool(cancel_event is not None and cancel_event.is_set())

        def abort(stage: str) -> dict[str, Any]:
            emit("RUN_CANCELLED", stage=stage)
            return {"cancelled": True, "cancel_stage": stage, "receipt_sha384": None}
        env_info = auto_detect_environment(merged_cfg)

        target_spec = (target or env_info["recommended_target"]).strip()
        target_prov, target_model = parse_model_spec(target_spec)
        target_family = infer_model_family(target_model)

        if scouts:
            scout_specs = [s.strip() for s in scouts if s.strip()]
        elif target_prov == "demo":
            scout_specs = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]
        else:
            scout_specs = list(env_info["recommended_scouts"])

        resolved_mode = detect_prompt_mode(prompt) if mode == "auto" else mode

        # Compute out-of-fold competence weights across scouts (Entry 015 v2.3 F8 fix)
        scout_briers = [estimate_prior_brier(parse_model_spec(s)[1]) for s in scout_specs]
        comp_weights = fit_cross_family_competence_weights(scout_briers, beta_cf=6.0)
        scout_families = [infer_model_family(parse_model_spec(s)[1]) for s in scout_specs]
        zero_same_vendor = all(sf != target_family for sf in scout_families)

        pre_state = dict(self._last_sealed_proprioception) if (enable_proprioception and self._last_sealed_proprioception) else None
        emit(
            "PROMPT_DISPATCHED",
            prompt_preview=prompt[:240],
            mode=resolved_mode,
            target=target_spec,
            scouts=scout_specs,
            enable_proprioception=bool(enable_proprioception),
            truth_anchor=truth_anchor,
        )
        if enable_proprioception:
            emit("PROPRIOCEPTION_FRAME", pre_state=pre_state, banner=format_proprioception_banner(pre_state))

        # 1. Query local/peer scout constellation
        t_scouts_0 = time.perf_counter()
        scout_records: list[dict[str, Any]] = []
        for s_spec, s_w, s_brier in zip(scout_specs, comp_weights, scout_briers):
            s_sys = (
                SYS_MCQ_SCOUT
                if resolved_mode == "mcq"
                else (SYS_CODE_SCOUT if resolved_mode == "code" else SYS_FREEFORM_SCOUT)
            )
            s_max_tok = 12 if resolved_mode == "mcq" else (600 if resolved_mode == "code" else 180)
            if cancelled():
                return abort("scouts")
            emit("SCOUT_START", spec=s_spec, competence_weight=round(s_w, 4), prior_brier=s_brier)

            def _scout_tok(ev: dict[str, Any], _spec: str = s_spec) -> None:
                emit("SCOUT_TOKEN", spec=_spec, **ev)

            s_res = stream_query_model(
                s_spec,
                prompt,
                system_prompt=s_sys,
                temperature=0.0,
                max_tokens=s_max_tok,
                want_mcq_logprobs=(resolved_mode == "mcq"),
                is_scout=True,
                config=merged_cfg,
                on_token=_scout_tok,
                cancel_event=cancel_event,
            )
            if s_res.get("cancelled"):
                return abort("scouts")
            s_res["spec"] = s_spec
            s_res["competence_weight"] = round(s_w, 4)
            s_res["prior_brier"] = s_brier
            scout_records.append(s_res)
        scouts_wall_ms = (time.perf_counter() - t_scouts_0) * 1000.0
        for sr in scout_records:
            sp = sr.get("mcq_probs") or {}
            emit(
                "SCOUT_DISTRIBUTION",
                spec=sr["spec"],
                family=sr.get("family"),
                simplex=sp,
                a_tau=(accessible_volume(list(sp.values()), 0.12) if sp else None),
                parsed_choice=sr.get("parsed_choice") or (extract_mcq_letter(str(sr.get("text", ""))) if resolved_mode == "mcq" else None),
                competence_weight=sr["competence_weight"],
                latency_ms=sr.get("latency_ms"),
                preview=str(sr.get("text", ""))[:160],
            )

        # 2. Pure Mathematical Router Pass (BandpassSlate + NO_TRADE + Stereo/Code Witness)
        t_router_0 = time.perf_counter()
        steered_prompt = prompt
        advisory_brief: str | None = None
        router_summary: dict[str, Any] = {}

        if resolved_mode == "mcq":
            gemma_maps: list[dict[str, float]] = []
            gemma_scales: list[float] = []
            cf_maps: list[dict[str, float]] = []
            cf_briers: list[float] = []
            all_maps: list[dict[str, float]] = []

            for sr in scout_records:
                probs = sr.get("mcq_probs")
                if not probs:
                    letter = extract_mcq_letter(sr["text"])
                    probs = _letter_to_smoothed_probs(letter)
                    sr["mcq_probs"] = probs
                sr["parsed_choice"] = extract_mcq_letter(sr["text"])
                all_maps.append(probs)
                if sr["family"] == "gemma":
                    gemma_maps.append(probs)
                    gemma_scales.append(estimate_model_scale_b(sr["model"]))
                else:
                    cf_maps.append(probs)
                    cf_briers.append(float(sr["prior_brier"]))

            if not gemma_maps:
                # Use primary scout group as Pass-1 anchor if no Gemma scout is present
                gemma_maps = [all_maps[0]]
                gemma_scales = [estimate_model_scale_b(scout_records[0]["model"])]
                cf_maps = all_maps[1:]
                cf_briers = [float(sr["prior_brier"]) for sr in scout_records[1:]]

            n_p1 = len(gemma_maps)
            lw_w = [1.0 / n_p1] * n_p1
            lmsr_scores = [0.0] * n_p1
            cf_w = fit_cross_family_competence_weights(cf_briers, beta_cf=6.0) if cf_maps else None

            dp_eval = evaluate_dual_pass_prompt(
                gemma_maps,
                lw_weights=lw_w,
                lmsr_log_scores=lmsr_scores,
                model_scales_b=gemma_scales,
                target_scale_b=max(14.0, estimate_model_scale_b(target_model)),
                theta_hurdle=0.48,
                cross_family_prob_maps=cf_maps or None,
                cross_family_weights=cf_w,
            )
            maybe_steered = build_bandpass_notrade_steering_prompt(prompt, dp_eval)
            if maybe_steered is not None:
                steered_prompt = maybe_steered
                advisory_brief = maybe_steered[len(prompt.rstrip()):].strip()

            p2_probs = dp_eval["pass2_answer_slating"]["supernode_slate_probs"]
            router_summary = {
                "mode": "mcq",
                "trade_action": dp_eval["trade_action"],
                "inject_steering": bool(dp_eval["inject_steering"]),
                "vpin_toxicity_score": dp_eval["vpin_toxicity_score"],
                "a_tau": dp_eval["pass2_answer_slating"]["a_tau0_ans"],
                "phi4": dp_eval["phi4"],
                "dk": max(dp_eval["dk_lw"], dp_eval["cross_family_dk"]),
                "orthogonal_alpha_norm": dp_eval["orthogonal_alpha_norm"],
                "conformal_choice_set_95": dp_eval["conformal_choice_set_95"],
                "slate_distribution": p2_probs,
                "pred_top1": dp_eval["pred_top1"],
                "pred_runner_up": dp_eval["pred_runner_up"],
            }

        elif resolved_mode == "code":
            fn_name, pub_examples, probes = _parse_code_spec_and_probes(prompt)
            cands = []
            for sr in scout_records:
                code_str = extract_python_code(sr["text"], fn_name=fn_name)
                sr["extracted_loc"] = len(code_str.splitlines()) if code_str else 0
                cands.append(
                    {
                        "model": sr["model"],
                        "family": sr["family"],
                        "weight": sr["competence_weight"],
                        "code": code_str,
                    }
                )
            comm_eval = evaluate_open_ended_code_committee(
                cands,
                fn_name=fn_name,
                public_examples=pub_examples,
                public_probes=probes,
                tau=0.15,
                min_settled_scouts=min(2, max(1, len(cands))),
            )
            steered_prompt = build_open_ended_code_steering_prompt(
                prompt,
                comm_eval,
                fn_name=fn_name,
                fallback_probes=probes,
            )
            if comm_eval["inject_steering"]:
                advisory_brief = steered_prompt[len(prompt):].strip()
            slate_dist = {
                f"Cluster_{idx + 1} ({','.join(cs['models'])})": cs["prob"]
                for idx, cs in enumerate(comm_eval["cluster_summary"])
            }
            router_summary = {
                "mode": "code",
                "fn_name": fn_name,
                "trade_action": comm_eval["trade_action"],
                "inject_steering": bool(comm_eval["inject_steering"]),
                "vpin_toxicity_score": comm_eval["blind_code_risk"],
                "a_tau": comm_eval["a_tau_beh"],
                "phi4": comm_eval["phi4_beh"],
                "dk": comm_eval["dk_beh"],
                "n_behavioral_clusters": comm_eval["n_behavioral_clusters"],
                "witnesses": comm_eval["witnesses"],
                "crash_witnesses": comm_eval["crash_witnesses"],
                "slate_distribution": slate_dist,
            }

        else:
            ff_eval = _cluster_freeform_scouts(scout_records, comp_weights)
            if ff_eval["inject_steering"] and ff_eval["advisory_brief"]:
                advisory_brief = ff_eval["advisory_brief"]
                steered_prompt = f"{prompt.rstrip()}\n\n{advisory_brief}"
            slate_dist = {
                f"Cluster_{i + 1} ({','.join(c['families'])})": c["slate_prob"]
                for i, c in enumerate(ff_eval["clusters"])
            }
            router_summary = {
                "mode": "freeform",
                "trade_action": ff_eval["trade_action"],
                "inject_steering": bool(ff_eval["inject_steering"]),
                "vpin_toxicity_score": ff_eval["vpin_toxicity_score"],
                "a_tau": ff_eval["a_tau"],
                "phi4": ff_eval["phi4"],
                "dk": ff_eval["dk"],
                "fake_entity_split": ff_eval["fake_entity_split"],
                "stereo": ff_eval["stereo"],
                "clusters": ff_eval["clusters"],
                "slate_distribution": slate_dist,
            }

        router_cpu_ms = (time.perf_counter() - t_router_0) * 1000.0
        emit(
            "ROUTER_DECISION",
            trade_action=router_summary["trade_action"],
            inject_steering=bool(router_summary["inject_steering"]),
            vpin_toxicity_score=router_summary.get("vpin_toxicity_score"),
            a_tau=router_summary.get("a_tau"),
            phi4=router_summary.get("phi4"),
            dk=router_summary.get("dk"),
            slate_distribution=router_summary.get("slate_distribution"),
            mode=router_summary.get("mode"),
            router_cpu_ms=round(router_cpu_ms, 3),
        )

        # 3. Step Multi-Turn Hawkes/CUSUM Breaker & Halbwachs Synchronous Reactive Safety Kernel
        sess = self._get_session(session_id)
        sess["turns"] += 1
        j_corr = float(
            (router_summary.get("stereo") or {}).get(
                "stereo_corroboration_score", 1.0 - 0.5 * float(router_summary.get("dk", 0.0))
            )
        )
        breaker_step = sess["breaker"].step(
            jaccard_corroboration=j_corr,
            thm15_dk=float(router_summary.get("dk", 0.0)),
            unanimous_peer_refusal=False,
        )

        kernel_transitions: list[dict[str, Any]] = []
        primary_event = "contested" if router_summary["inject_steering"] else "settled"
        kernel_transitions.append(self._step_kernel(sess, primary_event))
        emit(
            "HALBWACHS_STEP",
            input_symbol=primary_event,
            output=kernel_transitions[-1].get("output"),
            kernel_state=kernel_transitions[-1].get("kernel_state"),
            quotient_state=kernel_transitions[-1].get("quotient_state"),
            observers=kernel_transitions[-1].get("observers"),
            observers_passed=sum(1 for v in (kernel_transitions[-1].get("observers") or {}).values() if v),
            observers_total=len(kernel_transitions[-1].get("observers") or {}),
        )
        if cancelled():
            return abort("router")

        # Closed-loop proprioception: only the sealed prior-turn readout enters the target context (pre delay).
        proprioception_banner = format_proprioception_banner(pre_state) if enable_proprioception else ""
        if proprioception_banner:
            steered_prompt = f"{steered_prompt.rstrip()}\n\n{proprioception_banner}"

        # 4. Optional Baseline Unsteered Target Call (for live Side-by-Side A/B comparison)
        baseline_result: dict[str, Any] | None = None
        if compare_baseline:
            if not router_summary["inject_steering"]:
                # On NO_TRADE, steered == unsteered (zero distraction guarantee!)
                pass
            else:
                baseline_result = stream_query_model(
                    target_spec,
                    prompt,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    is_scout=False,
                    wakeup_thinking=False,
                    config=merged_cfg,
                    on_token=lambda ev: emit("BASELINE_TOKEN", **ev),
                    cancel_event=cancel_event,
                )
                if baseline_result.get("cancelled"):
                    return abort("baseline")

        # 5. Query Target Model (with Counterexample F9 Zero-Thinking Dropout Rescue)
        target_result = stream_query_model(
            target_spec,
            steered_prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            is_scout=False,
            wakeup_thinking=False,
            config=merged_cfg,
            on_token=lambda ev: emit("TARGET_TOKEN", **ev),
            cancel_event=cancel_event,
        )
        if target_result.get("cancelled"):
            return abort("target")

        f9_wakeup_triggered = False
        initial_thoughts = target_result.get("thoughts_tokens")
        if (
            enable_f9_wakeup
            and router_summary["inject_steering"]
            and initial_thoughts == 0
            and target_prov in ("gemini", "gemini-cli", "deepseek", "openai", "demo")
        ):
            f9_wakeup_triggered = True
            wakeup_prompt = steered_prompt + F9_WAKEUP_SUFFIX
            emit("F9_WAKEUP_TRIGGERED", initial_thoughts_tokens=initial_thoughts)
            target_result = stream_query_model(
                target_spec,
                wakeup_prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                is_scout=False,
                wakeup_thinking=True,
                config=merged_cfg,
                on_token=lambda ev: emit("TARGET_TOKEN", wakeup=True, **ev),
                cancel_event=cancel_event,
            )
            if target_result.get("cancelled"):
                return abort("target_wakeup")
            steered_prompt = wakeup_prompt

        if compare_baseline and baseline_result is None:
            # Reuse the single untouched call on NO_TRADE so we don't double-bill identical prompts
            baseline_result = dict(target_result)

        kernel_transitions.append(self._step_kernel(sess, "commit"))

        # 6. Seal Cryptographic SHA-384 Receipt
        receipt_payload = {
            "axiom": CONSTITUTIONAL_INVARIANTS["axiom"],
            "prompt_sha384": canonical_sha384({"prompt": prompt}),
            "target": target_spec,
            "scouts": scout_specs,
            "mode": resolved_mode,
            "trade_action": router_summary["trade_action"],
            "vpin_toxicity": router_summary["vpin_toxicity_score"],
            "f9_wakeup_triggered": f9_wakeup_triggered,
            "halbwachs_quotient_state": kernel_transitions[-1]["quotient_state"],
            "output_sha384": canonical_sha384({"text": target_result["text"]}),
        }
        receipt_hash = canonical_sha384(receipt_payload)

        result: dict[str, Any] = {
            "target": {
                "spec": target_spec,
                "provider": target_result["provider"],
                "model": target_result["model"],
                "family": target_family,
                "text": target_result["text"],
                "thoughts_tokens": target_result.get("thoughts_tokens"),
                "initial_thoughts_tokens": initial_thoughts,
                "latency_ms": target_result["latency_ms"],
                "parsed_choice": extract_mcq_letter(target_result["text"]) if resolved_mode == "mcq" else None,
            },
            "baseline": (
                {
                    "text": baseline_result["text"],
                    "thoughts_tokens": baseline_result.get("thoughts_tokens"),
                    "latency_ms": baseline_result["latency_ms"],
                    "parsed_choice": extract_mcq_letter(baseline_result["text"]) if resolved_mode == "mcq" else None,
                }
                if baseline_result is not None
                else None
            ),
            "lineage": {
                "zero_target_weights": True,
                "zero_target_logprobs": True,
                "zero_same_vendor": zero_same_vendor,
                "target_family": target_family,
                "scout_families": scout_families,
            },
            "router": {
                **router_summary,
                "router_cpu_ms": round(router_cpu_ms, 3),
                "scouts_wall_ms": round(scouts_wall_ms, 2),
                "f9_wakeup_triggered": f9_wakeup_triggered,
                "advisory_brief": advisory_brief,
                "steered_prompt": steered_prompt,
            },
            "scouts": [
                {
                    "spec": sr["spec"],
                    "model": sr["model"],
                    "family": sr["family"],
                    "competence_weight": sr["competence_weight"],
                    "prior_brier": sr["prior_brier"],
                    "latency_ms": sr["latency_ms"],
                    "parsed_choice": sr.get("parsed_choice"),
                    "preview": str(sr["text"])[:240],
                }
                for sr in scout_records
            ],
            "halbwachs": {
                "session_id": session_id,
                "turn": sess["turns"],
                "kernel_state": sess["kernel_state"],
                "quotient_state": self._state_to_quotient.get(sess["kernel_state"], "C0_READY"),
                "transitions": kernel_transitions,
                "exhaustive_safety_verified": self.safety_proof["all_safe"],
                "reachable_pairs_checked": self.safety_proof["reachable_states"],
                "bisimulation_reduction": f"{self.bisim['full_states']} -> {self.bisim['quotient_states']}",
                "hawkes_cusum": breaker_step,
            },
            "receipt_sha384": receipt_hash,
            "truth_anchor": truth_anchor,
            "cancelled": False,
        }
        sealed_state = {
            "a_tau": router_summary.get("a_tau"),
            "phi4": router_summary.get("phi4"),
            "k_band": router_summary.get("k_band"),
            "vpin": router_summary.get("vpin_toxicity_score"),
            "dk": router_summary.get("dk"),
            "halbwachs": result["halbwachs"]["quotient_state"],
            "tension": router_summary.get("vpin_toxicity_score"),
            "turn": sess["turns"],
            "receipt_sha384": receipt_hash,
        }
        self._last_sealed_proprioception = sealed_state
        result["proprioception_sealed"] = sealed_state
        emit(
            "TURN_SEALED",
            receipt_sha384=receipt_hash,
            truth_anchor=truth_anchor,
            trade_action=router_summary["trade_action"],
            halbwachs_quotient_state=result["halbwachs"]["quotient_state"],
            f9_wakeup_triggered=f9_wakeup_triggered,
            target_text=str(target_result.get("text", ""))[:2000],
            thoughts_tokens=target_result.get("thoughts_tokens"),
            latency_ms=target_result.get("latency_ms"),
            proprioception_sealed=sealed_state,
            constitutional={k: v for k, v in CONSTITUTIONAL_INVARIANTS.items() if k != "axiom"},
        )
        return result
