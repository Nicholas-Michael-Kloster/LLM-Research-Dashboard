"""AI-Native Kildall-FlexOS Unified OS Spine for GEM.

Unifies GEM's clean-room Digital Research kernel stack (CP/M · MP/M · Concurrent
CP/M-86 · FlexOS 286/386 · GEM AES/VDI) with GEM's 9-Law Spatial Shell, native
Rome OS compartment, and the read-only primary-source Digital Research FTS5
corpus (`/media/cowboy/research/GEM/analysis/cpm-family/corpus_fts5.sqlite`)
under one deterministic, capability-gated, SHA-384-sealed AI Syscall ABI:

  - FlexOS 16-bit `RWEDMask` capability lattice with deflationary `A_REDUCE`
    monotonicity (`mask_{t+1} = mask_t & keep_mask`; never escalates).
  - FlexOS `FlexOSAsyncEngine` bounded 64-slot ASR + 31-bit EVB async AI task
    kernel (Halbwachs synchronous preemption & O(1) cancel of stochastic LLM ops).
  - FlexOS `FlexOSNetV86Engine` `sm:` shared-memory slot enforced by `mid == 0`
    locality firewall (`DRI_ERR_SM_REMOTE_DENIED = -61` for remote mid != 0).
  - FlexOS `DriverManager` (`avx512:`, `vulkan0:`, `kvm8086:`, `agy_net:`,
    `tiny_zoe:`) and `pi:` `A_NODESCT` non-destructive telemetry pipe.
  - Zero-token read-only primary-source oracle across 10,995 indexed pages of
    CP/M, MP/M, Concurrent CP/M-86, CP/M-68K, and CP/M-8000 manuals (graceful
    offline fallback when the research drive is unmounted).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Callable, Mapping

from .ccpm_kernel import (
    RTMKernel,
    RWEDMask,
    canonical_sha384,
    constitutional_metadata,
)
from .flexos_drivers import (
    A_NODESCT,
    DRI_ERR_REDUCED_ACCESS,
    DRI_MAX_ASRS,
    DRI_OK,
    DriverManager,
    FlexOSAsyncEngine,
    PipeManager,
)
from .flexos_pillars_11_12 import (
    DRI_ERR_SM_REMOTE_DENIED,
    FlexOSNetV86Engine,
)
from .cern_interlock import (
    OneHotSafeFSM,
    PostMortemFreezeRing,
    ResonantTriggerVeto,
    TripleModularVoter,
    WupperReorderBuffer,
)
from .spatial_layout import evaluate_spatial_layout, resolve_ai_intent
from .gem_sync_guard import (
    check_gui_code_drift,
    emit_live_sync_snapshot,
    install_git_sync_hooks,
    is_training_path_protected,
    read_git_head_info,
)

AI_OS_SPINE_CONTRACT: str = "gem-kildall-flexos-cern-timi-ai-spine/v4.0"

DEFAULT_DRI_ARCHIVE_ROOT: Path = Path("/media/cowboy/research/GEM")
DEFAULT_CORPUS_FTS_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "cpm-family" / "corpus_fts5.sqlite"
DEFAULT_BDOS_MATRIX_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "cpm-family" / "specs" / "bdos_matrix.json"
DEFAULT_INT_E0_MATRIX_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "ccpm86-1.0" / "int_e0_matrix.json"
DEFAULT_CERN_BOUTIQUE_ROOT: Path = Path("/media/cowboy/research/CERN/Boutique")
DEFAULT_CERN_INVENTORY_PATH: Path = DEFAULT_CERN_BOUTIQUE_ROOT / "11-catalogue" / "inventory.jsonl"
DEFAULT_CERN_VERIFY_PATH: Path = DEFAULT_CERN_BOUTIQUE_ROOT / "11-catalogue" / "verification.json"
DEFAULT_IBM_RE_ROOT: Path = Path("/media/cowboy/research/IBM-RE")
DEFAULT_IBM_RE_RESEARCH_DIR: Path = DEFAULT_IBM_RE_ROOT / "research"

# Clean-room FELIX-inspired AI E-Link chunk framing constants (11-bit E-link + 32-bit trailer)
FELIX_MAX_ELINK: int = 2047
FELIX_SEQNR_MOD: int = 32  # 5-bit sequence counter per E-link
FELIX_CHUNK_TYPES: dict[str, int] = {
    "NULLFILL": 0,
    "FIRST": 1,
    "LAST": 2,
    "BOTH": 3,
    "MIDDLE": 4,
    "TIMEOUT": 5,
    "OUTOFBAND": 7,
}
_FELIX_TRAILER_BUSY: int = 1 << 25
_FELIX_TRAILER_CRCERR: int = 1 << 26
_FELIX_TRAILER_ERROR: int = 1 << 27
_FELIX_TRAILER_TRUNC: int = 1 << 28


def _crc16_ccitt(data: bytes) -> int:
    """Clean-room CRC-16/CCITT-FALSE checksum for per-chunk E-link integrity."""
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


class FelixAiElinkBus:
    """Clean-room FELIX-inspired multiplexed AI streaming bus with 32-bit chunk trailers.

    Supports up to 2,048 logical AI/Sister/Model E-link channels (`0..2047`),
    5-bit per-channel sequence tracking, `FIRST/MIDDLE/LAST/BOTH/TIMEOUT/OUTOFBAND`
    reassembly, CRC-16 integrity verification, and bounded circular ring XOFF
    backpressure (`BUSY` bit asserted when ring occupancy >= 75%).
    """

    def __init__(self, *, ring_capacity: int = 128) -> None:
        self._capacity = max(8, int(ring_capacity))
        self._ring: list[dict[str, Any]] = []
        self._oob_queue: list[dict[str, Any]] = []
        self._reassembly: dict[int, bytearray] = {}
        self._seqnr: dict[int, int] = {}
        self._chunks_sent = 0
        self._messages_reassembled = 0
        self._wraps = 0
        self._full_occurred = False
        self._trunc_count = 0
        self._err_count = 0
        self._crcerr_count = 0

    def _pack_trailer32(
        self,
        *,
        length: int,
        chunk_type_code: int,
        busy: bool = False,
        crcerr: bool = False,
        err: bool = False,
        trunc: bool = False,
    ) -> int:
        word = (int(length) & 0xFFFF) | ((int(chunk_type_code) & 0x07) << 29)
        if busy:
            word |= _FELIX_TRAILER_BUSY
        if crcerr:
            word |= _FELIX_TRAILER_CRCERR
        if err:
            word |= _FELIX_TRAILER_ERROR
        if trunc:
            word |= _FELIX_TRAILER_TRUNC
        return word

    def send_chunk(
        self,
        *,
        elink: int,
        payload: bytes,
        chunk_type: str = "BOTH",
        trunc: bool = False,
        err: bool = False,
        corrupt_crc_for_test: bool = False,
    ) -> dict[str, Any]:
        ch = int(elink)
        if ch < 0 or ch > FELIX_MAX_ELINK:
            return {"ok": False, "error": f"E-link {ch} out of 11-bit range [0, {FELIX_MAX_ELINK}]"}
        ctype_key = str(chunk_type or "BOTH").strip().upper()
        if ctype_key not in FELIX_CHUNK_TYPES:
            return {"ok": False, "error": f"Invalid chunk_type {chunk_type!r}"}

        seq = self._seqnr.get(ch, 0)
        self._seqnr[ch] = (seq + 1) % FELIX_SEQNR_MOD
        crc_calc = _crc16_ccitt(payload)
        crc_wire = (crc_calc ^ 0x00FF) if corrupt_crc_for_test else crc_calc
        crcerr = crc_wire != crc_calc
        busy = len(self._ring) >= int(self._capacity * 0.75)

        if trunc:
            self._trunc_count += 1
        if err:
            self._err_count += 1
        if crcerr:
            self._crcerr_count += 1

        trailer = self._pack_trailer32(
            length=len(payload),
            chunk_type_code=FELIX_CHUNK_TYPES[ctype_key],
            busy=busy,
            crcerr=crcerr,
            err=err,
            trunc=trunc,
        )
        self._chunks_sent += 1

        # Out-of-band fast-bypass signals jump ahead of bulk data chunks
        if ctype_key in ("OUTOFBAND", "TIMEOUT"):
            msg = {
                "elink": ch,
                "seqnr": seq,
                "chunk_type": ctype_key,
                "trailer32_hex": f"0x{trailer:08x}",
                "crc16_hex": f"0x{crc_wire:04x}",
                "busy": busy,
                "crcerr": crcerr,
                "err": err,
                "trunc": trunc,
                "text": payload.decode("utf-8", errors="replace"),
            }
            self._oob_queue.append(msg)
            return {"ok": True, "completed": True, "out_of_band": True, **msg}

        completed_bytes: bytes | None = None
        if ctype_key == "BOTH":
            self._reassembly.pop(ch, None)
            completed_bytes = payload
        elif ctype_key == "FIRST":
            self._reassembly[ch] = bytearray(payload)
        elif ctype_key == "MIDDLE":
            self._reassembly.setdefault(ch, bytearray()).extend(payload)
        elif ctype_key == "LAST":
            buf = self._reassembly.pop(ch, bytearray())
            buf.extend(payload)
            completed_bytes = bytes(buf)

        if completed_bytes is not None:
            if len(self._ring) >= self._capacity:
                self._ring.pop(0)
                self._wraps += 1
                self._full_occurred = True
            self._messages_reassembled += 1
            self._ring.append({
                "elink": ch,
                "seqnr": seq,
                "chunk_type": ctype_key,
                "trailer32_hex": f"0x{trailer:08x}",
                "crc16_hex": f"0x{crc_wire:04x}",
                "busy": busy,
                "crcerr": crcerr,
                "err": err,
                "trunc": trunc,
                "bytes": len(completed_bytes),
                "text": completed_bytes.decode("utf-8", errors="replace"),
            })

        return {
            "ok": True,
            "elink": ch,
            "seqnr": seq,
            "chunk_type": ctype_key,
            "completed": completed_bytes is not None,
            "trailer32_hex": f"0x{trailer:08x}",
            "crc16_hex": f"0x{crc_wire:04x}",
            "busy": busy,
            "crcerr": crcerr,
            "trunc": trunc,
        }

    def recv_message(self, *, elink_filter: int | None = None) -> dict[str, Any] | None:
        """Pop the next out-of-band signal first, else next reassembled message."""
        for q in (self._oob_queue, self._ring):
            for idx, item in enumerate(q):
                if elink_filter is None or int(item["elink"]) == int(elink_filter):
                    return q.pop(idx)
        return None

    def stats(self) -> dict[str, Any]:
        occ = len(self._ring)
        return {
            "ring_capacity": self._capacity,
            "ring_occupancy": occ,
            "oob_pending": len(self._oob_queue),
            "busy_xoff_asserted": occ >= int(self._capacity * 0.75),
            "active_elinks": len(self._seqnr),
            "chunks_sent": self._chunks_sent,
            "messages_reassembled": self._messages_reassembled,
            "buffer_wraps": self._wraps,
            "full_occurred": self._full_occurred,
            "trunc_count": self._trunc_count,
            "err_count": self._err_count,
            "crcerr_count": self._crcerr_count,
        }


# Clean-room CERN ftools-inspired DC-balanced 8b/10b framing (IEEE 802.3 K-symbols)
K_SYMBOL_CODES: dict[str, tuple[int, int, int]] = {
    # name -> (placeholder_code, rd_neg_10b, rd_pos_10b)
    "SOC": (0x100, 0b0011111000, 0b1100000111),    # K28.7
    "EOC": (0x200, 0b1011101000, 0b0100010111),    # K29.7
    "COMMA": (0x300, 0b0011111010, 0b1100000101),  # K28.5
    "SOB": (0x400, 0b0011111001, 0b1100000110),    # K28.1
    "EOB": (0x500, 0b0011110101, 0b1100001010),    # K28.2
}


def _max_bit_run_10(word: int) -> int:
    bits = f"{word & 0x3FF:010b}"
    best = 1
    cur = 1
    for i in range(1, 10):
        if bits[i] == bits[i - 1]:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 1
    return best


def _build_dc_balanced_8b10b_tables() -> tuple[list[tuple[int, int]], dict[int, int]]:
    """Construct a clean-room disjoint DC-balanced 8b/10b codebook (max run <= 4 for all data)."""
    reserved: set[int] = set()
    decode_map: dict[int, int] = {}
    for code, w_neg, w_pos in K_SYMBOL_CODES.values():
        reserved.add(w_neg)
        reserved.add(w_pos)
        decode_map[w_neg] = code
        decode_map[w_pos] = code

    neutral: list[tuple[int, int]] = []
    paired: list[tuple[int, int]] = []
    seen_pairs: set[int] = set()
    for w in range(1024):
        if w in reserved or _max_bit_run_10(w) > 4:
            continue
        ones = bin(w).count("1")
        if ones == 5:
            neutral.append((w, w))
        elif ones == 6:
            comp = (~w) & 0x3FF
            if comp not in reserved and comp not in seen_pairs and _max_bit_run_10(comp) <= 4:
                seen_pairs.add(w)
                seen_pairs.add(comp)
                # For rd=-1 emit disp=+2 (6 ones); for rd=+1 emit disp=-2 (4 ones)
                paired.append((w, comp))

    entries = (neutral + paired)[:256]
    assert len(entries) == 256
    for byte_val, (w_neg, w_pos) in enumerate(entries):
        decode_map[w_neg] = byte_val
        decode_map[w_pos] = byte_val
    return entries, decode_map


_ENC_8B10B_TABLE, _DEC_8B10B_MAP = _build_dc_balanced_8b10b_tables()


class Encoder8b10bFraming:
    """Clean-room DC-balanced 8b/10b line-code framing inspired by CERN ftools Encoder8b10b."""

    def __init__(self) -> None:
        self.frames_encoded = 0
        self.frames_decoded = 0
        self.decode_errors = 0

    def encode_frame(self, payload: bytes, *, wrap_soc_eoc: bool = True) -> dict[str, Any]:
        rd = -1
        symbols: list[int] = []
        raw_seq: list[int] = []
        if wrap_soc_eoc:
            raw_seq.append(K_SYMBOL_CODES["COMMA"][0])
            raw_seq.append(K_SYMBOL_CODES["SOC"][0])
        raw_seq.extend(int(b) for b in payload)
        if wrap_soc_eoc:
            raw_seq.append(K_SYMBOL_CODES["EOC"][0])

        k_lookup = {code: (wn, wp) for code, wn, wp in K_SYMBOL_CODES.values()}
        rd_trace: list[int] = []
        for sym in raw_seq:
            if sym in k_lookup:
                w_neg, w_pos = k_lookup[sym]
            else:
                w_neg, w_pos = _ENC_8B10B_TABLE[sym & 0xFF]
            w = w_neg if rd < 0 else w_pos
            ones = bin(w).count("1")
            rd += (2 * ones - 10)
            symbols.append(w)
            rd_trace.append(rd)

        self.frames_encoded += 1
        max_abs_rd = max((abs(x) for x in rd_trace), default=0)
        return {
            "ok": max_abs_rd <= 1,
            "symbol_count": len(symbols),
            "symbols_hex": [f"0x{s:03x}" for s in symbols],
            "symbols": symbols,
            "final_rd": rd,
            "max_abs_rd": max_abs_rd,
            "dc_balanced": max_abs_rd <= 1,
        }

    def decode_frame(self, symbols: list[int]) -> dict[str, Any]:
        out_bytes = bytearray()
        k_events: list[str] = []
        k_rev = {code: name for name, (code, _, _) in K_SYMBOL_CODES.items()}
        for idx, sym in enumerate(symbols):
            val = _DEC_8B10B_MAP.get(int(sym) & 0x3FF)
            if val is None:
                self.decode_errors += 1
                return {"ok": False, "error": f"Invalid 10-bit codeword 0x{int(sym):03x} at index {idx}", "err_index": idx}
            if val >= 0x100:
                k_events.append(k_rev.get(val, f"K_{val:03x}"))
            else:
                out_bytes.append(val)
        self.frames_decoded += 1
        return {
            "ok": True,
            "payload_bytes": len(out_bytes),
            "text": out_bytes.decode("utf-8", errors="replace"),
            "control_symbols": k_events,
        }

    def stats(self) -> dict[str, Any]:
        return {
            "frames_encoded": self.frames_encoded,
            "frames_decoded": self.frames_decoded,
            "decode_errors": self.decode_errors,
        }


class FlxSequenceChecker:
    """Clean-room FELIX L1ID / ECR / 5-bit seqnr / chunk-FSM verifier inspired by FlxChecker.h."""

    def __init__(self) -> None:
        self._expected_seqnr: dict[int, int] = {}
        self._expected_l1id: dict[int, int] = {}
        self._current_ecr: dict[int, int] = {}
        self._in_multi: dict[int, bool] = {}
        self.chunks_checked = 0
        self.seqnr_errors = 0
        self.l1id_errors = 0
        self.fsm_errors = 0
        self.crc_errors = 0

    def check_chunk(
        self,
        *,
        elink: int,
        seqnr: int,
        chunk_type: str,
        l1id: int | None = None,
        ecr: int | None = None,
        crc_ok: bool = True,
    ) -> dict[str, Any]:
        ch = int(elink) & 0x7FF
        s = int(seqnr) % FELIX_SEQNR_MOD
        ctype = str(chunk_type or "BOTH").strip().upper()
        errors: list[str] = []

        if ch in self._expected_seqnr and self._expected_seqnr[ch] != s:
            self.seqnr_errors += 1
            errors.append(f"seqnr_mismatch:expected={self._expected_seqnr[ch]},got={s}")
        self._expected_seqnr[ch] = (s + 1) % FELIX_SEQNR_MOD

        in_m = self._in_multi.get(ch, False)
        if ctype == "BOTH":
            if in_m:
                self.fsm_errors += 1
                errors.append("chunk_fsm:BOTH_while_in_multi_chunk")
            self._in_multi[ch] = False
        elif ctype == "FIRST":
            if in_m:
                self.fsm_errors += 1
                errors.append("chunk_fsm:FIRST_without_prior_LAST")
            self._in_multi[ch] = True
        elif ctype == "MIDDLE":
            if not in_m:
                self.fsm_errors += 1
                errors.append("chunk_fsm:orphan_MIDDLE")
        elif ctype == "LAST":
            if not in_m:
                self.fsm_errors += 1
                errors.append("chunk_fsm:orphan_LAST")
            self._in_multi[ch] = False
        elif ctype not in ("OUTOFBAND", "TIMEOUT", "NULLFILL"):
            self.fsm_errors += 1
            errors.append(f"chunk_fsm:unknown_type:{ctype}")

        if l1id is not None:
            l1 = int(l1id) & 0xFFFFFF
            ecr_val = int(ecr) & 0xFF if ecr is not None else self._current_ecr.get(ch, 0)
            prev_ecr = self._current_ecr.get(ch)
            if prev_ecr is not None and ecr_val != prev_ecr:
                # Event Counter Reset (ECR) cleanly resets L1ID expectation to 0
                self._expected_l1id[ch] = 0
            self._current_ecr[ch] = ecr_val
            if ch in self._expected_l1id and self._expected_l1id[ch] != l1:
                self.l1id_errors += 1
                errors.append(f"l1id_mismatch:expected={self._expected_l1id[ch]},got={l1}")
            self._expected_l1id[ch] = (l1 + 1) & 0xFFFFFF

        if not crc_ok:
            self.crc_errors += 1
            errors.append("crc16_mismatch")

        self.chunks_checked += 1
        return {
            "ok": len(errors) == 0,
            "elink": ch,
            "seqnr": s,
            "chunk_type": ctype,
            "errors": errors,
            "stats": self.stats(),
        }

    def stats(self) -> dict[str, Any]:
        return {
            "chunks_checked": self.chunks_checked,
            "seqnr_errors": self.seqnr_errors,
            "l1id_errors": self.l1id_errors,
            "fsm_errors": self.fsm_errors,
            "crc_errors": self.crc_errors,
            "tracked_elinks": len(self._expected_seqnr),
        }


# Clean-room IEEE 1149.1 16-state JTAG TAP FSM (inspired by CERN ftools JtagSequence.h)
_JTAG_TAP_TRANSITIONS: dict[str, tuple[str, str]] = {
    # state -> (next_if_tms_0, next_if_tms_1)
    "TEST_LOGIC_RESET": ("RUN_TEST_IDLE", "TEST_LOGIC_RESET"),
    "RUN_TEST_IDLE": ("RUN_TEST_IDLE", "SELECT_DR_SCAN"),
    "SELECT_DR_SCAN": ("CAPTURE_DR", "SELECT_IR_SCAN"),
    "CAPTURE_DR": ("SHIFT_DR", "EXIT1_DR"),
    "SHIFT_DR": ("SHIFT_DR", "EXIT1_DR"),
    "EXIT1_DR": ("PAUSE_DR", "UPDATE_DR"),
    "PAUSE_DR": ("PAUSE_DR", "EXIT2_DR"),
    "EXIT2_DR": ("SHIFT_DR", "UPDATE_DR"),
    "UPDATE_DR": ("RUN_TEST_IDLE", "SELECT_DR_SCAN"),
    "SELECT_IR_SCAN": ("CAPTURE_IR", "TEST_LOGIC_RESET"),
    "CAPTURE_IR": ("SHIFT_IR", "EXIT1_IR"),
    "SHIFT_IR": ("SHIFT_IR", "EXIT1_IR"),
    "EXIT1_IR": ("PAUSE_IR", "UPDATE_IR"),
    "PAUSE_IR": ("PAUSE_IR", "EXIT2_IR"),
    "EXIT2_IR": ("SHIFT_IR", "UPDATE_IR"),
    "UPDATE_IR": ("RUN_TEST_IDLE", "SELECT_DR_SCAN"),
}


class JtagTapVerifier:
    """Clean-room IEEE 1149.1 16-state JTAG TAP controller & I/D scan sequence parser."""

    def __init__(self) -> None:
        self.state: str = "TEST_LOGIC_RESET"
        self.steps: int = 0

    def step_tms(self, tms_bits: list[int]) -> dict[str, Any]:
        trace: list[str] = [self.state]
        for bit in tms_bits:
            b = 1 if int(bit) else 0
            self.state = _JTAG_TAP_TRANSITIONS[self.state][b]
            self.steps += 1
            trace.append(self.state)
        return {"ok": True, "state": self.state, "steps": self.steps, "trace": trace}

    def verify_5_ones_reset_invariant(self) -> bool:
        """Exhaustively check that 5 consecutive TMS=1 cycles reset ALL 16 TAP states."""
        for start in _JTAG_TAP_TRANSITIONS:
            st = start
            for _ in range(5):
                st = _JTAG_TAP_TRANSITIONS[st][1]
            if st != "TEST_LOGIC_RESET":
                return False
        return True

    def parse_sequence(self, text: str) -> dict[str, Any]:
        """Parse JtagSequence-format lines (`I|i|D|d <nbits> <hex_bytes...>`)."""
        records: list[dict[str, Any]] = []
        for lineno, raw in enumerate(str(text or "").splitlines(), 1):
            ln = raw.strip()
            if not ln or ln.startswith("#"):
                continue
            parts = ln.split()
            if len(parts) < 3:
                return {"ok": False, "error": f"Line {lineno}: expected '<I|i|D|d> <nbits> <hex...>'", "records": records}
            kind = parts[0]
            if kind not in ("I", "i", "D", "d"):
                return {"ok": False, "error": f"Line {lineno}: invalid record tag {kind!r}", "records": records}
            try:
                nbits = int(parts[1])
                raw_bytes = [int(tok, 16) for tok in parts[2:]]
            except ValueError as exc:
                return {"ok": False, "error": f"Line {lineno}: parse error ({exc})", "records": records}
            need_bytes = (nbits + 7) // 8
            if nbits <= 0 or len(raw_bytes) != need_bytes or any(b < 0 or b > 0xFF for b in raw_bytes):
                return {
                    "ok": False,
                    "error": f"Line {lineno}: bit/byte width mismatch (nbits={nbits}, need={need_bytes}, got={len(raw_bytes)})",
                    "records": records,
                }
            records.append({
                "is_instruction": kind in ("I", "i"),
                "read_tdi": kind in ("I", "D"),
                "nbits": nbits,
                "hex_bytes": [f"0x{b:02x}" for b in raw_bytes],
            })
        return {"ok": True, "string_count": len(records), "records": records}


# Clean-room IBM AS/400 TIMI (Technology-Independent Machine Interface) Typed Object Store
TIMI_OBJECT_TYPES: dict[str, tuple[str, ...]] = {
    "*MODEL": ("inspect", "evaluate", "route"),
    "*SESSION": ("inspect", "append_receipt", "verify_chain"),
    "*WORKSPACE": ("inspect", "activate", "sync"),
    "*PROOF": ("inspect", "verify"),  # Strictly immutable: no write/delete methods allowed
    "*CORPUS": ("inspect", "query"),  # Strictly read-only archive object
    "*STREAM": ("inspect", "send", "recv"),
}

TIMI_AUTHORITIES: dict[str, int] = {
    "*EXCLUDE": 0,
    "*OBJOPR": 1,
    "*USE": 2,
    "*CHANGE": 3,
    "*ALL": 4,
}


@dataclass
class TimiObject:
    """Single-level-store typed capability object inspired by IBM System/38 & AS/400 TIMI."""

    name: str
    obj_type: str  # Must be in TIMI_OBJECT_TYPES
    owner_pid: int
    rwed_mask: int
    immutable: bool
    metadata: dict[str, Any]
    authorities: dict[int, str] | None = None
    header_sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "obj_type": self.obj_type,
            "allowed_ops": list(TIMI_OBJECT_TYPES.get(self.obj_type, ())),
            "owner_pid": self.owner_pid,
            "rwed_hex": f"0x{self.rwed_mask:04x}",
            "immutable": self.immutable,
            "authorities": {str(k): v for k, v in (self.authorities or {}).items()},
            "metadata": dict(self.metadata),
            "header_sha384": self.header_sha384,
        }


class TimiObjectStore:
    """Capability-tagged typed object store with IBM AS/400 object-level authority matrix."""

    def __init__(self) -> None:
        self._objects: dict[str, TimiObject] = {}

    def create(
        self,
        *,
        name: str,
        obj_type: str,
        owner_pid: int,
        rwed_mask: int,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = str(name or "").strip()
        otype = str(obj_type or "").strip().upper()
        if not key or len(key) > 64:
            return {"ok": False, "error": "Object name must be 1..64 characters"}
        if otype not in TIMI_OBJECT_TYPES:
            return {"ok": False, "error": f"Unknown TIMI object type: {otype!r}"}
        immutable = otype in ("*PROOF", "*CORPUS")
        meta = dict(metadata or {})
        hdr = canonical_sha384({"name": key, "obj_type": otype, "owner_pid": int(owner_pid), "immutable": immutable, "metadata": meta})
        auths = {int(owner_pid): "*USE" if immutable else "*ALL"}
        obj = TimiObject(
            name=key,
            obj_type=otype,
            owner_pid=int(owner_pid),
            rwed_mask=int(rwed_mask) & 0x0FFF,
            immutable=immutable,
            metadata=meta,
            authorities=auths,
            header_sha384=hdr,
        )
        self._objects[key] = obj
        return {"ok": True, "object": obj.to_dict()}

    def grant_authority(self, *, name: str, target_pid: int, authority: str) -> dict[str, Any]:
        obj = self._objects.get(str(name or "").strip())
        if obj is None:
            return {"ok": False, "error": f"TIMI object not found: {name!r}", "retcode": -1}
        auth = str(authority or "").strip().upper()
        if auth not in TIMI_AUTHORITIES:
            return {"ok": False, "error": f"Unknown TIMI authority {auth!r}", "retcode": -1}
        if obj.immutable and TIMI_AUTHORITIES[auth] > TIMI_AUTHORITIES["*USE"]:
            return {
                "ok": False,
                "error": f"Immutable {obj.obj_type} cannot grant mutating authority {auth}",
                "retcode": DRI_ERR_REDUCED_ACCESS,
            }
        if obj.authorities is None:
            obj.authorities = {}
        obj.authorities[int(target_pid)] = auth
        return {"ok": True, "retcode": DRI_OK, "object": obj.to_dict()}

    def invoke(self, *, name: str, method: str, caller_rwed: int, caller_pid: int = 1) -> dict[str, Any]:
        key = str(name or "").strip()
        meth = str(method or "").strip().lower()
        obj = self._objects.get(key)
        if obj is None:
            return {"ok": False, "error": f"TIMI object not found: {key!r}", "retcode": -1}
        allowed = TIMI_OBJECT_TYPES.get(obj.obj_type, ())
        if meth not in allowed:
            return {
                "ok": False,
                "error": f"TIMI type enforcement rejected '{meth}' on {obj.obj_type} (allowed: {list(allowed)})",
                "retcode": DRI_ERR_REDUCED_ACCESS,
            }
        auths = obj.authorities or {}
        eff_auth = auths.get(int(caller_pid), "*USE")
        if eff_auth == "*EXCLUDE":
            return {
                "ok": False,
                "error": f"TIMI authority *EXCLUDE denied PID {caller_pid} on {key}",
                "retcode": DRI_ERR_REDUCED_ACCESS,
            }
        is_read = meth in ("inspect", "verify", "verify_chain", "query", "recv")
        need = int(RWEDMask.OWNER_R) if is_read else int(RWEDMask.OWNER_E)
        if (int(caller_rwed) & need) != need:
            return {"ok": False, "error": f"Insufficient RWED capability for {meth} on {key}", "retcode": DRI_ERR_REDUCED_ACCESS}
        return {"ok": True, "retcode": DRI_OK, "method": meth, "effective_authority": eff_auth, "object": obj.to_dict()}

    def list_objects(self) -> list[dict[str, Any]]:
        return [o.to_dict() for o in self._objects.values()]


class HacmpQuorumManager:
    """Clean-room IBM AIX HACMP / PowerHA strict-majority quorum & split-brain fence."""

    def __init__(self, nodes: tuple[str, ...] = ("gem-gtk", "rome-os:8774", "frontier:8780", "ollama:11434", "core3-c99")) -> None:
        self._nodes: dict[str, bool] = {n: True for n in nodes}
        self._failovers: int = 0

    def set_node_alive(self, node: str, alive: bool) -> dict[str, Any]:
        key = str(node or "").strip()
        if not key:
            return {"ok": False, "error": "node name must be non-empty"}
        prev = self._nodes.get(key)
        self._nodes[key] = bool(alive)
        if prev is True and not alive:
            self._failovers += 1
        return {"ok": True, **self.status()}

    def status(self) -> dict[str, Any]:
        total = len(self._nodes)
        alive_nodes = [n for n, ok in self._nodes.items() if ok]
        quorum_needed = (total // 2) + 1
        quorum_ok = len(alive_nodes) >= quorum_needed
        return {
            "total_nodes": total,
            "alive_count": len(alive_nodes),
            "quorum_needed": quorum_needed,
            "quorum_ok": quorum_ok,
            "fence_mode": "ACTIVE_RW" if quorum_ok else "FENCE_READONLY",
            "primary_node": alive_nodes[0] if (quorum_ok and alive_nodes) else None,
            "failovers": self._failovers,
            "nodes": dict(self._nodes),
        }


def check_ibm4690_flexos_parity(
    *,
    variant: str = "fastload",
    dat_magic_hex: str = "0x98765432",
) -> dict[str, Any]:
    """Clean-room IBM 4690 OS / Digital Research FlexOS 286 structural parity verifier."""
    v = str(variant or "fastload").strip().lower()
    valid_variants = ("fastload", "relocatable", "flat32", "standard")
    magic = str(dat_magic_hex or "").strip().lower()
    if magic == "0x98765432":
        dat_mode = "plain_raw_records"
        fail_closed = False
    elif magic == "0x98765aa5":
        dat_mode = "opaque_compressed_bytes"
        fail_closed = True
    else:
        dat_mode = "unknown_magic_rejected"
        fail_closed = True
    return {
        "ok": v in valid_variants and dat_mode != "unknown_magic_rejected",
        "lineage": "Digital Research FlexOS 286/386 -> IBM 4690 OS",
        "variant": v,
        "variant_valid": v in valid_variants,
        "dat_magic_hex": magic,
        "dat_mode": dat_mode,
        "fail_closed_opaque": fail_closed,
        "static_only_non_executing": True,
    }


@dataclass(frozen=True)
class AiSyscallSpec:
    """Self-describing specification for one AI-native OS syscall."""

    fn_id: int
    name: str
    lineage: str  # Authentic DRI lineage (CP/M INT E0h, MP/M RTM, FlexOS SVC, GEM AES)
    required_rwed: int
    summary: str
    params_schema: dict[str, str]


AI_SYSCALL_SPECS: tuple[AiSyscallSpec, ...] = (
    AiSyscallSpec(
        fn_id=0x01,
        name="SYS_ABI",
        lineage="CP/M INT E0h Fn 12 / FlexOS SVC",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Return the self-describing AI OS syscall table, register lineage, and caller RWED mask.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x02,
        name="P_SYSTAT",
        lineage="MP/M-86 SYSDAT / FlexOS pi: A_NODESCT",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Zero-mutation snapshot of RTM kernel, FlexOS 64-slot ASR/EVB, silicon drivers, and sm: locality.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x03,
        name="S_SCENE",
        lineage="GEM AES Object Tree / 9-Law Spatial Shell",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Read GEM's live 9-Law AI Spatial Scene Graph, ATK IDs, and valid next actions.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x04,
        name="S_INTENT",
        lineage="Kloster A_tau=1 Selective-Commit Gate",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_E),
        summary="Resolve a natural-language goal via Kloster A_tau/Phi_4 and commit iff A_tau==1 and Phi_4>=0.55.",
        params_schema={"goal": "str", "auto_commit": "bool (default true)"},
    ),
    AiSyscallSpec(
        fn_id=0x05,
        name="R_WORKSPACE",
        lineage="GEM / Rome OS Native Compartment (:8774)",
        required_rwed=int(RWEDMask.OWNER_E),
        summary="Switch native embedded Rome OS cleanly to desktop|gemz|sunburst|frontier|zoeverse|pixel7.",
        params_schema={"workspace": "str", "session_id": "optional str"},
    ),
    AiSyscallSpec(
        fn_id=0x06,
        name="F_ASR_SUBMIT",
        lineage="FlexOS T1/T2 Bounded 64-Slot ASR + 31-Bit EVB",
        required_rwed=int(RWEDMask.OWNER_W | RWEDMask.OWNER_E),
        summary="Enqueue a bounded async AI task into the 64-slot FlexOS ASR queue with a 31-bit EVB handle.",
        params_schema={"label": "str", "priority": "int (1..255, default 180)"},
    ),
    AiSyscallSpec(
        fn_id=0x07,
        name="F_ASR_PREEMPT",
        lineage="FlexOS T1/T2 EVB CANCEL / Halbwachs Preempt",
        required_rwed=int(RWEDMask.OWNER_W | RWEDMask.OWNER_E),
        summary="Cancel an async AI task bitmask or drain completed ASRs deterministically in O(1).",
        params_schema={"ev_mask": "optional int bitmask", "drain": "bool (default true)"},
    ),
    AiSyscallSpec(
        fn_id=0x08,
        name="F_SM_LOCAL",
        lineage="FlexOS T5 sm: Shared Memory (mid==0 Firewall)",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_W),
        summary="Read or write a loopback-only sm: shared-memory scratch slot; hard-denies remote mid!=0.",
        params_schema={"op": "read|write", "slot": "str", "data": "optional str", "mid": "int (must be 0)"},
    ),
    AiSyscallSpec(
        fn_id=0x09,
        name="F_REDUCE",
        lineage="FlexOS T3 wmex.h A_REDUCE Monotone Drop",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Deflationarily reduce caller's 16-bit RWEDMask (mask &= keep_mask); escalation impossible.",
        params_schema={"keep_mask": "int bitmask"},
    ),
    AiSyscallSpec(
        fn_id=0x0A,
        name="K_CORPUS",
        lineage="Digital Research Primary-Source FTS5 Oracle",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="0-token read-only full-text search across 11,734 indexed CP/M, MP/M, and FlexOS pages.",
        params_schema={"query": "str", "family": "optional str", "limit": "int (1..10)"},
    ),
    AiSyscallSpec(
        fn_id=0x0B,
        name="C_INTERLOCK",
        lineage="CERN LHC-DAQ TIM / Wupper Radiation-Hardened Interlock",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Run CERN TMR 3-way vote, OneHotSafeFSM check, Wupper reorder buffer, FFTV veto, or PostMortem freeze.",
        params_schema={"op": "status|tmr_vote|fftv_tick|reorder_alloc|reorder_complete|freeze_clear"},
    ),
    AiSyscallSpec(
        fn_id=0x0C,
        name="C_CORPUS",
        lineage="CERN Boutique Catalogue Oracle (9,965 SHA-256 Artifacts)",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="0-token read-only search across CERN TIM, FELIX, Wupper, LCB, and ALICE Boutique inventory.",
        params_schema={"query": "str", "category": "optional str", "limit": "int (1..10)"},
    ),
    AiSyscallSpec(
        fn_id=0x0D,
        name="F_ELINK",
        lineage="CERN ATLAS FELIX E-Link Framing (11-bit Ch + 32-bit Trailer + Ring)",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_W),
        summary="Send or receive multiplexed AI chunks (FIRST/MIDDLE/LAST/BOTH/TIMEOUT/OOB) with BUSY/CRCERR/TRUNC flags.",
        params_schema={"op": "send|recv|stats", "elink": "int (0..2047)", "payload": "str", "chunk_type": "BOTH|FIRST|MIDDLE|LAST|TIMEOUT|OUTOFBAND"},
    ),
    AiSyscallSpec(
        fn_id=0x0E,
        name="I_OBJECT",
        lineage="IBM AS/400 TIMI Typed Capability Single-Level Object Store",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Create, list, grant authority, or invoke type-enforced TIMI objects (*MODEL/*SESSION/*WORKSPACE/*PROOF/*CORPUS/*STREAM).",
        params_schema={"op": "list|create|invoke|grant", "name": "str", "obj_type": "str", "method": "str"},
    ),
    AiSyscallSpec(
        fn_id=0x0F,
        name="F_VERIFY",
        lineage="CERN ftools Encoder8b10b + FlxChecker (L1ID/ECR) + IEEE 1149.1 JTAG TAP",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Run DC-balanced 8b/10b framing round-trip, FELIX L1ID/ECR/seqnr checks, or IEEE 1149.1 JTAG TAP verification.",
        params_schema={"op": "status|8b10b_roundtrip|flx_check|jtag_step|jtag_parse"},
    ),
    AiSyscallSpec(
        fn_id=0x10,
        name="I_QUORUM",
        lineage="IBM AIX HACMP Quorum Fence + IBM 4690 / FlexOS 286 Parity",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Inspect or heartbeat majority quorum (split-brain FENCE_READONLY) and verify IBM 4690 / FlexOS structural parity.",
        params_schema={"op": "status|heartbeat|ibm4690_check", "node": "str", "alive": "bool"},
    ),
    AiSyscallSpec(
        fn_id=0x11,
        name="I_CORPUS",
        lineage="IBM-RE Primary Research Archive Oracle (10,911 Verified Files / 128 Sessions)",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="0-token read-only search across IBM-RE research STATUS.md and target monographs (AS/400 TIMI, AIX, HACMP, IBM 4690).",
        params_schema={"query": "str", "limit": "int (1..10)"},
    ),
    AiSyscallSpec(
        fn_id=0x12,
        name="G_SYNC",
        lineage="GEM Immutable Live Auto-Sync & Training-Data Isolation Guard",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Inspect git HEAD drift, active training freeze, protected training paths, or emit immutable SHA-384 sync snapshots.",
        params_schema={"op": "status|sync|check_path|install_hooks_dry_run", "path": "optional str"},
    ),
)

AI_SYSCALL_BY_NAME: dict[str, AiSyscallSpec] = {s.name: s for s in AI_SYSCALL_SPECS}
AI_SYSCALL_BY_ID: dict[int, AiSyscallSpec] = {s.fn_id: s for s in AI_SYSCALL_SPECS}


@dataclass
class AiProcessToken:
    """FlexOS-style capability descriptor for one AI agent connected to GEM."""

    pid: int
    name: str
    rwed_mask: int = int(RWEDMask.OWNER_ALL)
    mid: int = 0  # FlexNet machine ID: 0 == local loopback only
    syscalls_executed: int = 0
    syscalls_denied: int = 0
    active_ev_bits: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "name": self.name,
            "rwed_mask": self.rwed_mask,
            "rwed_hex": f"0x{self.rwed_mask:04x}",
            "mid": self.mid,
            "syscalls_executed": self.syscalls_executed,
            "syscalls_denied": self.syscalls_denied,
            "active_ev_bits": self.active_ev_bits,
        }


def _path_blocked_by_unmounted_autofs(path: Path) -> bool:
    """Return True if path sits under a systemd autofs trigger with no real backing mount.

    Reading /proc/mounts avoids triggering a 90s kernel autofs timeout when an
    external research drive (e.g. /media/cowboy/research) is unplugged.
    """
    try:
        raw = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    autofs_mps: set[str] = set()
    real_mps: set[str] = set()
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mp = parts[1].replace("\\040", " ")
        fstype = parts[2]
        if fstype == "autofs":
            autofs_mps.add(mp)
        else:
            real_mps.add(mp)
    unmounted_autofs = autofs_mps - real_mps
    if not unmounted_autofs:
        return False
    p_str = str(path)
    for mp in unmounted_autofs:
        if p_str == mp or p_str.startswith(mp.rstrip("/") + "/"):
            return True
    return False


def _safe_is_file(path: Path) -> bool:
    if _path_blocked_by_unmounted_autofs(path):
        return False
    return path.is_file()


def _safe_is_dir(path: Path) -> bool:
    if _path_blocked_by_unmounted_autofs(path):
        return False
    return path.is_dir()


def inspect_dri_archive_status(
    *,
    fts_path: Path | None = None,
    bdos_path: Path | None = None,
    int_e0_path: Path | None = None,
) -> dict[str, Any]:
    """Read-only check of the mounted Digital Research primary-source corpus."""
    db_p = Path(fts_path) if fts_path is not None else Path(
        os.environ.get("GEM_DRI_CORPUS_FTS", str(DEFAULT_CORPUS_FTS_PATH))
    )
    bdos_p = Path(bdos_path) if bdos_path is not None else DEFAULT_BDOS_MATRIX_PATH
    e0_p = Path(int_e0_path) if int_e0_path is not None else DEFAULT_INT_E0_MATRIX_PATH

    db_ok = _safe_is_file(db_p)
    status: dict[str, Any] = {
        "drive_mounted": db_ok,
        "fts_path": str(db_p),
        "documents": 0,
        "pages": 0,
        "bdos_matrix_present": _safe_is_file(bdos_p),
        "int_e0_matrix_present": _safe_is_file(e0_p),
        "digested_catalog_available": False,
        "digested_files_indexed": 0,
        "read_only": True,
    }
    try:
        from .cern_knowledge_pack import load_gem_archive_catalog

        gcat = load_gem_archive_catalog()
        if gcat.get("loaded"):
            status["digested_catalog_available"] = True
            status["digested_files_indexed"] = int(gcat.get("summary", {}).get("total_files") or 0)
            status["digested_receipt_sha384"] = str(gcat.get("receipt_sha384") or "")[:24]
    except Exception:
        pass
    if not db_ok:
        return status
    try:
        con = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True, timeout=1.0)
        try:
            row = con.execute("SELECT COUNT(*), COALESCE(SUM(page_count), 0) FROM documents").fetchone()
            if row:
                status["documents"] = int(row[0] or 0)
                status["pages"] = int(row[1] or 0)
        finally:
            con.close()
    except sqlite3.Error as exc:
        status["error"] = str(exc)
    return status


def query_dri_corpus(
    query: str,
    *,
    family: str = "",
    limit: int = 5,
    fts_path: Path | None = None,
) -> dict[str, Any]:
    """Run a 0-token read-only FTS5 lookup across Digital Research CP/M · MP/M · FlexOS manuals."""
    clean_q = str(query or "").strip()
    lim = max(1, min(10, int(limit or 5)))
    db_p = Path(fts_path) if fts_path is not None else Path(
        os.environ.get("GEM_DRI_CORPUS_FTS", str(DEFAULT_CORPUS_FTS_PATH))
    )
    if not clean_q:
        return {
            "ok": False,
            "error": "query must be non-empty",
            "hits": [],
            "drive_mounted": _safe_is_file(db_p),
            "tokens_used": 0,
        }
    if not _safe_is_file(db_p):
        if fts_path is None:
            try:
                from .gem_cern_merger import search_merged_corpus

                mres = search_merged_corpus(clean_q, archive="GEM", limit=lim)
                if mres.get("ok") and mres.get("doc_hits"):
                    return {
                        "ok": True,
                        "query": clean_q,
                        "source": "unified_gem_cern_merged_sqlite",
                        "hit_count": len(mres["doc_hits"]),
                        "hits": [
                            {"family": h["kind"], "document": h["rel_path"], "locator": h["title"], "snippet": h["snippet"]}
                            for h in mres["doc_hits"]
                        ],
                        "drive_mounted": False,
                        "read_only": True,
                        "tokens_used": 0,
                    }
            except Exception:
                pass
            try:
                from .cern_knowledge_pack import query_gem_archive

                res = query_gem_archive(clean_q)
                hits_fb: list[dict[str, Any]] = []
                for h in res.get("highlights", []):
                    hits_fb.append({"family": "GEM_DIGEST", "document": h.get("id", ""), "locator": h.get("domain", ""), "snippet": str(h.get("finding", ""))[:240]})
                for d in res.get("dossiers", []):
                    hits_fb.append({"family": "RE_DOSSIER", "document": d.get("rel_path", ""), "locator": "sha256", "snippet": str(d.get("title", ""))[:240]})
                if hits_fb:
                    return {
                        "ok": True,
                        "query": clean_q,
                        "source": "digested_gem_archive_catalog",
                        "hit_count": len(hits_fb[:lim]),
                        "hits": hits_fb[:lim],
                        "drive_mounted": False,
                        "read_only": True,
                        "tokens_used": 0,
                    }
            except Exception:
                pass
        return {
            "ok": False,
            "error": f"Digital Research corpus index not mounted at {db_p}",
            "hits": [],
            "drive_mounted": False,
            "tokens_used": 0,
        }

    # Wrap raw query terms safely for FTS5 phrase/AND search without syntax injection
    safe_terms = [tok.replace('"', "") for tok in clean_q.split() if tok.strip()]
    fts_expr = " AND ".join(f'"{t}"' for t in safe_terms[:8])
    hits: list[dict[str, Any]] = []
    try:
        con = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True, timeout=1.5)
        try:
            if family.strip():
                sql = (
                    "SELECT family, rel_dr, locator, snippet(corpus_fts, 4, '[', ']', '...', 24) "
                    "FROM corpus_fts WHERE corpus_fts MATCH ? AND lower(family) = lower(?) LIMIT ?"
                )
                rows = con.execute(sql, (fts_expr, family.strip(), lim)).fetchall()
            else:
                sql = (
                    "SELECT family, rel_dr, locator, snippet(corpus_fts, 4, '[', ']', '...', 24) "
                    "FROM corpus_fts WHERE corpus_fts MATCH ? LIMIT ?"
                )
                rows = con.execute(sql, (fts_expr, lim)).fetchall()
            for fam, rel_dr, loc, snip in rows:
                hits.append({
                    "family": str(fam),
                    "document": str(rel_dr),
                    "locator": str(loc),
                    "snippet": str(snip or "").replace("\u2014", " - ").strip()[:240],
                })
        finally:
            con.close()
    except sqlite3.Error as exc:
        return {
            "ok": False,
            "error": f"FTS5 query error: {exc}",
            "hits": [],
            "drive_mounted": True,
            "tokens_used": 0,
        }
    return {
        "ok": True,
        "query": clean_q,
        "fts_expr": fts_expr,
        "hit_count": len(hits),
        "hits": hits,
        "drive_mounted": True,
        "read_only": True,
        "tokens_used": 0,
    }


def inspect_cern_boutique_status(
    *,
    inventory_path: Path | None = None,
    verify_path: Path | None = None,
) -> dict[str, Any]:
    """Read-only status check of the mounted CERN Boutique archive (35.5 GB, 9,965 files)."""
    inv_p = Path(inventory_path) if inventory_path is not None else Path(
        os.environ.get("GEM_CERN_INVENTORY", str(DEFAULT_CERN_INVENTORY_PATH))
    )
    ver_p = Path(verify_path) if verify_path is not None else DEFAULT_CERN_VERIFY_PATH
    inv_ok = _safe_is_file(inv_p)
    out: dict[str, Any] = {
        "drive_mounted": inv_ok,
        "inventory_path": str(inv_p),
        "regular_files": 0,
        "sha256_mismatches": 0,
        "digested_catalog_available": False,
        "digested_findings_count": 0,
        "read_only": True,
    }
    try:
        from .cern_knowledge_pack import load_cern_boutique_catalog

        ccat = load_cern_boutique_catalog()
        if ccat.get("loaded"):
            cs = ccat.get("summary", {})
            out["digested_catalog_available"] = True
            out["digested_findings_count"] = int(cs.get("verified_findings_count") or 0)
            out["digested_classified_docs"] = int(cs.get("classified_doc_previews") or 0)
            out["digested_receipt_sha384"] = str(ccat.get("receipt_sha384") or "")[:24]
            if not inv_ok:
                out["regular_files"] = int(cs.get("regular_files") or 0)
    except Exception:
        pass
    if not inv_ok:
        return out
    if _safe_is_file(ver_p):
        try:
            vdata = json.loads(ver_p.read_text(encoding="utf-8"))
            if isinstance(vdata, Mapping):
                out["regular_files"] = int(vdata.get("regular_files") or vdata.get("files_checked") or 0)
                out["sha256_mismatches"] = int(vdata.get("sha256_mismatches") or 0)
        except (OSError, json.JSONDecodeError):
            pass
    if out["regular_files"] == 0:
        try:
            with inv_p.open("rb") as fh:
                out["regular_files"] = sum(1 for ln in fh if ln.strip())
        except OSError:
            pass
    return out


def query_cern_boutique(
    query: str,
    *,
    category: str = "",
    limit: int = 5,
    inventory_path: Path | None = None,
) -> dict[str, Any]:
    """0-token read-only search across CERN Boutique's 9,965 SHA-256-verified artifacts."""
    clean_q = str(query or "").strip()
    lim = max(1, min(10, int(limit or 5)))
    inv_p = Path(inventory_path) if inventory_path is not None else Path(
        os.environ.get("GEM_CERN_INVENTORY", str(DEFAULT_CERN_INVENTORY_PATH))
    )
    if not clean_q:
        return {"ok": False, "error": "query must be non-empty", "hits": [], "drive_mounted": _safe_is_file(inv_p), "tokens_used": 0}
    if not _safe_is_file(inv_p):
        if inventory_path is None:
            try:
                from .gem_cern_merger import search_merged_corpus

                mres = search_merged_corpus(clean_q, archive="CERN", limit=lim)
                if mres.get("ok") and (mres.get("doc_hits") or mres.get("inventory_hits")):
                    hits_m: list[dict[str, Any]] = []
                    for h in mres.get("doc_hits", [])[:lim]:
                        hits_m.append({
                            "boutique": h["rel_path"],
                            "category": h["kind"],
                            "extension": Path(h["rel_path"]).suffix or ".txt",
                            "size": h["byte_size"],
                            "sha256": "fts5",
                            "what": h["title"],
                            "why": h["snippet"][:180],
                        })
                    for iv in mres.get("inventory_hits", []):
                        if len(hits_m) >= lim:
                            break
                        hits_m.append({
                            "boutique": iv["rel_path"],
                            "category": iv["section"],
                            "extension": iv["ext"],
                            "size": iv["size_bytes"],
                            "sha256": iv["sha256"],
                            "what": iv["what"],
                            "why": "Unified GEM+CERN offline SQLite index",
                        })
                    return {
                        "ok": True,
                        "query": clean_q,
                        "source": "unified_gem_cern_merged_sqlite",
                        "hit_count": len(hits_m),
                        "hits": hits_m,
                        "drive_mounted": False,
                        "read_only": True,
                        "tokens_used": 0,
                    }
            except Exception:
                pass
            try:
                from .cern_knowledge_pack import query_cern_docs, query_cern_findings

                f_res = query_cern_findings(clean_q)
                d_res = query_cern_docs(clean_q, limit=lim)
                hits_fb: list[dict[str, Any]] = []
                for f in f_res.get("findings", []):
                    hits_fb.append({
                        "boutique": str(f.get("evidence_ref") or f.get("id") or ""),
                        "category": str(f.get("track") or "findings"),
                        "extension": ".json",
                        "size": 0,
                        "sha256": str(f.get("id") or ""),
                        "what": f"[{f.get('severity')}] {f.get('subsystem')}",
                        "why": str(f.get("summary") or "")[:180],
                    })
                for d in d_res.get("documents", []):
                    hits_fb.append({
                        "boutique": str(d.get("source_path") or ""),
                        "category": f"{d.get('complexity','')}/{d.get('purpose','')}",
                        "extension": ".pdf",
                        "size": 0,
                        "sha256": str(d.get("id") or "")[:16],
                        "what": str(d.get("title") or ""),
                        "why": f"Classified {d.get('complexity','')} {d.get('novelty','')} {d.get('purpose','')}",
                    })
                if hits_fb:
                    return {
                        "ok": True,
                        "query": clean_q,
                        "source": "digested_cern_boutique_catalog",
                        "hit_count": len(hits_fb[:lim]),
                        "hits": hits_fb[:lim],
                        "drive_mounted": False,
                        "read_only": True,
                        "tokens_used": 0,
                    }
            except Exception:
                pass
        return {
            "ok": False,
            "error": f"CERN Boutique inventory not mounted at {inv_p}",
            "hits": [],
            "drive_mounted": False,
            "tokens_used": 0,
        }

    terms = [t.lower() for t in clean_q.split() if t.strip()]
    cat_filter = category.strip().lower()
    hits: list[dict[str, Any]] = []
    try:
        with inv_p.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                raw = line.strip()
                if not raw:
                    continue
                low_line = raw.lower()
                if not all(t in low_line for t in terms):
                    continue
                try:
                    rec = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if cat_filter and cat_filter not in str(rec.get("category") or "").lower():
                    continue
                hits.append({
                    "boutique": str(rec.get("boutique") or ""),
                    "category": str(rec.get("category") or ""),
                    "extension": str(rec.get("extension") or ""),
                    "size": int(rec.get("size") or 0),
                    "sha256": str(rec.get("sha256") or "")[:16],
                    "what": str(rec.get("what") or "").replace("\u2014", " - "),
                    "why": str(rec.get("why") or "").replace("\u2014", " - ")[:180],
                })
                if len(hits) >= lim:
                    break
    except OSError as exc:
        return {"ok": False, "error": str(exc), "hits": [], "drive_mounted": True, "tokens_used": 0}

    return {
        "ok": True,
        "query": clean_q,
        "hit_count": len(hits),
        "hits": hits,
        "drive_mounted": True,
        "read_only": True,
        "tokens_used": 0,
    }


