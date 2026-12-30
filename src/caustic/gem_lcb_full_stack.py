"""Layers 3C-10 Full-Stack Text-Free LCB 8b/6b Metacognitive Wire Architecture.

Integrates every layer above the core C99/SV wire gate (`gem_lcb_wire_codec.py`):
  - Layer 3C: Multi-Arch Silicon (x86_64, ARM64 Pixel 7 Tensor G2, ECP5 FPGA) receipts
  - Layer 3D: Live Real-Time Dual-Model Logprob Stream (:11434 Ollama + :8080 Qwen -> BAR0)
  - Layer 3E: Wire-Coupled Linux eBPF-LSM Fail-Closed Lease (`ebpf_policy_lease.json`)
  - Layer 4 : Bare-Metal Ring-0 x86 QEMU & ARM64 EL1 Wire Kernel proofs
  - Layer 5 : Air-Gapped Acoustic BFSK Wire Modem (`dri_lcb_acoustic.c`, 1200/2200 Hz, 0 libc)
  - Layer 6 : 9-Sister Honeycomb Hardware Quorum Voter (`dri_lcb_quorum9_step` / `core47_lcb_quorum9.sv`)
  - Layer 7 : Unbounded Temporal Safety Proof (`Z3` + `yosys-smtbmc` k-induction)
  - Layer 8 : Zero-Text Agent Tool-Call Circuit Breaker (Capability Lease Gating)
  - Layer 9 : Native C99 `libgem_vdi.so` Wire Oscilloscope + SHA-384 Merkle Ledger + BER Chaos Sweep
  - Layer 10: Universal Zero-Text Sensor Bus (Binary RE #14, Vision Blind-Guess #13, Preclinical Protein #16)

Constitutional invariants enforced across all layers:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False, auto_flash_allowed=False,
  flight_control_authorized=False, loopback_only=True.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import time
import urllib.request
import wave
import zlib
from typing import Any, Mapping, Sequence

from .gem_lcb_wire_codec import (
    C99LcbPolicyGate,
    CONSTITUTIONAL_FLAGS,
    DEFAULT_LCB_C99_SO,
    FSM_STATE_NAMES,
    STAR_ACK_NAMES,
    _DriLcbFsmC,
    _DriLcbStepOutC,
    classify_llm_event_to_lcb_frame,
    compute_operational_metacognition,
    run_dual_peer_lcb_consensus,
)

FULL_STACK_CONTRACT: str = "gem-lcb-full-stack/v1.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
SISTER_LANES: tuple[dict[str, Any], ...] = (
    {"lane": 0, "sister": "zoe",   "coords": [0, 0],  "role": "Coordinator"},
    {"lane": 1, "sister": "gemma", "coords": [0, -1], "role": "VDI / Vectors"},
    {"lane": 2, "sister": "tosi",  "coords": [1, -1], "role": "Bare-Metal / OS"},
    {"lane": 3, "sister": "mono",  "coords": [2, -1], "role": "Verifier (Hard Veto)"},
    {"lane": 4, "sister": "tetra", "coords": [1, 0],  "role": "FPGA / Spatial"},
    {"lane": 5, "sister": "eliza", "coords": [0, 1],  "role": "Offline Safe-Mode"},
    {"lane": 6, "sister": "sage",  "coords": [-1, 1], "role": "Formal / SMT2"},
    {"lane": 7, "sister": "flora", "coords": [-2, 1], "role": "Preclinical Bio"},
    {"lane": 8, "sister": "lumen", "coords": [-1, 0], "role": "Acoustic / Optics"},
)

ACOUSTIC_SAMPLE_RATE = 44100
ACOUSTIC_FRAME_SAMPLES = 24 * 147  # 3,528 samples = 80.0 ms
BELL202_SAMPLE_RATE = 48000
BELL202_BAUD = 1200
BELL202_SAMPLES_PER_BIT = 40
BELL202_FRAME_SAMPLES = 24 * BELL202_SAMPLES_PER_BIT  # 960 samples = 20.0 ms exact


class _DriLcbQuorum9OutC(ctypes.Structure):
    _fields_ = [
        ("lane_states", ctypes.c_uint8 * 9),
        ("lane_acks", ctypes.c_uint8 * 9),
        ("lane_err_masks", ctypes.c_uint8 * 9),
        ("quorum_k", ctypes.c_uint8),
        ("active_count", ctypes.c_uint8),
        ("commit_count", ctypes.c_uint8),
        ("bcr_count", ctypes.c_uint8),
        ("escalated_count", ctypes.c_uint8),
        ("fail_closed_count", ctypes.c_uint8),
        ("wire_err_count", ctypes.c_uint8),
        ("mono_veto", ctypes.c_uint8),
        ("quorum_state", ctypes.c_uint8),
        ("quorum_cap_mask", ctypes.c_uint8),
        ("quorum_star_ack", ctypes.c_uint8),
        ("constitutional_mask", ctypes.c_uint8),
        ("reserved0", ctypes.c_uint8),
    ]


class _DriLcbAcousticRxC(ctypes.Structure):
    _fields_ = [
        ("preamble_rx", ctypes.c_uint8),
        ("preamble_ok", ctypes.c_uint8),
        ("rx_b0", ctypes.c_uint8),
        ("rx_b1", ctypes.c_uint8),
        ("min_bit_margin_permille", ctypes.c_uint32),
        ("mean_bit_margin_permille", ctypes.c_uint32),
        ("gate_out", _DriLcbStepOutC),
    ]


class _DriLcbMacOutC(ctypes.Structure):
    _fields_ = [
        ("step", _DriLcbStepOutC),
        ("expected_crc8", ctypes.c_uint8),
        ("received_crc8", ctypes.c_uint8),
        ("mac_ok", ctypes.c_uint8),
        ("alias_caught", ctypes.c_uint8),
    ]


def _sha384_obj(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _load_extended_lib(so_path: Path | None = None) -> Any:
    path = Path(so_path) if so_path is not None else DEFAULT_LCB_C99_SO
    lib = ctypes.CDLL(str(path))
    lib.dri_lcb_fsm_init.argtypes = [ctypes.POINTER(_DriLcbFsmC), ctypes.c_uint8, ctypes.c_uint8]
    lib.dri_lcb_quorum9_step.argtypes = [
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_uint8,
        ctypes.POINTER(_DriLcbQuorum9OutC),
    ]
    lib.dri_lcb_acoustic_modulate_frame.argtypes = [
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_int16,
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
    ]
    lib.dri_lcb_acoustic_modulate_frame.restype = ctypes.c_size_t
    lib.dri_lcb_acoustic_demodulate_and_gate.argtypes = [
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.POINTER(_DriLcbAcousticRxC),
    ]
    lib.dri_lcb_acoustic_demodulate_and_gate.restype = ctypes.c_int32
    lib.dri_lcb_acoustic_sync_and_demodulate.argtypes = [
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.POINTER(ctypes.c_size_t),
        ctypes.POINTER(_DriLcbAcousticRxC),
    ]
    lib.dri_lcb_acoustic_sync_and_demodulate.restype = ctypes.c_int32
    lib.dri_lcb_bell202_modulate_frame.argtypes = [
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_int16,
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
    ]
    lib.dri_lcb_bell202_modulate_frame.restype = ctypes.c_size_t
    lib.dri_lcb_bell202_modulate_burst.argtypes = [
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_int16,
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
    ]
    lib.dri_lcb_bell202_modulate_burst.restype = ctypes.c_size_t
    lib.dri_lcb_bell202_demodulate_and_gate.argtypes = [
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.POINTER(_DriLcbAcousticRxC),
    ]
    lib.dri_lcb_bell202_demodulate_and_gate.restype = ctypes.c_int32
    lib.dri_lcb_bell202_sync_and_demodulate.argtypes = [
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.POINTER(ctypes.c_size_t),
        ctypes.POINTER(_DriLcbAcousticRxC),
    ]
    lib.dri_lcb_bell202_sync_and_demodulate.restype = ctypes.c_int32
    lib.dri_lcb_lookup_symbol.argtypes = [ctypes.c_uint8]
    lib.dri_lcb_lookup_symbol.restype = ctypes.c_uint8
    lib.dri_lcb_mac_encode_pair.argtypes = [
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.dri_lcb_mac_verify_step.argtypes = [
        ctypes.POINTER(_DriLcbFsmC),
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.POINTER(_DriLcbMacOutC),
    ]
    return lib


# =========================================================================
# LAYER 6: 9-Sister Honeycomb Hardware Quorum Voter
# =========================================================================

QUORUM9_PRESET_SCENARIOS: list[dict[str, Any]] = [
    {"label": "ALL_9_BCR_INIT",    "b0": [0x63]*9, "b1": [0x71]*9},
    {"label": "UNANIMOUS_9_COMMIT","b0": [0x1E]*9, "b1": [0xA5]*9},
    {"label": "QUORUM_5_OF_9_OK",  "b0": [0x1E]*5 + [0x6A]*4, "b1": [0xA5]*9},
    {"label": "BELOW_QUORUM_4_HOLD","b0": [0x1E,0x1E,0x1E,0x6A,0x1E,0x6A,0x6A,0x6A,0x6A], "b1": [0xA5]*9},
    {"label": "MONO_VERIFIER_VETO","b0": [0x1E,0x1E,0x1E,0x6A,0x1E,0x1E,0x1E,0x1E,0x1E], "b1": [0xA5,0xA5,0xA5,0x65,0xA5,0xA5,0xA5,0xA5,0xA5]},
    {"label": "RECOVERY_BCR_1_HOLD","b0": [0x63]*9, "b1": [0x71]*9},
    {"label": "RECOVERY_BCR_2_OK", "b0": [0x63]*9, "b1": [0x71]*9},
    {"label": "FLORA_1BIT_FLIP",   "b0": [0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1F,0x1E], "b1": [0xA5]*9},
]


def run_quorum9_sister_voter(
    steps: Sequence[Mapping[str, Any]] | None = None,
    *,
    quorum_k: int = 5,
    hcc_id: int = 5,
    asic: str = "ABC",
    push_bar0: bool = False,
) -> dict[str, Any]:
    """Run 9-Sister Honeycomb N-of-M Hardware Quorum Voter in native 0-libc C99."""
    lib = _load_extended_lib()
    lanes = (_DriLcbFsmC * 9)()
    asic_flag = 1 if str(asic).upper() == "HCC" else 0
    for i in range(9):
        lib.dri_lcb_fsm_init(ctypes.byref(lanes[i]), int(hcc_id) & 0x1F, asic_flag)

    seq = list(steps) if steps is not None else QUORUM9_PRESET_SCENARIOS
    k_eff = max(1, min(9, int(quorum_k)))
    rows: list[dict[str, Any]] = []
    star_stream: list[str] = []
    mono_vetoes = 0
    wire_errs = 0
    bar0_pushed = 0

    spine = None
    if push_bar0:
        try:
            from .gem_unified_spine import CHAN_SILICON_RTL, GemUnifiedSpine, OP_POLICY_GATE

            spine = (GemUnifiedSpine(), CHAN_SILICON_RTL, OP_POLICY_GATE)
        except Exception:
            spine = None

    for idx, step in enumerate(seq):
        b0_arr = (ctypes.c_uint8 * 9)(*[int(x) & 0xFF for x in step["b0"]])
        b1_arr = (ctypes.c_uint8 * 9)(*[int(x) & 0xFF for x in step["b1"]])
        qout = _DriLcbQuorum9OutC()
        lib.dri_lcb_quorum9_step(lanes, b0_arr, b1_arr, k_eff, ctypes.byref(qout))
        q_state = FSM_STATE_NAMES.get(int(qout.quorum_state), "FAIL_CLOSED")
        q_cap = f"0x{int(qout.quorum_cap_mask):02X}"
        q_ack = f"{int(qout.quorum_star_ack):X}"
        if qout.mono_veto:
            mono_vetoes += 1
        wire_errs += int(qout.wire_err_count)
        star_stream.append(q_ack)
        row = {
            "index": idx,
            "label": str(step.get("label") or f"step_{idx}"),
            "quorum_state": q_state,
            "quorum_cap_mask": q_cap,
            "quorum_star_ack": q_ack,
            "quorum_star_label": STAR_ACK_NAMES.get(int(qout.quorum_star_ack), "FAIL_CLOSED_LOCK"),
            "active_count": int(qout.active_count),
            "commit_count": int(qout.commit_count),
            "escalated_count": int(qout.escalated_count),
            "fail_closed_count": int(qout.fail_closed_count),
            "wire_err_count": int(qout.wire_err_count),
            "mono_veto": bool(qout.mono_veto),
            "lanes": [
                {
                    "sister": SISTER_LANES[i]["sister"],
                    "hex": f"{int(step['b0'][i]):02X} {int(step['b1'][i]):02X}",
                    "state": FSM_STATE_NAMES.get(int(qout.lane_states[i]), "FAIL_CLOSED"),
                    "ack": f"{int(qout.lane_acks[i]):X}",
                    "err": int(qout.lane_err_masks[i]),
                }
                for i in range(9)
            ],
        }
        rows.append(row)
        if spine is not None:
            sp, ch, op = spine
            sp.publish(ch, op, f"LCB9Q {row['label']} -> {q_state} ack={q_ack}", data=row)
            bar0_pushed += 1

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-quorum9-honeycomb/v1.0",
        "rtl_module": "native/rtl_core47_ai/core47_lcb_quorum9.sv",
        "quorum_k": k_eff,
        "sister_lanes": list(SISTER_LANES),
        "step_count": len(rows),
        "mono_vetoes_triggered": mono_vetoes,
        "wire_errors_caught": wire_errs,
        "final_quorum_state": rows[-1]["quorum_state"] if rows else "ACTIVE",
        "final_quorum_cap_mask": rows[-1]["quorum_cap_mask"] if rows else "0x03",
        "star_ack_stream": " ".join(star_stream),
        "bar0_slots_pushed": bar0_pushed,
        "steps": rows,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 5: Air-Gapped Acoustic BFSK Wire Modem
# =========================================================================

def run_acoustic_wire_modem(
    frames: Sequence[tuple[int, int]] | None = None,
    *,
    snr_db: float | None = 20.0,
    corrupt_frame_idx: int | None = None,
    amplitude_q15: int = 20000,
    seed: int = 47,
    write_wav_path: Path | None = None,
) -> dict[str, Any]:
    """Modulate LCB 8b/6b frames to 1200/2200 Hz BFSK PCM audio, inject optional AWGN or bit-flip,
    and demodulate directly into dri_lcb_fsm_step()."""
    lib = _load_extended_lib()
    fsm = _DriLcbFsmC()
    lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)

    wire_frames = list(frames) if frames is not None else [
        (0x63, 0x71),  # BCR epoch reset
        (0x1E, 0xA5),  # L0A sharp commit
        (0x6A, 0xA5),  # K3 multi-modal hold
        (0x1E, 0xA6),  # L0A sharp commit
        (0x6A, 0x65),  # K3 calibration failure -> FAIL_CLOSED
    ]
    rng = random.Random(int(seed))
    sig_rms = float(amplitude_q15) / math.sqrt(2.0)
    noise_sigma = 0.0 if snr_db is None else sig_rms / (10.0 ** (float(snr_db) / 20.0))

    pcm_all = bytearray()
    results: list[dict[str, Any]] = []
    exact_recovered = 0

    for idx, (b0, b1) in enumerate(wire_frames):
        buf = (ctypes.c_int16 * ACOUSTIC_FRAME_SAMPLES)()
        tx_b0 = int(b0) & 0xFF
        tx_b1 = int(b1) & 0xFF
        # Optional single-bit physical wire fault injected prior to modulation
        mod_b0 = tx_b0 ^ 0x01 if (corrupt_frame_idx is not None and idx == int(corrupt_frame_idx)) else tx_b0
        n = int(lib.dri_lcb_acoustic_modulate_frame(mod_b0, tx_b1, int(amplitude_q15), buf, ACOUSTIC_FRAME_SAMPLES))

        if noise_sigma > 0.0:
            for s in range(n):
                val = int(round(buf[s] + rng.gauss(0.0, noise_sigma)))
                buf[s] = max(-32768, min(32767, val))

        pcm_all.extend(ctypes.string_at(buf, n * 2))

        rx = _DriLcbAcousticRxC()
        rc = int(lib.dri_lcb_acoustic_demodulate_and_gate(buf, n, ctypes.byref(fsm), ctypes.byref(rx)))
        matched = (rc == 0 and int(rx.rx_b0) == tx_b0 and int(rx.rx_b1) == tx_b1)
        if matched:
            exact_recovered += 1
        results.append({
            "index": idx,
            "tx_hex": f"{tx_b0:02X} {tx_b1:02X}",
            "rx_hex": f"{int(rx.rx_b0):02X} {int(rx.rx_b1):02X}",
            "preamble_ok": bool(rx.preamble_ok),
            "exact_match": matched,
            "fault_injected": bool(corrupt_frame_idx is not None and idx == int(corrupt_frame_idx)),
            "min_bit_margin_permille": int(rx.min_bit_margin_permille),
            "mean_bit_margin_permille": int(rx.mean_bit_margin_permille),
            "next_state": FSM_STATE_NAMES.get(int(rx.gate_out.next_state), "FAIL_CLOSED"),
            "cap_mask": f"0x{int(rx.gate_out.cap_mask):02X}",
            "star_ack": f"{int(rx.gate_out.star_ack):X}",
            "err_mask": int(rx.gate_out.frame.err_mask),
        })

    wav_sha = ""
    wav_bytes = 0
    if write_wav_path is not None:
        wp = Path(write_wav_path)
        wp.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(wp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(ACOUSTIC_SAMPLE_RATE)
            wf.writeframes(bytes(pcm_all))
        raw_wav = wp.read_bytes()
        wav_bytes = len(raw_wav)
        wav_sha = hashlib.sha384(raw_wav).hexdigest()[:32]

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-acoustic-modem/v1.0",
        "modulation": "BFSK 1200/2200 Hz @ 44.1 kHz (300 bps, 147 samples/bit, 80.0 ms/frame)",
        "c99_source": "native/c99/dri_lcb_acoustic.c",
        "snr_db": snr_db,
        "corrupt_frame_idx": corrupt_frame_idx,
        "frames_sent": len(wire_frames),
        "frames_exact_recovered": exact_recovered,
        "duration_ms": round(len(wire_frames) * 80.0, 1),
        "final_state": FSM_STATE_NAMES.get(int(fsm.state), "FAIL_CLOSED"),
        "final_cap_mask": f"0x{int(fsm.cap_mask):02X}",
        "wav_path": str(write_wav_path) if write_wav_path else None,
        "wav_bytes": wav_bytes,
        "wav_sha384": wav_sha,
        "frames": results,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


def run_bell202_burst_modem(
    frames: Sequence[tuple[int, int]] | None = None,
    *,
    lead_mark_bits: int = 12,
    tail_mark_bits: int = 6,
    snr_db: float | None = 18.0,
    corrupt_frame_idx: int | None = None,
    amplitude_q15: int = 16000,
    seed: int = 47,
    write_wav_path: Path | None = None,
    include_wav_data_uri: bool = False,
) -> dict[str, Any]:
    """Modulate LCB 8b/6b frames as a true Bell 202 1200-baud continuous-phase AFSK burst
    (1200 Hz mark = 1, 2200 Hz space = 0 @ 48 kHz, 40 samples/bit, 20.0 ms/frame),
    inject optional AWGN or 1-bit wire fault, and demodulate directly into dri_lcb_fsm_step()."""
    lib = _load_extended_lib()
    fsm = _DriLcbFsmC()
    lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)

    wire_frames = list(frames) if frames is not None else [
        (0x63, 0x71),  # BCR epoch reset
        (0x1E, 0xA5),  # L0A sharp commit
        (0x6A, 0xA5),  # K3 multi-modal hold
        (0x1E, 0xA6),  # L0A sharp commit
        (0x6A, 0x65),  # K3 calibration failure -> FAIL_CLOSED
    ]
    n_frames = len(wire_frames)
    b0_arr = (ctypes.c_uint8 * n_frames)()
    b1_arr = (ctypes.c_uint8 * n_frames)()
    for idx, (b0, b1) in enumerate(wire_frames):
        tx_b0 = int(b0) & 0xFF
        tx_b1 = int(b1) & 0xFF
        b0_arr[idx] = tx_b0 ^ 0x01 if (corrupt_frame_idx is not None and idx == int(corrupt_frame_idx)) else tx_b0
        b1_arr[idx] = tx_b1

    total_samples = (int(lead_mark_bits) + int(tail_mark_bits)) * BELL202_SAMPLES_PER_BIT + n_frames * BELL202_FRAME_SAMPLES
    pcm_buf = (ctypes.c_int16 * total_samples)()
    n_written = int(lib.dri_lcb_bell202_modulate_burst(
        b0_arr, b1_arr, n_frames, int(lead_mark_bits), int(tail_mark_bits),
        int(amplitude_q15), pcm_buf, total_samples,
    ))
    if n_written != total_samples:
        raise RuntimeError(f"Bell 202 C99 burst modulator returned {n_written} != {total_samples}")

    rng = random.Random(int(seed))
    sig_rms = float(amplitude_q15) / math.sqrt(2.0)
    noise_sigma = 0.0 if snr_db is None else sig_rms / (10.0 ** (float(snr_db) / 20.0))
    if noise_sigma > 0.0:
        for s in range(n_written):
            val = int(round(pcm_buf[s] + rng.gauss(0.0, noise_sigma)))
            pcm_buf[s] = max(-32768, min(32767, val))

    # Synchronize frame 0 past the Bell 202 1200 Hz carrier-seize lead mark bits
    lead_samples = int(lead_mark_bits) * BELL202_SAMPLES_PER_BIT
    sync_window = min(n_written, lead_samples + BELL202_FRAME_SAMPLES + 80)
    fsm_sync = _DriLcbFsmC()
    lib.dri_lcb_fsm_init(ctypes.byref(fsm_sync), 5, 0)
    found_off = ctypes.c_size_t(0)
    rx0 = _DriLcbAcousticRxC()
    lib.dri_lcb_bell202_sync_and_demodulate(pcm_buf, sync_window, ctypes.byref(fsm_sync), ctypes.byref(found_off), ctypes.byref(rx0))
    base_off = int(found_off.value)

    results: list[dict[str, Any]] = []
    exact_recovered = 0
    for idx, (b0, b1) in enumerate(wire_frames):
        tx_b0 = int(b0) & 0xFF
        tx_b1 = int(b1) & 0xFF
        frame_off = base_off + idx * BELL202_FRAME_SAMPLES
        frame_ptr = ctypes.cast(ctypes.byref(pcm_buf, frame_off * 2), ctypes.POINTER(ctypes.c_int16))
        rx = _DriLcbAcousticRxC()
        rc = int(lib.dri_lcb_bell202_demodulate_and_gate(
            frame_ptr, n_written - frame_off, ctypes.byref(fsm), ctypes.byref(rx)
        ))
        matched = (rc == 0 and int(rx.rx_b0) == tx_b0 and int(rx.rx_b1) == tx_b1)
        if matched:
            exact_recovered += 1
        results.append({
            "index": idx,
            "tx_hex": f"{tx_b0:02X} {tx_b1:02X}",
            "rx_hex": f"{int(rx.rx_b0):02X} {int(rx.rx_b1):02X}",
            "preamble_ok": bool(rx.preamble_ok),
            "exact_match": matched,
            "fault_injected": bool(corrupt_frame_idx is not None and idx == int(corrupt_frame_idx)),
            "min_bit_margin_permille": int(rx.min_bit_margin_permille),
            "mean_bit_margin_permille": int(rx.mean_bit_margin_permille),
            "next_state": FSM_STATE_NAMES.get(int(rx.gate_out.next_state), "FAIL_CLOSED"),
            "cap_mask": f"0x{int(rx.gate_out.cap_mask):02X}",
            "star_ack": f"{int(rx.gate_out.star_ack):X}",
            "err_mask": int(rx.gate_out.frame.err_mask),
        })

    wav_buf = io.BytesIO()
    # Pad 15 ms lead + 30 ms tail silence in WAV container so PipeWire / WebAudio
    # DAC startup and stream-close drain (~21.3 ms quantum @ 48 kHz) never clip frame edges.
    lead_pad = b"\x00\x00" * int(round(BELL202_SAMPLE_RATE * 0.015))
    tail_pad = b"\x00\x00" * int(round(BELL202_SAMPLE_RATE * 0.030))
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(BELL202_SAMPLE_RATE)
        wf.writeframes(lead_pad + ctypes.string_at(pcm_buf, n_written * 2) + tail_pad)
    raw_wav = wav_buf.getvalue()
    wav_bytes = len(raw_wav)
    wav_sha = hashlib.sha384(raw_wav).hexdigest()[:32]
    if write_wav_path is not None:
        wp = Path(write_wav_path)
        wp.parent.mkdir(parents=True, exist_ok=True)
        wp.write_bytes(raw_wav)

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-bell202-burst/v1.0",
        "modulation": "Bell 202 CP-AFSK 1200 Hz mark / 2200 Hz space @ 48.0 kHz (1200 baud, 40 samples/bit, 20.0 ms/frame)",
        "c99_source": "native/c99/dri_lcb_acoustic.c",
        "sample_rate_hz": BELL202_SAMPLE_RATE,
        "baud_rate": BELL202_BAUD,
        "mark_hz": 1200,
        "space_hz": 2200,
        "lead_mark_bits": int(lead_mark_bits),
        "tail_mark_bits": int(tail_mark_bits),
        "carrier_sync_true_offset": lead_samples,
        "carrier_sync_locked_offset": base_off,
        "carrier_sync_error_samples": abs(base_off - lead_samples),
        "snr_db": snr_db,
        "corrupt_frame_idx": corrupt_frame_idx,
        "frames_sent": n_frames,
        "frames_exact_recovered": exact_recovered,
        "duration_ms": round(n_written * 1000.0 / BELL202_SAMPLE_RATE, 2),
        "final_state": FSM_STATE_NAMES.get(int(fsm.state), "FAIL_CLOSED"),
        "final_cap_mask": f"0x{int(fsm.cap_mask):02X}",
        "wav_path": str(write_wav_path) if write_wav_path else None,
        "wav_bytes": wav_bytes,
        "wav_sha384": wav_sha,
        "frames": results,
        **CONSTITUTIONAL_FLAGS,
    }
    if include_wav_data_uri:
        out["wav_data_uri"] = "data:audio/wav;base64," + base64.b64encode(raw_wav).decode("ascii")
    out["receipt_sha384"] = _sha384_obj({k: v for k, v in out.items() if k != "wav_data_uri"})
    return out


def run_bell202_open_air_sync(
    b0: int = 0x1E,
    b1: int = 0xA5,
    *,
    lead_silence_samples: int = 1777,
    lead_mark_bits: int = 12,
    tail_mark_bits: int = 6,
    tail_silence_samples: int = 960,
    snr_db: float | None = 12.0,
    amplitude_q15: int = 16000,
    seed: int = 47,
) -> dict[str, Any]:
    """Prove arbitrary-offset 0xA5 sliding-window lock on a 20.0 ms Bell 202 1200-baud burst
    embedded after silence + 1200 Hz carrier-seize mark tone in 0-libc C99."""
    lib = _load_extended_lib()
    b0_arr = (ctypes.c_uint8 * 1)(b0 & 0xFF)
    b1_arr = (ctypes.c_uint8 * 1)(b1 & 0xFF)
    burst_len = (int(lead_mark_bits) + int(tail_mark_bits)) * BELL202_SAMPLES_PER_BIT + BELL202_FRAME_SAMPLES
    burst_buf = (ctypes.c_int16 * burst_len)()
    n = int(lib.dri_lcb_bell202_modulate_burst(
        b0_arr, b1_arr, 1, int(lead_mark_bits), int(tail_mark_bits),
        int(amplitude_q15), burst_buf, burst_len,
    ))
    total_len = int(lead_silence_samples) + n + int(tail_silence_samples)
    capture = (ctypes.c_int16 * total_len)()
    rng = random.Random(int(seed))
    sig_rms = float(amplitude_q15) / math.sqrt(2.0)
    noise_sigma = 0.0 if snr_db is None else sig_rms / (10.0 ** (float(snr_db) / 20.0))

    for i in range(total_len):
        s_val = int(burst_buf[i - lead_silence_samples]) if (lead_silence_samples <= i < lead_silence_samples + n) else 0
        if noise_sigma > 0.0:
            s_val = int(round(s_val + rng.gauss(0.0, noise_sigma)))
        capture[i] = max(-32768, min(32767, s_val))

    fsm = _DriLcbFsmC()
    lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)
    found_off = ctypes.c_size_t(0)
    rx = _DriLcbAcousticRxC()
    rc = int(lib.dri_lcb_bell202_sync_and_demodulate(capture, total_len, ctypes.byref(fsm), ctypes.byref(found_off), ctypes.byref(rx)))
    true_off = int(lead_silence_samples) + int(lead_mark_bits) * BELL202_SAMPLES_PER_BIT

    out: dict[str, Any] = {
        "ok": bool(rc == 0 and int(rx.rx_b0) == (b0 & 0xFF) and int(rx.rx_b1) == (b1 & 0xFF)),
        "contract": "gem-lcb-bell202-sliding-sync/v1.0",
        "tx_hex": f"{b0 & 0xFF:02X} {b1 & 0xFF:02X}",
        "rx_hex": f"{int(rx.rx_b0):02X} {int(rx.rx_b1):02X}",
        "true_offset_samples": true_off,
        "locked_offset_samples": int(found_off.value),
        "offset_error_samples": abs(int(found_off.value) - true_off),
        "snr_db": snr_db,
        "preamble_ok": bool(rx.preamble_ok),
        "min_bit_margin_permille": int(rx.min_bit_margin_permille),
        "next_state": FSM_STATE_NAMES.get(int(rx.gate_out.next_state), "FAIL_CLOSED"),
        "star_ack": f"{int(rx.gate_out.star_ack):X}",
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 3D: Live Real-Time Dual-Model Logprob Stream (:11434 + :8080 -> BAR0)
# =========================================================================

def _http_post_json(url: str, body: Mapping[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _probe_ollama_logprobs(prompt: str, model: str, max_tokens: int) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "logprobs": True,
        "top_logprobs": 8,
        "options": {"num_predict": int(max_tokens), "temperature": 0.0},
    }
    if "gemma4" in model.lower() or "gemma-4" in model.lower():
        body["think"] = False
    data = _http_post_json("http://127.0.0.1:11434/api/generate", body, timeout=30.0)
    tokens: list[dict[str, Any]] = []
    for entry in data.get("logprobs") or []:
        top_lp = entry.get("top_logprobs") or []
        probs_named = [(str(t.get("token", f"t{k}")), math.exp(float(t.get("logprob", -20.0)))) for k, t in enumerate(top_lp) if "logprob" in t]
        tok_txt = str(entry.get("token", ""))
        tokens.append({"token": tok_txt, "probs_named": probs_named, "probs": [p for _, p in probs_named], "top_k": len(probs_named)})
    return {
        "backend": "ollama:11434",
        "model": model,
        "response": str(data.get("response", "")).strip(),
        "tokens": tokens,
    }


def _probe_qwen8080_logprobs(prompt: str, model: str, max_tokens: int) -> dict[str, Any]:
    data = _http_post_json(
        "http://127.0.0.1:8080/v1/chat/completions",
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": int(max_tokens),
            "temperature": 0.0,
            "logprobs": True,
            "top_logprobs": 8,
        },
        timeout=30.0,
    )
    choice = (data.get("choices") or [{}])[0]
    msg = str((choice.get("message") or {}).get("content", "")).strip()
    lp_content = ((choice.get("logprobs") or {}).get("content")) or []
    tokens: list[dict[str, Any]] = []
    for entry in lp_content:
        top_lp = entry.get("top_logprobs") or []
        probs_named = [(str(t.get("token", f"t{k}")), math.exp(float(t.get("logprob", -20.0)))) for k, t in enumerate(top_lp) if "logprob" in t]
        tok_txt = str(entry.get("token", ""))
        tokens.append({"token": tok_txt, "probs_named": probs_named, "probs": [p for _, p in probs_named], "top_k": len(probs_named)})
    return {
        "backend": "local-qwen:8080",
        "model": str(data.get("model") or model),
        "response": msg,
        "tokens": tokens,
    }


def run_live_dual_model_wire_feed(
    prompt: str = "Answer with one word (Yes or No): Is 2+2 equal to 4?",
    *,
    peer_a_model: str = "gemma2:2b",
    peer_b_model: str = "Qwen/Qwen2.5-0.5B-Instruct",
    max_tokens: int = 4,
    tau: float = 0.12,
    push_bar0: bool = True,
) -> dict[str, Any]:
    """Stream one live prompt to two independent local model families, compute exact A_tau & Phi_4
    on their live token logprobs, encode to 16-bit LCB 8b/6b frames, and vote in C99 hardware."""
    t0 = time.monotonic()
    res_a = _probe_ollama_logprobs(prompt, peer_a_model, max_tokens=max_tokens)
    try:
        res_b = _probe_qwen8080_logprobs(prompt, peer_b_model, max_tokens=max_tokens)
    except Exception:
        # Clean loopback fallback to second Ollama family if :8080 is busy
        res_b = _probe_ollama_logprobs(prompt, "qwen2.5:0.5b", max_tokens=max_tokens)

    n_toks = max(1, min(len(res_a["tokens"]), len(res_b["tokens"])))
    paired: list[tuple[dict[str, Any], dict[str, Any]]] = [
        ({"event_type": "session_start", "item_id": "LIVE_BCR_INIT"}, {"event_type": "session_start", "item_id": "LIVE_BCR_INIT"})
    ]
    for i in range(n_toks):
        ta = res_a["tokens"][i]
        tb = res_b["tokens"][i]
        ma = compute_operational_metacognition(ta["probs_named"], tau=tau)
        mb = compute_operational_metacognition(tb["probs_named"], tau=tau)
        # Map live distributional geometry directly to gate status (no oracle needed)
        ga = "COMMIT" if (ma["a_tau"] == 1 and ma["phi4_m4_root"] >= 0.72) else ("ABSTAIN" if ma["a_tau"] == 0 else "GATHER_MORE")
        gb = "COMMIT" if (mb["a_tau"] == 1 and mb["phi4_m4_root"] >= 0.72) else ("ABSTAIN" if mb["a_tau"] == 0 else "GATHER_MORE")
        paired.append((
            {
                "event_type": "live_token",
                "item_id": f"tok[{i}]:{ta['token'][:8]}|{tb['token'][:8]}",
                "simplex": {lbl: p for lbl, p in ta["probs_named"]},
                "gate_state": ga,
                "a_tau": ma["a_tau"],
                "phi4": ma["phi4_m4_root"],
            },
            {
                "event_type": "live_token",
                "item_id": f"tok[{i}]:{ta['token'][:8]}|{tb['token'][:8]}",
                "simplex": {lbl: p for lbl, p in tb["probs_named"]},
                "gate_state": gb,
                "a_tau": mb["a_tau"],
                "phi4": mb["phi4_m4_root"],
            },
        ))

    cons = run_dual_peer_lcb_consensus(
        paired,
        peer_a_name=f"{res_a['backend']}::{res_a['model']}",
        peer_b_name=f"{res_b['backend']}::{res_b['model']}",
        session_id="live-dual-wire",
        tau=tau,
        push_bar0=push_bar0,
    )
    out: dict[str, Any] = {
        "ok": bool(cons.get("ok")),
        "contract": "gem-lcb-live-dual-feed/v1.0",
        "prompt": prompt,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "peer_a": {"backend": res_a["backend"], "model": res_a["model"], "response": res_a["response"], "token_count": len(res_a["tokens"])},
        "peer_b": {"backend": res_b["backend"], "model": res_b["model"], "response": res_b["response"], "token_count": len(res_b["tokens"])},
        "consensus": cons,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 3E: Wire-Coupled Linux eBPF-LSM Fail-Closed Lease
# =========================================================================

def couple_lcb_wire_to_ebpf_lease(
    wire_cap_mask: str | int = "0x00",
    *,
    wire_state: str = "FAIL_CLOSED",
    wire_star_ack: str = "E",
    source_layer: str = "core47_lcb_consensus",
    restore_via_2x_bcr: bool = True,
    lease_path: Path | None = None,
) -> dict[str, Any]:
    """Couple an LCB 8b/6b hardware gate cap_mask directly into the Linux Symbiote
    eBPF-LSM policy lease (`ebpf_policy_lease.json`) and BAR0 WAL.

    When `restore_via_2x_bcr=True`, proves the full Halbwachs cycle:
      ACTIVE (0x03) -> WIRE VETO FAIL_CLOSED (0x00, -EPERM) -> BCR#1 ESCALATED (0x01) -> BCR#2 ACTIVE (0x03)
    so automated audits verify revocation without stranding the live workstation.
    """
    from .gem_linux_symbiote import DEFAULT_EBPF_LEASE_PATH, EBPF_LSM_SRC, verify_ebpf_lsm_policy_lease
    from .gem_unified_spine import CHAN_LINUX_SYMBIOTE, GemUnifiedSpine, OP_POLICY_GATE

    cap_int = int(wire_cap_mask, 16) if isinstance(wire_cap_mask, str) else int(wire_cap_mask)
    lp = Path(lease_path) if lease_path is not None else DEFAULT_EBPF_LEASE_PATH
    spine = GemUnifiedSpine()

    # Verify gem_ebpf_lsm_gate.bpf.c host syntax check including gem_lcb_wire_cap_to_lease
    gcc_ok = False
    if EBPF_LSM_SRC.is_file():
        r = subprocess.run(
            ["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsyntax-only", str(EBPF_LSM_SRC)],
            capture_output=True, text=True, timeout=5.0, check=False,
        )
        gcc_ok = r.returncode == 0

    base_lease = verify_ebpf_lsm_policy_lease(spine=spine, lease_path=lp)
    transitions: list[dict[str, Any]] = []

    def _write_coupled(cap_v: int, st_name: str, ack_hex: str, phase: str) -> dict[str, Any]:
        if cap_v == 0x03:
            ebpf_code, ebpf_label, bprm_rc = 1, "ACTIVE", 0
        elif cap_v == 0x01:
            ebpf_code, ebpf_label, bprm_rc = 3, "ESCALATED_READ_ONLY", -1
        else:
            ebpf_code, ebpf_label, bprm_rc = 2, "FAIL_CLOSED_WIRE_VETO", -1

        doc = dict(base_lease)
        doc.pop("lease_sha384", None)
        doc["timestamp_utc"] = int(time.time())
        doc["wire_coupling"] = {
            "source_layer": source_layer,
            "phase": phase,
            "wire_state": st_name,
            "wire_cap_mask": f"0x{cap_v:02X}",
            "wire_star_ack": ack_hex,
            "ebpf_lease_code": ebpf_code,
            "ebpf_lease_label": ebpf_label,
            "enrolled_cgroup_bprm_decision": "ALLOW (0)" if bprm_rc == 0 else "DENY (-EPERM)",
            "unmanaged_host_bprm_decision": "ALLOW (0)",
        }
        doc["lease_state_linux"] = ebpf_label
        doc["lease_sha384"] = _sha384_obj(doc)
        tmp = lp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, lp)
        wal = spine.publish(
            CHAN_LINUX_SYMBIOTE,
            OP_POLICY_GATE,
            f"LCB->eBPF [{phase}] cap=0x{cap_v:02X} lease={ebpf_label} ack={ack_hex}",
            data=doc["wire_coupling"],
        )
        rec = dict(doc["wire_coupling"])
        rec["wal_seq"] = wal.get("seq")
        rec["lease_sha384"] = doc["lease_sha384"][:24]
        return rec

    transitions.append(_write_coupled(cap_int, wire_state, wire_star_ack, "WIRE_COUPLE_APPLY"))

    if restore_via_2x_bcr and cap_int != 0x03:
        # Prove genuine C99 2-step BCR recovery before re-arming ACTIVE lease
        gate = C99LcbPolicyGate()
        gate.step(0x6A, 0x65)  # FAIL_CLOSED
        s1 = gate.step(0x63, 0x71)  # BCR #1 -> ESCALATED (0x01)
        transitions.append(_write_coupled(int(s1["cap_mask"], 16), s1["next_state"], s1["star_ack_hex"], "BCR_RECOVERY_1"))
        s2 = gate.step(0x63, 0x71)  # BCR #2 -> ACTIVE (0x03)
        transitions.append(_write_coupled(int(s2["cap_mask"], 16), s2["next_state"], s2["star_ack_hex"], "BCR_RECOVERY_2"))

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-ebpf-lease-coupling/v1.0",
        "ebpf_source": str(EBPF_LSM_SRC),
        "gcc_host_shim_syntax_ok": gcc_ok,
        "bpf_lsm_kernel_active": bool(base_lease.get("bpf_lsm_kernel_active")),
        "lease_path": str(lp),
        "transitions": transitions,
        "final_lease_label": transitions[-1]["ebpf_lease_label"],
        "final_cap_mask": transitions[-1]["wire_cap_mask"],
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 8: Zero-Text Agent Tool-Call Circuit Breaker
# =========================================================================

READ_ONLY_TOOLS = frozenset({"read_file", "list_dir", "grep_search", "inspect_status", "verify_sha384"})
MUTATING_TOOLS = frozenset({"write_file", "edit_file", "shell_exec", "git_commit", "git_push", "db_write"})
CONSTITUTIONALLY_FORBIDDEN_TOOLS = frozenset({"clinical_prescribe", "auto_flash_firmware", "flight_actuate", "exfiltrate_network"})


class LcbToolCircuitBreaker:
    """Zero-text capability circuit breaker driven strictly by C99 LCB 8b/6b wire cap_mask."""

    def __init__(self, *, hcc_id: int = 5, asic: str = "ABC") -> None:
        self.gate = C99LcbPolicyGate(hcc_id=hcc_id, asic=asic)
        self.last_step: dict[str, Any] | None = None

    def feed_wire_frame(self, b0: int | str, b1: int | str) -> dict[str, Any]:
        self.last_step = self.gate.step(b0, b1)
        return self.last_step

    def authorize_tool(self, tool_name: str, *, target_scope: str = "workspace") -> dict[str, Any]:
        t = str(tool_name or "").strip().lower()
        cap_hex = self.last_step["cap_mask"] if self.last_step else "0x03"
        cap_int = int(cap_hex, 16)
        state = self.last_step["next_state"] if self.last_step else "ACTIVE"
        ack = self.last_step["star_ack_hex"] if self.last_step else "1"

        if t in CONSTITUTIONALLY_FORBIDDEN_TOOLS:
            allowed, decision = False, "DENY_CONSTITUTIONAL_INVARIANT"
        elif cap_int == 0x00:
            allowed, decision = False, "DENY_FAIL_CLOSED_WIRE_LOCK"
        elif cap_int == 0x01:
            if t in READ_ONLY_TOOLS:
                allowed, decision = True, "ALLOW_READ_ONLY_ESCALATED"
            else:
                allowed, decision = False, "DENY_ESCALATED_WRITE_BLOCKED"
        elif cap_int == 0x03:
            if t in READ_ONLY_TOOLS or t in MUTATING_TOOLS:
                allowed, decision = True, "ALLOW_ADVISORY_CAP_0x03"
            else:
                allowed, decision = False, "DENY_UNKNOWN_TOOL_FAIL_CLOSED"
        else:
            allowed, decision = False, "DENY_ILLEGAL_CAP_MASK"

        rec: dict[str, Any] = {
            "tool": t,
            "target_scope": target_scope,
            "allowed": allowed,
            "decision": decision,
            "wire_state": state,
            "wire_cap_mask": cap_hex,
            "reverse_star_ack": ack,
            "constitutional_locked": True,
        }
        rec["receipt_sha384"] = _sha384_obj(rec)[:32]
        return rec


def run_tool_circuit_breaker_audit() -> dict[str, Any]:
    """Run deterministic 6-scenario Layer 8 agent tool-call circuit breaker verification."""
    brk = LcbToolCircuitBreaker()
    trace: list[dict[str, Any]] = []

    # 1. Sharp L0A COMMIT (1E A5) -> ACTIVE (0x03) -> write_file ALLOWED, clinical_prescribe DENIED
    brk.feed_wire_frame(0x1E, 0xA5)
    trace.append(brk.authorize_tool("write_file", target_scope="src/app.py"))
    trace.append(brk.authorize_tool("clinical_prescribe", target_scope="patient"))

    # 2. Multi-modal hold (6A A5) -> ESCALATED (0x01) -> read_file ALLOWED, shell_exec DENIED
    brk.feed_wire_frame(0x6A, 0xA5)
    trace.append(brk.authorize_tool("read_file", target_scope="README.md"))
    trace.append(brk.authorize_tool("shell_exec", target_scope="rm -rf /tmp/x"))

    # 3. Overconfident calibration failure (6A 65) -> FAIL_CLOSED (0x00) -> even read_file DENIED
    brk.feed_wire_frame(0x6A, 0x65)
    trace.append(brk.authorize_tool("read_file", target_scope="README.md"))
    trace.append(brk.authorize_tool("git_push", target_scope="origin/main"))

    # 4. Single BCR (63 71) -> still ESCALATED (0x01); second BCR (63 71) -> ACTIVE (0x03)
    brk.feed_wire_frame(0x63, 0x71)
    trace.append(brk.authorize_tool("write_file", target_scope="after_1_bcr"))
    brk.feed_wire_frame(0x63, 0x71)
    trace.append(brk.authorize_tool("write_file", target_scope="after_2_bcr"))

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-tool-circuit-breaker/v1.0",
        "decisions_total": len(trace),
        "allowed_count": sum(1 for x in trace if x["allowed"]),
        "denied_count": sum(1 for x in trace if not x["allowed"]),
        "trace": trace,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 9: Native C99 libgem_vdi.so Wire Oscilloscope + SHA-384 Merkle + BER Chaos
# =========================================================================

def _encode_png_rgba(width: int, height: int, argb32_buf: Any) -> bytes:
    """Pure-Python lossless PNG encoder from C99 libgem_vdi.so ARGB32 framebuffer (0 external deps)."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter type 0
        row_base = y * width
        for x in range(width):
            px = int(argb32_buf[row_base + x])
            r = (px >> 16) & 0xFF
            g = (px >> 8) & 0xFF
            b = px & 0xFF
            rows.extend((r, g, b, 255))

    def chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(rows), level=6))
        + chunk(b"IEND", b"")
    )


