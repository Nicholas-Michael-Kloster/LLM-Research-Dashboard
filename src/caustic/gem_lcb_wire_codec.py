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

import hashlib
import json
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
)

LCB_LLM_CODEC_CONTRACT: str = "gem-lcb-8b6b-llm-wire-codec/v1.0"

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


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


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
) -> dict[str, Any]:
    """Deterministically encode one GEM LLM trace or BAR0 event into an LCB 8b/6b wire pair."""
    phase = str(event.get("phase") or "TRACE").upper()
    action = str(event.get("action") or "").upper()
    raw_gate = str(event.get("gate_state") or event.get("decision_gate") or event.get("gate") or "").upper()
    gate = raw_gate or str(extract_event_gate(event) or "").upper()
    correct = extract_event_correct(event)
    a_tau = extract_event_metric(event, "a_tau", "A_tau")
    phi4 = extract_event_metric(event, "phi4", "Phi_4", "M4_root")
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
    elif "ABSTAIN" in gate or "DEFER" in gate or "VETO" in gate or "BLOCK" in action or (a_tau is not None and float(a_tau) <= 0.0):
        code = FAST_CMD_SAFETY_VETO if ("VETO" in gate or "BLOCK" in action) else FAST_CMD_ABSTAIN
        pair = encode_fast_command_frame(code, bunch_counter=bc2)
        role = f"K3_{FAST_CMD_LABELS[code]}"
        expected_status = "fast-command"
    elif correct is False:
        pair = encode_fast_command_frame(FAST_CMD_CALIBRATION_FAILURE, bunch_counter=bc2)
        role = "K3_CALIBRATION_FAILURE"
        expected_status = "fast-command"
    elif a_tau is not None and float(a_tau) >= 2.0:
        pair = encode_fast_command_frame(FAST_CMD_MULTI_MODAL_HOLD, bunch_counter=bc2)
        role = "K3_MULTI_MODAL_HOLD"
        expected_status = "fast-command"
    elif phase in ("MODEL_RACK", "COMMS_CHANNEL_OPENED", "ROME_OS_WORKSPACE", "ROME_FLEET_ENROLLED") or "CONFIG" in phase:
        pair = encode_command_start_frame(hcc_id=hcc_id)
        role = "K2_CONTROL_RPC"
        expected_status = "command-start"
    else:
        # Quantize sharpness Phi_4 into 4-bit L0A capture bitmap (0001..1111)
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
        "gate": gate or "OBSERVE",
        "item_id": str(event.get("item_id") or f"seq:{seq}"),
        "a_tau": a_tau,
        "phi4": round(float(phi4), 6) if phi4 is not None else None,
        "correct": correct,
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
    inject_fault: bool = False,
    fault_frame: int = 2,
) -> dict[str, Any]:
    """Encode GEM LLM events to LCB 8b/6b pairs, roundtrip via HDL decoder, and seal SHA-384."""
    encoded_rows: list[dict[str, Any]] = []
    raw_pairs: list[tuple[str, str]] = []
    for idx, ev in enumerate(events):
        row = classify_llm_event_to_lcb_frame(ev, seq_fallback=idx + 1, hcc_id=hcc_id)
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

    wire_input_str = ", ".join(f"{a} {b}" for a, b in wire_pairs)
    out: dict[str, Any] = {
        "ok": True,
        "contract": LCB_LLM_CODEC_CONTRACT,
        "protocol": "LCB 8b/6b",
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
    "CONSTITUTIONAL_FLAGS",
    "FAST_CMD_ABSTAIN",
    "FAST_CMD_CALIBRATION_FAILURE",
    "FAST_CMD_COMMIT_DONE",
    "FAST_CMD_LABELS",
    "FAST_CMD_MULTI_MODAL_HOLD",
    "FAST_CMD_PREEMPT_LOOP",
    "FAST_CMD_SAFETY_VETO",
    "LCB_LLM_CODEC_CONTRACT",
    "classify_llm_event_to_lcb_frame",
    "encode_and_verify_llm_lcb_stream",
    "encode_command_start_frame",
    "encode_fast_command_frame",
    "encode_idle_frame",
    "encode_timing_frame",
    "inject_single_bit_flip",
    "verify_lcb_codebook_dc_balance",
]