def inspect_ibm_re_status(
    *,
    research_dir: Path | None = None,
) -> dict[str, Any]:
    """Read-only status check of the mounted IBM-RE primary research archive."""
    rdir = Path(research_dir) if research_dir is not None else Path(
        os.environ.get("GEM_IBM_RE_RESEARCH_DIR", str(DEFAULT_IBM_RE_RESEARCH_DIR))
    )
    status_md = rdir / "STATUS.md"
    targets_dir = rdir / "targets"
    status_ok = _safe_is_file(status_md)
    target_docs = list(targets_dir.glob("*.md")) if _safe_is_dir(targets_dir) else []
    return {
        "drive_mounted": status_ok,
        "research_dir": str(rdir),
        "status_md_present": status_ok,
        "target_monographs": len(target_docs),
        "read_only": True,
    }


def query_ibm_re_corpus(
    query: str,
    *,
    limit: int = 5,
    research_dir: Path | None = None,
) -> dict[str, Any]:
    """0-token read-only search over IBM-RE research STATUS.md and targets/*.md."""
    clean_q = str(query or "").strip()
    lim = max(1, min(10, int(limit or 5)))
    rdir = Path(research_dir) if research_dir is not None else Path(
        os.environ.get("GEM_IBM_RE_RESEARCH_DIR", str(DEFAULT_IBM_RE_RESEARCH_DIR))
    )
    status_md = rdir / "STATUS.md"
    if not clean_q:
        return {"ok": False, "error": "query must be non-empty", "hits": [], "drive_mounted": _safe_is_file(status_md), "tokens_used": 0}
    if not _safe_is_dir(rdir) or not _safe_is_file(status_md):
        return {
            "ok": False,
            "error": f"IBM-RE research directory not mounted at {rdir}",
            "hits": [],
            "drive_mounted": False,
            "tokens_used": 0,
        }

    terms = [t.lower() for t in clean_q.split() if t.strip()]
    candidates: list[Path] = []
    tdir = rdir / "targets"
    if tdir.is_dir():
        candidates.extend(sorted(tdir.glob("*.md")))
    candidates.append(status_md)

    hits: list[dict[str, Any]] = []
    for doc_path in candidates:
        if len(hits) >= lim:
            break
        try:
            with doc_path.open("r", encoding="utf-8", errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    low = line.lower()
                    if all(t in low for t in terms):
                        hits.append({
                            "document": str(doc_path.relative_to(rdir)),
                            "line": lineno,
                            "snippet": line.strip().replace("\u2014", " - ")[:240],
                        })
                        if len(hits) >= lim:
                            break
        except OSError:
            continue

    return {
        "ok": True,
        "query": clean_q,
        "hit_count": len(hits),
        "hits": hits,
        "drive_mounted": True,
        "read_only": True,
        "tokens_used": 0,
    }


class GemAiOsSpine:
    """Unified AI-Native Kildall-FlexOS OS Spine bridging kernel, Rome OS, and Spatial Shell."""

    def __init__(
        self,
        *,
        rtm_kernel: RTMKernel | None = None,
        get_scene_graph: Callable[[], dict[str, Any]] | None = None,
        get_app_by_id: Callable[[], Mapping[str, Any]] | None = None,
        on_open_app: Callable[[str], Any] | None = None,
        on_open_rome_workspace: Callable[[str, str | None], Any] | None = None,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        fts_path: Path | None = None,
        cern_inventory_path: Path | None = None,
        ibm_re_research_dir: Path | None = None,
    ) -> None:
        self.rtm_kernel = rtm_kernel if rtm_kernel is not None else RTMKernel(num_consoles=4)
        self.flexos_async = FlexOSAsyncEngine(max_procs=32)
        self.driver_mgr = DriverManager()
        self.driver_mgr.install_default_silicon_lanes()
        self.pipe_mgr = PipeManager()
        self.pipe_mgr.create("ai_spine", capacity=128, flags=0, pid=0)
        self.pipe_mgr.open_pipe("ai_spine", pid=0, reader=True, writer=True)
        self.net_v86 = FlexOSNetV86Engine()
        self.net_v86.net_set_loclname("GEM_LOCAL_0")

        # CERN LHC-DAQ Radiation-Hardened Interlock Plane (TIM + Wupper + FELIX E-Link + 8b/10b + FlxChecker + JTAG TAP)
        self.cern_fsm = OneHotSafeFSM()
        self.cern_freeze_ring = PostMortemFreezeRing(capacity=64)
        self.cern_fftv = ResonantTriggerVeto(match_level=10, run_mode=True)
        self.cern_reorder: WupperReorderBuffer[dict[str, Any]] = WupperReorderBuffer(max_tags=16)
        self.felix_ring = FelixAiElinkBus(ring_capacity=128)
        self.encoder_8b10b = Encoder8b10bFraming()
        self.flx_checker = FlxSequenceChecker()
        self.jtag_tap = JtagTapVerifier()

        # IBM AS/400 TIMI Typed Single-Level Object Store + AIX HACMP Quorum Manager
        self.timi_store = TimiObjectStore()
        self.timi_store.create(name="DRI_CPM_FLEXOS", obj_type="*CORPUS", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"root": str(DEFAULT_DRI_ARCHIVE_ROOT)})
        self.timi_store.create(name="CERN_BOUTIQUE", obj_type="*CORPUS", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"root": str(DEFAULT_CERN_BOUTIQUE_ROOT)})
        self.timi_store.create(name="IBM_RE_ARCHIVE", obj_type="*CORPUS", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"root": str(DEFAULT_IBM_RE_ROOT)})
        self.timi_store.create(name="SPATIAL_9LAWS", obj_type="*PROOF", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"laws": 9, "sisters": 9})
        self.timi_store.create(name="ROME_OS_STAGE", obj_type="*WORKSPACE", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R | RWEDMask.OWNER_E), metadata={"port": 8774})
        self.hacmp_quorum = HacmpQuorumManager()
        self._boot_git_head: str = str(read_git_head_info().get("head_sha") or "")

        self._get_scene_graph = get_scene_graph
        self._get_app_by_id = get_app_by_id
        self._on_open_app = on_open_app
        self._on_open_rome_workspace = on_open_rome_workspace
        self._on_log_event = on_log_event
        self._fts_path = fts_path
        self._cern_inventory_path = cern_inventory_path
        self._ibm_re_research_dir = ibm_re_research_dir

        self._agents: dict[int, AiProcessToken] = {}
        self._sm_ids: dict[str, int] = {}
        self._task_seq = 0
        self._total_syscalls = 0
        self._total_denied = 0

        # Register default local AI agents (PID 1 = Antigravity/Cloud, PID 2 = Local GEM Engineer)
        self.register_agent(1, "antigravity-cloud", rwed_mask=int(RWEDMask.OWNER_ALL), mid=0)
        self.register_agent(2, "gem-engineer-local", rwed_mask=int(RWEDMask.OWNER_ALL), mid=0)

    def register_agent(
        self,
        pid: int,
        name: str,
        *,
        rwed_mask: int = int(RWEDMask.OWNER_ALL),
        mid: int = 0,
    ) -> AiProcessToken:
        """Register an AI agent with a bounded FlexOS capability token."""
        clean_pid = max(1, min(31, int(pid)))
        clean_mask = int(rwed_mask) & 0x0FFF
        tok = AiProcessToken(pid=clean_pid, name=str(name or f"agent-{clean_pid}"), rwed_mask=clean_mask, mid=int(mid))
        self._agents[clean_pid] = tok
        return tok

    def get_agent(self, pid: int = 1) -> AiProcessToken:
        clean_pid = max(1, min(31, int(pid)))
        if clean_pid not in self._agents:
            return self.register_agent(clean_pid, f"agent-{clean_pid}", rwed_mask=int(RWEDMask.OWNER_R))
        return self._agents[clean_pid]

    def list_ai_syscalls(self) -> list[dict[str, Any]]:
        """Return the full self-describing AI OS syscall table."""
        return [
            {
                "fn_id": s.fn_id,
                "fn_hex": f"0x{s.fn_id:02x}",
                "name": s.name,
                "lineage": s.lineage,
                "required_rwed": s.required_rwed,
                "required_rwed_hex": f"0x{s.required_rwed:04x}",
                "summary": s.summary,
                "params_schema": dict(s.params_schema),
            }
            for s in AI_SYSCALL_SPECS
        ]

    def _finalize(
        self,
        *,
        ok: bool,
        syscall: str,
        fn_id: int,
        token: AiProcessToken,
        retcode: int,
        data: Mapping[str, Any],
        error: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": bool(ok),
            "contract": AI_OS_SPINE_CONTRACT,
            "syscall": syscall,
            "fn_id": int(fn_id),
            "pid": token.pid,
            "agent": token.name,
            "rwed_hex": f"0x{token.rwed_mask:04x}",
            "retcode": int(retcode),
            "error": str(error or ""),
            "data": dict(data),
            "loopback_only": True,
            "constitutional": constitutional_metadata(),
        }
        payload["receipt_sha384"] = canonical_sha384(payload)
        try:
            self.cern_freeze_ring.record({
                "syscall": syscall,
                "pid": token.pid,
                "ok": bool(ok),
                "retcode": int(retcode),
                "receipt": payload["receipt_sha384"][:16],
            })
            if not ok and retcode in (DRI_ERR_SM_REMOTE_DENIED, DRI_ERR_REDUCED_ACCESS):
                self.cern_freeze_ring.trigger_freeze(f"{syscall}:{retcode}")
        except Exception:
            pass
        try:
            self.pipe_mgr.write("ai_spine", 0, {
                "syscall": syscall,
                "pid": token.pid,
                "ok": bool(ok),
                "retcode": int(retcode),
                "receipt": payload["receipt_sha384"][:16],
            })
        except Exception:
            pass
        if self._on_log_event is not None:
            try:
                self._on_log_event({
                    "phase": "AI_OS_SYSCALL",
                    "model": token.name,
                    "action": "OK" if ok else "DENIED",
                    "syscall": syscall,
                    "fn_id": int(fn_id),
                    "retcode": int(retcode),
                    "receipt_sha384": payload["receipt_sha384"],
                })
            except Exception:
                pass
        return payload

    def dispatch(
        self,
        syscall: str | int,
        args: Mapping[str, Any] | None = None,
        *,
        pid: int = 1,
    ) -> dict[str, Any]:
        """Execute a capability-checked, loopback-enforced AI OS syscall."""
        token = self.get_agent(pid)
        params = dict(args or {})

        spec: AiSyscallSpec | None
        if isinstance(syscall, int):
            spec = AI_SYSCALL_BY_ID.get(int(syscall))
        else:
            spec = AI_SYSCALL_BY_NAME.get(str(syscall or "").strip().upper())

        if spec is None:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=str(syscall),
                fn_id=-1,
                token=token,
                retcode=-1,
                data={},
                error=f"Unknown AI OS syscall: {syscall!r}",
            )

        # FlexOS T5 Locality Wall: remote machine IDs (mid != 0) are hard-denied
        req_mid = int(params.get("mid", token.mid))
        if token.mid != 0 or req_mid != 0:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_ERR_SM_REMOTE_DENIED,
                data={"mid": req_mid},
                error="FlexOS sm: locality firewall denied remote machine ID (mid != 0)",
            )

        # FlexOS T3 RWEDMask Capability Gate
        if (token.rwed_mask & spec.required_rwed) != spec.required_rwed:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_ERR_REDUCED_ACCESS,
                data={"required_rwed_hex": f"0x{spec.required_rwed:04x}", "caller_rwed_hex": f"0x{token.rwed_mask:04x}"},
                error=f"Insufficient FlexOS RWED capability for {spec.name}",
            )

        token.syscalls_executed += 1
        self._total_syscalls += 1

        if spec.name == "SYS_ABI":
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "syscalls": self.list_ai_syscalls(),
                    "lineage_entries": {
                        "cpm_2_2": "CALL 0005h (C=fn, DE=param)",
                        "cpm_86_ccpm": "INT E0h (CL=fn, DX=param)",
                        "cpm_68k": "TRAP #2 (D0.W=fn, D1.L=param)",
                        "gem_vdi_aes": "INT EFh (CX=0473h VDI / CX=00C8h AES)",
                        "flexos_286_386": "SVC PL3->PL0 (64-slot ASR, 31-bit EVB, 16-bit RWED)",
                    },
                    "agent": token.to_dict(),
                },
            )

        if spec.name == "P_SYSTAT":
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data=self.snapshot(),
            )

        if spec.name == "S_SCENE":
            sg = self._get_scene_graph() if self._get_scene_graph is not None else {"spatial_audit": evaluate_spatial_layout()}
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"scene_graph": sg},
            )

        if spec.name == "S_INTENT":
            goal = str(params.get("goal") or "").strip()
            auto_commit = bool(params.get("auto_commit", True))
            app_map = self._get_app_by_id() if self._get_app_by_id is not None else None
            res = resolve_ai_intent(goal, app_by_id=app_map)
            executed = False
            if auto_commit and res.get("decision_gate") == "COMMIT" and isinstance(res.get("target"), Mapping):
                tgt = res["target"]
                if tgt.get("kind") == "rome_workspace" and self._on_open_rome_workspace is not None:
                    self._on_open_rome_workspace(str(tgt.get("rome_workspace") or "desktop"), None)
                    executed = True
                elif tgt.get("app_id") and self._on_open_app is not None:
                    self._on_open_app(str(tgt["app_id"]))
                    executed = True
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"intent": res, "executed": executed},
            )

        if spec.name == "R_WORKSPACE":
            ws = str(params.get("workspace") or "desktop").strip()
            sid = str(params.get("session_id") or "").strip() or None
            ws_res: Any = {"workspace": ws}
            if self._on_open_rome_workspace is not None:
                ws_res = self._on_open_rome_workspace(ws, sid) or {"workspace": ws}
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"workspace_result": ws_res},
            )

        if spec.name == "F_ASR_SUBMIT":
            label = str(params.get("label") or "ai-task").strip()[:48]
            prio = max(1, min(255, int(params.get("priority", 180))))
            self._task_seq += 1
            ev_rc, ev_bit = self.flexos_async.ev_alloc(token.pid, flags=0)
            if ev_rc != DRI_OK:
                return self._finalize(
                    ok=False,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=ev_rc,
                    data={"pending_asrs": self.flexos_async.pending_asr_count()},
                    error="FlexOS 31-bit EVB table full for agent",
                )
            ev_mask = 1 << int(ev_bit)
            asr_rc = self.flexos_async.doasr_evb(prio, self._task_seq, token.pid, ev_mask)
            if asr_rc != DRI_OK:
                self.flexos_async.ev_cancel_mask(token.pid, ev_mask)
                return self._finalize(
                    ok=False,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=asr_rc,
                    data={"pending_asrs": self.flexos_async.pending_asr_count(), "max_asrs": DRI_MAX_ASRS},
                    error="FlexOS 64-slot ASR queue full (T1 bounded queue backpressure)",
                )
            token.active_ev_bits |= ev_mask
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "task_seq": self._task_seq,
                    "label": label,
                    "priority": prio,
                    "ev_bit": int(ev_bit),
                    "ev_mask": ev_mask,
                    "pending_asrs": self.flexos_async.pending_asr_count(),
                    "max_asrs": DRI_MAX_ASRS,
                },
            )

        if spec.name == "F_ASR_PREEMPT":
            ev_mask = int(params.get("ev_mask", 0))
            do_drain = bool(params.get("drain", True))
            cancelled_mask = 0
            if ev_mask > 0:
                _rc, cancelled_mask = self.flexos_async.ev_cancel_mask(token.pid, ev_mask)
                token.active_ev_bits &= ~int(cancelled_mask)
            drained = self.flexos_async.dispatch_drain_asrs() if do_drain else 0
            if do_drain:
                token.active_ev_bits = 0
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "cancelled_mask": int(cancelled_mask),
                    "drained_asrs": int(drained),
                    "pending_asrs": self.flexos_async.pending_asr_count(),
                },
            )

        if spec.name == "F_SM_LOCAL":
            op = str(params.get("op") or "read").strip().lower()
            slot = str(params.get("slot") or "ai_ctx").strip()[:15] or "ai_ctx"
            if slot not in self._sm_ids:
                rc, sm_id = self.net_v86.sm_create(0, token.pid, slot, 256, int(RWEDMask.OWNER_ALL))
                if rc != DRI_OK:
                    return self._finalize(ok=False, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=rc, data={}, error="sm_create failed")
                self._sm_ids[slot] = sm_id
            sm_id = self._sm_ids[slot]
            if op == "write":
                raw_bytes = str(params.get("data") or "").encode("utf-8")[:256]
                rc = self.net_v86.sm_write(0, token.pid, sm_id, 0, raw_bytes)
                return self._finalize(
                    ok=(rc == DRI_OK),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=rc,
                    data={"slot": slot, "sm_id": sm_id, "bytes_written": len(raw_bytes)},
                    error="" if rc == DRI_OK else f"sm_write failed ({rc})",
                )
            rc, data_bytes = self.net_v86.sm_read(0, token.pid, sm_id, 0, 256)
            text = data_bytes.rstrip(b"\x00").decode("utf-8", errors="replace")
            return self._finalize(
                ok=(rc == DRI_OK),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=rc,
                data={"slot": slot, "sm_id": sm_id, "text": text},
                error="" if rc == DRI_OK else f"sm_read failed ({rc})",
            )

        if spec.name == "F_REDUCE":
            # Authentic FlexOS T3 deflationary monotonicity: new_mask = old_mask & keep_mask
            keep_mask = int(params.get("keep_mask", token.rwed_mask)) & 0x0FFF
            prev_mask = token.rwed_mask
            token.rwed_mask = prev_mask & keep_mask
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "prev_rwed_hex": f"0x{prev_mask:04x}",
                    "new_rwed_hex": f"0x{token.rwed_mask:04x}",
                    "monotone_non_escalating": (token.rwed_mask & ~prev_mask) == 0,
                },
            )

        if spec.name == "K_CORPUS":
            q = str(params.get("query") or "").strip()
            fam = str(params.get("family") or "").strip()
            lim = int(params.get("limit", 5))
            cres = query_dri_corpus(q, family=fam, limit=lim, fts_path=self._fts_path)
            return self._finalize(
                ok=bool(cres.get("ok")),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK if cres.get("ok") else -1,
                data=cres,
                error=str(cres.get("error") or ""),
            )

        if spec.name == "C_INTERLOCK":
            op = str(params.get("op") or "status").strip().lower()
            if op == "tmr_vote":
                a = str(params.get("a") or "")
                b = str(params.get("b") or "")
                c = str(params.get("c") or "")
                v = TripleModularVoter.vote_symbols(a, b, c)
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"tmr_vote": v})
            if op == "fftv_tick":
                tick = int(params.get("tick", 0))
                res_fftv = self.cern_fftv.observe_trigger(tick)
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"fftv": res_fftv})
            if op == "reorder_alloc":
                tag = self.cern_reorder.allocate_tag()
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"tag": tag, "outstanding": self.cern_reorder.outstanding_count})
            if op == "reorder_complete":
                tag = int(params.get("tag", 0))
                item = params.get("payload") if isinstance(params.get("payload"), Mapping) else {"value": params.get("payload")}
                retired = self.cern_reorder.complete(tag, dict(item))
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"retired": [{"tag": t, "payload": p} for t, p in retired], "outstanding": self.cern_reorder.outstanding_count})
            if op == "freeze_clear":
                self.cern_freeze_ring.clear_freeze()
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"freeze_ring": self.cern_freeze_ring.snapshot()})
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "fsm_state": self.cern_fsm.state_name,
                    "fsm_one_hot_ok": self.cern_fsm.verify_one_hot(),
                    "freeze_ring": self.cern_freeze_ring.snapshot(),
                    "reorder_outstanding": self.cern_reorder.outstanding_count,
                    "fftv_disabled": self.cern_fftv.disabled,
                },
            )

        if spec.name == "C_CORPUS":
            q = str(params.get("query") or "").strip()
            cat = str(params.get("category") or "").strip()
            lim = int(params.get("limit", 5))
            bres = query_cern_boutique(q, category=cat, limit=lim, inventory_path=self._cern_inventory_path)
            return self._finalize(
                ok=bool(bres.get("ok")),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK if bres.get("ok") else -1,
                data=bres,
                error=str(bres.get("error") or ""),
            )

        if spec.name == "F_ELINK":
            op = str(params.get("op") or "stats").strip().lower()
            elink = int(params.get("elink", token.pid))
            if op == "send":
                ctype = str(params.get("chunk_type") or "BOTH").strip().upper()
                body = str(params.get("payload") or "").encode("utf-8")
                res_el = self.felix_ring.send_chunk(
                    elink=elink,
                    payload=body,
                    chunk_type=ctype,
                    trunc=bool(params.get("trunc", False)),
                    err=bool(params.get("err", False)),
                )
                return self._finalize(
                    ok=bool(res_el.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if res_el.get("ok") else -1,
                    data=res_el,
                    error=str(res_el.get("error") or ""),
                )
            if op == "recv":
                rec = self.felix_ring.recv_message(elink_filter=elink if "elink" in params else None)
                return self._finalize(
                    ok=True,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK,
                    data={"message": rec, "stats": self.felix_ring.stats()},
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"stats": self.felix_ring.stats()},
            )

        if spec.name == "I_OBJECT":
            op = str(params.get("op") or "list").strip().lower()
            if op == "create":
                if (token.rwed_mask & int(RWEDMask.OWNER_W)) != int(RWEDMask.OWNER_W):
                    return self._finalize(
                        ok=False,
                        syscall=spec.name,
                        fn_id=spec.fn_id,
                        token=token,
                        retcode=DRI_ERR_REDUCED_ACCESS,
                        data={},
                        error="TIMI object creation requires OWNER_W capability",
                    )
                cres = self.timi_store.create(
                    name=str(params.get("name") or ""),
                    obj_type=str(params.get("obj_type") or ""),
                    owner_pid=token.pid,
                    rwed_mask=token.rwed_mask,
                    metadata=params.get("metadata") if isinstance(params.get("metadata"), Mapping) else {},
                )
                return self._finalize(
                    ok=bool(cres.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if cres.get("ok") else -1,
                    data=cres,
                    error=str(cres.get("error") or ""),
                )
            if op == "grant":
                if (token.rwed_mask & int(RWEDMask.OWNER_W)) != int(RWEDMask.OWNER_W):
                    return self._finalize(
                        ok=False,
                        syscall=spec.name,
                        fn_id=spec.fn_id,
                        token=token,
                        retcode=DRI_ERR_REDUCED_ACCESS,
                        data={},
                        error="TIMI authority grant requires OWNER_W capability",
                    )
                gres = self.timi_store.grant_authority(
                    name=str(params.get("name") or ""),
                    target_pid=int(params.get("target_pid", token.pid)),
                    authority=str(params.get("authority") or "*USE"),
                )
                return self._finalize(
                    ok=bool(gres.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=int(gres.get("retcode", DRI_OK if gres.get("ok") else -1)),
                    data=gres,
                    error=str(gres.get("error") or ""),
                )
            if op == "invoke":
                ires = self.timi_store.invoke(
                    name=str(params.get("name") or ""),
                    method=str(params.get("method") or "inspect"),
                    caller_rwed=token.rwed_mask,
                    caller_pid=token.pid,
                )
                return self._finalize(
                    ok=bool(ires.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=int(ires.get("retcode", DRI_OK if ires.get("ok") else -1)),
                    data=ires,
                    error=str(ires.get("error") or ""),
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"objects": self.timi_store.list_objects(), "supported_types": list(TIMI_OBJECT_TYPES.keys())},
            )

        if spec.name == "F_VERIFY":
            op = str(params.get("op") or "status").strip().lower()
            if op == "8b10b_roundtrip":
                raw_txt = str(params.get("payload") or "GEM-8B10B-SYNC")
                enc = self.encoder_8b10b.encode_frame(raw_txt.encode("utf-8"), wrap_soc_eoc=bool(params.get("wrap", True)))
                dec = self.encoder_8b10b.decode_frame(enc["symbols"])
                rt_ok = bool(enc["ok"] and dec["ok"] and dec["text"] == raw_txt)
                return self._finalize(
                    ok=rt_ok,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if rt_ok else -1,
                    data={"encoded": enc, "decoded": dec, "roundtrip_exact": rt_ok},
                )
            if op == "flx_check":
                chk = self.flx_checker.check_chunk(
                    elink=int(params.get("elink", 1)),
                    seqnr=int(params.get("seqnr", 0)),
                    chunk_type=str(params.get("chunk_type") or "BOTH"),
                    l1id=params.get("l1id"),
                    ecr=params.get("ecr"),
                    crc_ok=bool(params.get("crc_ok", True)),
                )
                return self._finalize(
                    ok=bool(chk["ok"]),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if chk["ok"] else -1,
                    data=chk,
                    error=", ".join(chk["errors"]),
                )
            if op == "jtag_step":
                bits = [int(x) for x in (params.get("tms") or [1, 1, 1, 1, 1])]
                jres = self.jtag_tap.step_tms(bits)
                jres["reset_5_ones_proven"] = self.jtag_tap.verify_5_ones_reset_invariant()
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data=jres)
            if op == "jtag_parse":
                pres = self.jtag_tap.parse_sequence(str(params.get("sequence") or ""))
                return self._finalize(
                    ok=bool(pres["ok"]),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if pres["ok"] else -1,
                    data=pres,
                    error=str(pres.get("error") or ""),
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "encoder_8b10b": self.encoder_8b10b.stats(),
                    "flx_checker": self.flx_checker.stats(),
                    "jtag_tap": {
                        "state": self.jtag_tap.state,
                        "steps": self.jtag_tap.steps,
                        "reset_5_ones_proven": self.jtag_tap.verify_5_ones_reset_invariant(),
                    },
                },
            )

        if spec.name == "I_QUORUM":
            op = str(params.get("op") or "status").strip().lower()
            if op == "heartbeat":
                if (token.rwed_mask & int(RWEDMask.OWNER_W)) != int(RWEDMask.OWNER_W):
                    return self._finalize(
                        ok=False,
                        syscall=spec.name,
                        fn_id=spec.fn_id,
                        token=token,
                        retcode=DRI_ERR_REDUCED_ACCESS,
                        data={},
                        error="HACMP quorum heartbeat mutation requires OWNER_W capability",
                    )
                qres = self.hacmp_quorum.set_node_alive(str(params.get("node") or ""), bool(params.get("alive", True)))
                return self._finalize(
                    ok=bool(qres.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if qres.get("ok") else -1,
                    data=qres,
                    error=str(qres.get("error") or ""),
                )
            if op == "ibm4690_check":
                p4690 = check_ibm4690_flexos_parity(
                    variant=str(params.get("variant") or "fastload"),
                    dat_magic_hex=str(params.get("dat_magic_hex") or "0x98765432"),
                )
                return self._finalize(
                    ok=bool(p4690["ok"]),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if p4690["ok"] else -1,
                    data=p4690,
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "hacmp_quorum": self.hacmp_quorum.status(),
                    "ibm4690_parity": check_ibm4690_flexos_parity(),
                },
            )

        if spec.name == "I_CORPUS":
            q = str(params.get("query") or "").strip()
            lim = int(params.get("limit", 5))
            ires_c = query_ibm_re_corpus(q, limit=lim, research_dir=self._ibm_re_research_dir)
            return self._finalize(
                ok=bool(ires_c.get("ok")),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK if ires_c.get("ok") else -1,
                data=ires_c,
                error=str(ires_c.get("error") or ""),
            )

        if spec.name == "G_SYNC":
            op = str(params.get("op") or "status").strip().lower()
            if op == "check_path":
                chk_p = is_training_path_protected(str(params.get("path") or ""))
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data=chk_p)
            if op == "sync":
                if (token.rwed_mask & int(RWEDMask.OWNER_W)) != int(RWEDMask.OWNER_W):
                    return self._finalize(
                        ok=False,
                        syscall=spec.name,
                        fn_id=spec.fn_id,
                        token=token,
                        retcode=DRI_ERR_REDUCED_ACCESS,
                        data={},
                        error="G_SYNC snapshot emission requires OWNER_W capability",
                    )
                s_dir = Path(params["sync_dir"]) if params.get("sync_dir") else None
                sres = emit_live_sync_snapshot(
                    sync_dir=s_dir,
                    extra_contracts={"ai_os_spine_contract": AI_OS_SPINE_CONTRACT, "syscalls_available": len(AI_SYSCALL_SPECS)},
                )
                return self._finalize(ok=bool(sres.get("ok")), syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data=sres)
            if op == "install_hooks_dry_run":
                hres = install_git_sync_hooks(dry_run=True)
                return self._finalize(ok=bool(hres.get("ok")), syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data=hres)
            drift = check_gui_code_drift(self._boot_git_head)
            return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data=drift)

        return self._finalize(ok=False, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=-1, data={}, error="Unhandled syscall")

    def snapshot(self) -> dict[str, Any]:
        """Zero-mutation `pi: A_NODESCT` snapshot of the complete Kildall-FlexOS AI OS Spine."""
        sysdat = self.rtm_kernel.systat() if hasattr(self.rtm_kernel, "systat") else {}
        pipe_peek = self.pipe_mgr.read("ai_spine", 0, flags=A_NODESCT, server_wait_on_eof=False)
        archive = inspect_dri_archive_status(fts_path=self._fts_path)
        unified_snap: dict[str, Any] = {}
        try:
            from .gem_unified_spine import GemUnifiedSpine

            unified_snap = GemUnifiedSpine().snapshot()
        except Exception:
            unified_snap = {}
        return {
            "contract": AI_OS_SPINE_CONTRACT,
            "unified_spine": unified_snap,
            "syscalls_available": len(AI_SYSCALL_SPECS),
            "total_syscalls_executed": self._total_syscalls,
            "total_syscalls_denied": self._total_denied,
            "agents": [tok.to_dict() for tok in self._agents.values()],
            "rtm_kernel": {
                "processes_count": len(sysdat.get("processes") or []),
                "queues_count": len(sysdat.get("queues") or []),
                "consoles_count": len(sysdat.get("consoles") or []),
                "open_locks": len(sysdat.get("locks") or []),
                "tick": int(sysdat.get("tick") or 0),
            },
            "flexos_async": {
                "pending_asrs": self.flexos_async.pending_asr_count(),
                "max_asrs": DRI_MAX_ASRS,
                "bounded_t1_ok": self.flexos_async.pending_asr_count() <= DRI_MAX_ASRS,
            },
            "flexos_drivers": {
                "installed_lanes": [d.get("name") for d in self.driver_mgr.snapshot()],
            },
            "flexos_net_v86": {
                "locality_firewall": "sm: mid==0",
                "oip_memory_bytes": self.net_v86.net_oip_memory_bytes(),
                "sm_slots": sorted(self._sm_ids.keys()),
            },
            "pipe_peek_nondestructive": {
                "ok": bool(pipe_peek.get("ok")),
                "a_nodesct": True,
            },
            "dri_primary_corpus": archive,
            "cern_interlock": {
                "fsm_state": self.cern_fsm.state_name,
                "fsm_one_hot_ok": self.cern_fsm.verify_one_hot(),
                "post_mortem_frozen": bool(self.cern_freeze_ring.snapshot().get("frozen")),
                "reorder_outstanding": self.cern_reorder.outstanding_count,
            },
            "felix_elink_bus": self.felix_ring.stats(),
            "felix_verification": {
                "encoder_8b10b": self.encoder_8b10b.stats(),
                "flx_checker": self.flx_checker.stats(),
                "jtag_tap_state": self.jtag_tap.state,
                "jtag_reset_5_ones_proven": self.jtag_tap.verify_5_ones_reset_invariant(),
            },
            "timi_object_store": {
                "object_count": len(self.timi_store.list_objects()),
                "types": list(TIMI_OBJECT_TYPES.keys()),
            },
            "hacmp_quorum": self.hacmp_quorum.status(),
            "cern_boutique_corpus": inspect_cern_boutique_status(inventory_path=self._cern_inventory_path),
            "ibm_re_corpus": inspect_ibm_re_status(research_dir=self._ibm_re_research_dir),
            "live_sync_guard": check_gui_code_drift(self._boot_git_head),
            "loopback_only": True,
            "constitutional": constitutional_metadata(),
        }


__all__ = [
    "AI_OS_SPINE_CONTRACT",
    "AI_SYSCALL_BY_ID",
    "AI_SYSCALL_BY_NAME",
    "AI_SYSCALL_SPECS",
    "AiProcessToken",
    "AiSyscallSpec",
    "DEFAULT_CERN_INVENTORY_PATH",
    "DEFAULT_CORPUS_FTS_PATH",
    "DEFAULT_IBM_RE_RESEARCH_DIR",
    "Encoder8b10bFraming",
    "FELIX_CHUNK_TYPES",
    "FelixAiElinkBus",
    "FlxSequenceChecker",
    "GemAiOsSpine",
    "HacmpQuorumManager",
    "JtagTapVerifier",
    "K_SYMBOL_CODES",
    "TIMI_AUTHORITIES",
    "TIMI_OBJECT_TYPES",
    "TimiObject",
    "TimiObjectStore",
    "check_ibm4690_flexos_parity",
    "inspect_cern_boutique_status",
    "inspect_dri_archive_status",
    "inspect_ibm_re_status",
    "query_cern_boutique",
    "query_dri_corpus",
    "query_ibm_re_corpus",
]