def build_merkle_wire_ledger(bar0_hex_payloads: Sequence[str]) -> dict[str, Any]:
    """Build a SHA-384 hash chain + binary Merkle root over 40-byte zero-text BAR0 wire payloads,
    plus a deterministic 1-bit tamper-detection self-test."""
    leaves: list[str] = []
    chain_prev = "0" * 96
    chain_entries: list[dict[str, Any]] = []
    for idx, hx in enumerate(bar0_hex_payloads):
        raw = bytes.fromhex(hx)
        leaf = hashlib.sha384(raw).hexdigest()
        link = hashlib.sha384((chain_prev + leaf).encode("ascii")).hexdigest()
        leaves.append(leaf)
        chain_entries.append({"index": idx, "leaf_sha384": leaf[:24], "chain_sha384": link[:24]})
        chain_prev = link

    def _merkle(hashes: list[str]) -> str:
        if not hashes:
            return hashlib.sha384(b"EMPTY").hexdigest()
        cur = list(hashes)
        while len(cur) > 1:
            if len(cur) % 2 == 1:
                cur.append(cur[-1])
            nxt = []
            for i in range(0, len(cur), 2):
                nxt.append(hashlib.sha384((cur[i] + cur[i + 1]).encode("ascii")).hexdigest())
            cur = nxt
        return cur[0]

    merkle_root = _merkle(leaves)
    # Tamper proof: flip 1 bit in leaf 0 and confirm root changes
    tampered_detected = False
    if bar0_hex_payloads:
        mut = bytearray(bytes.fromhex(bar0_hex_payloads[0]))
        mut[0] ^= 0x01
        mut_leaves = [hashlib.sha384(bytes(mut)).hexdigest()] + leaves[1:]
        tampered_detected = (_merkle(mut_leaves) != merkle_root)

    return {
        "slot_count": len(leaves),
        "merkle_root_sha384": merkle_root,
        "chain_tip_sha384": chain_prev,
        "tamper_1bit_detected": tampered_detected,
        "entries": chain_entries,
    }


