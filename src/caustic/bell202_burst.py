"""Bell 202 1200-Baud Continuous-Phase AFSK Burst Encoder, Decoder & Earcon Studio.

Implements two complementary Bell 202 1200-baud burst stacks (1200 Hz mark = 1,
2200 Hz space = 0 @ 48,000 Hz exact 40 samples/bit):
  1. Classic AX.25 / HDLC-NRZI Packet Burst:
     - CRC-16/CCITT-X.25 FCS (reflected poly 0x8408, init 0xFFFF, final XOR 0xFFFF)
     - HDLC 0x7E flags + zero-bit stuffing after 5 consecutive 1s + NRZI line coding
     - Continuous-phase 1200/2200 Hz AFSK with click-free cosine onset/release ramp
     - O(N) prefix-sum quadrature matched filter + zero-crossing DPLL clock recovery
       + NRZI decode + HDLC deframer + FCS verification
  2. Native 0-Libc C99 LCB 8b/6b Wire Burst:
     - Delegates directly to `dri_lcb_acoustic.c::dri_lcb_bell202_*` (20.0 ms/frame)
       and `gem_lcb_full_stack.run_bell202_burst_modem` / `run_bell202_open_air_sync`
  3. Ear-Safe Telemetry Burst Chimes (`bell202`, `ack`, `commit`, `escalate`, `veto`, `aprs`):
     - Real decodable Bell 202 frames capped below -1.0 dBFS peak ceiling for GEM,
       Lume Accessibility, and Honeycomb room chimes.

Constitutional invariants enforced:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import argparse
import array
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import wave
from typing import Any, Mapping, Sequence

BELL202_MARK_HZ: float = 1200.0
BELL202_SPACE_HZ: float = 2200.0
BELL202_BAUD: float = 1200.0
BELL202_SAMPLE_RATE: int = 48000
EAR_SAFE_MAX_Q15: int = 29000  # <= -1.06 dBFS hard peak ceiling

CONSTITUTIONAL_FLAGS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "tokens_used": 0,
}

CHIME_PRESETS: dict[str, dict[str, Any]] = {
    "bell202": {
        "mode": "ax25",
        "payload": b"NUCLIDE|||ACK",
        "lead_flags": 4,
        "tail_flags": 2,
        "amplitude_q15": 13000,
        "description": "Crisp Bell 202 1200-baud AX.25/HDLC telemetry ack burst (~160 ms)",
    },
    "ack": {
        "mode": "ax25",
        "payload": b"NUCLIDE|||OK",
        "lead_flags": 4,
        "tail_flags": 2,
        "amplitude_q15": 13000,
        "description": "Short Bell 202 AX.25 completion ack burst (~150 ms)",
    },
    "aprs": {
        "mode": "ax25",
        "payload": b"NUCLIDE|||BELL202:1200BAUD:VERIFIED",
        "lead_flags": 8,
        "tail_flags": 3,
        "amplitude_q15": 13500,
        "description": "Classic vintage packet-radio Bell 202 AFSK burst (~340 ms)",
    },
    "commit": {
        "mode": "lcb",
        "frames": [(0x63, 0x71), (0x1E, 0xA5), (0x1E, 0xA6)],
        "lead_mark_bits": 12,
        "tail_mark_bits": 6,
        "amplitude_q15": 13000,
        "description": "Native C99 LCB Bell 202 ACTIVE commit burst (BCR -> L0A -> L0A, 75 ms)",
    },
    "escalate": {
        "mode": "lcb",
        "frames": [(0x63, 0x71), (0x6A, 0xA5), (0x6A, 0xA5)],
        "lead_mark_bits": 12,
        "tail_mark_bits": 6,
        "amplitude_q15": 13000,
        "description": "Native C99 LCB Bell 202 ESCALATED hold burst (BCR -> HOLD -> HOLD, 75 ms)",
    },
    "veto": {
        "mode": "lcb",
        "frames": [(0x63, 0x71), (0x6A, 0x65), (0x6A, 0x65)],
        "lead_mark_bits": 12,
        "tail_mark_bits": 6,
        "amplitude_q15": 13500,
        "description": "Native C99 LCB Bell 202 FAIL_CLOSED veto burst (BCR -> VETO -> VETO, 75 ms)",
    },
}


def crc16_x25_fcs(data: bytes) -> int:
    """Standard AX.25 / HDLC CRC-16/CCITT-X.25 Frame Check Sequence (poly 0x8408 reflected)."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return (crc ^ 0xFFFF) & 0xFFFF


