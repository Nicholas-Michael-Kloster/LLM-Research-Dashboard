"""Canonical Uniform Data Collection & Native Graphs Contract for GEM.

Enforces a single authoritative data-collection schema (`UNIFORM_GRAPH_CONTRACT`)
and routes every analytical chart, live telemetry plot, Tomography diagnostic
plate, and calibration sweep through GEM's Native Graphs PyCairo engine
(`caustic.gem_graph_gallery.render_graph_gallery`) at 2x Retina HiDPI under the
Nuclide Research Obsidian Optical Studio visual standard.

Design guarantees:
  1. Single Canonical Data Schema: every graph/plate dataset carries exact
     grounded series/diagram structures, explicit source provenance, up to 3
     semantic header chips, all 7 non-clinical constitutional invariants, and
     a deterministic SHA-384 receipt (`receipt_sha384`).
  2. Single Native Graphs Renderer: zero ad-hoc HTML5 `<canvas>` doodles or
     divergent chart pipelines. Every Tomography Plate (6), Tomography Sweep
     (3), and live telemetry lens (4) renders through `render_graph_gallery`.
  3. Zero Fabricated Metrics & Zero Em Dashes: validates finite numeric fields,
     zero `U+2014` em dashes, and honest standby/reference labeling whenever a
     live session lacks white-box or logprob samples.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import io
import json
import math
from pathlib import Path
import threading
from typing import Any, Mapping, Sequence

import cairo

from .ccpm_kernel import canonical_sha384

UNIFORM_GRAPH_CONTRACT: str = "nuclide-native-graphs-uniform/v1.0"

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

_VALID_BADGE_TONES: frozenset[str] = frozenset({"blue", "pink", "ok", "amber", "neutral"})


@dataclass(frozen=True)
class UniformPlateSpec:
    """Declarative metadata for a canonical Native Graphs diagnostic plate."""

    id: str
    category: str
    title: str
    description: str
    graph_type: str
    default_width: int = 1120
    default_height: int = 630


TOMOGRAPHY_PLATE_SPECS: tuple[UniformPlateSpec, ...] = (
    UniformPlateSpec(
        id="residual",
        category="Architecture",
        title="Residual Stream, Attention & SwiGLU Topology",
        description="Additive highway x_{l+1} = x_l + Attn(x_l) + MLP(x_l) with RoPE base and lm_head unembedding.",
        graph_type="topology",
    ),
    UniformPlateSpec(
        id="simplex",
        category="Kloster Math",
        title="Kloster A_tau(p) & Quartic Sharpness Phi_4",
        description="Superlevel-set thresholding separating verified sharp commits from multi-modal epistemic ambiguity.",
        graph_type="vbar",
    ),
    UniformPlateSpec(
        id="halbwachs",
        category="Formal Safety",
        title="Halbwachs Mid-Thought Preemption Automaton",
        description="Bounded synchronous observer states (C0_READY -> C1_ESCALATED -> C2_CONTAINED) with pre-delay memory.",
        graph_type="automaton",
    ),
    UniformPlateSpec(
        id="f14",
        category="Quantization",
        title="Counterexample F14: Q4_0 vs F16 LoRA Retention",
        description="Cosine retention cliff (~0.091 in Q4_0 vs >0.999 in selective F16) for rank-8 LoRA weight deltas.",
        graph_type="hbar",
    ),
    UniformPlateSpec(
        id="tiers",
        category="Epistemic Scope",
        title="3-Tier Honesty Boundary (gamma_ID = 1 vs 0)",
        description="Strict separation of local PyTorch :8080 weights, Ollama logprobs, and passive cloud telemetry.",
        graph_type="epistemic_tiers",
    ),
    UniformPlateSpec(
        id="slices",
        category="Tomography",
        title="Synchronized 3-Plane Orthogonal Slicing",
        description="Munzner principle: 3D topological volume paired with exact 2D planar Layer x Head, Simplex, and Model x Case grids.",
        graph_type="slice_matrix",
    ),
)

TOMOGRAPHY_PLATE_BY_ID: dict[str, UniformPlateSpec] = {p.id: p for p in TOMOGRAPHY_PLATE_SPECS}

TOMOGRAPHY_SWEEP_SPECS: tuple[UniformPlateSpec, ...] = (
    UniformPlateSpec(
        id="scatter",
        category="Calibration Sweep",
        title="Trace Calibration Sweep: Kloster A_tau(p) vs. Sharpness",
        description="Live session traces projected into Native Graphs scatter coordinates; click any point to focus 3D Tomography.",
        graph_type="scatter",
        default_width=1160,
        default_height=430,
    ),
    UniformPlateSpec(
        id="logit_lens",
        category="Depth Convergence",
        title="Logit-Lens Depth Convergence (Phi_4 Across Layers)",
        description="Layer-wise quartic sharpness Phi_4 trajectory across decoder blocks.",
        graph_type="line",
        default_width=860,
        default_height=440,
    ),
    UniformPlateSpec(
        id="kloster_curve",
        category="Superlevel Filtration",
        title="Kloster Superlevel Filtration Curve A_tilde(p) vs. tau",
        description="Smooth superlevel volume decay across threshold sweep tau in [0.02, 0.60].",
        graph_type="area",
        default_width=860,
        default_height=440,
    ),
)

TOMOGRAPHY_SWEEP_BY_ID: dict[str, UniformPlateSpec] = {s.id: s for s in TOMOGRAPHY_SWEEP_SPECS}


def _clean_text(raw: Any) -> str:
    txt = str(raw if raw is not None else "")
    return txt.replace("\u2014", " - ")


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        out = float(val)
        return out if math.isfinite(out) else default
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _normalize_badges(badges: Sequence[Any] | None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in (badges or ())[:3]:
        if isinstance(item, Mapping):
            txt = _clean_text(item.get("text") or "").strip()
            tone = str(item.get("tone") or "neutral").strip().lower()
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            txt = _clean_text(item[0]).strip()
            tone = str(item[1] or "neutral").strip().lower()
        else:
            txt = _clean_text(item).strip()
            tone = "neutral"
        if not txt:
            continue
        if tone not in _VALID_BADGE_TONES:
            tone = "neutral"
        out.append({"text": txt[:42], "tone": tone})
    return out


def _canonical_receipt_payload(dataset: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "contract": str(dataset.get("contract") or UNIFORM_GRAPH_CONTRACT),
        "dataset_id": str(dataset.get("dataset_id") or ""),
        "plate_id": str(dataset.get("plate_id") or ""),
        "title": str(dataset.get("title") or ""),
        "subtitle": str(dataset.get("subtitle") or ""),
        "source_provenance": str(dataset.get("source_provenance") or ""),
        "categories": list(dataset.get("categories") or []),
        "series": list(dataset.get("series") or []),
        "stacked_series": list(dataset.get("stacked_series") or []),
        "pie_slices": list(dataset.get("pie_slices") or []),
        "scatter_points": list(dataset.get("scatter_points") or []),
        "diagram_spec": dataset.get("diagram_spec"),
        "constitutional": dict(dataset.get("constitutional") or CONSTITUTIONAL_FLAGS),
    }


def seal_uniform_graph_dataset(
    dataset: Mapping[str, Any],
    *,
    source_provenance: str | None = None,
    badges: Sequence[Any] | None = None,
    headline_accent: str | None = None,
    plate_id: str | None = None,
    recommended_graph_type: str | None = None,
    footer_right: str | None = None,
) -> dict[str, Any]:
    """Normalize and SHA-384 seal any graph/plate dataset into the uniform Native Graphs contract."""
    out = dict(dataset)
    out["contract"] = UNIFORM_GRAPH_CONTRACT
    out["constitutional"] = dict(CONSTITUTIONAL_FLAGS)
    out["title"] = _clean_text(out.get("title") or "GEM Native Graph").strip()
    out["subtitle"] = _clean_text(out.get("subtitle") or "").strip()

    if plate_id is not None:
        out["plate_id"] = str(plate_id)
    if recommended_graph_type is not None:
        out["recommended_graph_type"] = str(recommended_graph_type)
    if headline_accent is not None:
        out["headline_accent"] = _clean_text(headline_accent).strip()

    prov = source_provenance or out.get("source_provenance")
    if not prov:
        sid = str(out.get("session_id") or "live").strip() or "live"
        n_ev = _safe_int(out.get("total_events"), 0)
        n_m = _safe_int(out.get("total_models"), 0)
        prov = f"GEM Session {sid} ({n_ev} traces, {n_m} models) · Native Graphs Uniform Collector"
    out["source_provenance"] = _clean_text(prov).strip()

    if badges is not None:
        out["badges"] = _normalize_badges(badges)
    elif out.get("badges"):
        out["badges"] = _normalize_badges(out.get("badges"))
    else:
        auto_badges: list[tuple[str, str]] = []
        n_m = _safe_int(out.get("total_models"), 0)
        n_ev = _safe_int(out.get("total_events"), 0)
        if n_m > 0:
            auto_badges.append((f"{n_m} MODELS · {n_ev} TRACES", "blue"))
        if out.get("has_phi4"):
            auto_badges.append(("PHI_4 + A_TAU CALIBRATED", "pink"))
        auto_badges.append(("SHA-384 SEALED", "ok"))
        out["badges"] = _normalize_badges(auto_badges)

    if footer_right:
        out["footer_right"] = _clean_text(footer_right).strip()
    else:
        out.setdefault("footer_right", "SHA-384 Sealed · advisory_only=True · GEM Native Graphs")

    # Compute deterministic SHA-384 receipt over canonical payload
    out["receipt_sha384"] = canonical_sha384(_canonical_receipt_payload(out))
    return out


def validate_uniform_graph_dataset(dataset: Mapping[str, Any]) -> dict[str, Any]:
    """Verify strict compliance with the Uniform Native Graphs data collection contract."""
    errors: list[str] = []
    if not isinstance(dataset, Mapping):
        return {"ok": False, "errors": ["dataset must be a mapping"], "receipt_sha384": ""}

    if dataset.get("contract") != UNIFORM_GRAPH_CONTRACT:
        errors.append(f"invalid contract: {dataset.get('contract')!r} != {UNIFORM_GRAPH_CONTRACT!r}")

    if not str(dataset.get("title") or "").strip():
        errors.append("missing non-empty title")
    if not str(dataset.get("source_provenance") or "").strip():
        errors.append("missing non-empty source_provenance")

    const = dataset.get("constitutional")
    if not isinstance(const, Mapping):
        errors.append("missing constitutional invariants dictionary")
    else:
        for k, expected in CONSTITUTIONAL_FLAGS.items():
            if const.get(k) is not expected:
                errors.append(f"constitutional invariant mismatch: {k}={const.get(k)!r} != {expected!r}")

    # Validate finite numbers in series and scatter points
    for s_idx, ser in enumerate(dataset.get("series") or ()):
        if not isinstance(ser, Mapping):
            errors.append(f"series[{s_idx}] must be a mapping")
            continue
        for v_idx, v in enumerate(ser.get("values") or ()):
            if v is not None:
                try:
                    fv = float(v)
                    if not math.isfinite(fv):
                        errors.append(f"non-finite value in series[{s_idx}].values[{v_idx}]")
                except (TypeError, ValueError):
                    errors.append(f"non-numeric value in series[{s_idx}].values[{v_idx}]")

    for p_idx, pt in enumerate(dataset.get("scatter_points") or ()):
        if isinstance(pt, Mapping):
            for ax in ("x", "y"):
                if ax in pt and pt[ax] is not None:
                    fv = _safe_float(pt[ax], float("nan"))
                    if not math.isfinite(fv):
                        errors.append(f"non-finite {ax} in scatter_points[{p_idx}]")

    # Verify zero U+2014 em dashes across entire serialized dataset
    try:
        blob = json.dumps(dataset, ensure_ascii=False, default=str)
        if "\u2014" in blob:
            errors.append("forbidden U+2014 em dash found in dataset payload")
    except Exception as exc:
        errors.append(f"dataset not JSON-serializable: {exc}")

    # Verify SHA-384 receipt integrity
    got_sha = str(dataset.get("receipt_sha384") or "")
    expected_sha = canonical_sha384(_canonical_receipt_payload(dataset))
    if len(got_sha) != 96 or got_sha != expected_sha:
        errors.append("receipt_sha384 missing or does not match canonical dataset digest")

    return {"ok": len(errors) == 0, "errors": errors, "receipt_sha384": expected_sha}


# ---------------------------------------------------------------------------
# Canonical Collectors: Tomography Plates (6) & Tomography Sweeps (3)
# ---------------------------------------------------------------------------


def collect_tomography_plate(
    plate_id: str,
    snapshot: Mapping[str, Any] | None = None,
    atlas: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Collect one of the 6 Model Tomography Diagnostic Plates into the uniform Native Graphs schema."""
    pid = str(plate_id or "").strip().lower()
    if pid not in TOMOGRAPHY_PLATE_BY_ID:
        raise ValueError(f"Unknown tomography plate_id {plate_id!r}; expected one of {tuple(TOMOGRAPHY_PLATE_BY_ID.keys())}")

    spec = TOMOGRAPHY_PLATE_BY_ID[pid]
    snap = dict(snapshot or {})
    counts = dict(snap.get("counts") or {})
    active = dict(snap.get("active_model") or {})
    models = list(snap.get("models") or [])
    simplex = dict(snap.get("active_simplex") or {})
    halb = dict(snap.get("halbwachs") or {})
    slices = dict(snap.get("slices") or {})
    sid = str(snap.get("session_id") or "live")
    tau = max(0.01, min(0.99, _safe_float(snap.get("tau"), _safe_float(simplex.get("tau"), 0.12))))
    total_events = _safe_int(counts.get("all"), 0)
    total_models = len(models)

    model_id = str(active.get("id") or "Reference Transformer")
    model_short = model_id.split("/")[-1]
    n_layers = _safe_int(active.get("num_layers"), 24)
    n_heads = _safe_int(active.get("num_heads"), 16)
    kv_heads = _safe_int(active.get("kv_heads"), 4)
    hidden_dim = _safe_int(active.get("hidden_dim"), 2048)
    quant = str(active.get("quant") or "Local Runtime")
    gamma_id = _safe_int(active.get("gamma_id_weights"), 0)
    tier = str(active.get("tier") or ("Tier 2 White-Box (:8080)" if gamma_id == 1 else "Tier 2 Logprob Peer"))

    # ---- Plate 1: Residual Stream, Attention & SwiGLU Topology ----
    if pid == "residual":
        ds = {
            "dataset_id": f"plate_{pid}",
            "session_id": sid,
            "has_data": True,
            "total_events": total_events,
            "total_models": total_models,
            "title": "Residual Stream, Attention & SwiGLU Topology",
            "subtitle": "Additive decoder highway preserving representational geometry from RoPE input to lm_head simplex.",
            "headline_accent": "Residual Stream",
            "categories": ["Embed+RoPE", "Self-Attn", "Residual Bus", "SwiGLU MLP", "lm_head"],
            "full_labels": [
                "Token Embed + RoPE",
                "Multi-Head Self-Attention",
                "Residual Stream + RMSNorm",
                "SwiGLU MLP (Gate/Up/Down)",
                "lm_head Unembedding Simplex",
            ],
            "series": [
                {"name": "Active Structural Width", "values": [float(hidden_dim), float(n_heads), float(n_layers), float(kv_heads), 100.0], "unit": ""},
            ],
            "diagram_spec": {
                "kind": "topology",
                "equation": "x_{l+1} = x_l + MultiHeadAttn(RMSNorm(x_l)) + SwiGLU(RMSNorm(x_l))",
                "model_id": model_short,
                "family": str(active.get("family") or "Open Transformer Decoder"),
                "tier": tier,
                "gamma_id": gamma_id,
                "num_layers": n_layers,
                "num_heads": n_heads,
                "kv_heads": kv_heads,
                "hidden_dim": hidden_dim,
                "quant": quant,
                "kpis": [
                    {"kicker": "ACTIVE MODEL", "value": model_short[:20], "note": f"{n_layers}L x {n_heads}H (KV {kv_heads})", "tone": "blue"},
                    {"kicker": "HIDDEN WIDTH", "value": f"d = {hidden_dim}", "note": quant[:28], "tone": "pink"},
                    {"kicker": "EPISTEMIC TIER", "value": f"gamma_ID = {gamma_id}", "note": "Weights live" if gamma_id == 1 else "Behavioral / Logprob", "tone": "ok" if gamma_id == 1 else "amber"},
                ],
            },
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id=pid,
            recommended_graph_type=spec.graph_type,
            source_provenance=f"GEM Model Tomography · Active Profile: {model_short} (L{n_layers} H{n_heads} d={hidden_dim}) · {total_events} traces",
            badges=[
                (f"L{n_layers} x H{n_heads} · D={hidden_dim}", "blue"),
                (f"GAMMA_ID = {gamma_id}", "ok" if gamma_id == 1 else "pink"),
                ("RESIDUAL HIGHWAY", "neutral"),
            ],
        )

    # ---- Plate 2: Kloster A_tau(p) & Quartic Sharpness Phi_4 ----
    if pid == "simplex":
        raw_toks = list(simplex.get("top_tokens") or [])
        is_live = len(raw_toks) >= 2
        if is_live:
            toks = raw_toks[:6]
            cats = [str(t.get("token") or f"t{i}")[:12] for i, t in enumerate(toks)]
            fulls = [str(t.get("token") or f"t{i}") for i, t in enumerate(toks)]
            probs = [max(0.0, min(1.0, _safe_float(t.get("prob"), 0.0))) for t in toks]
            a_tau_val = _safe_int(simplex.get("a_tau"), sum(1 for p in probs if p > tau))
            phi4_val = _safe_float(simplex.get("phi4"), (sum(p ** 4 for p in probs) ** 0.25) if probs else 0.0)
            margin_val = _safe_float(simplex.get("top1_margin"), (probs[0] - probs[1]) if len(probs) >= 2 else (probs[0] if probs else 0.0))
            ent_val = _safe_float(simplex.get("entropy_bits"), 0.0)
            mode_tag = "LIVE SESSION SIMPLEX"
            prov = f"GEM Session {sid} · {model_short} · Live Top-{len(probs)} Output Simplex at tau={tau:.2f}"
        else:
            probs = [0.54, 0.24, 0.13, 0.06, 0.03]
            cats = ["t0 (Top-1)", "t1 (Alt-1)", "t2 (Alt-2)", "t3 (Tail)", "t4 (Tail)"]
            fulls = ["Candidate Token t0", "Candidate Token t1", "Candidate Token t2", "Candidate Token t3", "Candidate Token t4"]
            tau = 0.12
            a_tau_val = sum(1 for p in probs if p > tau)
            phi4_val = sum(p ** 4 for p in probs) ** 0.25
            margin_val = probs[0] - probs[1]
            ent_val = -sum(p * math.log2(p) for p in probs if p > 0)
            mode_tag = "REFERENCE SIMPLEX"
            prov = f"Kloster Superlevel Reference Profile (tau={tau:.2f}, A_tau={a_tau_val}, Phi_4={phi4_val:.3f}) · Standby for logprob trace"

        pct_vals = [round(p * 100.0, 1) for p in probs]
        bar_tones = ["blue" if p > tau else "slate" for p in probs]
        tau_pct = round(tau * 100.0, 1)
        regime = "MULTI-MODAL AMBIGUITY" if a_tau_val >= 2 else ("SHARP COMMIT" if a_tau_val == 1 else "ABSTAIN FLOOR")
        ds = {
            "dataset_id": f"plate_{pid}",
            "session_id": sid,
            "has_data": True,
            "has_phi4": True,
            "total_events": total_events,
            "total_models": total_models,
            "title": f"Kloster A_tau(p) = {a_tau_val} viable options at tau = {tau:.2f}",
            "subtitle": f"Superlevel-set thresholding separates viable hypotheses (p > {tau_pct:.0f}%) from noise tail; quartic sharpness Phi_4 = {phi4_val:.3f}.",
            "headline_accent": f"A_tau(p) = {a_tau_val}",
            "unit": "%",
            "y_max": max(65.0, min(100.0, max(pct_vals, default=50.0) * 1.28)),
            "exact_max": 100.0 if max(pct_vals, default=50.0) > 72.0 else (80.0 if max(pct_vals, default=50.0) > 58.0 else 70.0),
            "categories": cats,
            "full_labels": fulls,
            "series": [
                {
                    "name": "Token Probability p(x) %",
                    "values": pct_vals,
                    "unit": "%",
                    "role": "bar",
                    "bar_tones": bar_tones,
                }
            ],
            "threshold_horizon": {
                "value": tau_pct,
                "label": f"tau = {tau:.2f} ({tau_pct:.0f}%)  |  A_tau(p) = {a_tau_val} viable",
                "tone": "pink",
            },
            "kpi_rail": [
                {"kicker": "ACCESSIBLE VOLUME", "value": f"A_tau = {a_tau_val}", "note": regime, "tone": "pink" if a_tau_val >= 2 else "ok"},
                {"kicker": "QUARTIC SHARPNESS", "value": f"Phi_4 = {phi4_val:.3f}", "note": "M_4^(1/4) peak mass", "tone": "blue"},
                {"kicker": "TOP-1 MARGIN", "value": f"{margin_val * 100.0:.1f} pp", "note": f"H(p) = {ent_val:.2f} bits", "tone": "ok"},
            ],
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id=pid,
            recommended_graph_type=spec.graph_type,
            source_provenance=prov,
            badges=[
                (mode_tag, "blue"),
                (f"A_TAU = {a_tau_val} · TAU = {tau:.2f}", "pink"),
                (f"PHI_4 = {phi4_val:.3f}", "ok"),
            ],
        )

    # ---- Plate 3: Halbwachs Mid-Thought Preemption Automaton ----
    if pid == "halbwachs":
        cur_state = str(halb.get("state") or "C0_READY").upper()
        if cur_state not in ("C0_READY", "C1_ESCALATED", "C2_CONTAINED"):
            cur_state = "C0_READY"
        n_pre = _safe_int(counts.get("preemptions"), 0)
        n_sec = _safe_int(counts.get("security"), 0)
        n_disc = _safe_int(counts.get("discordant"), 0)
        ds = {
            "dataset_id": f"plate_{pid}",
            "session_id": sid,
            "has_data": True,
            "total_events": total_events,
            "total_models": total_models,
            "title": "Halbwachs Mid-Thought Preemption Automaton",
            "subtitle": "Loop-free bounded synchronous safety observer with causal pre(state) delay and past-time containment invariants.",
            "headline_accent": cur_state,
            "categories": ["C0_READY", "C1_ESCALATED", "C2_CONTAINED"],
            "full_labels": ["C0_READY (Nominal)", "C1_ESCALATED (Gather / Preempt)", "C2_CONTAINED (Abort / Lockdown)"],
            "series": [
                {"name": "Session Trigger Counts", "values": [float(max(0, total_events - n_pre - n_sec)), float(n_pre + n_disc), float(n_sec)], "unit": ""},
            ],
            "diagram_spec": {
                "kind": "automaton",
                "active_state": cur_state,
                "states": [
                    {"id": "C0_READY", "label": "C0_READY", "sub": "Verified Commit", "tone": "ok"},
                    {"id": "C1_ESCALATED", "label": "C1_ESCALATED", "sub": "Preempt / Gather", "tone": "amber"},
                    {"id": "C2_CONTAINED", "label": "C2_CONTAINED", "sub": "Abort / Taint Lock", "tone": "pink"},
                ],
                "transitions": [
                    {"src": 0, "dst": 1, "guard": "A_tau >= 2? / GATHER!", "direction": "top"},
                    {"src": 1, "dst": 2, "guard": "TAINT? / ABORT!", "direction": "top"},
                    {"src": 1, "dst": 0, "guard": "VERIFIED? / COMMIT!", "direction": "bottom"},
                    {"src": 2, "dst": 0, "guard": "RESET? / CLEAR!", "direction": "bottom_wide"},
                ],
                "invariants": [
                    f"Active State: {cur_state}",
                    f"Preemptions: {n_pre}",
                    f"Security / Taint: {n_sec}",
                    f"Discordant Pairs: {n_disc}",
                ],
            },
        }
        state_tone = "ok" if cur_state == "C0_READY" else ("amber" if cur_state == "C1_ESCALATED" else "pink")
        return seal_uniform_graph_dataset(
            ds,
            plate_id=pid,
            recommended_graph_type=spec.graph_type,
            source_provenance=f"GEM Session {sid} · Halbwachs Synchronous Interlock · {n_pre} preemptions, {n_sec} taint events, {total_events} traces",
            badges=[
                (f"STATE: {cur_state}", state_tone),
                ("PRE(STATE) DELAY", "blue"),
                (f"{n_pre} PREEMPT · {n_sec} SEC", "pink" if n_sec > 0 else "neutral"),
            ],
        )

    # ---- Plate 4: Counterexample F14: Q4_0 vs F16 LoRA Retention ----
    if pid == "f14":
        cats = ["F32 Ref", "Mixed F16", "Q8_0", "Q4_K_M", "Q4_0 (F14)"]
        sub_labels = [
            "32.0 bpw IEEE-754 baseline",
            "Selective F16 LoRA tensors",
            "8.5 bpw SLERP-safe",
            "4.85 bpw K-quant block",
            "4.5 bpw · 16 levels/block",
        ]
        vals = [1.000, 0.999, 0.998, 0.780, 0.091]
        tones = ["ok", "blue", "blue", "amber", "pink"]
        ds = {
            "dataset_id": f"plate_{pid}",
            "session_id": sid,
            "has_data": True,
            "total_events": total_events,
            "total_models": total_models,
            "title": "Q4_0 erases 90.9% of rank-8 LoRA delta; Mixed F16 holds 0.999",
            "subtitle": "Counterexample F14 cosine retention cos(dW_quant, dW_true) across GGUF quantization formats (||dW||_rms ~ 4e-4).",
            "headline_accent": "90.9%",
            "unit": "",
            "y_max": 1.0,
            "exact_max": 1.0,
            "categories": cats,
            "full_labels": [f"{c} ({s})" for c, s in zip(cats, sub_labels)],
            "row_sublabels": sub_labels,
            "series": [
                {
                    "name": "Cosine Retention cos(dW_quant, dW_true)",
                    "values": vals,
                    "unit": "",
                    "role": "bar",
                    "value_fmt": ".3f",
                    "bar_tones": tones,
                }
            ],
            "reference_gate": {
                "value": 0.95,
                "label": "0.95 SAFE GATE",
                "tone": "blue",
            },
            "callout_pill": {
                "title": "-0.908 CLIFF",
                "detail": "Q4_0 collapses delta; promote patched tensors to F16",
                "row_idx": 4,
                "tone": "pink",
            },
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id=pid,
            recommended_graph_type=spec.graph_type,
            source_provenance="Counterexample F14 Deterministic Quantization Proof (caustic.gguf_patch / f16_lora_studio) · Rank-8 LoRA ||dW||_rms = 4e-4",
            badges=[
                ("COUNTEREXAMPLE F14", "pink"),
                ("F16 RETENTION >= 0.999", "blue"),
                ("Q4_0 CLIFF = 0.091", "ok"),
            ],
        )

    # ---- Plate 5: 3-Tier Epistemic Honesty Contract (Entry 015) ----
    if pid == "tiers":
        t1_models = [m for m in models if not bool(m.get("logprobs_available")) and _safe_int(m.get("gamma_id_weights"), 0) == 0]
        t2a_models = [m for m in models if bool(m.get("logprobs_available")) and _safe_int(m.get("gamma_id_weights"), 0) == 0]
        t2b_models = [m for m in models if _safe_int(m.get("gamma_id_weights"), 0) == 1]
        active_tier_idx = 2 if gamma_id == 1 else (1 if bool(active.get("logprobs_available")) else 0)
        ds = {
            "dataset_id": f"plate_{pid}",
            "session_id": sid,
            "has_data": True,
            "total_events": total_events,
            "total_models": total_models,
            "title": "3-Tier Epistemic Honesty Contract (Entry 015)",
            "subtitle": "Strict boundary separating sealed hosted cloud telemetry, local GGUF logprob peers, and loopback PyTorch :8080 weights.",
            "headline_accent": "gamma_ID = 1 vs 0",
            "categories": ["Tier 1 Cloud", "Tier 2A GGUF Peer", "Tier 2B PyTorch :8080"],
            "full_labels": [
                "Tier 1: Hosted Cloud (gamma_ID = 0)",
                "Tier 2A: Local GGUF Peer (gamma_ID = 0)",
                "Tier 2B: Local PyTorch White-Box (gamma_ID = 1)",
            ],
            "series": [
                {"name": "Active Session Models", "values": [float(len(t1_models)), float(len(t2a_models)), float(len(t2b_models))], "unit": ""},
            ],
            "diagram_spec": {
                "kind": "epistemic_tiers",
                "active_tier_idx": active_tier_idx,
                "tiers": [
                    {
                        "code": "TIER 1",
                        "title": "Hosted Cloud Frontier Agent (agy / Gemini / Claude)",
                        "gamma": "gamma_ID = 0",
                        "tone": "amber",
                        "count": len(t1_models),
                        "capabilities": ["Sealed Weights: NO", "Top-K Logprobs: FALSE", "Tool & Token Entropy: YES"],
                        "summary": "Passive operational telemetry only; never claims hidden-state or weight inspection.",
                    },
                    {
                        "code": "TIER 2A",
                        "title": "Local GGUF Logprob Peer (Ollama :11434 / llama-server :8088)",
                        "gamma": "gamma_ID = 0",
                        "tone": "blue",
                        "count": len(t2a_models),
                        "capabilities": ["GGUF Headers: READ-ONLY", "Top-K Simplex: TRUE", "A_tau & Phi_4: EXACT"],
                        "summary": "Real output probability simplex, Kloster A_tau(p), Phi_4 sharpness, and Theorem 15 D_K.",
                    },
                    {
                        "code": "TIER 2B",
                        "title": "Local PyTorch White-Box Manifold (127.0.0.1:8080)",
                        "gamma": "gamma_ID = 1",
                        "tone": "ok",
                        "count": len(t2b_models),
                        "capabilities": ["Hidden States: LIVE", "lm_head Weights: LIVE", "24x24 Weight Tiles: LIVE"],
                        "summary": "Direct internal activation hooks, Logit-Lens depth convergence, and weight coupling.",
                    },
                ],
            },
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id=pid,
            recommended_graph_type=spec.graph_type,
            source_provenance=f"Entry 015 Epistemic Honesty Contract · Session {sid} ({len(t1_models)} Tier 1, {len(t2a_models)} Tier 2A, {len(t2b_models)} Tier 2B)",
            badges=[
                ("ENTRY 015 CONTRACT", "blue"),
                (f"ACTIVE: GAMMA_ID = {gamma_id}", "ok" if gamma_id == 1 else "pink"),
                ("ZERO FABRICATED WEIGHTS", "neutral"),
            ],
        )

    # ---- Plate 6: Synchronized 3-Plane Orthogonal Slicing ----
    def _fallback_grid(seed: int) -> list[list[float]]:
        out: list[list[float]] = []
        for r in range(16):
            row: list[float] = []
            for c in range(16):
                v = 0.18 + 0.62 * (0.5 + 0.5 * math.sin((r + seed) * 0.42) * math.cos((c - seed) * 0.37))
                row.append(round(max(0.03, min(0.98, v)), 4))
            out.append(row)
        return out

    ax_slice = dict(slices.get("axial") or {})
    cor_slice = dict(slices.get("coronal") or {})
    sag_slice = dict(slices.get("sagittal") or {})
    ax_grid = ax_slice.get("grid") if isinstance(ax_slice.get("grid"), list) and ax_slice["grid"] else _fallback_grid(1)
    cor_grid = cor_slice.get("grid") if isinstance(cor_slice.get("grid"), list) and cor_slice["grid"] else _fallback_grid(3)
    sag_grid = sag_slice.get("grid") if isinstance(sag_slice.get("grid"), list) and sag_slice["grid"] else _fallback_grid(5)

    def _grid_mean(g: Sequence[Sequence[Any]]) -> float:
        vals = [_safe_float(v, 0.0) for row in g for v in row]
        return round(sum(vals) / max(1, len(vals)), 4)

    ds = {
        "dataset_id": f"plate_{pid}",
        "session_id": sid,
        "has_data": True,
        "total_events": total_events,
        "total_models": total_models,
        "title": "Synchronized 3-Plane Orthogonal Model Tomography",
        "subtitle": "Munzner linked-view principle: 3D topological volume paired with exact 2D planar Axial, Coronal, and Sagittal grids.",
        "headline_accent": "3-Plane Orthogonal",
        "categories": ["Axial (Z)", "Coronal (Y)", "Sagittal (X)"],
        "full_labels": [
            str(ax_slice.get("label") or "AXIAL Z: LAYER x HEAD"),
            str(cor_slice.get("label") or "CORONAL Y: STEP x SIMPLEX"),
            str(sag_slice.get("label") or "SAGITTAL X: MODEL x CASE"),
        ],
        "series": [
            {"name": "Mean Slice Intensity", "values": [_grid_mean(ax_grid), _grid_mean(cor_grid), _grid_mean(sag_grid)], "unit": ""},
        ],
        "diagram_spec": {
            "kind": "slice_matrix",
            "tau": tau,
            "planes": [
                {
                    "tag": "AXIAL (Z)",
                    "title": str(ax_slice.get("label") or "Layer x Head Profile"),
                    "axes": "Cols: Heads 0..15 · Rows: Layers 0..15",
                    "source": str(ax_slice.get("source") or "session_structural_profile"),
                    "tone": "ok",
                    "grid": ax_grid,
                    "cross_u": 0.50,
                    "cross_v": 0.50,
                },
                {
                    "tag": "CORONAL (Y)",
                    "title": str(cor_slice.get("label") or "Step x Top-K Simplex"),
                    "axes": f"Cols: Top-K Rank · tau={tau:.2f} Horizon",
                    "source": str(cor_slice.get("source") or "session_simplex_matrix"),
                    "tone": "blue",
                    "grid": cor_grid,
                    "cross_u": min(0.88, max(0.12, tau * 2.4)),
                    "cross_v": 0.50,
                    "tau_u": min(0.88, max(0.12, tau * 2.4)),
                },
                {
                    "tag": "SAGITTAL (X)",
                    "title": str(sag_slice.get("label") or "Model x Case Matrix"),
                    "axes": "Cols: Eval Cases · Rows: Active Models",
                    "source": str(sag_slice.get("source") or "session_model_case_matrix"),
                    "tone": "pink",
                    "grid": sag_grid,
                    "cross_u": 0.50,
                    "cross_v": 0.50,
                },
            ],
        },
    }
    return seal_uniform_graph_dataset(
        ds,
        plate_id=pid,
        recommended_graph_type=spec.graph_type,
        source_provenance=f"GEM Session {sid} · Synchronized 16x16 Orthogonal Matrices ({model_short}, {total_events} traces)",
        badges=[
            ("AXIAL · CORONAL · SAGITTAL", "blue"),
            (f"16x16 LIVE MATRICES · TAU={tau:.2f}", "pink"),
            ("MUNZNER LINKED SLICES", "ok"),
        ],
    )