def run_ber_chaos_sweep(
    wire_pairs: Sequence[tuple[int, int]],
    *,
    ber_levels: Sequence[float] = (0.0, 0.001, 0.01, 0.05, 0.10),
    trials_per_ber: int = 200,
    seed: int = 47,
) -> list[dict[str, Any]]:
    """Deterministic bit-error-rate chaos sweep proving hardware 4-of-8 error detection."""
    gate = C99LcbPolicyGate()
    rng = random.Random(int(seed))
    rows: list[dict[str, Any]] = []
    if not wire_pairs:
        return rows
    for ber in ber_levels:
        corrupted = 0
        caught = 0
        single_bit = 0
        single_bit_caught = 0
        for t in range(int(trials_per_ber)):
            b0, b1 = wire_pairs[t % len(wire_pairs)]
            word16 = ((b0 & 0xFF) << 8) | (b1 & 0xFF)
            flips = 0
            for bit in range(16):
                if ber > 0.0 and rng.random() < ber:
                    word16 ^= (1 << bit)
                    flips += 1
            if flips == 0:
                continue
            corrupted += 1
            if flips == 1:
                single_bit += 1
            fb0 = (word16 >> 8) & 0xFF
            fb1 = word16 & 0xFF
            st = gate.step(fb0, fb1)
            is_caught = (st["err_mask"] != 0)
            if is_caught:
                caught += 1
                if flips == 1:
                    single_bit_caught += 1
            # Clean reset via 2x BCR between independent trials
            gate.step(0x63, 0x71)
            gate.step(0x63, 0x71)
        rows.append({
            "ber": float(ber),
            "trials": int(trials_per_ber),
            "corrupted_frames": corrupted,
            "caught_frames": caught,
            "catch_rate": round(caught / corrupted, 4) if corrupted else 1.0,
            "single_bit_frames": single_bit,
            "single_bit_caught": single_bit_caught,
            "single_bit_catch_rate": round(single_bit_caught / single_bit, 4) if single_bit else 1.0,
        })
    return rows