def _byte_bits_lsb(byte_val: int) -> list[int]:
    return [(byte_val >> shift) & 1 for shift in range(8)]


def encode_hdlc_bits(
    payload: bytes,
    *,
    lead_flags: int = 8,
    tail_flags: int = 3,
) -> list[int]:
    """Build HDLC bit stream: lead 0x7E flags + bit-stuffed (payload + CRC-16 FCS) + tail flags."""
    if not payload:
        raise ValueError("HDLC payload must be non-empty.")
    fcs = crc16_x25_fcs(payload)
    framed = payload + bytes((fcs & 0xFF, (fcs >> 8) & 0xFF))
    flag_bits = _byte_bits_lsb(0x7E)

    bits: list[int] = []
    for _ in range(max(1, int(lead_flags))):
        bits.extend(flag_bits)

    ones = 0
    for b in framed:
        for bit in _byte_bits_lsb(b):
            bits.append(bit)
            if bit == 1:
                ones += 1
                if ones == 5:
                    bits.append(0)
                    ones = 0
            else:
                ones = 0

    for _ in range(max(1, int(tail_flags))):
        bits.extend(flag_bits)
    return bits


def encode_nrzi(bits: Sequence[int], *, initial_tone: int = 1) -> list[int]:
    """NRZI line code: logic 0 toggles tone (mark<->space), logic 1 holds tone."""
    tone = 1 if initial_tone else 0
    tones: list[int] = []
    for bit in bits:
        if not bit:
            tone ^= 1
        tones.append(tone)
    return tones


def modulate_bell202_pcm(
    tones: Sequence[int],
    *,
    sample_rate: int = BELL202_SAMPLE_RATE,
    baud: float = BELL202_BAUD,
    amplitude_q15: int = 14000,
    lead_silence_ms: float = 15.0,
    tail_silence_ms: float = 30.0,
    ramp_ms: float = 2.0,
) -> array.array:
    """Synthesize continuous-phase Bell 202 AFSK (1200 Hz mark=1, 2200 Hz space=0) int16 PCM."""
    amp = max(1, min(EAR_SAFE_MAX_Q15, int(amplitude_q15)))
    spb = float(sample_rate) / float(baud)
    n_tone_samples = int(round(len(tones) * spb))
    ramp_n = max(1, int(round(sample_rate * ramp_ms / 1000.0)))
    lead_n = max(0, int(round(sample_rate * lead_silence_ms / 1000.0)))
    tail_n = max(0, int(round(sample_rate * tail_silence_ms / 1000.0)))

    pcm = array.array("h", [0] * (lead_n + n_tone_samples + tail_n))
    phase = 0.0
    two_pi = 2.0 * math.pi
    d_mark = two_pi * BELL202_MARK_HZ / float(sample_rate)
    d_space = two_pi * BELL202_SPACE_HZ / float(sample_rate)

    for i in range(n_tone_samples):
        bit_idx = min(len(tones) - 1, int(i / spb))
        dphi = d_mark if tones[bit_idx] else d_space
        env = 1.0
        if i < ramp_n:
            env = 0.5 * (1.0 - math.cos(math.pi * (i + 1) / ramp_n))
        elif i >= n_tone_samples - ramp_n:
            rem = n_tone_samples - 1 - i
            env = 0.5 * (1.0 - math.cos(math.pi * (rem + 1) / ramp_n))
        val = int(round(amp * env * math.sin(phase)))
        pcm[lead_n + i] = max(-32768, min(32767, val))
        phase += dphi
        if phase >= two_pi:
            phase -= two_pi

    return pcm


def pcm_to_wav_bytes(pcm: Sequence[int], sample_rate: int = BELL202_SAMPLE_RATE) -> bytes:
    arr = pcm if isinstance(pcm, array.array) and pcm.typecode == "h" else array.array("h", pcm)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(arr.tobytes())
    return buf.getvalue()