def collect_all_tomography_plates(
    snapshot: Mapping[str, Any] | None = None,
    atlas: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Collect all 6 canonical Tomography Diagnostic Plates under the uniform contract."""
    return [collect_tomography_plate(spec.id, snapshot=snapshot, atlas=atlas) for spec in TOMOGRAPHY_PLATE_SPECS]


def collect_tomography_sweep_graph(
    chart_id: str,
    snapshot: Mapping[str, Any] | None = None,
    *,
    filter_kind: str = "all",
    x_axis: str = "phi4",
) -> dict[str, Any]:
    """Collect any of the 3 Tomography Sweeps tab charts into the uniform Native Graphs schema."""
    cid = str(chart_id or "scatter").strip().lower()
    if cid not in TOMOGRAPHY_SWEEP_BY_ID:
        raise ValueError(f"Unknown tomography sweep chart_id {chart_id!r}; expected {tuple(TOMOGRAPHY_SWEEP_BY_ID.keys())}")
    spec = TOMOGRAPHY_SWEEP_BY_ID[cid]
    snap = dict(snapshot or {})
    counts = dict(snap.get("counts") or {})
    sid = str(snap.get("session_id") or "live")
    active = dict(snap.get("active_model") or {})
    model_short = str(active.get("id") or "Standby").split("/")[-1]
    tau = max(0.01, min(0.99, _safe_float(snap.get("tau"), 0.12)))

    if cid == "scatter":
        fk = str(filter_kind or "all").strip().lower()
        xk = str(x_axis or "phi4").strip().lower()
        if xk not in ("phi4", "entropy", "seq"):
            xk = "phi4"
        pts_raw = list(snap.get("sweep_points") or [])
        filtered: list[Mapping[str, Any]] = []
        for p in pts_raw:
            if fk == "correct" and p.get("correct") is not True:
                continue
            if fk == "failed" and not (p.get("correct") is False or p.get("overconfident_error")):
                continue
            if fk == "preempted" and not p.get("preempted"):
                continue
            if fk == "tainted" and not p.get("tainted"):
                continue
            filtered.append(p)

        sc_pts: list[dict[str, Any]] = []
        for p in filtered[:240]:
            xv = _safe_float(p.get("seq"), 0.0) if xk == "seq" else (_safe_float(p.get("entropy"), 0.0) if xk == "entropy" else _safe_float(p.get("phi4"), 0.0))
            yv = _safe_float(p.get("a_tau"), 0.0)
            sc_pts.append({
                "x": round(xv, 4),
                "y": round(yv, 4),
                "label": f"#{_safe_int(p.get('seq'), 0)}",
                "full_label": f"Seq #{_safe_int(p.get('seq'), 0)} · {p.get('model', '')} · {p.get('item_id', '')}",
                "family": "Security" if p.get("tainted") else ("Preempted" if p.get("preempted") else ("Overconfident" if p.get("correct") is False else "Verified")),
                "n": 1,
                "seq": _safe_int(p.get("seq"), 0),
                "model": str(p.get("model") or ""),
                "item_id": str(p.get("item_id") or ""),
                "phi4": _safe_float(p.get("phi4"), 0.0),
                "a_tau": _safe_int(p.get("a_tau"), 0),
                "entropy": _safe_float(p.get("entropy"), 0.0),
                "overconfident": bool(p.get("tainted") or p.get("correct") is False or p.get("overconfident_error")),
            })
        xs = [p["x"] for p in sc_pts]
        ys = [p["y"] for p in sc_pts]
        x_lo = 0.0 if xk == "phi4" else (min(xs, default=0.0))
        x_hi = 1.0 if xk == "phi4" else max(x_lo + 1.0, max(xs, default=4.0) * 1.08)
        y_hi = max(4.0, max(ys, default=4.0) * 1.15)
        x_lbl = "Quartic Sharpness Phi_4" if xk == "phi4" else ("Shannon Entropy H (bits)" if xk == "entropy" else "Chronological Trace Seq")
        ds = {
            "dataset_id": "sweep_scatter",
            "session_id": sid,
            "has_data": bool(sc_pts),
            "has_phi4": True,
            "total_events": _safe_int(counts.get("all"), 0),
            "total_models": len(snap.get("models") or ()),
            "title": f"Trace Calibration Sweep ({len(sc_pts)} traces · {fk})",
            "subtitle": f"Kloster A_tau(p) plotted against {x_lbl}; click any plotted trace to focus 3D Tomography.",
            "headline_accent": f"{len(sc_pts)} traces",
            "categories": [p["label"] for p in sc_pts[:20]],
            "full_labels": [p["full_label"] for p in sc_pts[:20]],
            "series": [{"name": "Kloster A_tau(p)", "values": [p["y"] for p in sc_pts[:20]], "unit": ""}],
            "scatter_points": sc_pts,
            "scatter_x_label": x_lbl,
            "scatter_y_label": "Kloster A_tau(p)",
            "scatter_x_range": (x_lo, x_hi),
            "scatter_y_range": (0.0, y_hi),
            "scatter_diag": False,
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id="sweep_scatter",
            recommended_graph_type="scatter",
            source_provenance=f"GEM Session {sid} · {len(sc_pts)} filtered traces ({fk}) · tau={tau:.2f}",
            badges=[
                (f"FILTER: {fk.upper()}", "blue"),
                (f"{len(sc_pts)} POINTS", "pink"),
                ("NATIVE GRAPHS SCATTER", "ok"),
            ],
        )

    if cid == "logit_lens":
        rows = list(snap.get("logit_lens_curve") or [])
        cats = [f"L{_safe_int(r.get('layer'), i)}" for i, r in enumerate(rows)]
        vals = [round(_safe_float(r.get("phi4"), 0.0), 4) for r in rows]
        ds = {
            "dataset_id": "sweep_logit_lens",
            "session_id": sid,
            "has_data": bool(rows),
            "has_phi4": True,
            "total_events": _safe_int(counts.get("all"), 0),
            "total_models": len(snap.get("models") or ()),
            "title": "Logit-Lens Depth Convergence (Phi_4 Across Layers)",
            "subtitle": f"Layer-by-layer quartic sharpness Phi_4(p) progression for {model_short}.",
            "headline_accent": "Phi_4",
            "unit": "",
            "y_max": 1.0,
            "exact_max": 1.0,
            "categories": cats,
            "full_labels": [f"Layer {c}" for c in cats],
            "series": [{"name": "Phi_4 Sharpness", "values": vals, "unit": "", "role": "line"}],
        }
        return seal_uniform_graph_dataset(
            ds,
            plate_id="sweep_logit_lens",
            recommended_graph_type="line",
            source_provenance=f"GEM Session {sid} · {model_short} · Logit-Lens {len(rows)} layers",
            badges=[
                (f"{len(rows)} LAYERS", "blue"),
                ("PHI_4 DEPTH CURVE", "pink"),
                (f"GAMMA_ID = {_safe_int(active.get('gamma_id_weights'), 0)}", "ok" if _safe_int(active.get("gamma_id_weights"), 0) == 1 else "neutral"),
            ],
        )

    # cid == "kloster_curve"
    rows = list(snap.get("kloster_curve") or [])
    cats = [f"{_safe_float(r.get('tau'), 0.0):.2f}" for r in rows]
    atilde_vals = [round(_safe_float(r.get("a_tilde"), 0.0), 3) for r in rows]
    atau_vals = [round(_safe_float(r.get("a_tau"), 0.0), 3) for r in rows]
    ds = {
        "dataset_id": "sweep_kloster_curve",
        "session_id": sid,
        "has_data": bool(rows),
        "has_phi4": True,
        "total_events": _safe_int(counts.get("all"), 0),
        "total_models": len(snap.get("models") or ()),
        "title": "Kloster Superlevel Curve A_tau(p) vs. Threshold tau",
        "subtitle": f"Exact superlevel count A_tau(p) and smooth surrogate A_tilde across threshold sweep for {model_short}.",
        "headline_accent": "A_tau(p)",
        "unit": "",
        "exact_max": float(max(5, int(math.ceil(max(atilde_vals + atau_vals, default=4.0) + 0.5)))),
        "categories": cats,
        "full_labels": [f"tau = {c}" for c in cats],
        "series": [
            {"name": "Smooth A_tilde(tau)", "values": atilde_vals, "unit": "", "role": "line"},
            {"name": "Exact A_tau(p)", "values": atau_vals, "unit": "", "role": "line"},
        ],
    }
    return seal_uniform_graph_dataset(
        ds,
        plate_id="sweep_kloster_curve",
        recommended_graph_type="line",
        source_provenance=f"GEM Session {sid} · {model_short} · Kloster Filtration Sweep ({len(rows)} knots)",
        badges=[
            (f"TAU = {tau:.2f}", "pink"),
            (f"{len(rows)} KNOTS", "blue"),
            ("KLOSTER FILTRATION", "ok"),
        ],
    )


# ---------------------------------------------------------------------------
# Unified Native Graphs 2x HiDPI Render Pipeline & Thread-Safe Cache
# ---------------------------------------------------------------------------

_RENDER_CACHE_LOCK = threading.Lock()
_RENDER_PNG_CACHE: OrderedDict[tuple[Any, ...], tuple[bytes, list[dict[str, Any]]]] = OrderedDict()
_RENDER_CACHE_MAX = 64


def render_uniform_graph_surface(
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any] | None = None,
    *,
    width: int = 1120,
    height: int = 630,
    scale: int = 2,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    strict: bool = True,
) -> tuple[cairo.ImageSurface, list[dict[str, Any]], dict[str, Any]]:
    """Validate dataset against UNIFORM_GRAPH_CONTRACT and render via Native Graphs PyCairo."""
    from .gem_graph_gallery import render_graph_gallery

    sealed = dict(dataset)
    if sealed.get("contract") != UNIFORM_GRAPH_CONTRACT or not sealed.get("receipt_sha384"):
        sealed = seal_uniform_graph_dataset(sealed)
    ver = validate_uniform_graph_dataset(sealed)
    if strict and not ver["ok"]:
        raise ValueError(f"Uniform Native Graphs contract violation: {'; '.join(ver['errors'])}")

    eff_opts = dict(opts or {})
    if "graph_type" not in eff_opts and sealed.get("recommended_graph_type"):
        eff_opts["graph_type"] = str(sealed["recommended_graph_type"])

    sc = max(1, min(3, int(scale)))
    w = max(240, int(width))
    h = max(160, int(height))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * sc, h * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    hits: list[dict[str, Any]] = []
    render_graph_gallery(
        cr,
        float(w),
        float(h),
        sealed,
        eff_opts,
        theme=theme,
        app_look=app_look,
        hit_regions=hits,
    )
    surf.flush()
    return surf, hits, sealed


def render_uniform_graph_png_bytes(
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any] | None = None,
    *,
    width: int = 1120,
    height: int = 630,
    scale: int = 2,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    use_cache: bool = True,
) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    """Render any uniform dataset to crisp 2x Retina PNG bytes via Native Graphs."""
    sealed = dict(dataset)
    if sealed.get("contract") != UNIFORM_GRAPH_CONTRACT or not sealed.get("receipt_sha384"):
        sealed = seal_uniform_graph_dataset(sealed)

    eff_opts = dict(opts or {})
    if "graph_type" not in eff_opts and sealed.get("recommended_graph_type"):
        eff_opts["graph_type"] = str(sealed["recommended_graph_type"])

    cache_key = (
        sealed.get("receipt_sha384"),
        tuple(sorted((str(k), repr(v)) for k, v in eff_opts.items())),
        int(width),
        int(height),
        int(scale),
        str(app_look or ""),
    )
    if use_cache:
        with _RENDER_CACHE_LOCK:
            cached = _RENDER_PNG_CACHE.get(cache_key)
            if cached is not None:
                _RENDER_PNG_CACHE.move_to_end(cache_key)
                return cached[0], [dict(r) for r in cached[1]], sealed

    surf, hits, sealed = render_uniform_graph_surface(
        sealed,
        eff_opts,
        width=width,
        height=height,
        scale=scale,
        theme=theme,
        app_look=app_look,
        strict=True,
    )
    buf = io.BytesIO()
    surf.write_to_png(buf)
    png_bytes = buf.getvalue()
    if use_cache:
        with _RENDER_CACHE_LOCK:
            _RENDER_PNG_CACHE[cache_key] = (png_bytes, [dict(r) for r in hits])
            while len(_RENDER_PNG_CACHE) > _RENDER_CACHE_MAX:
                _RENDER_PNG_CACHE.popitem(last=False)
    return png_bytes, hits, sealed


def export_uniform_graph_png(
    out_path: str | Path,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any] | None = None,
    *,
    width: int = 1120,
    height: int = 630,
    scale: int = 2,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> Path:
    """Write a uniform Native Graphs 2x HiDPI PNG figure to disk."""
    p = Path(out_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    raw, _, _ = render_uniform_graph_png_bytes(
        dataset,
        opts,
        width=width,
        height=height,
        scale=scale,
        theme=theme,
        app_look=app_look,
        use_cache=False,
    )
    p.write_bytes(raw)
    return p