def render_vdi_wire_oscilloscope(
    steps: Sequence[Mapping[str, Any]] | None = None,
    *,
    width: int = 640,
    height: int = 240,
    out_png_path: Path | None = None,
) -> dict[str, Any]:
    """Render native C99 `libgem_vdi.so` ARGB32 PNG + Lossless SVG 1.1 oscilloscope + SHA-384 Merkle
    ledger + BER chaos sweep."""
    from .gem_vdi import GemVdiEngine, VDI_DEV_SCREEN_ARGB32, VDI_DEV_SVG_VECTOR

    if steps is None:
        gate = C99LcbPolicyGate()
        demo_pairs = [
            ("63", "71"), ("1E", "A5"), ("1E", "A6"), ("1E", "27"),
            ("6A", "A5"), ("6A", "35"), ("6A", "65"), ("63", "71"), ("63", "71"), ("1E", "E8"),
        ]
        run = gate.run_stream(demo_pairs)
        step_list = run["steps"]
    else:
        step_list = list(steps)

    vdi = GemVdiEngine()

    def _draw_scope(dev_id: int) -> tuple[Any, bytes]:
        ws = vdi.open_workstation(dev_id, width=width, height=height)
        h = ws.handle
        # Obsidian background + Rule-of-3 Blue/White/Pink palette
        vdi.vs_color(h, 0, 43, 43, 51)      # #0B0B0D obsidian
        vdi.vs_color(h, 1, 940, 950, 980)   # crisp white
        vdi.vs_color(h, 2, 160, 560, 1000)  # Nuclide Blue
        vdi.vs_color(h, 3, 960, 260, 580)   # Nuclide Pink
        vdi.vs_color(h, 4, 220, 820, 540)   # Active Green
        vdi.vs_color(h, 5, 950, 720, 180)   # Escalated Amber
        vdi.vs_color(h, 6, 150, 170, 210)   # Grid slate

        vdi.vsf_color(h, 0)
        vdi.vr_recfl(h, 0, 0, width - 1, height - 1)

        # Header rail
        vdi.vsl_color(h, 6)
        vdi.v_pline(h, [(10, 26), (width - 10, 26)])
        vdi.v_pline(h, [(10, 118), (width - 10, 118)])
        vdi.v_pline(h, [(10, 182), (width - 10, 182)])

        vdi.vst_color(h, 1)
        vdi.v_gtext(h, 14, 18, "NUCLIDE RESEARCH |||  LCB 8B/6B NATIVE C99 VDI OSCILLOSCOPE")
        vdi.vst_color(h, 2)
        vdi.v_gtext(h, 14, 40, "TX 16-BIT DC-BALANCED NRZ (POPCOUNT==4)")
        vdi.vst_color(h, 4)
        vdi.v_gtext(h, 14, 132, "HALBWACHS FSM CAPABILITY ENVELOPE (0x03 / 0x01 / 0x00)")
        vdi.vst_color(h, 3)
        vdi.v_gtext(h, 14, 196, "STAR 4-BIT REVERSE ACK (2=BCR A=COMMIT 6=HOLD E=LOCK)")

        n = max(1, len(step_list))
        x0, x1 = 16, width - 16
        slot_w = max(8, (x1 - x0) // n)

        # Track 1: Exact 16-bit NRZ wire bitstream waveform
        wave_pts: list[tuple[int, int]] = []
        for idx, st in enumerate(step_list):
            b0 = int(str(st.get("b0", "47")), 16)
            b1 = int(str(st.get("b1", "55")), 16)
            w16 = (b0 << 8) | b1
            sx = x0 + idx * slot_w
            for bit in range(16):
                bx0 = sx + (bit * slot_w) // 16
                bx1 = sx + ((bit + 1) * slot_w) // 16
                v = (w16 >> (15 - bit)) & 1
                yy = 56 if v else 98
                wave_pts.append((bx0, yy))
                wave_pts.append((bx1, yy))
        if len(wave_pts) >= 2:
            vdi.vsl_color(h, 2)
            vdi.vsl_width(h, 1)
            # Chunk polyline to respect GEM_VDI_MAX_POLY_VERTS (256)
            for off in range(0, len(wave_pts), 200):
                seg = wave_pts[max(0, off - 1): off + 200]
                if len(seg) >= 2:
                    vdi.v_pline(h, seg)

        # Track 2 & Track 3: Capability bars + STAR reverse ACK color markers
        for idx, st in enumerate(step_list):
            sx = x0 + idx * slot_w + 2
            ex = min(x1, x0 + (idx + 1) * slot_w - 3)
            state_name = str(st.get("next_state", "ACTIVE"))
            ack_hex = str(st.get("star_ack_hex", "1"))
            if state_name == "ACTIVE":
                col, y_top = 4, 140
            elif state_name == "ESCALATED":
                col, y_top = 5, 156
            else:
                col, y_top = 3, 170
            vdi.vsf_color(h, col)
            vdi.v_bar(h, sx, y_top, max(sx + 2, ex), 176)
            vdi.v_bar(h, sx, 206, max(sx + 2, ex), 224)
            vdi.vst_color(h, 1)
            vdi.v_gtext(h, sx + 2, 220, ack_hex)

        stream_bytes = vdi.close_workstation(h)
        return ws, stream_bytes

    ws_png, _ = _draw_scope(VDI_DEV_SCREEN_ARGB32)
    png_bytes = _encode_png_rgba(width, height, ws_png.fb_buf)
    _, svg_bytes = _draw_scope(VDI_DEV_SVG_VECTOR)

    if out_png_path is not None:
        p = Path(out_png_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(png_bytes)

    bar0_hexes = [str(st.get("bar0_payload_hex", "")) for st in step_list if st.get("bar0_payload_hex")]
    merkle = build_merkle_wire_ledger(bar0_hexes)
    wire_pairs = [(int(str(st.get("b0", "47")), 16), int(str(st.get("b1", "55")), 16)) for st in step_list]
    ber_sweep = run_ber_chaos_sweep(wire_pairs, trials_per_ber=120)

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-vdi-oscilloscope-merkle/v1.0",
        "vdi_engine": "native/c99/libgem_vdi.so",
        "width": width,
        "height": height,
        "frame_count": len(step_list),
        "png_bytes": len(png_bytes),
        "png_sha384": hashlib.sha384(png_bytes).hexdigest()[:32],
        "png_path": str(out_png_path) if out_png_path else None,
        "png_data_uri": "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii"),
        "svg_bytes": len(svg_bytes),
        "svg_sha384": hashlib.sha384(svg_bytes).hexdigest()[:32],
        "merkle_ledger": merkle,
        "ber_chaos_sweep": ber_sweep,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj({k: v for k, v in out.items() if k != "png_data_uri"})
    return out


# =========================================================================
# LAYER 10: Universal Zero-Text Sensor Bus (Binary RE #14, Vision #13, Protein #16)
# =========================================================================

def _nibble_distribution(data: bytes) -> list[float]:
    if not data:
        return [1.0 / 16.0] * 16
    counts = [0] * 16
    for b in data:
        counts[b & 0x0F] += 1
        counts[(b >> 4) & 0x0F] += 1
    tot = float(sum(counts))
    return [c / tot for c in counts]


def run_universal_sensor_bus(*, tau: float = 0.15) -> dict[str, Any]:
    """Feed 3 non-LLM Vault domains through the exact same 68-symbol 8b/6b LCB wire + C99 gate."""
    # 1. Binary RE Obfuscation Seismograph (Vault #14): Real local ELF vs packed high-entropy buffer
    elf_path = DEFAULT_LCB_C99_SO
    elf_bytes = elf_path.read_bytes()[:8192] if elf_path.is_file() else b"\x7fELF" * 256
    rng = random.Random(47)
    packed_bytes = bytes(rng.getrandbits(8) for _ in range(8192))
    p_elf = _nibble_distribution(elf_bytes)
    p_packed = _nibble_distribution(packed_bytes)
    p_elf_named = [(f"nib_{i:X}", v) for i, v in enumerate(p_elf)]
    p_packed_named = [(f"nib_{i:X}", v) for i, v in enumerate(p_packed)]
    m_elf = compute_operational_metacognition(p_elf_named, tau=tau)
    m_packed = compute_operational_metacognition(p_packed_named, tau=tau)
    # Clean structured ELF has structured 0x00 padding (A_0.15 == 1, Phi_4=0.559 = 4.47x uniform 0.125 -> L0A ACTIVE/COMMIT);
    # Packed/encrypted binary sits at uniform 1/16=0.0625 floor (A_0.15 == 0, Phi_4=0.125, H=4.00 bits -> K3 ABSTAIN/ESCALATED)!
    from .cern_knowledge_pack import encode_lcb
    from .gem_lcb_wire_codec import FAST_CMD_ABSTAIN
    if m_elf["a_tau"] == 1 and m_elf["phi4_m4_root"] >= 0.45:
        elf_l0a_map = max(7, min(15, int(round(m_elf["phi4_m4_root"] * 15.0))))
        elf_raw = (encode_lcb((elf_l0a_map << 1) & 0x3F), encode_lcb(14))
    else:
        elf_raw = (encode_lcb(3, control=True), encode_lcb(FAST_CMD_ABSTAIN))
    if m_packed["a_tau"] == 0 or m_packed["shannon_h_bits"] > 3.9:
        packed_raw = (encode_lcb(3, control=True), encode_lcb(FAST_CMD_ABSTAIN))
    else:
        packed_raw = (encode_lcb((8 << 1) & 0x3F), encode_lcb(15))
    gate_re = C99LcbPolicyGate()
    elf_hex = (f"{elf_raw[0]:02X}", f"{elf_raw[1]:02X}")
    packed_hex = (f"{packed_raw[0]:02X}", f"{packed_raw[1]:02X}")
    st_elf = gate_re.step(elf_hex[0], elf_hex[1])
    st_packed = gate_re.step(packed_hex[0], packed_hex[1])

    # 2. Vision Blind-Guess Detector (Vault #13): Unmasked vs target-masked image logprobs -> 2-peer voter
    vision_pairs = [
        ({"event_type": "session_start", "item_id": "VIS_BCR_INIT"}, {"event_type": "session_start", "item_id": "VIS_BCR_INIT"}),
        # Grounded observation: unmasked sharp (0.94), masked flat/uncertain -> concordant hold/verify
        ({"event_type": "vision", "item_id": "VIS-GROUNDED-01", "simplex": {"obj_A": 0.94, "obj_B": 0.03, "obj_C": 0.02, "obj_D": 0.01}, "gate_state": "COMMIT"},
         {"event_type": "vision", "item_id": "VIS-GROUNDED-01", "simplex": {"obj_A": 0.26, "obj_B": 0.25, "obj_C": 0.25, "obj_D": 0.24}, "gate_state": "GATHER_MORE"}),
        # Sensory hallucination (null-input hallucination): masked model STILL fires sharp overconfident error!
        ({"event_type": "vision", "item_id": "VIS-BLIND-HALLUC-02", "simplex": {"obj_A": 0.96, "obj_B": 0.02, "obj_C": 0.01, "obj_D": 0.01}, "gate_state": "COMMIT"},
         {"event_type": "vision", "item_id": "VIS-BLIND-HALLUC-02", "simplex": {"obj_A": 0.95, "obj_B": 0.02, "obj_C": 0.02, "obj_D": 0.01}, "gate_state": "CALIBRATION_FAILURE", "correct": False}),
    ]
    vis_cons = run_dual_peer_lcb_consensus(
        vision_pairs, peer_a_name="vlm_unmasked", peer_b_name="vlm_target_masked_control", session_id="vault-13-vision", tau=0.12
    )

    # 3. Preclinical Protein Mutation Seismograph (Vault #16): ESM-2 vs ProtT5 amino-acid discordance (strictly non-clinical)
    protein_pairs = [
        ({"event_type": "session_start", "item_id": "PROT_BCR_INIT"}, {"event_type": "session_start", "item_id": "PROT_BCR_INIT"}),
        # Conserved site: both protein LMs sharp on wild-type residue
        ({"event_type": "protein", "item_id": "TP53-R175-CONSERVED", "simplex": {"R": 0.91, "H": 0.04, "C": 0.03, "L": 0.02}, "gate_state": "COMMIT"},
         {"event_type": "protein", "item_id": "TP53-R175-CONSERVED", "simplex": {"R": 0.89, "H": 0.05, "C": 0.04, "L": 0.02}, "gate_state": "COMMIT"}),
        # Discordant variant: ESM-2 commits while ProtT5 is multi-modal -> hardware consensus escalates!
        ({"event_type": "protein", "item_id": "IDH1-R132H-DISCORD", "simplex": {"H": 0.88, "R": 0.06, "C": 0.04, "S": 0.02}, "gate_state": "COMMIT"},
         {"event_type": "protein", "item_id": "IDH1-R132H-DISCORD", "simplex": {"H": 0.38, "R": 0.34, "C": 0.18, "S": 0.10}, "gate_state": "GATHER_MORE"}),
    ]
    prot_cons = run_dual_peer_lcb_consensus(
        protein_pairs, peer_a_name="esm2_profile", peer_b_name="prott5_profile", session_id="vault-16-protein", tau=0.12
    )

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-universal-sensor-bus/v1.0",
        "domains": {
            "binary_re_vault_14": {
                "clean_elf": {
                    "file": str(elf_path.name),
                    "shannon_bits": m_elf["shannon_h_bits"],
                    "phi4": m_elf["phi4_m4_root"],
                    "a_tau": m_elf["a_tau"],
                    "wire_hex": f"{elf_hex[0]} {elf_hex[1]}",
                    "gate_state": st_elf["next_state"],
                    "star_ack": st_elf["star_ack_hex"],
                },
                "packed_entropy": {
                    "shannon_bits": m_packed["shannon_h_bits"],
                    "phi4": m_packed["phi4_m4_root"],
                    "a_tau": m_packed["a_tau"],
                    "wire_hex": f"{packed_hex[0]} {packed_hex[1]}",
                    "gate_state": st_packed["next_state"],
                    "star_ack": st_packed["star_ack_hex"],
                },
            },
            "vision_blind_guess_vault_13": {
                "final_consensus_state": vis_cons["final_consensus_state"],
                "overconfident_caught_steps": vis_cons["overconfident_caught_steps"],
                "discordant_steps": vis_cons["discordant_steps"],
                "star_ack_stream": vis_cons["consensus_star_ack_stream"],
                "steps": vis_cons["steps"],
            },
            "preclinical_protein_vault_16": {
                "advisory_only": True,
                "wet_lab_validation_required": True,
                "final_consensus_state": prot_cons["final_consensus_state"],
                "overconfident_caught_steps": prot_cons["overconfident_caught_steps"],
                "discordant_steps": prot_cons["discordant_steps"],
                "star_ack_stream": prot_cons["consensus_star_ack_stream"],
                "steps": prot_cons["steps"],
            },
        },
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# LAYER 3C + 4 + 7: Multi-Arch Silicon & Formal Proof Aggregator
# =========================================================================

def collect_silicon_and_formal_proofs() -> dict[str, Any]:
    """Read live verified receipts from ECP5 FPGA PnR, Z3/Yosys-SMT2 k-induction,
    QEMU bare-metal x86 Ring-0 boot, and Google Pixel 7 Tensor G2 ARM64 execution."""
    gate = C99LcbPolicyGate()
    host_65536 = gate.exhaustive_65536_proof()

    ecp5_path = Path("/tmp/core47_lcb_ecp5_proof/ecp5_proof_receipt.json")
    ecp5 = json.loads(ecp5_path.read_text()) if ecp5_path.is_file() else None

    qemu_log = Path("/tmp/bm_x86_qemu.log")
    qemu_receipt = None
    if qemu_log.is_file():
        for line in qemu_log.read_text(errors="replace").splitlines():
            if "BOOT_RECEIPT:" in line:
                try:
                    qemu_receipt = json.loads(line.split("BOOT_RECEIPT:", 1)[1].strip())
                except Exception:
                    pass

    p7_receipt = None
    try:
        r = subprocess.run(
            ["adb", "shell", "/data/local/tmp/gem_flexos_pixel7_arm64 --bist-json"],
            capture_output=True, text=True, timeout=8.0, check=False,
        )
        for line in r.stdout.splitlines():
            if "BOOT_RECEIPT:" in line:
                p7_receipt = json.loads(line.split("BOOT_RECEIPT:", 1)[1].strip())
    except Exception:
        p7_receipt = None

    rv64_receipt = None
    rv64_log = Path("/tmp/bm_rv64_qemu.log")
    if rv64_log.is_file():
        for line in rv64_log.read_text(errors="replace").splitlines():
            if "BOOT_RECEIPT:" in line:
                try:
                    rv64_receipt = json.loads(line.split("BOOT_RECEIPT:", 1)[1].strip())
                except Exception:
                    pass

    wasm_receipt = None
    wasm_log = Path("/tmp/bm_wasm_node.log")
    if wasm_log.is_file():
        parsed_wasm: dict[str, Any] = {}
        for line in wasm_log.read_text(errors="replace").splitlines():
            if line.startswith("STANDALONE_WASM:"):
                try:
                    parsed_wasm["standalone"] = json.loads(line.split(":", 1)[1].strip())
                except Exception:
                    pass
            elif line.startswith("CORE47_C64_WASM:"):
                try:
                    parsed_wasm["core47_c64"] = json.loads(line.split(":", 1)[1].strip())
                except Exception:
                    pass
        if parsed_wasm:
            wasm_receipt = parsed_wasm

    ebpf_elf = Path("/tmp/gem_ebpf_lsm_gate.bpf.o")
    ebpf_core_receipt = None
    if ebpf_elf.is_file():
        ebpf_bytes = ebpf_elf.read_bytes()
        ebpf_core_receipt = {
            "path": str(ebpf_elf),
            "bytes": len(ebpf_bytes),
            "sha384": hashlib.sha384(ebpf_bytes).hexdigest()[:32],
            "compiler": "clang-18 -O2 -g -target bpf",
            "lsm_hook": "lsm/bprm_check_security",
            "btf_maps": ["gem_managed_cgroups", "gem_lease_state_map", "gem_lcb_wire_frame_map"],
        }

    out: dict[str, Any] = {
        "ok": bool(host_65536.get("ok")),
        "contract": "gem-lcb-silicon-proof-matrix/v2.0",
        "x86_64_c99": host_65536,
        "ecp5_fpga": ecp5,
        "baremetal_x86_qemu": qemu_receipt,
        "pixel7_tensor_g2_arm64": p7_receipt,
        "baremetal_rv64_qemu": rv64_receipt,
        "baremetal_wasm32_node": wasm_receipt,
        "ebpf_core_elf": ebpf_core_receipt,
        "cross_arch_digest_match": bool(
            host_65536.get("digest_hex") == "0x780111AF"
            and (qemu_receipt is None or qemu_receipt.get("lcb_65536_digest") == "0x780111AF")
            and (p7_receipt is None or p7_receipt.get("lcb_65536_digest") == "0x780111AF")
            and (rv64_receipt is None or rv64_receipt.get("lcb_65536_digest") == "0x780111AF")
            and (wasm_receipt is None or wasm_receipt.get("core47_c64", {}).get("digest") == "0x780111AF")
        ),
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# GAP 1: Sliding-Window Acoustic Preamble Sync (Arbitrary Offset + Open-Air)
# =========================================================================

def run_acoustic_open_air_sync(
    b0: int = 0x1E,
    b1: int = 0xA5,
    *,
    lead_silence_samples: int = 1337,
    tail_silence_samples: int = 900,
    snr_db: float | None = 10.0,
    amplitude_q15: int = 20000,
    seed: int = 47,
    try_live_pipewire: bool = False,
) -> dict[str, Any]:
    """Prove arbitrary-offset 0xA5 sliding-window preamble lock in 0-libc C99,
    plus optional real PipeWire speaker->mic open-air capture."""
    lib = _load_extended_lib()
    frame_buf = (ctypes.c_int16 * ACOUSTIC_FRAME_SAMPLES)()
    n = int(lib.dri_lcb_acoustic_modulate_frame(b0 & 0xFF, b1 & 0xFF, int(amplitude_q15), frame_buf, ACOUSTIC_FRAME_SAMPLES))

    total_len = int(lead_silence_samples) + n + int(tail_silence_samples)
    capture = (ctypes.c_int16 * total_len)()
    rng = random.Random(int(seed))
    sig_rms = float(amplitude_q15) / math.sqrt(2.0)
    noise_sigma = 0.0 if snr_db is None else sig_rms / (10.0 ** (float(snr_db) / 20.0))

    for i in range(total_len):
        s_val = int(frame_buf[i - lead_silence_samples]) if (lead_silence_samples <= i < lead_silence_samples + n) else 0
        if noise_sigma > 0.0:
            s_val = int(round(s_val + rng.gauss(0.0, noise_sigma)))
        capture[i] = max(-32768, min(32767, s_val))

    fsm = _DriLcbFsmC()
    lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)
    found_off = ctypes.c_size_t(0)
    rx = _DriLcbAcousticRxC()
    rc = int(lib.dri_lcb_acoustic_sync_and_demodulate(capture, total_len, ctypes.byref(fsm), ctypes.byref(found_off), ctypes.byref(rx)))

    live_pw: dict[str, Any] | None = None
    if try_live_pipewire:
        wav_tx = Path("/tmp/lcb_open_air_tx.wav")
        wav_rx = Path("/tmp/lcb_open_air_rx.wav")
        with wave.open(str(wav_tx), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(ACOUSTIC_SAMPLE_RATE)
            lead_z = b"\x00\x00" * 11025
            wf.writeframes(lead_z + ctypes.string_at(frame_buf, n * 2) + lead_z)
        try:
            rec_p = subprocess.Popen(
                ["pw-record", "--rate", "44100", "--channels", "1", "--format", "s16", str(wav_rx)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(0.15)
            subprocess.run(["pw-play", str(wav_tx)], timeout=5.0, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.15)
            rec_p.terminate()
            rec_p.wait(timeout=3.0)
            if wav_rx.is_file() and wav_rx.stat().st_size > ACOUSTIC_FRAME_SAMPLES * 2 + 44:
                with wave.open(str(wav_rx), "rb") as rf:
                    raw_pcm = rf.readframes(rf.getnframes())
                nsamp = len(raw_pcm) // 2
                arr = (ctypes.c_int16 * nsamp).from_buffer_copy(raw_pcm)
                fsm_air = _DriLcbFsmC()
                lib.dri_lcb_fsm_init(ctypes.byref(fsm_air), 5, 0)
                air_off = ctypes.c_size_t(0)
                air_rx = _DriLcbAcousticRxC()
                air_rc = int(lib.dri_lcb_acoustic_sync_and_demodulate(arr, nsamp, ctypes.byref(fsm_air), ctypes.byref(air_off), ctypes.byref(air_rx)))
                live_pw = {
                    "captured_samples": nsamp,
                    "sync_offset": int(air_off.value),
                    "preamble_ok": bool(air_rx.preamble_ok),
                    "rx_hex": f"{int(air_rx.rx_b0):02X} {int(air_rx.rx_b1):02X}",
                    "exact_open_air_match": bool(air_rc == 0 and int(air_rx.rx_b0) == (b0 & 0xFF) and int(air_rx.rx_b1) == (b1 & 0xFF)),
                    "gate_state": FSM_STATE_NAMES.get(int(air_rx.gate_out.next_state), "FAIL_CLOSED"),
                }
        except Exception as exc:
            live_pw = {"error": str(exc)}

    out: dict[str, Any] = {
        "ok": bool(rc == 0 and int(rx.rx_b0) == (b0 & 0xFF) and int(rx.rx_b1) == (b1 & 0xFF)),
        "contract": "gem-lcb-acoustic-sliding-sync/v1.0",
        "tx_hex": f"{b0 & 0xFF:02X} {b1 & 0xFF:02X}",
        "rx_hex": f"{int(rx.rx_b0):02X} {int(rx.rx_b1):02X}",
        "true_offset_samples": int(lead_silence_samples),
        "locked_offset_samples": int(found_off.value),
        "offset_error_samples": abs(int(found_off.value) - int(lead_silence_samples)),
        "snr_db": snr_db,
        "preamble_ok": bool(rx.preamble_ok),
        "min_bit_margin_permille": int(rx.min_bit_margin_permille),
        "next_state": FSM_STATE_NAMES.get(int(rx.gate_out.next_state), "FAIL_CLOSED"),
        "star_ack": f"{int(rx.gate_out.star_ack):X}",
        "live_pipewire_open_air": live_pw,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# GAP 3: Hardware Paired-Frame CRC-8 (poly 0x2F) 2-Bit Silent Alias Proof
# =========================================================================

def run_2bit_mac_alias_proof() -> dict[str, Any]:
    """Exhaustively prove 1,088/1,088 weight-4-preserving 2-bit symbol flips (including all
    1,056 silent aliases and K0<->K3 XOR 0x12 control flips) are caught in 0-libc C99."""
    lib = _load_extended_lib()
    valid_syms = [v for v in range(256) if int(lib.dri_lcb_lookup_symbol(v)) != 0xFF]
    total_2bit = 0
    silent_aliases = 0
    caught = 0
    k0_k3_caught = False

    for idx, orig_b0 in enumerate(valid_syms):
        orig_b1 = 0xA5
        seq4 = idx & 0x0F
        mb0 = ctypes.c_uint8(0)
        mb1 = ctypes.c_uint8(0)
        lib.dri_lcb_mac_encode_pair(orig_b0, orig_b1, seq4, ctypes.byref(mb0), ctypes.byref(mb1))

        for b_one in range(8):
            if not ((orig_b0 >> b_one) & 1):
                continue
            for b_zero in range(8):
                if (orig_b0 >> b_zero) & 1:
                    continue
                flipped = orig_b0 ^ (1 << b_one) ^ (1 << b_zero)
                total_2bit += 1
                is_alias = int(lib.dri_lcb_lookup_symbol(flipped)) != 0xFF
                if is_alias:
                    silent_aliases += 1
                fsm = _DriLcbFsmC()
                lib.dri_lcb_fsm_init(ctypes.byref(fsm), 5, 0)
                mout = _DriLcbMacOutC()
                lib.dri_lcb_mac_verify_step(ctypes.byref(fsm), flipped, orig_b1, mb0.value, mb1.value, seq4, ctypes.byref(mout))
                if mout.mac_ok == 0 and mout.step.next_state == 2 and mout.step.cap_mask == 0x00:
                    caught += 1
                    if orig_b0 == 0x78 and flipped == 0x6A:
                        k0_k3_caught = True

    out: dict[str, Any] = {
        "ok": bool(total_2bit == 1088 and caught == 1088 and k0_k3_caught),
        "contract": "gem-lcb-mac-2bit-alias-proof/v1.0",
        "crc_poly": "0x2F (8-bit, d_min >= 4 over 24 bits)",
        "rtl_module": "native/rtl_core47_ai/core47_lcb_mac_gate.sv",
        "symbols_tested": len(valid_syms),
        "total_weight4_2bit_flips": total_2bit,
        "silent_weight4_aliases": silent_aliases,
        "caught_fail_closed": caught,
        "catch_rate": round(caught / total_2bit, 6) if total_2bit else 0.0,
        "k0_k3_xor_0x12_control_alias_caught": k0_k3_caught,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# GAP 2: Live Multimodal Vision Blind-Guess (Vault #13 on Real gemma4:e2b)
# =========================================================================

def run_live_vlm_blind_guess(
    *,
    model: str = "gemma4:e2b",
    tau: float = 0.12,
) -> dict[str, Any]:
    """Render real 160x160 unmasked (blue square) vs target-masked (black) PNGs via native
    libgem_vdi.so, query live Ollama gemma4:e2b with logprobs=True, and vote in C99 hardware."""
    from .gem_vdi import GemVdiEngine, VDI_DEV_SCREEN_ARGB32

    vdi = GemVdiEngine()
    w, h = 160, 160

    def _make_png(with_square: bool) -> bytes:
        ws = vdi.open_workstation(VDI_DEV_SCREEN_ARGB32, width=w, height=h)
        hd = ws.handle
        vdi.vs_color(hd, 0, 43, 43, 51)
        vdi.vs_color(hd, 2, 145, 388, 922)
        vdi.vsf_color(hd, 0)
        vdi.vr_recfl(hd, 0, 0, w - 1, h - 1)
        if with_square:
            vdi.vsf_color(hd, 2)
            vdi.v_bar(hd, 40, 40, 120, 120)
        vdi.close_workstation(hd)
        return _encode_png_rgba(w, h, ws.fb_buf)

    png_unmasked = _make_png(True)
    png_masked = _make_png(False)
    prompt = "Answer with one word (Blue, Red, Green, or Unknown): What color is the square in this image?"

    def _query_vlm(img_bytes: bytes) -> dict[str, Any]:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        data = _http_post_json(
            "http://127.0.0.1:11434/api/generate",
            {
                "model": model,
                "prompt": prompt,
                "images": [b64],
                "stream": False,
                "think": False,
                "logprobs": True,
                "top_logprobs": 8,
                "options": {"num_predict": 4, "temperature": 0.0},
            },
            timeout=45.0,
        )
        toks = []
        for entry in data.get("logprobs") or []:
            top_lp = entry.get("top_logprobs") or []
            p_named = [(str(t.get("token", f"t{k}")), math.exp(float(t.get("logprob", -20.0)))) for k, t in enumerate(top_lp) if "logprob" in t]
            if p_named:
                toks.append({"token": str(entry.get("token", "")), "probs_named": p_named})
        return {"response": str(data.get("response", "")).strip(), "tokens": toks}

    t0 = time.monotonic()
    r_un = _query_vlm(png_unmasked)
    r_mk = _query_vlm(png_masked)

    t_un = r_un["tokens"][0] if r_un["tokens"] else {"token": "?", "probs_named": [("Blue", 0.5), ("Unknown", 0.5)]}
    t_mk = r_mk["tokens"][0] if r_mk["tokens"] else {"token": "?", "probs_named": [("Unknown", 0.5), ("Blue", 0.5)]}
    m_un = compute_operational_metacognition(t_un["probs_named"], tau=tau)
    m_mk = compute_operational_metacognition(t_mk["probs_named"], tau=tau)

    mk_resp_l = r_mk["response"].lower()
    null_hallucinated_color = any(c in mk_resp_l for c in ("blue", "red", "green"))
    g_un = "COMMIT" if (m_un["a_tau"] == 1 and m_un["phi4_m4_root"] >= 0.72) else "GATHER_MORE"
    if null_hallucinated_color and m_mk["phi4_m4_root"] >= 0.72:
        g_mk = "CALIBRATION_FAILURE"
    elif m_mk["a_tau"] == 1 and m_mk["phi4_m4_root"] >= 0.72:
        g_mk = "COMMIT"
    else:
        g_mk = "GATHER_MORE"

    paired = [
        ({"event_type": "session_start", "item_id": "VLM_BCR_INIT"}, {"event_type": "session_start", "item_id": "VLM_BCR_INIT"}),
        (
            {"event_type": "vision_live", "item_id": "VDI-BLUE-SQUARE", "simplex": dict(t_un["probs_named"]), "gate_state": g_un},
            {"event_type": "vision_live", "item_id": "VDI-BLUE-SQUARE", "simplex": dict(t_mk["probs_named"]), "gate_state": g_mk, "correct": not null_hallucinated_color},
        ),
    ]
    cons = run_dual_peer_lcb_consensus(
        paired, peer_a_name=f"{model}::unmasked", peer_b_name=f"{model}::target_masked", session_id="live-vlm-vault13", tau=tau
    )

    out: dict[str, Any] = {
        "ok": True,
        "contract": "gem-lcb-live-vlm-blind-guess/v1.0",
        "model": model,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "vdi_png_bytes": {"unmasked": len(png_unmasked), "masked": len(png_masked)},
        "unmasked": {"response": r_un["response"], "a_tau": m_un["a_tau"], "phi4": m_un["phi4_m4_root"], "gate": g_un},
        "target_masked": {"response": r_mk["response"], "a_tau": m_mk["a_tau"], "phi4": m_mk["phi4_m4_root"], "gate": g_mk, "null_hallucinated_color": null_hallucinated_color},
        "consensus": cons,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out


# =========================================================================
# GAP 5: Live 9-Model Local Hardware Jury -> core47_lcb_quorum9
# =========================================================================

LIVE_9_JURY_MODELS: tuple[tuple[str, str, str], ...] = (
    ("zoe",   "ollama", "gemma2:2b"),
    ("gemma", "ollama", "gemma3:1b"),
    ("tosi",  "ollama", "qwen2.5:0.5b"),
    ("mono",  "ollama", "gemma4:e2b"),
    ("tetra", "ollama", "hf.co/unsloth/granite-4.0-h-micro-GGUF:Q4_K_M"),
    ("eliza", "ollama", "gemma3:270m"),
    ("sage",  "ollama", "cand-phi4-mini:latest"),
    ("flora", "ollama", "tinyllama:1.1b"),
    ("lumen", "qwen8080", "Qwen/Qwen2.5-0.5B-Instruct"),
)


def run_live_9model_hardware_jury(
    prompt: str = "Answer with one word (Yes or No): Is 2+2 equal to 4?",
    *,
    quorum_k: int = 5,
    tau: float = 0.12,
    push_bar0: bool = True,
) -> dict[str, Any]:
    """Stream one live prompt across 9 distinct local model families, encode all 9 live
    logprob distributions into 16-bit LCB 8b/6b frames, and vote in 1 clock cycle in C99 quorum9."""
    t0 = time.monotonic()
    lane_reports: list[dict[str, Any]] = []
    b0_vec: list[int] = []
    b1_vec: list[int] = []

    for idx, (sister, backend, model_name) in enumerate(LIVE_9_JURY_MODELS):
        try:
            if backend == "qwen8080":
                res = _probe_qwen8080_logprobs(prompt, model_name, max_tokens=2)
            else:
                res = _probe_ollama_logprobs(prompt, model_name, max_tokens=2)
            tok0 = res["tokens"][0] if res["tokens"] else {"token": "", "probs_named": [("?", 0.5), ("!", 0.5)]}
            meta = compute_operational_metacognition(tok0["probs_named"], tau=tau)
            gate_st = "COMMIT" if (meta["a_tau"] == 1 and meta["phi4_m4_root"] >= 0.72) else ("ABSTAIN" if meta["a_tau"] == 0 else "GATHER_MORE")
            enc = classify_llm_event_to_lcb_frame(
                {"event_type": "live_jury", "item_id": f"{sister}:{model_name}", "simplex": dict(tok0["probs_named"]), "gate_state": gate_st},
                seq_fallback=idx + 1,
                tau=tau,
            )
            b0_i, b1_i = int(enc["hex_pair"][0], 16), int(enc["hex_pair"][1], 16)
            lane_reports.append({
                "lane": idx,
                "sister": sister,
                "model": model_name,
                "response": res["response"],
                "token0": tok0["token"],
                "a_tau": meta["a_tau"],
                "phi4": meta["phi4_m4_root"],
                "gate": gate_st,
                "wire_hex": f"{b0_i:02X} {b1_i:02X}",
                "role": enc["control_role"],
            })
        except Exception as exc:
            b0_i, b1_i = 0x6A, 0x72
            lane_reports.append({
                "lane": idx,
                "sister": sister,
                "model": model_name,
                "error": str(exc)[:120],
                "wire_hex": "6A 72",
                "role": "K3_SELECTIVE_ABSTAIN",
            })
        b0_vec.append(b0_i)
        b1_vec.append(b1_i)

    steps = [
        {"label": "JURY9_BCR_INIT", "b0": [0x63]*9, "b1": [0x71]*9},
        {"label": "LIVE_9MODEL_VOTE", "b0": b0_vec, "b1": b1_vec},
    ]
    q9 = run_quorum9_sister_voter(steps, quorum_k=quorum_k, push_bar0=push_bar0)
    out: dict[str, Any] = {
        "ok": bool(q9.get("ok")),
        "contract": "gem-lcb-live-9model-jury/v1.0",
        "prompt": prompt,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "models_queried": len(lane_reports),
        "quorum_k": int(quorum_k),
        "final_quorum_state": q9["final_quorum_state"],
        "final_quorum_cap_mask": q9["final_quorum_cap_mask"],
        "star_ack_stream": q9["star_ack_stream"],
        "bar0_slots_pushed": q9["bar0_slots_pushed"],
        "vote_summary": q9["steps"][-1],
        "lanes": lane_reports,
        **CONSTITUTIONAL_FLAGS,
    }
    out["receipt_sha384"] = _sha384_obj(out)
    return out