def wav_bytes_to_pcm(raw_wav: bytes) -> tuple[array.array, int]:
    with wave.open(io.BytesIO(raw_wav), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"Expected 16-bit PCM WAV, got sample width {sw} bytes.")
    arr = array.array("h")
    arr.frombytes(raw)
    if ch == 1:
        return arr, sr
    # Mix multi-channel audio down to mono cleanly
    mono = array.array("h", [0] * (len(arr) // ch))
    for i in range(len(mono)):
        mono[i] = int(sum(arr[i * ch : (i + 1) * ch]) // ch)
    return mono, sr


def inject_awgn(pcm: Sequence[int], *, snr_db: float | None, seed: int = 47) -> array.array:
    arr = array.array("h", pcm)
    if snr_db is None:
        return arr
    # Measure RMS over active burst samples (> 10% peak)
    peak = max((abs(x) for x in arr), default=0)
    if peak == 0:
        return arr
    active = [x for x in arr if abs(x) >= peak * 0.1]
    sig_rms = math.sqrt(sum(float(x) * float(x) for x in active) / max(1, len(active)))
    sigma = sig_rms / (10.0 ** (float(snr_db) / 20.0))
    rng = random.Random(int(seed))
    for i in range(len(arr)):
        val = int(round(arr[i] + rng.gauss(0.0, sigma)))
        arr[i] = max(-32768, min(32767, val))
    return arr


def _decode_hdlc_frames(nrzi_bits: Sequence[int]) -> list[dict[str, Any]]:
    """Deframe HDLC 0x7E flags, unstuff 5-ones zeros, and verify CRC-16/X.25 FCS."""
    frames: list[dict[str, Any]] = []
    in_frame = False
    ones = 0
    cur_bits: list[int] = []

    def _flush() -> None:
        nonlocal cur_bits
        if len(cur_bits) >= 24 and len(cur_bits) % 8 == 0:
            raw = bytearray()
            for i in range(0, len(cur_bits), 8):
                b = 0
                for shift in range(8):
                    b |= (cur_bits[i + shift] & 1) << shift
                raw.append(b)
            payload = bytes(raw[:-2])
            rx_fcs = raw[-2] | (raw[-1] << 8)
            exp_fcs = crc16_x25_fcs(payload)
            if rx_fcs == exp_fcs:
                frames.append({
                    "payload_bytes": payload,
                    "payload_hex": payload.hex(),
                    "payload_text": payload.decode("utf-8", errors="replace"),
                    "fcs_hex": f"0x{rx_fcs:04X}",
                    "fcs_ok": True,
                    "byte_len": len(payload),
                })
        cur_bits = []

    # Canonical 1-counter HDLC state machine:
    #   ones == 5 + '0' -> stuffed zero (discard)
    #   ones == 6 + '0' -> 0x7E flag boundary (strip 6 prefix bits 011111 and flush)
    #   ones >= 7       -> HDLC abort
    for bit in nrzi_bits:
        b = 1 if bit else 0
        if b == 1:
            ones += 1
            if ones >= 7:
                in_frame = False
                cur_bits = []
            elif in_frame and ones <= 5:
                cur_bits.append(1)
        else:
            if ones == 5:
                ones = 0
                continue
            if ones == 6:
                if in_frame:
                    if len(cur_bits) >= 6:
                        cur_bits = cur_bits[:-6]
                    _flush()
                in_frame = True
                cur_bits = []
                ones = 0
                continue
            if ones < 5 and in_frame:
                cur_bits.append(0)
            ones = 0

    return frames


def demodulate_bell202_ax25(
    pcm: Sequence[int],
    *,
    sample_rate: int = BELL202_SAMPLE_RATE,
    baud: float = BELL202_BAUD,
) -> dict[str, Any]:
    """O(N) prefix-sum quadrature matched filter + zero-crossing DPLL Bell 202 AX.25 demodulator."""
    n = len(pcm)
    spb = float(sample_rate) / float(baud)
    win = max(4, int(round(spb)))
    if n < win * 16:
        return {
            "ok": False,
            "frames": [],
            "decoded_count": 0,
            "error": "PCM capture shorter than minimum HDLC frame.",
            **CONSTITUTIONAL_FLAGS,
        }

    two_pi = 2.0 * math.pi
    w_m = two_pi * BELL202_MARK_HZ / float(sample_rate)
    w_s = two_pi * BELL202_SPACE_HZ / float(sample_rate)

    # Prefix sums for exact O(N) sliding 1-bit quadrature I/Q matched filter
    pm_i = [0.0] * (n + 1)
    pm_q = [0.0] * (n + 1)
    ps_i = [0.0] * (n + 1)
    ps_q = [0.0] * (n + 1)

    sm_i = sm_q = ss_i = ss_q = 0.0
    for idx, x_int in enumerate(pcm):
        x = float(x_int)
        am = w_m * idx
        a_s = w_s * idx
        sm_i += x * math.cos(am)
        sm_q += x * math.sin(am)
        ss_i += x * math.cos(a_s)
        ss_q += x * math.sin(a_s)
        pm_i[idx + 1] = sm_i
        pm_q[idx + 1] = sm_q
        ps_i[idx + 1] = ss_i
        ps_q[idx + 1] = ss_q

    m_len = n - win + 1
    disc = [0.0] * m_len
    energy = [0.0] * m_len
    peak_e = 0.0
    for i in range(m_len):
        j = i + win
        mi = pm_i[j] - pm_i[i]
        mq = pm_q[j] - pm_q[i]
        si = ps_i[j] - ps_i[i]
        sq = ps_q[j] - ps_q[i]
        em = mi * mi + mq * mq
        es = si * si + sq * sq
        tot = em + es
        energy[i] = tot
        if tot > peak_e:
            peak_e = tot
        disc[i] = (em - es) / (tot + 1e-9)

    squelch = peak_e * 0.08
    # Zero-crossing DPLL sampling at bit centers
    phase = 0.0
    prev_sign = 1 if disc[0] >= 0.0 else 0
    prev_tone: int | None = None
    nrzi_bits: list[int] = []
    margins: list[float] = []

    for i in range(m_len):
        if energy[i] < squelch:
            phase = 0.0
            prev_tone = None
            continue
        cur_sign = 1 if disc[i] >= 0.0 else 0
        if cur_sign != prev_sign:
            # Pull phase toward half-symbol boundary so next sample lands at bit center
            phase += 0.35 * (0.5 * spb - phase)
            prev_sign = cur_sign
        phase += 1.0
        if phase >= spb:
            phase -= spb
            tone = cur_sign
            if prev_tone is not None:
                nrzi_bits.append(1 if tone == prev_tone else 0)
                margins.append(abs(disc[i]))
            prev_tone = tone

    frames = _decode_hdlc_frames(nrzi_bits)
    clean_frames = [{k: v for k, v in f.items() if k != "payload_bytes"} for f in frames]
    out: dict[str, Any] = {
        "ok": len(clean_frames) > 0,
        "contract": "bell202-ax25-demod/v1.0",
        "modulation": f"Bell 202 CP-AFSK 1200/2200 Hz @ {sample_rate} Hz ({int(baud)} baud, HDLC-NRZI + CRC-16/X.25)",
        "sample_rate_hz": int(sample_rate),
        "baud_rate": float(baud),
        "bits_recovered": len(nrzi_bits),
        "mean_margin": round(sum(margins) / max(1, len(margins)), 4),
        "min_margin": round(min(margins) if margins else 0.0, 4),
        "decoded_count": len(clean_frames),
        "frames": clean_frames,
        **CONSTITUTIONAL_FLAGS,
    }
    raw_hash = json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
    out["receipt_sha384"] = hashlib.sha384(raw_hash).hexdigest()
    return out


def encode_bell202_ax25_burst(
    payload: bytes,
    *,
    lead_flags: int = 8,
    tail_flags: int = 3,
    sample_rate: int = BELL202_SAMPLE_RATE,
    amplitude_q15: int = 14000,
    snr_db: float | None = None,
    seed: int = 47,
    write_wav_path: Path | None = None,
    include_wav_data_uri: bool = False,
) -> dict[str, Any]:
    """Encode payload bytes into a complete Bell 202 AX.25/HDLC-NRZI burst WAV + verify decode."""
    hdlc_bits = encode_hdlc_bits(payload, lead_flags=lead_flags, tail_flags=tail_flags)
    tones = encode_nrzi(hdlc_bits, initial_tone=1)
    pcm = modulate_bell202_pcm(tones, sample_rate=sample_rate, amplitude_q15=amplitude_q15)
    if snr_db is not None:
        pcm = inject_awgn(pcm, snr_db=snr_db, seed=seed)
    raw_wav = pcm_to_wav_bytes(pcm, sample_rate=sample_rate)
    if write_wav_path is not None:
        wp = Path(write_wav_path)
        wp.parent.mkdir(parents=True, exist_ok=True)
        wp.write_bytes(raw_wav)

    verify = demodulate_bell202_ax25(pcm, sample_rate=sample_rate)
    exact_match = any(f.get("payload_hex") == payload.hex() for f in verify.get("frames", []))

    out: dict[str, Any] = {
        "ok": exact_match,
        "contract": "bell202-ax25-burst/v1.0",
        "modulation": f"Bell 202 CP-AFSK 1200 Hz mark / 2200 Hz space @ {sample_rate} Hz (1200 baud, HDLC-NRZI)",
        "payload_hex": payload.hex(),
        "payload_text": payload.decode("utf-8", errors="replace"),
        "fcs_hex": f"0x{crc16_x25_fcs(payload):04X}",
        "lead_flags": int(lead_flags),
        "tail_flags": int(tail_flags),
        "bit_count": len(hdlc_bits),
        "sample_rate_hz": int(sample_rate),
        "samples": len(pcm),
        "duration_ms": round(len(pcm) * 1000.0 / float(sample_rate), 2),
        "snr_db": snr_db,
        "loopback_verified": exact_match,
        "loopback_mean_margin": verify.get("mean_margin"),
        "wav_path": str(write_wav_path) if write_wav_path else None,
        "wav_bytes": len(raw_wav),
        "wav_sha384": hashlib.sha384(raw_wav).hexdigest()[:32],
        **CONSTITUTIONAL_FLAGS,
    }
    if include_wav_data_uri:
        out["wav_data_uri"] = "data:audio/wav;base64," + base64.b64encode(raw_wav).decode("ascii")
    out["receipt_sha384"] = hashlib.sha384(
        json.dumps({k: v for k, v in out.items() if k != "wav_data_uri"}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return out


def synthesize_bell202_chime(
    preset: str = "bell202",
    *,
    text: str | None = None,
    out_wav: Path | None = None,
    play: bool = False,
    amplitude_q15: int | None = None,
) -> dict[str, Any]:
    """Generate a real decodable ear-safe Bell 202 chime burst WAV and optionally play via PipeWire."""
    spec = CHIME_PRESETS.get(preset.lower())
    if spec is None:
        raise ValueError(f"Unknown Bell 202 preset {preset!r}. Choose from: {', '.join(sorted(CHIME_PRESETS))}")

    amp = int(amplitude_q15) if amplitude_q15 is not None else int(spec["amplitude_q15"])
    amp = max(1, min(EAR_SAFE_MAX_Q15, amp))
    target_wav = Path(out_wav) if out_wav is not None else Path(f"/tmp/bell202_chime_{preset.lower()}.wav")

    if text is not None or spec["mode"] == "ax25":
        payload = text.encode("utf-8") if text is not None else bytes(spec["payload"])
        res = encode_bell202_ax25_burst(
            payload,
            lead_flags=int(spec.get("lead_flags", 4)),
            tail_flags=int(spec.get("tail_flags", 2)),
            amplitude_q15=amp,
            write_wav_path=target_wav,
        )
    else:
        from .gem_lcb_full_stack import run_bell202_burst_modem

        res = run_bell202_burst_modem(
            frames=spec["frames"],
            lead_mark_bits=int(spec.get("lead_mark_bits", 12)),
            tail_mark_bits=int(spec.get("tail_mark_bits", 6)),
            snr_db=None,
            amplitude_q15=amp,
            write_wav_path=target_wav,
        )

    played_via: str | None = None
    if play:
        played_via = play_wav_file(target_wav)

    res["preset"] = preset.lower()
    res["description"] = spec["description"]
    res["played"] = played_via is not None
    res["played_via"] = played_via
    return res


def play_wav_file(wav_path: Path) -> str | None:
    """Play a WAV file safely via local PipeWire (pw-play / paplay / aplay)."""
    player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
    if not player:
        return None
    subprocess.run([player, str(wav_path)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return Path(player).name


def parse_lcb_frames_spec(spec: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for chunk in spec.split(","):
        toks = chunk.strip().split()
        if len(toks) == 2:
            out.append((int(toks[0], 16) & 0xFF, int(toks[1], 16) & 0xFF))
    if not out:
        raise ValueError(f"No valid hex byte pairs found in {spec!r} (expected e.g. '63 71, 1E A5')")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bell202-burst",
        description="Nuclide Research ||| Bell 202 1200-Baud CP-AFSK Burst Studio (AX.25/HDLC + Native C99 LCB 8b/6b)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_enc = sub.add_parser("encode", help="Encode text/hex payload into a Bell 202 AX.25/HDLC burst WAV")
    p_enc.add_argument("--text", default="NUCLIDE ||| BELL 202 BURST", help="UTF-8 payload text")
    p_enc.add_argument("--hex", dest="hex_payload", default=None, help="Raw hex payload (overrides --text)")
    p_enc.add_argument("--lead-flags", type=int, default=8)
    p_enc.add_argument("--tail-flags", type=int, default=3)
    p_enc.add_argument("--snr", type=float, default=None, help="Optional AWGN SNR in dB")
    p_enc.add_argument("--amp", type=int, default=14000, help="Q15 amplitude (capped <= 29000)")
    p_enc.add_argument("--out", default="/tmp/bell202_ax25_burst.wav")
    p_enc.add_argument("--play", action="store_true")
    p_enc.add_argument("--json", action="store_true")

    p_dec = sub.add_parser("decode", help="Decode a Bell 202 AX.25/HDLC burst WAV")
    p_dec.add_argument("--in", dest="in_wav", required=True)
    p_dec.add_argument("--json", action="store_true")

    p_lcb = sub.add_parser("lcb", help="Run native 0-libc C99 LCB 8b/6b Bell 202 1200-baud burst modem")
    p_lcb.add_argument("--frames", default="63 71, 1E A5, 6A A5, 1E A6, 6A 65")
    p_lcb.add_argument("--snr", type=float, default=18.0)
    p_lcb.add_argument("--clean", action="store_true", help="Disable AWGN noise")
    p_lcb.add_argument("--corrupt-idx", type=int, default=None)
    p_lcb.add_argument("--out", default="/tmp/bell202_lcb_burst.wav")
    p_lcb.add_argument("--play", action="store_true")
    p_lcb.add_argument("--json", action="store_true")

    p_ch = sub.add_parser("chime", help="Synthesize and optionally play a Bell 202 telemetry chime preset")
    p_ch.add_argument("--preset", default="bell202", choices=sorted(CHIME_PRESETS.keys()))
    p_ch.add_argument("--text", default=None, help="Optional custom UTF-8 burst text")
    p_ch.add_argument("--out", default=None)
    p_ch.add_argument("--play", action="store_true")
    p_ch.add_argument("--json", action="store_true")

    p_lb = sub.add_parser("loopback", help="Run full Bell 202 AX.25 + C99 LCB AWGN & arbitrary-offset sync verification")
    p_lb.add_argument("--play", action="store_true")
    p_lb.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "encode":
        payload = bytes.fromhex(args.hex_payload) if args.hex_payload else args.text.encode("utf-8")
        res = encode_bell202_ax25_burst(
            payload,
            lead_flags=args.lead_flags,
            tail_flags=args.tail_flags,
            amplitude_q15=args.amp,
            snr_db=args.snr,
            write_wav_path=Path(args.out),
        )
        if args.play:
            res["played_via"] = play_wav_file(Path(args.out))
        print(json.dumps(res, indent=2) if args.json else f"Bell 202 AX.25 burst -> {args.out} ({res['duration_ms']} ms, FCS={res['fcs_hex']}, verified={res['loopback_verified']})")
        return 0 if res["ok"] else 1

    if args.cmd == "decode":
        pcm, sr = wav_bytes_to_pcm(Path(args.in_wav).read_bytes())
        res = demodulate_bell202_ax25(pcm, sample_rate=sr)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Decoded {res['decoded_count']} Bell 202 AX.25 frame(s) @ {sr} Hz:")
            for idx, fr in enumerate(res["frames"]):
                print(f"  [{idx}] FCS={fr['fcs_hex']} OK | {fr['payload_text']!r}")
        return 0 if res["ok"] else 1

    if args.cmd == "lcb":
        from .gem_lcb_full_stack import run_bell202_burst_modem

        frames = parse_lcb_frames_spec(args.frames)
        res = run_bell202_burst_modem(
            frames=frames,
            snr_db=(None if args.clean else args.snr),
            corrupt_frame_idx=args.corrupt_idx,
            write_wav_path=Path(args.out),
        )
        if args.play:
            res["played_via"] = play_wav_file(Path(args.out))
        print(json.dumps(res, indent=2) if args.json else f"Bell 202 C99 LCB burst -> {args.out} ({res['duration_ms']} ms, {res['frames_exact_recovered']}/{res['frames_sent']} exact, final={res['final_state']})")
        return 0 if res["ok"] else 1

    if args.cmd == "chime":
        res = synthesize_bell202_chime(
            args.preset,
            text=args.text,
            out_wav=(Path(args.out) if args.out else None),
            play=args.play,
        )
        print(json.dumps(res, indent=2) if args.json else f"Bell 202 chime [{res['preset']}] -> {res['wav_path']} ({res['duration_ms']} ms, played={res['played']})")
        return 0 if res["ok"] else 1

    if args.cmd == "loopback":
        from .gem_lcb_full_stack import run_bell202_burst_modem, run_bell202_open_air_sync

        ax_clean = encode_bell202_ax25_burst(b"NUCLIDE|||BELL202:1200BAUD:LOOPBACK", snr_db=None, write_wav_path=Path("/tmp/bell202_loopback_ax25.wav"))
        ax_noisy = encode_bell202_ax25_burst(b"NUCLIDE|||BELL202:1200BAUD:AWGN12DB", snr_db=12.0)
        lcb_burst = run_bell202_burst_modem(snr_db=14.0, write_wav_path=Path("/tmp/bell202_loopback_lcb.wav"))
        lcb_fault = run_bell202_burst_modem(snr_db=18.0, corrupt_frame_idx=1)
        lcb_sync = run_bell202_open_air_sync(0x1E, 0xA5, lead_silence_samples=1777, snr_db=12.0)
        if args.play:
            play_wav_file(Path("/tmp/bell202_loopback_lcb.wav"))
        summary = {
            "ok": bool(
                ax_clean["ok"]
                and ax_noisy["ok"]
                and lcb_burst["frames_exact_recovered"] == 5
                and lcb_fault["frames"][1]["next_state"] == "FAIL_CLOSED"
                and lcb_sync["ok"]
                and lcb_sync["offset_error_samples"] <= 2
            ),
            "ax25_clean_verified": ax_clean["loopback_verified"],
            "ax25_awgn_12db_verified": ax_noisy["loopback_verified"],
            "lcb_c99_awgn_14db_recovered": f"{lcb_burst['frames_exact_recovered']}/{lcb_burst['frames_sent']}",
            "lcb_c99_1bit_fault_state": lcb_fault["frames"][1]["next_state"],
            "lcb_c99_sliding_sync_offset_err": lcb_sync["offset_error_samples"],
            "ax25_wav": ax_clean["wav_path"],
            "lcb_wav": lcb_burst["wav_path"],
            **CONSTITUTIONAL_FLAGS,
        }
        print(json.dumps(summary, indent=2) if args.json else f"Bell 202 Loopback Suite: ok={summary['ok']} | AX.25 clean={summary['ax25_clean_verified']} AWGN12dB={summary['ax25_awgn_12db_verified']} | C99 LCB={summary['lcb_c99_awgn_14db_recovered']} sync_err={summary['lcb_c99_sliding_sync_offset_err']} samples")
        return 0 if summary["ok"] else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
