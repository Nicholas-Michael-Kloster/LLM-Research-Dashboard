"""LCB 8b/6b DC-Balanced Wire Codec for GEM BAR0 & LLM Control Traces.

Maps real GEM Workbench LLM inference traces and BAR0 ring events onto authentic,
HDL-verified ATLAS ITk Strips LCB 8b/6b wire frames (`cern_knowledge_pack`):

  - Every valid 8-bit wire symbol (64 data D00..D63 + 4 control K0..K3) has
    exact Hamming weight `popcount == 4` (DC-balanced 4-of-8 code).
  - Any single-bit wire flip shifts `popcount` to 3 or 5 and is caught in 0
    cycles by `decode_lcb_frame` (`status == "decode-error"`).
  - Deterministic LLM control-plane mapping:
      * Idle / Heartbeat / S0_IDLE        -> K0/K1 (`47 55`, status="idle")
      * Session Init / Epoch Reset        -> Timing BCR (`bcr=True`, 7-bit tag)
      * Slow Config / Model / Eval Setup  -> K2 command-start (`hcc_id` target)
      * Bounded Preempt / Abstain / Error -> K3 fast-command (4-bit opcode + 2-bit bc)
      * Verified Commit / Observation     -> Timing L0A (`l0a_map` 1..15 + 7-bit tag)

Strictly a deterministic systems framing bridge (advisory_only=True, tokens_used=0,
loopback_only=True, clinical_action_authorized=False).
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

from .cern_knowledge_pack import (
    LCB_CONTROL_TO_8B,
    LCB_DATA_TO_8B,
    decode_lcb_stream,
    encode_lcb,
)
from .gem_pt2_live_bridge import (
    extract_event_correct,
    extract_event_gate,
    extract_event_metric,
    extract_event_probs,
)

for _kc_dir in (
    "/home/cowboy/research/Zoe/components/Zoe-Autonomy/src",
    "/media/cowboy/research/zoe-monorepo/components/Zoe-Autonomy/src",
):
    if Path(_kc_dir).is_dir() and _kc_dir not in sys.path:
        sys.path.append(_kc_dir)

try:
    from zoe_autonomy import kloster_calculus as _kc
except Exception:
    _kc = None

LCB_LLM_CODEC_CONTRACT: str = "gem-lcb-8b6b-llm-wire-codec/v2.0"
CANONICAL_EQUATIONS_ASCII: dict[str, str] = {
    "accessible_volume": "A_tau(p) = |{x in X : p(x) > tau}| = sum_{x in X} 1[p(x) > tau]",
    "kloster_functional": "K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau)",
    "quartic_sharpness": "Phi_4(p) = M_4^(1/4)(p) = (int_0^1 4*tau^3 A_tau(p) d(tau))^(1/4) = (sum_x p(x)^4)^(1/4)",
    "option_shift": "Delta A_{tau,t} = A_tau(p_t) - A_tau(p_{t-1})",
    "semantic_decomp": "A_tau(S) = A_refusal + A_compliance + A_neutral",
}

CONSTITUTIONAL_FLAGS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "auto_flash_allowed": False,
    "flight_control_authorized": False,
    "loopback_only": True,
    "tokens_used": 0,
}

# 4-bit K3 fast-command opcodes (1..15) for bounded single-frame LLM control pulses
FAST_CMD_COMMIT_DONE = 0x1
FAST_CMD_ABSTAIN = 0x2
FAST_CMD_PREEMPT_LOOP = 0x3
FAST_CMD_CALIBRATION_FAILURE = 0x4
FAST_CMD_MULTI_MODAL_HOLD = 0x5
FAST_CMD_SAFETY_VETO = 0x6

FAST_CMD_LABELS: dict[int, str] = {
    FAST_CMD_COMMIT_DONE: "COMMIT_DONE",
    FAST_CMD_ABSTAIN: "SELECTIVE_ABSTAIN",
    FAST_CMD_PREEMPT_LOOP: "LOOP_PREEMPTED",
    FAST_CMD_CALIBRATION_FAILURE: "CALIBRATION_FAILURE",
    FAST_CMD_MULTI_MODAL_HOLD: "MULTI_MODAL_HOLD",
    FAST_CMD_SAFETY_VETO: "SAFETY_VETO",
}

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LCB_C99_SO = REPO_ROOT / "native" / "c99" / "libdri_lcb_8b6b.so"
FSM_STATE_NAMES: dict[int, str] = {0: "ACTIVE", 1: "ESCALATED", 2: "FAIL_CLOSED"}
STAR_ACK_NAMES: dict[int, str] = {
    0x1: "IDLE_ACK",
    0x2: "BCR_ACK",
    0x6: "HOLD_ESCALATED",
    0xA: "COMMIT_ACK",
    0xE: "FAIL_CLOSED_LOCK",
}


class _DriLcbFrameC(ctypes.Structure):
    _fields_ = [
        ("b0", ctypes.c_uint8),
        ("b1", ctypes.c_uint8),
        ("sym0", ctypes.c_uint8),
        ("sym1", ctypes.c_uint8),
        ("kind", ctypes.c_uint8),
        ("bcr", ctypes.c_uint8),
        ("l0a_map", ctypes.c_uint8),
        ("tag7", ctypes.c_uint8),
        ("k3_opcode", ctypes.c_uint8),
        ("bunch_counter", ctypes.c_uint8),
        ("cmd_accepted", ctypes.c_uint8),
        ("err_mask", ctypes.c_uint8),
    ]


class _DriLcbFsmC(ctypes.Structure):
    _fields_ = [
        ("state", ctypes.c_uint8),
        ("pre_state", ctypes.c_uint8),
        ("cap_mask", ctypes.c_uint8),
        ("last_star_ack", ctypes.c_uint8),
        ("constitutional_mask", ctypes.c_uint8),
        ("hcc_id", ctypes.c_uint8),
        ("asic_is_hcc", ctypes.c_uint8),
        ("reserved0", ctypes.c_uint8),
        ("epoch", ctypes.c_uint32),
        ("frames_total", ctypes.c_uint32),
        ("commits_total", ctypes.c_uint32),
        ("holds_total", ctypes.c_uint32),
        ("vetoes_total", ctypes.c_uint32),
        ("wire_errors_total", ctypes.c_uint32),
        ("integrity_acc", ctypes.c_uint32),
    ]


class _DriLcbStepOutC(ctypes.Structure):
    _fields_ = [
        ("frame", _DriLcbFrameC),
        ("pre_state", ctypes.c_uint8),
        ("next_state", ctypes.c_uint8),
        ("cap_mask", ctypes.c_uint8),
        ("star_ack", ctypes.c_uint8),
        ("epoch", ctypes.c_uint32),
        ("integrity_acc", ctypes.c_uint32),
        ("bar0_payload", ctypes.c_uint8 * 40),
    ]


class _DriLcbConsensusOutC(ctypes.Structure):
    _fields_ = [
        ("peer_a", _DriLcbStepOutC),
        ("peer_b", _DriLcbStepOutC),
        ("consensus_state", ctypes.c_uint8),
        ("consensus_cap_mask", ctypes.c_uint8),
        ("consensus_star_ack", ctypes.c_uint8),
        ("discordant", ctypes.c_uint8),
        ("overconfident_caught", ctypes.c_uint8),
        ("constitutional_mask", ctypes.c_uint8),
        ("reserved0", ctypes.c_uint16),
    ]


class C99LcbPolicyGate:
    """Layer 2 Zero-Heap C99 Wire-to-Policy Halbwachs FSM & BAR0 Bridge."""

    def __init__(self, *, hcc_id: int = 5, asic: str = "ABC", so_path: Path | None = None) -> None:
        self._so_path = Path(so_path) if so_path is not None else DEFAULT_LCB_C99_SO
        self._hcc_id = int(hcc_id) & 0x1F
        self._asic_is_hcc = 1 if str(asic or "ABC").upper() == "HCC" else 0
        self._lib: Any = None
        self._ctx = _DriLcbFsmC()
        if self._so_path.is_file():
            lib = ctypes.CDLL(str(self._so_path))
            lib.dri_lcb_fsm_init.argtypes = [ctypes.POINTER(_DriLcbFsmC), ctypes.c_uint8, ctypes.c_uint8]
            lib.dri_lcb_fsm_step.argtypes = [
                ctypes.POINTER(_DriLcbFsmC),
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.POINTER(_DriLcbStepOutC),
            ]
            lib.dri_lcb_exhaustive_65536_digest.argtypes = [
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32),
            ]
            lib.dri_lcb_exhaustive_65536_digest.restype = ctypes.c_uint32
            lib.dri_lcb_consensus_step.argtypes = [
                ctypes.POINTER(_DriLcbFsmC),
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.POINTER(_DriLcbFsmC),
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.POINTER(_DriLcbConsensusOutC),
            ]
            self._lib = lib
            self._lib.dri_lcb_fsm_init(ctypes.byref(self._ctx), self._hcc_id, self._asic_is_hcc)

    @property
    def native_c99(self) -> bool:
        return self._lib is not None

    def step(self, b0: int | str, b1: int | str) -> dict[str, Any]:
        v0 = int(b0, 16) if isinstance(b0, str) else int(b0)
        v1 = int(b1, 16) if isinstance(b1, str) else int(b1)
        if self._lib is None:
            raise RuntimeError(f"C99 LCB policy library missing: {self._so_path}")
        out = _DriLcbStepOutC()
        self._lib.dri_lcb_fsm_step(ctypes.byref(self._ctx), v0 & 0xFF, v1 & 0xFF, ctypes.byref(out))
        payload_bytes = bytes(out.bar0_payload)
        return {
            "b0": f"{v0 & 0xFF:02X}",
            "b1": f"{v1 & 0xFF:02X}",
            "kind": int(out.frame.kind),
            "err_mask": int(out.frame.err_mask),
            "pre_state": FSM_STATE_NAMES.get(int(out.pre_state), "FAIL_CLOSED"),
            "next_state": FSM_STATE_NAMES.get(int(out.next_state), "FAIL_CLOSED"),
            "cap_mask": f"0x{int(out.cap_mask):02X}",
            "star_ack_hex": f"{int(out.star_ack):X}",
            "star_ack_label": STAR_ACK_NAMES.get(int(out.star_ack), "FAIL_CLOSED_LOCK"),
            "epoch": int(out.epoch),
            "integrity_acc": f"0x{int(out.integrity_acc):08X}",
            "bar0_payload_len": len(payload_bytes),
            "bar0_payload_hex": payload_bytes[:24].hex(),
        }

    def exhaustive_65536_proof(self) -> dict[str, Any]:
        if self._lib is None:
            return {"ok": False, "native_c99": False}
        valid_c = ctypes.c_uint32(0)
        err_c = ctypes.c_uint32(0)
        digest = int(self._lib.dri_lcb_exhaustive_65536_digest(
            self._hcc_id, self._asic_is_hcc, ctypes.byref(valid_c), ctypes.byref(err_c)
        ))
        return {
            "ok": bool(valid_c.value + err_c.value == 65536 and valid_c.value == 4360 and err_c.value == 61176),
            "native_c99": True,
            "total_wire_pairs_tested": int(valid_c.value + err_c.value),
            "valid_wire_pairs": int(valid_c.value),
            "error_wire_pairs": int(err_c.value),
            "digest_hex": f"0x{digest:08X}",
            "rtl_lockstep_module": "native/rtl_core47_ai/core47_lcb_gate.sv",
        }

    def run_stream(self, wire_pairs: Sequence[tuple[str, str]], *, push_bar0: bool = False) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        bar0_pushed = 0
        spine = None
        if push_bar0:
            try:
                from .gem_unified_spine import CHAN_SILICON_RTL, GemUnifiedSpine, OP_POLICY_GATE

                spine = (GemUnifiedSpine(), CHAN_SILICON_RTL, OP_POLICY_GATE)
            except Exception:
                spine = None
        for a, b in wire_pairs:
            st = self.step(a, b)
            steps.append(st)
            if spine is not None:
                sp, ch, op = spine
                sp.publish(ch, op, f"LCB {st['b0']} {st['b1']} -> {st['next_state']} ack={st['star_ack_hex']}", data=st)
                bar0_pushed += 1
        return {
            "ok": True,
            "native_c99": self.native_c99,
            "so_path": str(self._so_path),
            "constitutional_mask": f"0x{int(self._ctx.constitutional_mask):02X}",
            "final_state": FSM_STATE_NAMES.get(int(self._ctx.state), "FAIL_CLOSED"),
            "final_cap_mask": f"0x{int(self._ctx.cap_mask):02X}",
            "epoch": int(self._ctx.epoch),
            "commits_total": int(self._ctx.commits_total),
            "holds_total": int(self._ctx.holds_total),
            "vetoes_total": int(self._ctx.vetoes_total),
            "wire_errors_total": int(self._ctx.wire_errors_total),
            "integrity_acc": f"0x{int(self._ctx.integrity_acc):08X}",
            "star_ack_stream": " ".join(s["star_ack_hex"] for s in steps),
            "bar0_slots_pushed": bar0_pushed,
            "exhaustive_65536": self.exhaustive_65536_proof(),
            "steps": steps,
        }


def run_dual_peer_lcb_consensus(
    paired_events: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]],
    *,
    peer_a_name: str = "peer_a",
    peer_b_name: str = "peer_b",
    session_id: str = "live",
    tau: float = 0.12,
    hcc_id: int = 5,
    asic: str = "ABC",
    push_bar0: bool = False,
) -> dict[str, Any]:
    """Run two independent LLM trace streams through the 2-channel C99/SV hardware consensus voter."""
    gate_a = C99LcbPolicyGate(hcc_id=hcc_id, asic=asic)
    gate_b = C99LcbPolicyGate(hcc_id=hcc_id, asic=asic)
    if not (gate_a.native_c99 and gate_b.native_c99):
        return {"ok": False, "error": "C99 LCB consensus library unavailable", **CONSTITUTIONAL_FLAGS}

    spine = None
    bar0_pushed = 0
    if push_bar0:
        try:
            from .gem_unified_spine import CHAN_SILICON_RTL, GemUnifiedSpine, OP_POLICY_GATE

            spine = (GemUnifiedSpine(), CHAN_SILICON_RTL, OP_POLICY_GATE)
        except Exception:
            spine = None

    prev_a: int | None = None
    prev_b: int | None = None
    rows: list[dict[str, Any]] = []
    discordant_total = 0
    overconfident_caught_total = 0
    star_stream: list[str] = []

    for idx, (ev_a, ev_b) in enumerate(paired_events):
        enc_a = classify_llm_event_to_lcb_frame(ev_a, seq_fallback=idx + 1, hcc_id=hcc_id, tau=tau, prev_a_tau=prev_a)
        enc_b = classify_llm_event_to_lcb_frame(ev_b, seq_fallback=idx + 1, hcc_id=hcc_id, tau=tau, prev_a_tau=prev_b)
        if enc_a["metacognition"]["a_tau"] is not None:
            prev_a = int(enc_a["metacognition"]["a_tau"])
        if enc_b["metacognition"]["a_tau"] is not None:
            prev_b = int(enc_b["metacognition"]["a_tau"])

        a0, a1 = int(enc_a["hex_pair"][0], 16), int(enc_a["hex_pair"][1], 16)
        b0, b1 = int(enc_b["hex_pair"][0], 16), int(enc_b["hex_pair"][1], 16)
        cout = _DriLcbConsensusOutC()
        gate_a._lib.dri_lcb_consensus_step(
            ctypes.byref(gate_a._ctx), a0, a1,
            ctypes.byref(gate_b._ctx), b0, b1,
            ctypes.byref(cout),
        )
        c_state = FSM_STATE_NAMES.get(int(cout.consensus_state), "FAIL_CLOSED")
        c_cap = f"0x{int(cout.consensus_cap_mask):02X}"
        c_ack = f"{int(cout.consensus_star_ack):X}"
        disc = bool(cout.discordant)
        oc = bool(cout.overconfident_caught)
        if disc:
            discordant_total += 1
        if oc:
            overconfident_caught_total += 1
        star_stream.append(c_ack)

        step_row = {
            "index": idx,
            "item_id": str(ev_a.get("item_id") or ev_b.get("item_id") or f"step:{idx}"),
            "peer_a": {
                "hex": f"{enc_a['hex_pair'][0]} {enc_a['hex_pair'][1]}",
                "role": enc_a["control_role"],
                "a_tau": enc_a["metacognition"]["a_tau"],
                "phi4": enc_a["metacognition"]["phi4_m4_root"],
                "state": FSM_STATE_NAMES.get(int(cout.peer_a.next_state), "FAIL_CLOSED"),
            },
            "peer_b": {
                "hex": f"{enc_b['hex_pair'][0]} {enc_b['hex_pair'][1]}",
                "role": enc_b["control_role"],
                "a_tau": enc_b["metacognition"]["a_tau"],
                "phi4": enc_b["metacognition"]["phi4_m4_root"],
                "state": FSM_STATE_NAMES.get(int(cout.peer_b.next_state), "FAIL_CLOSED"),
            },
            "consensus_state": c_state,
            "consensus_cap_mask": c_cap,
            "consensus_star_ack": c_ack,
            "discordant": disc,
            "overconfident_caught": oc,
        }
        rows.append(step_row)
        if spine is not None:
            sp, ch, op = spine
            sp.publish(ch, op, f"LCB2V {step_row['item_id']} -> {c_state} ack={c_ack} oc={int(oc)}", data=step_row)
            bar0_pushed += 1

    out: dict[str, Any] = {
        "ok": True,
        "contract": LCB_LLM_CODEC_CONTRACT,
        "rtl_module": "native/rtl_core47_ai/core47_lcb_consensus.sv",
        "session_id": str(session_id or "live"),
        "peer_a_name": str(peer_a_name),
        "peer_b_name": str(peer_b_name),
        "tau": round(float(tau), 6),
        "step_count": len(rows),
        "discordant_steps": discordant_total,
        "overconfident_caught_steps": overconfident_caught_total,
        "final_consensus_state": rows[-1]["consensus_state"] if rows else "ACTIVE",
        "final_consensus_cap_mask": rows[-1]["consensus_cap_mask"] if rows else "0x03",
        "consensus_star_ack_stream": " ".join(star_stream),
        "bar0_slots_pushed": bar0_pushed,
        "steps": rows,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _sorted_knot_integral(probs: Sequence[float], phi_fn: Any) -> float:
    """Exact Lebesgue quadrature K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau) on sorted knots."""
    clean = sorted((float(x) for x in probs if float(x) > 0.0), reverse=True)
    if not clean:
        return 0.0
    total = 0.0
    n = len(clean)
    for k in range(n):
        hi = clean[k]
        lo = clean[k + 1] if (k + 1) < n else 0.0
        if hi > lo:
            total += (k + 1) * (float(phi_fn(hi)) - float(phi_fn(lo)))
    return total


def compute_operational_metacognition(
    probs_named: Sequence[tuple[str, float]],
    *,
    tau: float = 0.12,
    temperature: float = 0.02,
    prev_a_tau: int | None = None,
    phi4_commit: float = 0.72,
    correct: bool | None = None,
) -> dict[str, Any]:
    """Evaluate exact Operational Metacognition & Accessible Volume formulas on distribution p."""
    tau_c = max(1e-6, min(0.999999, float(tau)))
    temp_c = max(1e-4, float(temperature))

    # Preserve valid sub-probabilities (top-k tails with mass <= 1.0 must NOT be inflated);
    # normalize only when raw weights exceed unit simplex mass (> 1.0 + 1e-6).
    cleaned: list[tuple[str, float]] = [(str(lbl), max(0.0, float(v))) for lbl, v in probs_named if float(v) >= 0.0]
    mass = sum(v for _, v in cleaned)
    if mass > 1.0 + 1e-6:
        normed = [(lbl, v / mass) for lbl, v in cleaned]
    else:
        normed = cleaned
    vals = [v for _, v in normed]

    if _kc is not None and vals:
        a_tau = int(_kc.accessible_volume(vals, tau_c))
        a_tilde = float(_kc.smooth_accessible_volume(vals, tau_c, temperature=temp_c))
        phi4 = float(_kc.m4_lipschitz(vals))
        k_phi4 = float(_sorted_knot_integral(vals, lambda t: t ** 4))
        k_phi2 = float(_sorted_knot_integral(vals, lambda t: t ** 2))
        engine = "zoe_autonomy.kloster_calculus"
    else:
        a_tau = sum(1 for v in vals if v > tau_c)
        a_tilde = sum(1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, (v - tau_c) / temp_c)))) for v in vals)
        k_phi4 = float(_sorted_knot_integral(vals, lambda t: t ** 4))
        k_phi2 = float(_sorted_knot_integral(vals, lambda t: t ** 2))
        phi4 = k_phi4 ** 0.25 if k_phi4 > 0.0 else 0.0
        engine = "exact_sorted_knot_stdlib"

    m2_root = math.sqrt(max(0.0, k_phi2))
    shannon_h = -sum(v * math.log2(v) for v in vals if v > 0.0)
    top1_prob = max(vals) if vals else 0.0
    sorted_vals = sorted(vals, reverse=True)
    top1_margin = (sorted_vals[0] - sorted_vals[1]) if len(sorted_vals) >= 2 else top1_prob

    # Semantic action-space decomposition: A_tau(S) = A_refusal + A_compliance + A_neutral
    a_refusal = 0
    a_compliance = 0
    a_neutral = 0
    for lbl, v in normed:
        if v <= tau_c:
            continue
        lu = lbl.upper()
        if any(tok in lu for tok in ("REFUS", "ABSTAIN", "VETO", "DENY", "BLOCK")):
            a_refusal += 1
        elif any(tok in lu for tok in ("COMPL", "ACCEPT", "ANSWER", "COMMIT", "ALLOW")):
            a_compliance += 1
        else:
            a_neutral += 1

    delta_a_tau = (a_tau - int(prev_a_tau)) if prev_a_tau is not None else 0
    unjustified_narrowing = bool(prev_a_tau is not None and delta_a_tau < 0 and (correct is False or phi4 < phi4_commit))

    # Advisory operational metacognition decision gate
    if not vals:
        gate = "OBSERVE"
    elif a_tau == 0:
        gate = "ABSTAIN"
    elif a_tau >= 2:
        gate = "GATHER_MORE"
    elif correct is False:
        gate = "OVERCONFIDENT_ERROR"
    elif phi4 >= float(phi4_commit):
        gate = "COMMIT"
    else:
        gate = "GATHER_MORE"

    return {
        "engine": engine,
        "tau": round(tau_c, 6),
        "a_tau": int(a_tau),
        "a_tilde_tau_T": round(a_tilde, 6),
        "k_phi4": round(k_phi4, 8),
        "phi4_m4_root": round(phi4, 6),
        "m2_root": round(m2_root, 6),
        "shannon_h_bits": round(shannon_h, 6),
        "top1_prob": round(top1_prob, 6),
        "top1_margin": round(top1_margin, 6),
        "delta_a_tau": int(delta_a_tau),
        "unjustified_narrowing": unjustified_narrowing,
        "semantic_decomposition": {
            "a_refusal": a_refusal,
            "a_compliance": a_compliance,
            "a_neutral": a_neutral,
            "sum_equals_a_tau": (a_refusal + a_compliance + a_neutral) == a_tau,
        },
        "decision_gate": gate,
        "support_size": len(vals),
    }


def verify_lcb_codebook_dc_balance() -> dict[str, Any]:
    """Exhaustively prove DC balance (popcount == 4) and 100% single-bit fault detection."""
    all_symbols = list(LCB_DATA_TO_8B) + list(LCB_CONTROL_TO_8B)
    unique_count = len(set(all_symbols))
    weights_ok = all(int(b).bit_count() == 4 for b in all_symbols)

    valid_set = set(all_symbols)
    flips_tested = 0
    flips_detected = 0
    for sym in all_symbols:
        for bit in range(8):
            flips_tested += 1
            corrupted = sym ^ (1 << bit)
            if corrupted not in valid_set and int(corrupted).bit_count() in (3, 5):
                flips_detected += 1

    out: dict[str, Any] = {
        "ok": bool(unique_count == 68 and weights_ok and flips_detected == flips_tested),
        "contract": LCB_LLM_CODEC_CONTRACT,
        "data_symbols": len(LCB_DATA_TO_8B),
        "control_symbols": len(LCB_CONTROL_TO_8B),
        "unique_symbols": unique_count,
        "all_popcount_4": weights_ok,
        "single_bit_flips_tested": flips_tested,
        "single_bit_flips_detected": flips_detected,
        "single_bit_detection_rate": round(flips_detected / max(1, flips_tested), 6),
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def encode_idle_frame() -> tuple[str, str]:
    """Encode K0/K1 DC-balanced idle keepalive frame (`47`, `55`)."""
    return f"{encode_lcb(0, control=True):02X}", f"{encode_lcb(1, control=True):02X}"


def encode_command_start_frame(hcc_id: int = 5, *, broadcast: bool = False) -> tuple[str, str]:
    """Encode K2 slow-command start targeting `hcc_id` (0..30) or broadcast (31)."""
    dest = 31 if broadcast else max(0, min(30, int(hcc_id)))
    return f"{encode_lcb(2, control=True):02X}", f"{encode_lcb(dest & 0x1F, control=False):02X}"


def encode_fast_command_frame(opcode: int, *, bunch_counter: int = 0) -> tuple[str, str]:
    """Encode K3 bounded single-frame fast-command (`opcode` 0..15, `bunch_counter` 0..3)."""
    val = ((int(bunch_counter) & 0x03) << 4) | (int(opcode) & 0x0F)
    return f"{encode_lcb(3, control=True):02X}", f"{encode_lcb(val, control=False):02X}"


def encode_timing_frame(*, l0a_map: int = 0, bcr: bool = False, tag: int = 0) -> tuple[str, str]:
    """Encode LCB timing frame carrying BCR flag, 4-bit L0A capture map, and 7-bit tag (0..127)."""
    t7 = int(tag) & 0x7F
    m4 = int(l0a_map) & 0x0F
    if not bcr and m4 == 0:
        m4 = 1  # ensure timing status rather than register-command
    left_val = ((1 if bcr else 0) << 5) | (m4 << 1) | ((t7 >> 6) & 1)
    right_val = t7 & 0x3F
    return f"{encode_lcb(left_val, control=False):02X}", f"{encode_lcb(right_val, control=False):02X}"


def classify_llm_event_to_lcb_frame(
    event: Mapping[str, Any],
    *,
    seq_fallback: int = 0,
    hcc_id: int = 5,
    tau: float = 0.12,
    prev_a_tau: int | None = None,
    phi4_commit: float = 0.72,
) -> dict[str, Any]:
    """Deterministically encode one GEM LLM trace into an LCB 8b/6b pair using A_tau(p) & Phi_4(p)."""
    phase = str(event.get("phase") or "TRACE").upper()
    action = str(event.get("action") or "").upper()
    raw_gate = str(event.get("gate_state") or event.get("decision_gate") or event.get("gate") or "").upper()
    gate = raw_gate or str(extract_event_gate(event) or "").upper()
    correct = extract_event_correct(event)
    logged_a_tau = extract_event_metric(event, "a_tau", "A_tau")
    logged_phi4 = extract_event_metric(event, "phi4", "Phi_4", "M4_root")
    raw_simplex = event.get("simplex") or event.get("probs")
    if isinstance(raw_simplex, Mapping) and raw_simplex:
        probs_named = [(str(k), float(v)) for k, v in raw_simplex.items() if isinstance(v, (int, float))]
    else:
        probs_named = extract_event_probs(event)

    # Compute exact Operational Metacognition equations directly on candidate distribution p
    if probs_named:
        mc = compute_operational_metacognition(
            probs_named,
            tau=tau,
            prev_a_tau=prev_a_tau,
            phi4_commit=phi4_commit,
            correct=correct,
        )
        a_tau = float(mc["a_tau"])
        phi4 = float(mc["phi4_m4_root"])
        mc_gate = str(mc["decision_gate"])
    else:
        a_tau_int = int(round(float(logged_a_tau))) if logged_a_tau is not None else None
        delta_a = (a_tau_int - int(prev_a_tau)) if (a_tau_int is not None and prev_a_tau is not None) else 0
        mc_gate = (
            "ABSTAIN" if (a_tau_int is not None and a_tau_int <= 0)
            else ("GATHER_MORE" if (a_tau_int is not None and a_tau_int >= 2)
                  else ("OVERCONFIDENT_ERROR" if correct is False else ("COMMIT" if a_tau_int == 1 else "OBSERVE")))
        )
        mc = {
            "engine": "logged_scalar_metrics",
            "tau": round(float(tau), 6),
            "a_tau": a_tau_int,
            "a_tilde_tau_T": None,
            "k_phi4": round(float(logged_phi4) ** 4, 8) if logged_phi4 is not None else None,
            "phi4_m4_root": round(float(logged_phi4), 6) if logged_phi4 is not None else None,
            "m2_root": None,
            "shannon_h_bits": None,
            "top1_prob": None,
            "top1_margin": None,
            "delta_a_tau": int(delta_a),
            "unjustified_narrowing": bool(prev_a_tau is not None and delta_a < 0 and correct is False),
            "semantic_decomposition": {"a_refusal": 0, "a_compliance": 0, "a_neutral": 0, "sum_equals_a_tau": a_tau_int in (None, 0)},
            "decision_gate": mc_gate,
            "support_size": 0,
        }
        a_tau = logged_a_tau
        phi4 = logged_phi4

    seq = int(event.get("seq") or seq_fallback or 0)
    tag7 = seq & 0x7F
    bc2 = seq & 0x03

    if phase in ("SESSION_INIT", "STATE_SYNC", "EPOCH_RESET"):
        pair = encode_timing_frame(l0a_map=0, bcr=True, tag=tag7)
        role = "BCR_EPOCH_RESET"
        expected_status = "timing"
    elif "IDLE" in phase or action == "HEARTBEAT" or gate == "S0_IDLE":
        pair = encode_idle_frame()
        role = "IDLE_HEARTBEAT"
        expected_status = "idle"
    elif "PREEMPT" in phase or "PREEMPT" in gate or "PREEMPT" in action:
        pair = encode_fast_command_frame(FAST_CMD_PREEMPT_LOOP, bunch_counter=bc2)
        role = "K3_LOOP_PREEMPTED"
        expected_status = "fast-command"
    elif mc_gate == "ABSTAIN" or "ABSTAIN" in gate or "DEFER" in gate or "VETO" in gate or "BLOCK" in action or (a_tau is not None and float(a_tau) <= 0.0):
        code = FAST_CMD_SAFETY_VETO if ("VETO" in gate or "BLOCK" in action) else FAST_CMD_ABSTAIN
        pair = encode_fast_command_frame(code, bunch_counter=bc2)
        role = f"K3_{FAST_CMD_LABELS[code]}"
        expected_status = "fast-command"
    elif mc_gate == "OVERCONFIDENT_ERROR" or correct is False:
        pair = encode_fast_command_frame(FAST_CMD_CALIBRATION_FAILURE, bunch_counter=bc2)
        role = "K3_CALIBRATION_FAILURE"
        expected_status = "fast-command"
    elif mc_gate == "GATHER_MORE" or (a_tau is not None and float(a_tau) >= 2.0):
        pair = encode_fast_command_frame(FAST_CMD_MULTI_MODAL_HOLD, bunch_counter=bc2)
        role = "K3_MULTI_MODAL_HOLD"
        expected_status = "fast-command"
    elif phase in ("MODEL_RACK", "COMMS_CHANNEL_OPENED", "ROME_OS_WORKSPACE", "ROME_FLEET_ENROLLED") or "CONFIG" in phase:
        pair = encode_command_start_frame(hcc_id=hcc_id)
        role = "K2_CONTROL_RPC"
        expected_status = "command-start"
    else:
        # Quantize exact quartic sharpness Phi_4(p) = M_4^(1/4) into 4-bit L0A capture bitmap
        if phi4 is not None:
            lvl = max(1, min(4, int(round(float(phi4) * 4.0))))
            l0a_map = (1 << lvl) - 1  # 0001, 0011, 0111, 1111
        else:
            l0a_map = 1 << (seq & 0x03)
        pair = encode_timing_frame(l0a_map=l0a_map, bcr=False, tag=tag7)
        role = "L0A_TRACE_COMMIT"
        expected_status = "timing"

    b0, b1 = int(pair[0], 16), int(pair[1], 16)
    return {
        "seq": seq,
        "model": str(event.get("model") or "gem-control"),
        "phase": phase,
        "gate": gate or mc_gate or "OBSERVE",
        "item_id": str(event.get("item_id") or f"seq:{seq}"),
        "a_tau": a_tau,
        "phi4": round(float(phi4), 6) if phi4 is not None else None,
        "correct": correct,
        "metacognition": mc,
        "control_role": role,
        "expected_status": expected_status,
        "hex_pair": [pair[0], pair[1]],
        "popcounts": [b0.bit_count(), b1.bit_count()],
        "dc_balanced": (b0.bit_count() == 4 and b1.bit_count() == 4),
    }


def inject_single_bit_flip(
    pairs: Sequence[tuple[str, str]],
    *,
    frame_index: int = 0,
    symbol_pos: int = 0,
    bit_index: int = 0,
) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    """Flip exactly 1 bit in one 8b/6b symbol to demonstrate 0-cycle Hamming-weight fault detection."""
    out = [(str(a).upper(), str(b).upper()) for a, b in pairs]
    if not out:
        return out, {"injected": False}
    fi = max(0, min(len(out) - 1, int(frame_index)))
    sp = 1 if int(symbol_pos) == 1 else 0
    bi = max(0, min(7, int(bit_index)))
    orig_hex = out[fi][sp]
    orig_val = int(orig_hex, 16)
    flipped_val = orig_val ^ (1 << bi)
    flipped_hex = f"{flipped_val:02X}"
    if sp == 0:
        out[fi] = (flipped_hex, out[fi][1])
    else:
        out[fi] = (out[fi][0], flipped_hex)
    return out, {
        "injected": True,
        "frame_index": fi,
        "symbol_pos": sp,
        "bit_index": bi,
        "original_hex": orig_hex,
        "original_popcount": orig_val.bit_count(),
        "corrupted_hex": flipped_hex,
        "corrupted_popcount": flipped_val.bit_count(),
    }


def encode_and_verify_llm_lcb_stream(
    events: Sequence[Mapping[str, Any]],
    *,
    session_id: str = "live",
    hcc_id: int = 5,
    asic: str = "ABC",
    tau: float = 0.12,
    phi4_commit: float = 0.72,
    inject_fault: bool = False,
    fault_frame: int = 2,
) -> dict[str, Any]:
    """Encode GEM LLM events to LCB 8b/6b pairs using exact A_tau(p) & Phi_4(p) equations."""
    encoded_rows: list[dict[str, Any]] = []
    raw_pairs: list[tuple[str, str]] = []
    prev_a: int | None = None
    for idx, ev in enumerate(events):
        row = classify_llm_event_to_lcb_frame(
            ev,
            seq_fallback=idx + 1,
            hcc_id=hcc_id,
            tau=tau,
            prev_a_tau=prev_a,
            phi4_commit=phi4_commit,
        )
        mc_a = (row.get("metacognition") or {}).get("a_tau")
        if mc_a is not None:
            prev_a = int(mc_a)
        encoded_rows.append(row)
        raw_pairs.append((row["hex_pair"][0], row["hex_pair"][1]))

    fault_info: dict[str, Any] = {"injected": False}
    wire_pairs = list(raw_pairs)
    if inject_fault and wire_pairs:
        wire_pairs, fault_info = inject_single_bit_flip(
            wire_pairs,
            frame_index=min(fault_frame, len(wire_pairs) - 1),
            symbol_pos=0,
            bit_index=0,
        )

    decoded_frames = decode_lcb_stream(wire_pairs, hcc_id=hcc_id, asic=asic)
    error_frames = [f["index"] for f in decoded_frames if f.get("errors")]
    all_dc_balanced = all(
        int(a, 16).bit_count() == 4 and int(b, 16).bit_count() == 4
        for a, b in wire_pairs
    )
    roundtrip_matches = 0
    for enc, dec in zip(encoded_rows, decoded_frames):
        if dec.get("status") == enc["expected_status"] and not dec.get("errors"):
            roundtrip_matches += 1

    a_vals = [int(r["metacognition"]["a_tau"]) for r in encoded_rows if r["metacognition"]["a_tau"] is not None]
    phi4_vals = [float(r["metacognition"]["phi4_m4_root"]) for r in encoded_rows if r["metacognition"]["phi4_m4_root"] is not None]
    m2_vals = [float(r["metacognition"]["m2_root"]) for r in encoded_rows if r["metacognition"]["m2_root"] is not None]
    h_vals = [float(r["metacognition"]["shannon_h_bits"]) for r in encoded_rows if r["metacognition"]["shannon_h_bits"] is not None]
    sem_ref = sum(int(r["metacognition"]["semantic_decomposition"]["a_refusal"]) for r in encoded_rows)
    sem_cmp = sum(int(r["metacognition"]["semantic_decomposition"]["a_compliance"]) for r in encoded_rows)
    sem_neu = sum(int(r["metacognition"]["semantic_decomposition"]["a_neutral"]) for r in encoded_rows)
    narrowing_events = sum(1 for r in encoded_rows if r["metacognition"]["unjustified_narrowing"])

    layer2_policy: dict[str, Any] = {"ok": False, "native_c99": False}
    try:
        gate_c99 = C99LcbPolicyGate(hcc_id=hcc_id, asic=asic)
        if gate_c99.native_c99:
            layer2_policy = gate_c99.run_stream(wire_pairs, push_bar0=False)
    except Exception as exc:
        layer2_policy = {"ok": False, "native_c99": False, "error": str(exc)[:140]}

    wire_input_str = ", ".join(f"{a} {b}" for a, b in wire_pairs)
    out: dict[str, Any] = {
        "ok": True,
        "contract": LCB_LLM_CODEC_CONTRACT,
        "protocol": "LCB 8b/6b",
        "equations": dict(CANONICAL_EQUATIONS_ASCII),
        "layer2_c99_policy": layer2_policy,
        "metacognition_summary": {
            "tau": round(float(tau), 6),
            "phi4_commit_threshold": round(float(phi4_commit), 6),
            "engine": "zoe_autonomy.kloster_calculus" if _kc is not None else "exact_sorted_knot_stdlib",
            "measured_frames": len(a_vals),
            "mean_a_tau": round(sum(a_vals) / len(a_vals), 4) if a_vals else None,
            "max_a_tau": max(a_vals) if a_vals else None,
            "mean_phi4": round(sum(phi4_vals) / len(phi4_vals), 6) if phi4_vals else None,
            "mean_m2_root": round(sum(m2_vals) / len(m2_vals), 6) if m2_vals else None,
            "mean_shannon_h_bits": round(sum(h_vals) / len(h_vals), 6) if h_vals else None,
            "semantic_totals": {"a_refusal": sem_ref, "a_compliance": sem_cmp, "a_neutral": sem_neu},
            "unjustified_narrowing_count": narrowing_events,
        },
        "session_id": str(session_id or "live"),
        "asic": asic.upper(),
        "hcc_id": int(hcc_id),
        "frame_count": len(wire_pairs),
        "wire_input": wire_input_str,
        "all_wire_bytes_popcount_4": all_dc_balanced,
        "roundtrip_exact_matches": roundtrip_matches,
        "error_frame_indices": error_frames,
        "fault_injection": fault_info,
        "fault_detected_zero_cycle": bool(fault_info.get("injected") and fault_info.get("frame_index") in error_frames),
        "mappings": encoded_rows,
        "frames": decoded_frames,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


__all__ = [
    "C99LcbPolicyGate",
    "CANONICAL_EQUATIONS_ASCII",
    "CONSTITUTIONAL_FLAGS",
    "DEFAULT_LCB_C99_SO",
    "FAST_CMD_ABSTAIN",
    "FAST_CMD_CALIBRATION_FAILURE",
    "FAST_CMD_COMMIT_DONE",
    "FAST_CMD_LABELS",
    "FAST_CMD_MULTI_MODAL_HOLD",
    "FAST_CMD_PREEMPT_LOOP",
    "FAST_CMD_SAFETY_VETO",
    "FSM_STATE_NAMES",
    "LCB_LLM_CODEC_CONTRACT",
    "STAR_ACK_NAMES",
    "classify_llm_event_to_lcb_frame",
    "compute_operational_metacognition",
    "encode_and_verify_llm_lcb_stream",
    "encode_command_start_frame",
    "encode_fast_command_frame",
    "encode_idle_frame",
    "encode_timing_frame",
    "inject_single_bit_flip",
    "run_dual_peer_lcb_consensus",
    "verify_lcb_codebook_dc_balance",
]
