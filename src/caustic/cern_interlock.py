"""Clean-Room LHC-DAQ & TIM Hardware-Reliability Interlock Primitives for Bicameral GEM OS.

Pure Python 3 standard library clean-room implementation (`gem-cern-interlock/v1.0`)
of 10 radiation-hardened, deterministic hardware-reliability primitives inspired by
high-energy physics DAQ and Timing/Trigger/Control (TTC/TIM) engineering:
  1. `TripleModularVoter`        - Exact majority vote `Y=(A&B)|(B&C)|(A&C)` with live
                                   single-event-upset flag `SEU=(A^B)|(B^C)` for 3-way
                                   `agy-council` (`Neon` + `Carbon` + `Local Silicon`).
  2. `OneHotSafeFSM`             - Strict `popcount(state)==1` one-hot Core-3 Halbwachs
                                   FSM; any illegal state hard-resets to `IDLE/ABSTAIN`.
  3. `WupperParityRing`, `XoffMonitor`, & `PostMortemFreezeRing`
                                 - Cycle-parity wrap tracking (`even_pc == even_dma`),
                                   hysteretic `THRESH_ASSERT < THRESH_NEGATE` XOFF
                                   backpressure, and interlock-triggered forensic ring freeze.
  4. `WupperReorderBuffer`       - Tag-indexed occupancy bitmap retiring out-of-order
                                   async completions (`Neon`, `Carbon`, `Vulkan0`, `AVX-512`)
                                   strictly in causal issue order.
  5. `LcbFastBypassFrame` + `crc20_lcb` + `Ds2401Identity`
                                 - Constant-weight 4-of-8 balanced line-code framing,
                                   CRC-20 (`0x8359f`), fast-bypass abort preemption over
                                   slow queues, and pre-energize `family||uid||crc8` check.
  6. `IpbusCapabilityRegMap`     - Word-aligned hierarchical register map enforcing
                                   strict `r` / `w` / `rw` / `-` hardware access permissions.
  7. `ClockFailoverFSM`          - Two-stage glitch-free failover MUX (`EXT/INT -> SA -> TTC`),
                                   <=3-tick failover, >4-tick loss-of-clock fault, lock gating,
                                   and auto-recovering crate `TIM_OK`.
  8. `BusyAggregator`            - 16-slot masked-OR backpressure (`RB_Mask`), live/latch/
                                   monitor registers, partition `RODBUSYOUT`, and dual 48-bit
                                   deadtime counters.
  9. `ResonantTriggerVeto`       - Band-windowed Fixed-Frequency Trigger Veto (FFTV)
                                   suppressing periodic trigger storms in `[85, 2666)` ticks
                                   with `+/-40`-tick matcher, 1 ms veto, 2 us Local Emergency
                                   Action (LEA) hard-lockout, and dual-lock (jumper + bit) disable.
 10. `SyncCommandSequencer`      - Staggered `BCR`/`ECR`/`FER`/`CAL` command sequencer,
                                   protocol deadtime lockouts, 64-event Event-ID FIFO, and
                                   <=50 ns propagation latency verifier.

Zero third-party source files or proprietary binaries are copied or referenced.
Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import pathlib
import struct
from typing import Any, Generic, Mapping, Sequence, TypeVar

from .ccpm_kernel import canonical_sha384, constitutional_metadata

CERN_INTERLOCK_CONTRACT: str = "gem-cern-interlock/v1.1"
CRC20_POLY: int = 0x8359F
CRC8_MAXIM_POLY: int = 0x31
CRC32C_POLY_REFLECTED: int = 0x82F63B78

# TIM3C 10-source BUSY bit assignments (bit-exact with C99 dri_kernel.h)
BUSY_SRC_RB: int = 1 << 0
BUSY_SRC_XRB: int = 1 << 1
BUSY_SRC_VRB: int = 1 << 2
BUSY_SRC_XB: int = 1 << 3
BUSY_SRC_VBUSY: int = 1 << 4
BUSY_SRC_BURST: int = 1 << 5
BUSY_SRC_TEST: int = 1 << 6
BUSY_SRC_FFTV: int = 1 << 7
BUSY_SRC_CLK_SWITCH: int = 1 << 8
BUSY_SRC_DTB: int = 1 << 9

BUSY_SOURCE_NAMES: dict[int, str] = {
    BUSY_SRC_RB: "RB",
    BUSY_SRC_XRB: "XRB",
    BUSY_SRC_VRB: "VRB",
    BUSY_SRC_XB: "XB",
    BUSY_SRC_VBUSY: "VBUSY",
    BUSY_SRC_BURST: "BURST",
    BUSY_SRC_TEST: "TEST",
    BUSY_SRC_FFTV: "FFTV",
    BUSY_SRC_CLK_SWITCH: "CLK_SWITCH",
    BUSY_SRC_DTB: "DTB",
}

# TIM_plds Precedence Matrix (highest -> lowest)
FAST_CMD_PRECEDENCE: tuple[str, ...] = ("BCR", "FER", "TRIG", "CAL", "ECR", "SPARE")
FAST_CMD_BITS: dict[str, int] = {
    "BCR": 1 << 5,
    "FER": 1 << 4,
    "TRIG": 1 << 3,
    "CAL": 1 << 2,
    "ECR": 1 << 1,
    "SPARE": 1 << 0,
}

TWO_KEY_A_MAGIC: int = 0xA55A1983
TWO_KEY_B_MAGIC: int = 0x5AA52026


def crc32c_castagnoli(data: bytes, init: int = 0) -> int:
    """Bit-exact Castagnoli CRC-32C (RFC 3720: crc32c(b'123456789') == 0xE3069283)."""
    crc = (~int(init)) & 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ CRC32C_POLY_REFLECTED
            else:
                crc >>= 1
    return (~crc) & 0xFFFFFFFF

T = TypeVar("T")


# ---------------------------------------------------------------------------
# 1. Triple Modular Voter (Majority + Single-Event-Upset Flag)
# ---------------------------------------------------------------------------


class TripleModularVoter:
    """Exact bitwise/symbolic 3-voter majority `Y = (A&B)|(B&C)|(A&C)` & `SEU = (A^B)|(B^C)`."""

    @staticmethod
    def vote_bits(a: int, b: int, c: int) -> dict[str, Any]:
        ba, bb, bc = (1 if a else 0), (1 if b else 0), (1 if c else 0)
        y = (ba & bb) | (bb & bc) | (ba & bc)
        seu = (ba ^ bb) | (bb ^ bc)
        faulty_lane = None
        if seu:
            if ba != y:
                faulty_lane = "A"
            elif bb != y:
                faulty_lane = "B"
            elif bc != y:
                faulty_lane = "C"
        return {
            "majority": y,
            "seu": bool(seu),
            "unanimous": not bool(seu),
            "faulty_lane": faulty_lane,
        }

    @staticmethod
    def vote_symbols(a: str, b: str, c: str, *, labels: tuple[str, str, str] = ("neon", "carbon", "silicon")) -> dict[str, Any]:
        """Exact 3-way symbolic majority voter for `agy-council` (`Neon` + `Carbon` + `Local Silicon`)."""
        va, vb, vc = str(a).strip().upper(), str(b).strip().upper(), str(c).strip().upper()
        if va == vb == vc:
            return {
                "majority": va,
                "seu": False,
                "unanimous": True,
                "split_3way": False,
                "faulty_voter": None,
                "votes": {labels[0]: va, labels[1]: vb, labels[2]: vc},
            }
        if va == vb:
            return {
                "majority": va,
                "seu": True,
                "unanimous": False,
                "split_3way": False,
                "faulty_voter": labels[2],
                "votes": {labels[0]: va, labels[1]: vb, labels[2]: vc},
            }
        if va == vc:
            return {
                "majority": va,
                "seu": True,
                "unanimous": False,
                "split_3way": False,
                "faulty_voter": labels[1],
                "votes": {labels[0]: va, labels[1]: vb, labels[2]: vc},
            }
        if vb == vc:
            return {
                "majority": vb,
                "seu": True,
                "unanimous": False,
                "split_3way": False,
                "faulty_voter": labels[0],
                "votes": {labels[0]: va, labels[1]: vb, labels[2]: vc},
            }
        # All 3 voters disagree: fail-closed to ABSTAIN
        return {
            "majority": "ABSTAIN",
            "seu": True,
            "unanimous": False,
            "split_3way": True,
            "faulty_voter": "ALL_THREE_SPLIT",
            "votes": {labels[0]: va, labels[1]: vb, labels[2]: vc},
        }


# ---------------------------------------------------------------------------
# 2. One-Hot Safe FSM (popcount(state) == 1, Fail-Closed Hard Reset)
# ---------------------------------------------------------------------------


class OneHotSafeFSM:
    """One-hot Core-3 Halbwachs FSM (`IDLE -> PROPOSE -> GATE -> APPROVED -> EXEC -> AUDIT`).

    Enforces `popcount(state_mask) == 1` at every tick; any single-bit flip,
    zero-hot state, multi-hot corruption, or illegal transition hard-resets to
    `IDLE` (`0b000001`) and increments `fault_resets`.
    """

    STATES: dict[str, int] = {
        "IDLE": 1 << 0,
        "PROPOSE": 1 << 1,
        "GATE": 1 << 2,
        "APPROVED": 1 << 3,
        "EXEC": 1 << 4,
        "AUDIT": 1 << 5,
    }
    MASK_TO_NAME: dict[int, str] = {v: k for k, v in STATES.items()}
    ALLOWED_EDGES: dict[str, frozenset[str]] = {
        "IDLE": frozenset({"PROPOSE", "IDLE"}),
        "PROPOSE": frozenset({"GATE", "IDLE"}),
        "GATE": frozenset({"APPROVED", "AUDIT", "IDLE"}),
        "APPROVED": frozenset({"EXEC", "IDLE"}),
        "EXEC": frozenset({"AUDIT", "IDLE"}),
        "AUDIT": frozenset({"IDLE", "PROPOSE"}),
    }

    def __init__(self) -> None:
        self.state_mask: int = self.STATES["IDLE"]
        self.fault_resets: int = 0
        self.transitions: int = 0

    @property
    def state_name(self) -> str:
        return self.MASK_TO_NAME.get(self.state_mask, "CORRUPTED")

    def verify_one_hot(self) -> bool:
        """Return True iff `popcount(state_mask) == 1` and bit is in valid state table."""
        return bin(self.state_mask).count("1") == 1 and self.state_mask in self.MASK_TO_NAME

    def inject_raw_state_for_test(self, raw_mask: int) -> None:
        """Inject a corrupted bitmask (e.g., 0 or multi-hot) to verify fail-closed recovery."""
        self.state_mask = int(raw_mask) & 0x3F

    def step(self, target_name: str) -> dict[str, Any]:
        """Advance FSM if one-hot invariant and transition table hold; else hard-reset to IDLE."""
        if not self.verify_one_hot():
            corrupted = self.state_mask
            self.state_mask = self.STATES["IDLE"]
            self.fault_resets += 1
            return {
                "ok": False,
                "fault_reset": True,
                "reason": f"ONE_HOT_INVARIANT_VIOLATED:0b{corrupted:06b}",
                "state": "IDLE",
                "state_mask": self.state_mask,
                "fault_resets": self.fault_resets,
            }
        cur = self.state_name
        tgt = str(target_name).strip().upper()
        if tgt not in self.STATES or tgt not in self.ALLOWED_EDGES[cur]:
            self.state_mask = self.STATES["IDLE"]
            self.fault_resets += 1
            return {
                "ok": False,
                "fault_reset": True,
                "reason": f"ILLEGAL_TRANSITION:{cur}->{tgt}",
                "state": "IDLE",
                "state_mask": self.state_mask,
                "fault_resets": self.fault_resets,
            }
        self.state_mask = self.STATES[tgt]
        self.transitions += 1
        return {
            "ok": True,
            "fault_reset": False,
            "state": tgt,
            "state_mask": self.state_mask,
            "transitions": self.transitions,
        }


# ---------------------------------------------------------------------------
# 3. Wupper Parity Ring, Hysteretic XOFF Monitor & Post-Mortem Freeze Ring
# ---------------------------------------------------------------------------


class WupperParityRing(Generic[T]):
    """Fixed-capacity ring buffer with wrap cycle-parity (`even_write == even_read`)."""

    def __init__(self, capacity: int = 32) -> None:
        self.capacity = max(2, int(capacity))
        self._buf: list[T | None] = [None] * self.capacity
        self.write_ptr: int = 0
        self.read_ptr: int = 0
        self.even_write: bool = True
        self.even_read: bool = True

    @property
    def is_empty(self) -> bool:
        return self.write_ptr == self.read_ptr and self.even_write == self.even_read

    @property
    def is_full(self) -> bool:
        return self.write_ptr == self.read_ptr and self.even_write != self.even_read

    @property
    def count(self) -> int:
        if self.is_full:
            return self.capacity
        if self.write_ptr >= self.read_ptr:
            return self.write_ptr - self.read_ptr
        return self.capacity - (self.read_ptr - self.write_ptr)

    @property
    def free_slots(self) -> int:
        return self.capacity - self.count

    def push(self, item: T) -> bool:
        if self.is_full:
            return False
        self._buf[self.write_ptr] = item
        self.write_ptr += 1
        if self.write_ptr == self.capacity:
            self.write_ptr = 0
            self.even_write = not self.even_write
        return True

    def pop(self) -> T | None:
        if self.is_empty:
            return None
        val = self._buf[self.read_ptr]
        self._buf[self.read_ptr] = None
        self.read_ptr += 1
        if self.read_ptr == self.capacity:
            self.read_ptr = 0
            self.even_read = not self.even_read
        return val


class XoffMonitor:
    """Dual-threshold hysteretic backpressure monitor (`thresh_assert < thresh_negate`)."""

    def __init__(self, *, thresh_assert_free: int = 4, thresh_negate_free: int = 10) -> None:
        if thresh_assert_free >= thresh_negate_free:
            raise ValueError("Hysteresis invariant violated: require thresh_assert_free < thresh_negate_free")
        self.thresh_assert_free = int(thresh_assert_free)
        self.thresh_negate_free = int(thresh_negate_free)
        self.xoff_active: bool = False
        self.xoff_count: int = 0
        self.current_duration: int = 0
        self.peak_duration: int = 0

    def sample(self, free_slots: int) -> dict[str, Any]:
        free = int(free_slots)
        if not self.xoff_active and free <= self.thresh_assert_free:
            self.xoff_active = True
            self.xoff_count += 1
            self.current_duration = 1
        elif self.xoff_active:
            if free >= self.thresh_negate_free:
                self.xoff_active = False
                self.current_duration = 0
            else:
                self.current_duration += 1
        self.peak_duration = max(self.peak_duration, self.current_duration)
        return {
            "xoff_active": self.xoff_active,
            "xoff_count": self.xoff_count,
            "current_duration": self.current_duration,
            "peak_duration": self.peak_duration,
            "free_slots": free,
        }


class PostMortemFreezeRing:
    """Circular forensic trace ring that immediately freezes on interlock trip or SEU=1."""

    def __init__(self, capacity: int = 64) -> None:
        self.capacity = max(4, int(capacity))
        self._ring: deque[dict[str, Any]] = deque(maxlen=self.capacity)
        self.frozen: bool = False
        self.freeze_reason: str = ""
        self.frozen_sha384: str = ""

    def record(self, event: Mapping[str, Any]) -> bool:
        if self.frozen:
            return False
        self._ring.append(dict(event))
        return True

    def trigger_freeze(self, reason: str) -> dict[str, Any]:
        if not self.frozen:
            self.frozen = True
            self.freeze_reason = str(reason)
            self.frozen_sha384 = canonical_sha384({"reason": self.freeze_reason, "events": list(self._ring)})
        return self.snapshot()

    def clear_freeze(self) -> None:
        self.frozen = False
        self.freeze_reason = ""
        self.frozen_sha384 = ""

    def snapshot(self) -> dict[str, Any]:
        return {
            "frozen": self.frozen,
            "freeze_reason": self.freeze_reason,
            "event_count": len(self._ring),
            "frozen_sha384": self.frozen_sha384[:32],
            "events": list(self._ring),
        }


# ---------------------------------------------------------------------------
# 4. Wupper Tag-Indexed Reorder Buffer
# ---------------------------------------------------------------------------


class WupperReorderBuffer(Generic[T]):
    """Tag-indexed occupancy bitmap retiring out-of-order async worker results in-order."""

    def __init__(self, max_tags: int = 16) -> None:
        self.max_tags = max(2, int(max_tags))
        self._issued_order: deque[int] = deque()
        self._occupancy_bitmap: int = 0
        self._completed: dict[int, T] = {}
        self._next_tag: int = 0

    def allocate_tag(self) -> int:
        if len(self._issued_order) >= self.max_tags:
            raise OverflowError("Reorder buffer outstanding tags exhausted")
        for _ in range(self.max_tags):
            tag = self._next_tag
            self._next_tag = (self._next_tag + 1) % self.max_tags
            if not (self._occupancy_bitmap & (1 << tag)):
                self._occupancy_bitmap |= 1 << tag
                self._issued_order.append(tag)
                return tag
        raise OverflowError("No free tag found")

    def complete(self, tag: int, payload: T) -> list[tuple[int, T]]:
        """Mark `tag` complete and retire all contiguous ready head tags in issue order."""
        if not (self._occupancy_bitmap & (1 << tag)):
            raise KeyError(f"Tag {tag} is not outstanding")
        self._completed[tag] = payload
        retired: list[tuple[int, T]] = []
        while self._issued_order and self._issued_order[0] in self._completed:
            head = self._issued_order.popleft()
            val = self._completed.pop(head)
            self._occupancy_bitmap &= ~(1 << head)
            retired.append((head, val))
        return retired

    @property
    def outstanding_count(self) -> int:
        return len(self._issued_order)


# ---------------------------------------------------------------------------
# 5. LCB Fast-Bypass Frame, 4-of-8 Balanced Code, CRC-20 (0x8359f) & DS2401 ID
# ---------------------------------------------------------------------------

_BALANCED_4_OF_8_TABLE: tuple[int, ...] = tuple(
    b for b in range(256) if bin(b).count("1") == 4
)[:64]
_BALANCED_4_OF_8_INV: dict[int, int] = {sym: idx for idx, sym in enumerate(_BALANCED_4_OF_8_TABLE)}


def encode_6b8b(val6: int) -> int:
    """Map 6-bit symbol (0..63) to DC-balanced constant-weight 4-of-8 byte."""
    v = int(val6)
    if not (0 <= v < 64):
        raise ValueError(f"6b/8b input out of range [0, 63]: {v}")
    return _BALANCED_4_OF_8_TABLE[v]


def decode_6b8b(sym8: int) -> int:
    """Decode DC-balanced 4-of-8 byte; raises ValueError on any 1-bit flip."""
    s = int(sym8) & 0xFF
    if bin(s).count("1") != 4 or s not in _BALANCED_4_OF_8_INV:
        raise ValueError(f"6b/8b disparity/code error: 0x{s:02X} (popcount={bin(s).count('1')})")
    return _BALANCED_4_OF_8_INV[s]


def crc20_lcb(data: bytes, *, poly: int = CRC20_POLY) -> int:
    """Exact 20-bit CRC using generator polynomial `0x8359f`."""
    crc = 0
    for byte in data:
        crc ^= byte << 12
        for _ in range(8):
            if crc & 0x80000:
                crc = ((crc << 1) ^ poly) & 0xFFFFF
            else:
                crc = (crc << 1) & 0xFFFFF
    return crc


def crc8_maxim(data: bytes) -> int:
    """Standard Dallas/Maxim 8-bit CRC (`x^8 + x^5 + x^4 + 1`) for DS2401 64-bit ROM IDs."""
    crc = 0
    for b in data:
        cur = b
        for _ in range(8):
            mix = (crc ^ cur) & 0x01
            crc >>= 1
            if mix:
                crc ^= 0x8C
            cur >>= 1
    return crc & 0xFF


@dataclass(frozen=True)
class Ds2401Identity:
    """Pre-energize 64-bit hardware/module identity check (`family || 48-bit uid || crc8`)."""

    family_code: int
    uid_bytes: bytes  # 6 bytes
    crc8: int

    @classmethod
    def build(cls, uid6: bytes, *, family_code: int = 0x01) -> "Ds2401Identity":
        if len(uid6) != 6:
            raise ValueError("DS2401 UID must be exactly 6 bytes (48 bits)")
        body = bytes([family_code & 0xFF]) + bytes(uid6)
        return cls(family_code=family_code & 0xFF, uid_bytes=bytes(uid6), crc8=crc8_maxim(body))

    def verify(self) -> bool:
        if len(self.uid_bytes) != 6:
            return False
        body = bytes([self.family_code & 0xFF]) + self.uid_bytes
        return crc8_maxim(body) == (self.crc8 & 0xFF)

    def hex_rom(self) -> str:
        return (bytes([self.family_code & 0xFF]) + self.uid_bytes + bytes([self.crc8 & 0xFF])).hex().upper()


class LcbFastBypassChannel:
    """Dual-lane command channel where fast `L0A`/`BCR`/`ABORT` preempts slow queued work."""

    def __init__(self) -> None:
        self._fast_bypass: deque[dict[str, Any]] = deque()
        self._slow_cbus: deque[dict[str, Any]] = deque()

    def enqueue_slow(self, opcode6: int, payload: bytes) -> dict[str, Any]:
        frame = {
            "lane": "SLOW_CBUS",
            "sym8": encode_6b8b(opcode6),
            "payload_hex": payload.hex(),
            "crc20": crc20_lcb(bytes([opcode6 & 0x3F]) + payload),
        }
        self._slow_cbus.append(frame)
        return frame

    def inject_fast_bypass(self, opcode6: int, payload: bytes) -> dict[str, Any]:
        """Inject safety abort / BCR frame that strictly preempts slow queue."""
        frame = {
            "lane": "FAST_BYPASS",
            "sym8": encode_6b8b(opcode6),
            "payload_hex": payload.hex(),
            "crc20": crc20_lcb(bytes([opcode6 & 0x3F]) + payload),
        }
        self._fast_bypass.append(frame)
        return frame

    def pop_next(self) -> dict[str, Any] | None:
        raw = self._fast_bypass.popleft() if self._fast_bypass else (self._slow_cbus.popleft() if self._slow_cbus else None)
        if raw is None:
            return None
        op6 = decode_6b8b(raw["sym8"])
        payload = bytes.fromhex(raw["payload_hex"])
        expected_crc = crc20_lcb(bytes([op6]) + payload)
        if expected_crc != raw["crc20"]:
            raise ValueError("CRC-20 frame corruption detected")
        return {**raw, "opcode6": op6, "crc20_valid": True}


# ---------------------------------------------------------------------------
# 6. IPbus Capability Register Map (`r` / `w` / `rw` / `-`)
# ---------------------------------------------------------------------------


@dataclass
class IpbusRegister:
    name: str
    address: int
    permissions: str  # "r", "w", "rw", or "-"
    value: int = 0


class IpbusCapabilityRegMap:
    """Word-aligned capability register bank enforcing read-only SYSDAT for LLMs."""

    def __init__(self) -> None:
        self._regs: dict[str, IpbusRegister] = {}

    def define(self, name: str, address: int, permissions: str, initial: int = 0) -> None:
        perm = str(permissions).strip().lower()
        if perm not in ("r", "w", "rw", "-"):
            raise ValueError(f"Invalid IPbus permission {permissions!r}")
        self._regs[name] = IpbusRegister(name=name, address=int(address), permissions=perm, value=int(initial) & 0xFFFFFFFF)

    def read(self, name: str, *, caller: str = "chamber_ii") -> int:
        reg = self._regs[name]
        if "r" not in reg.permissions:
            raise PermissionError(f"IPbus READ denied on {name} (perm={reg.permissions}) for {caller}")
        return reg.value

    def write(self, name: str, value: int, *, caller: str = "chamber_ii") -> int:
        reg = self._regs[name]
        if "w" not in reg.permissions:
            raise PermissionError(f"IPbus WRITE denied on {name} (perm={reg.permissions}) for {caller}")
        reg.value = int(value) & 0xFFFFFFFF
        return reg.value


# ---------------------------------------------------------------------------
# 7. TIM Clock Selection & Glitch-Free Failover FSM (40.08 MHz TTC vs Local)
# ---------------------------------------------------------------------------


class ClockFailoverFSM:
    """Two-stage glitch-free clock failover (`EXT/INT -> SA -> TTC`, <=3-clk switch, >4-clk fault).

    Optional 2-phase holdoff (`stabilize_ticks=1`, `drain_ticks=7`, default off unless
    `enable_two_phase_holdoff=True`) enforces break-before-make (`active_enable_mask == 0`
    during the 1/8 stabilize window, followed by `7/8` drain while `clk_switch_busy=True`).
    """

    def __init__(self, *, enable_two_phase_holdoff: bool = False, stabilize_ticks: int = 1, drain_ticks: int = 7) -> None:
        self.active_clock: str = "INTCLK"  # Safe power-on default (local crystal / local silicon)
        self.pending_clock: str = "INTCLK"
        self.ttc_enabled: bool = False
        self.ext_enabled: bool = False
        self.qpll_present: bool = True
        self.qpll_locked: bool = False
        self.ttc_ready: bool = False
        self.missing_ticks: int = 0
        self.tim_ok: bool = True
        self.clk_switch_busy: bool = False
        self.failover_count: int = 0
        self.enable_two_phase_holdoff: bool = bool(enable_two_phase_holdoff)
        self.stabilize_ticks: int = max(1, int(stabilize_ticks))
        self.drain_ticks: int = max(1, int(drain_ticks))
        self.holdoff_remaining: int = 0
        self.active_enable_mask: int = 1 << 0
        self.overlap_glitches: int = 0

    @staticmethod
    def _mask_for(clk: str) -> int:
        return {"INTCLK": 1 << 0, "EXTCLK": 1 << 1, "TTCCLK": 1 << 2}.get(clk, 1 << 0)

    def step(
        self,
        *,
        ttc_clk_on: bool = False,
        ttc_ready: bool = False,
        qpll_locked: bool = False,
        ext_clk_on: bool = False,
        power_rail_ok: bool = True,
    ) -> dict[str, Any]:
        """Advance clock-select MUX and loss-of-clock supervisor by 1 cycle."""
        self.ttc_ready = bool(ttc_ready)
        self.qpll_locked = bool(qpll_locked)
        self.clk_switch_busy = False

        ttc_ok = bool(
            self.ttc_enabled
            and ttc_clk_on
            and self.ttc_ready
            and (not self.qpll_present or self.qpll_locked)
        )
        sa_target = "EXTCLK" if (self.ext_enabled and ext_clk_on) else "INTCLK"

        if self.ttc_enabled and not ttc_ok:
            self.missing_ticks += 1
        else:
            self.missing_ticks = 0

        prev_clk = self.active_clock
        desired_clk = self.active_clock
        if ttc_ok:
            desired_clk = "TTCCLK"
        elif self.active_clock == "TTCCLK" and self.missing_ticks >= 3:
            desired_clk = sa_target
        elif not self.ttc_enabled:
            desired_clk = sa_target
        elif self.active_clock != "TTCCLK":
            desired_clk = sa_target

        switched = False
        in_stabilize = False
        in_drain = False
        if self.enable_two_phase_holdoff:
            if self.holdoff_remaining == 0 and desired_clk != self.active_clock:
                self.pending_clock = desired_clk
                self.active_enable_mask = 0
                self.holdoff_remaining = self.stabilize_ticks + self.drain_ticks
                self.clk_switch_busy = True
                if self.active_clock == "TTCCLK" and desired_clk != "TTCCLK":
                    self.failover_count += 1
                switched = True
            if self.holdoff_remaining > 0:
                if self.holdoff_remaining > self.drain_ticks:
                    self.active_enable_mask = 0
                    in_stabilize = True
                else:
                    self.active_clock = self.pending_clock
                    self.active_enable_mask = self._mask_for(self.active_clock)
                    in_drain = True
                self.clk_switch_busy = True
                self.holdoff_remaining -= 1
                if self.holdoff_remaining == 0:
                    self.active_clock = self.pending_clock
                    self.active_enable_mask = self._mask_for(self.active_clock)
            else:
                self.active_enable_mask = self._mask_for(self.active_clock)
                self.clk_switch_busy = False
        else:
            if desired_clk != self.active_clock:
                if self.active_clock == "TTCCLK" and desired_clk != "TTCCLK":
                    self.clk_switch_busy = True
                    self.failover_count += 1
                self.active_clock = desired_clk
                switched = True
            self.active_enable_mask = self._mask_for(self.active_clock)

        if bin(self.active_enable_mask).count("1") > 1:
            self.overlap_glitches += 1
            self.active_clock = "INTCLK"
            self.active_enable_mask = 1 << 0

        clock_fault = self.ttc_enabled and self.missing_ticks > 4
        # TIM-OK drops on rail fault or >4-tick clock fault; auto-recovers once healthy
        self.tim_ok = bool(power_rail_ok and not clock_fault)

        return {
            "active_clock": self.active_clock,
            "active_enable_mask": self.active_enable_mask,
            "switched": switched or (self.active_clock != prev_clk),
            "clk_switch_busy": self.clk_switch_busy,
            "in_stabilize_phase": in_stabilize,
            "in_drain_phase": in_drain,
            "missing_ticks": self.missing_ticks,
            "clock_fault": clock_fault,
            "tim_ok": self.tim_ok,
            "failover_count": self.failover_count,
            "overlap_glitches": self.overlap_glitches,
        }


# ---------------------------------------------------------------------------
# 8. TIM 10-Source Busy Tree, 16-Slot Red Box Mask & Dual 48-Bit Counters
# ---------------------------------------------------------------------------


class BusyAggregator:
    """10-source TIM3C BUSY tree + 16-slot Red Box mask + legacy-OR audit + DebugCtl:9."""

    MASK_16: int = 0xFFFF
    MASK_48: int = (1 << 48) - 1

    def __init__(self, rb_mask: int = 0xFFFF, *, strict_mask_mode: bool = True) -> None:
        self.rb_mask: int = int(rb_mask) & self.MASK_16
        self.strict_mask_mode: bool = bool(strict_mask_mode)
        self.legacy_en_rod_busy: bool = False
        self.legacy_en_ext_busy: bool = False
        self.legacy_en_int_busy: bool = False
        self.sarb_disable: bool = False  # DebugCtl:9 standalone ROD busy mask
        self.live_reg: int = 0
        self.latch_reg: int = 0
        self.monitor_reg: int = 0
        self.overall_deadtime_48b: int = 0
        self.fftv_deadtime_48b: int = 0
        self.veto_id_count: int = 0
        self.legacy_override_warnings: int = 0

    def sample_slots(
        self,
        slot_busy_bits: int,
        *,
        fftv_veto_on: bool = False,
        clk_switch_busy: bool = False,
        v_rod_busy: bool = False,
        aux_sources_10b: int = 0,
        ticks: int = 1,
    ) -> dict[str, Any]:
        """Evaluate 10-source BUSY tree + Red Box mask + legacy-OR hazard + 48-bit counters."""
        raw = int(slot_busy_bits) & self.MASK_16
        masked = 0 if self.sarb_disable else (raw & self.rb_mask)
        self.live_reg = masked
        self.latch_reg |= masked
        self.monitor_reg |= raw

        active_10b = int(aux_sources_10b) & 0x03FF
        if masked != 0:
            active_10b |= BUSY_SRC_RB
        if fftv_veto_on:
            active_10b |= BUSY_SRC_FFTV
        if clk_switch_busy:
            active_10b |= BUSY_SRC_CLK_SWITCH
        if v_rod_busy:
            active_10b |= BUSY_SRC_VRB

        legacy_override_warning = bool(
            (self.legacy_en_rod_busy and raw != 0 and masked == 0 and not self.sarb_disable)
            or (self.legacy_en_ext_busy and (aux_sources_10b & (BUSY_SRC_XB | BUSY_SRC_XRB)) != 0 and self.rb_mask == 0)
            or (self.legacy_en_int_busy and (aux_sources_10b & (BUSY_SRC_VBUSY | BUSY_SRC_TEST)) != 0 and self.rb_mask == 0)
        )
        if legacy_override_warning:
            self.legacy_override_warnings += 1

        rod_busy_out = bool(active_10b != 0)
        if not self.strict_mask_mode and legacy_override_warning:
            rod_busy_out = True
            active_10b |= BUSY_SRC_RB

        dt = max(1, int(ticks))
        if rod_busy_out:
            self.overall_deadtime_48b = (self.overall_deadtime_48b + dt) & self.MASK_48
        if active_10b & BUSY_SRC_FFTV:
            self.fftv_deadtime_48b = (self.fftv_deadtime_48b + dt) & self.MASK_48
            self.veto_id_count += 1

        return {
            "rod_busy_out": rod_busy_out,
            "masked_rb_hex": f"0x{masked:04X}",
            "latch_hex": f"0x{self.latch_reg:04X}",
            "active_sources_10b": active_10b,
            "active_source_names": [nm for bit, nm in BUSY_SOURCE_NAMES.items() if active_10b & bit],
            "legacy_or_override_warning": legacy_override_warning,
            "sarb_disable": self.sarb_disable,
            "overall_deadtime_48b": self.overall_deadtime_48b,
            "fftv_deadtime_48b": self.fftv_deadtime_48b,
            "veto_id_count": self.veto_id_count,
        }

    def clear_latch(self) -> None:
        self.latch_reg = 0


# ---------------------------------------------------------------------------
# 9. TIM Fixed-Frequency Trigger Veto (FFTV) & Local Emergency Action (LEA)
# ---------------------------------------------------------------------------


class ResonantTriggerVeto:
    """Band-windowed FFTV suppressing periodic/resonant trigger loops (15-90 kHz analog).

    Exact TIM hardware constants (25 ns ticks):
      - `LOWER_TIME_CUT = 85` ticks (2.125 us, 471 kHz)
      - `UPPER_TIME_CUT = 2666` ticks (66.66 us, 15 kHz)
      - `PERIOD_ROLLOVER = 3026` ticks (75.66 us)
      - `MATCH_TOLERANCE = 40` ticks (1.0 us)
      - `VETO_DURATION = 40000` ticks (1.0 ms)
      - `LEA_GRACE_TICKS = 80` ticks (2.0 us CTP round-trip grace)
    Disabling FFTV requires BOTH `hardware_jumper_disable=True` AND `software_disable=True`.
    """

    LOWER_TIME_CUT: int = 85
    UPPER_TIME_CUT: int = 2666
    PERIOD_ROLLOVER: int = 3026
    MATCH_TOLERANCE: int = 40
    VETO_DURATION: int = 40000
    LEA_GRACE_TICKS: int = 80

    def __init__(self, *, match_level: int = 10, run_mode: bool = True) -> None:
        self.match_level = max(2, min(10, int(match_level)))
        self.run_mode = bool(run_mode)
        self.prev_dt: int | None = None
        self.match_count: int = 0
        self.veto_until_tick: int = -1
        self.veto_asserted_tick: int = -1
        self.lea_active: bool = False
        self.hardware_jumper_disable: bool = False
        self.software_disable: bool = False
        self.veto_activations: int = 0
        self.last_trigger_tick: int | None = None

    @property
    def disabled(self) -> bool:
        """Dual-lock invariant: requires BOTH hardware jumper AND software bit to disable."""
        return bool(self.hardware_jumper_disable and self.software_disable)

    def observe_trigger(self, tick: int) -> dict[str, Any]:
        """Process a trigger arrival at monotonic `tick` (25 ns units)."""
        t = int(tick)
        if self.disabled:
            self.last_trigger_tick = t
            return {"veto_active": False, "lea_active": False, "match_count": self.match_count, "disabled": True}

        if self.lea_active:
            self.last_trigger_tick = t
            return {
                "veto_active": True,
                "lea_active": True,
                "blocked": True,
                "assert_rod_busy_out": True,
                "tim_ok": False,
                "match_count": self.match_count,
            }

        # Check Local Emergency Action: triggers continuing > 2 us after veto assertion
        if self.veto_asserted_tick >= 0 and t <= self.veto_until_tick:
            if (t - self.veto_asserted_tick) > self.LEA_GRACE_TICKS:
                self.lea_active = True
                self.last_trigger_tick = t
                return {
                    "veto_active": True,
                    "lea_active": True,
                    "blocked": True,
                    "assert_rod_busy_out": True,
                    "tim_ok": False,
                    "reason": "LEA_TRIGGERS_PERSISTED_PAST_2US_GRACE",
                    "match_count": self.match_count,
                }

        if self.last_trigger_tick is not None:
            dt = max(0, t - self.last_trigger_tick)
            if dt < self.LOWER_TIME_CUT:
                pass
            elif dt >= self.UPPER_TIME_CUT:
                decay = dt // self.PERIOD_ROLLOVER
                self.match_count = max(0, self.match_count - max(1, decay))
                self.prev_dt = None
            else:
                if self.prev_dt is not None and abs(dt - self.prev_dt) <= self.MATCH_TOLERANCE:
                    self.match_count += 1
                else:
                    self.match_count = max(0, self.match_count - 1)
                self.prev_dt = dt

        self.last_trigger_tick = t

        if self.match_count >= self.match_level and t > self.veto_until_tick:
            self.veto_asserted_tick = t
            self.veto_until_tick = t + self.VETO_DURATION
            self.veto_activations += 1

        veto_active = t <= self.veto_until_tick
        return {
            "veto_active": veto_active,
            "lea_active": self.lea_active,
            "blocked": bool(self.lea_active or (veto_active and not self.run_mode)),
            "assert_rod_busy_out": bool(veto_active and self.run_mode),
            "tim_ok": not self.lea_active,
            "match_count": self.match_count,
            "veto_activations": self.veto_activations,
        }

    def clear_lea(self, current_tick: int) -> bool:
        """Clear LEA only after the 1 ms veto duration has elapsed."""
        if int(current_tick) <= self.veto_until_tick:
            return False
        self.lea_active = False
        self.match_count = 0
        self.prev_dt = None
        self.veto_asserted_tick = -1
        return True


# ---------------------------------------------------------------------------
# 10. TIM Synchronous Command Sequencer & Latency Budget Verifier
# ---------------------------------------------------------------------------


class SyncCommandSequencer:
    """Staggered BCR/ECR/FER/CAL fast-command sequencer with 64-event FIFO & <=50 ns check."""

    LOCKOUT_TICKS: dict[str, int] = {
        "L1A": 3,
        "BCR": 7,
        "ECR": 7,
        "FER": 7,
        "SPARE": 7,
    }
    MAX_L1A_LATENCY_NS: float = 50.0

    def __init__(self, *, bcr_stagger_clks: int = 6, cal_pipeline_delay: int = 132) -> None:
        self.bcr_stagger_clks = int(bcr_stagger_clks)
        self.cal_pipeline_delay = max(0, min(143, int(cal_pipeline_delay)))
        self.bcid: int = 0
        self.l1id: int = 0
        self.ecr_count: int = 0
        self.lockout_until_tick: int = 0
        self.event_id_fifo: deque[dict[str, int]] = deque(maxlen=64)

    def issue(self, cmd: str, tick: int, *, measured_latency_ns: float = 29.0) -> dict[str, Any]:
        c = str(cmd).strip().upper()
        t = int(tick)
        if t < self.lockout_until_tick:
            return {
                "ok": False,
                "reason": "PROTOCOL_DEADTIME_LOCKOUT",
                "cmd": c,
                "lockout_remaining": self.lockout_until_tick - t,
            }
        latency_ok = float(measured_latency_ns) <= self.MAX_L1A_LATENCY_NS
        if not latency_ok:
            return {
                "ok": False,
                "reason": f"L1A_LATENCY_BUDGET_EXCEEDED:{measured_latency_ns}ns>{self.MAX_L1A_LATENCY_NS}ns",
                "cmd": c,
            }

        if c == "CAL":
            lockout = 27 + self.cal_pipeline_delay + 3
        else:
            lockout = self.LOCKOUT_TICKS.get(c, 7)
        self.lockout_until_tick = t + lockout

        if c == "BCR":
            self.bcid = 0
        elif c in ("ECR", "FER"):
            self.ecr_count = (self.ecr_count + 1) & 0xFF
            self.l1id = (self.ecr_count << 24)
        elif c == "L1A":
            self.bcid = (self.bcid + 1) % 3564
            self.l1id += 1
            self.event_id_fifo.append({"l1id": self.l1id, "bcid": self.bcid, "tick": t})

        return {
            "ok": True,
            "cmd": c,
            "tick": t,
            "lockout_ticks": lockout,
            "bcr_stagger_clks": self.bcr_stagger_clks if c == "BCR" else 0,
            "bcid": self.bcid,
            "l1id": self.l1id,
            "fifo_depth": len(self.event_id_fifo),
            "measured_latency_ns": float(measured_latency_ns),
            "latency_budget_ok": latency_ok,
        }

    @staticmethod
    def check_fast_cmd_clash(
        cmds: Sequence[str],
        *,
        delayed_trig_pending: bool = False,
    ) -> dict[str, Any]:
        """Verify TIM_plds fast-command precedence (BCR > FER > TRIG > CAL > ECR > SPARE) & delayed-trigger clash."""
        eff_mask = 0
        for c in cmds:
            eff_mask |= FAST_CMD_BITS.get(str(c).strip().upper(), 0)
        if delayed_trig_pending:
            eff_mask |= FAST_CMD_BITS["TRIG"]
        clash = bin(eff_mask).count("1") > 1
        winner = None
        for nm in FAST_CMD_PRECEDENCE:
            if eff_mask & FAST_CMD_BITS[nm]:
                winner = nm
                break
        return {
            "ok": not clash,
            "clash_detected": clash,
            "winner": winner,
            "winner_bit": FAST_CMD_BITS.get(winner or "", 0),
            "effective_mask": eff_mask,
            "delayed_trig_pending": bool(delayed_trig_pending),
        }


# ---------------------------------------------------------------------------
# 11. Pillar 1 & Pillar 4 Additions: Torn-Write Frame, HCC 4-Class Scheduler,
#     Two-Key Kill Switch, 0xBnnn Echo Watchdog & Safe Intel Latency Audit
# ---------------------------------------------------------------------------


@dataclass
class TornWriteFrame:
    """Shared-memory torn-write guard frame (exact 64B cache-line mirror of C99 dri_torn_msg_t)."""

    head_len: int
    seq: int
    payload: bytes
    crc32c: int
    tail_len: int

    @classmethod
    def pack(cls, seq: int, data: bytes) -> "TornWriteFrame":
        if len(data) > 48:
            raise ValueError("Payload exceeds 48-byte single-cache-line torn-write frame")
        head_len = len(data)
        buf = struct.pack("<II", head_len, int(seq) & 0xFFFFFFFF) + data
        crc = crc32c_castagnoli(buf, 0)
        return cls(head_len=head_len, seq=int(seq) & 0xFFFFFFFF, payload=bytes(data), crc32c=crc, tail_len=head_len)

    def verify(self) -> bool:
        if self.head_len != self.tail_len or self.head_len > 48 or len(self.payload) != self.head_len:
            return False
        buf = struct.pack("<II", self.head_len, self.seq & 0xFFFFFFFF) + self.payload
        return crc32c_castagnoli(buf, 0) == (self.crc32c & 0xFFFFFFFF)


class HccPriorityScheduler:
    """HCC 4-class priority scheduler (HIGH > weighted RIGHT/LEFT > LOW) + early XOFF at cap-1."""

    CLASSES: tuple[str, ...] = ("HIGH", "RIGHT", "LEFT", "LOW")

    def __init__(self, *, capacity: int = 8, weight_right: int = 2, weight_left: int = 1) -> None:
        self.capacity = max(2, int(capacity))
        self.weight_right = max(1, int(weight_right))
        self.weight_left = max(1, int(weight_left))
        self._queues: dict[str, deque[Any]] = {c: deque() for c in self.CLASSES}
        self._rr_right = self.weight_right
        self._rr_left = self.weight_left
        self._prefer_right = True
        self.high_preemptions: int = 0

    def enqueue(self, cls: str, item: Any) -> bool:
        c = str(cls).strip().upper()
        if c not in self._queues:
            raise ValueError(f"Unknown priority class: {cls}")
        if len(self._queues[c]) >= self.capacity:
            return False
        self._queues[c].append(item)
        return True

    def xoff_classes(self) -> list[str]:
        """Assert early XOFF at capacity - 1 before any queue overflows."""
        return [c for c in self.CLASSES if len(self._queues[c]) >= (self.capacity - 1)]

    def dequeue(self) -> tuple[str, Any] | None:
        if self._queues["HIGH"]:
            if self._queues["RIGHT"] or self._queues["LEFT"] or self._queues["LOW"]:
                self.high_preemptions += 1
            return "HIGH", self._queues["HIGH"].popleft()
        if self._queues["RIGHT"] or self._queues["LEFT"]:
            if self._rr_right == 0 and self._rr_left == 0:
                self._rr_right = self.weight_right
                self._rr_left = self.weight_left
            if self._queues["RIGHT"] and self._queues["LEFT"]:
                if self._prefer_right and self._rr_right > 0:
                    self._rr_right -= 1
                    if self._rr_right == 0:
                        self._prefer_right = False
                    return "RIGHT", self._queues["RIGHT"].popleft()
                if self._rr_left > 0:
                    self._rr_left -= 1
                    if self._rr_left == 0:
                        self._prefer_right = True
                    return "LEFT", self._queues["LEFT"].popleft()
                self._rr_right = max(0, self.weight_right - 1)
                return "RIGHT", self._queues["RIGHT"].popleft()
            if self._queues["RIGHT"]:
                self._rr_right = max(0, self._rr_right - 1)
                return "RIGHT", self._queues["RIGHT"].popleft()
            self._rr_left = max(0, self._rr_left - 1)
            return "LEFT", self._queues["LEFT"].popleft()
        if self._queues["LOW"]:
            return "LOW", self._queues["LOW"].popleft()
        return None


class TwoKeyKillSwitch:
    """Two-key launch interlock requiring two independent enable registers + matching nonce."""

    def __init__(self) -> None:
        self._reg_key_a: int = 0
        self._reg_key_b: int = 0
        self._nonce_a: int = 0
        self._nonce_b: int = 0
        self.fires_approved: int = 0
        self.fires_denied: int = 0

    def arm_a(self, key_a: int, nonce: int) -> None:
        self._reg_key_a = int(key_a) & 0xFFFFFFFF
        self._nonce_a = int(nonce)

    def arm_b(self, key_b: int, nonce: int) -> None:
        self._reg_key_b = int(key_b) & 0xFFFFFFFF
        self._nonce_b = int(nonce)

    def fire(self, nonce: int) -> dict[str, Any]:
        ok = bool(
            self._reg_key_a == TWO_KEY_A_MAGIC
            and self._reg_key_b == TWO_KEY_B_MAGIC
            and self._nonce_a == int(nonce)
            and self._nonce_b == int(nonce)
            and int(nonce) != 0
        )
        # Auto-disarm both independent registers immediately
        self._reg_key_a = 0
        self._reg_key_b = 0
        self._nonce_a = 0
        self._nonce_b = 0
        if ok:
            self.fires_approved += 1
        else:
            self.fires_denied += 1
        return {
            "authorized": ok,
            "reason": "TWO_KEY_VERIFIED" if ok else "AUTH_LOCKED_TWO_KEY_REQUIRED",
            "fires_approved": self.fires_approved,
            "fires_denied": self.fires_denied,
        }


class EchoWatchdog:
    """Stuck-command watchdog emitting unsolicited 0xBnnn timeout reply on hung Chamber-II calls."""

    def __init__(self) -> None:
        self.armed: bool = False
        self.cmd_id: int = 0
        self.deadline_tick: int = 0
        self.timeouts_emitted: int = 0
        self.last_error_code: int = 0

    def arm(self, cmd_id: int, now_tick: int, timeout_ticks: int) -> None:
        self.armed = True
        self.cmd_id = int(cmd_id) & 0x0FFF
        self.deadline_tick = int(now_tick) + int(timeout_ticks)

    def ack(self, cmd_id: int) -> bool:
        if self.armed and (int(cmd_id) & 0x0FFF) == self.cmd_id:
            self.armed = False
            return True
        return False

    def poll(self, now_tick: int) -> dict[str, Any]:
        if self.armed and int(now_tick) > self.deadline_tick:
            code = 0xB000 | self.cmd_id
            self.armed = False
            self.timeouts_emitted += 1
            self.last_error_code = code
            return {
                "timed_out": True,
                "error_code": code,
                "error_hex": f"0x{code:04X}",
                "timeouts_emitted": self.timeouts_emitted,
            }
        return {"timed_out": False, "error_code": 0, "error_hex": "0x0000", "timeouts_emitted": self.timeouts_emitted}


def check_intel_latency_posture(
    *,
    ptrace_scope_override: int | None = None,
    governor_override: str | None = None,
) -> dict[str, Any]:
    """Read-only Intel Linux latency & security posture audit (flags ptrace_scope==0 as SECURITY_WARNING)."""
    warnings: list[str] = []

    if ptrace_scope_override is not None:
        ptrace_scope: int | None = int(ptrace_scope_override)
    else:
        p = pathlib.Path("/proc/sys/kernel/yama/ptrace_scope")
        try:
            ptrace_scope = int(p.read_text(encoding="utf-8").strip()) if p.is_file() else None
        except Exception:
            ptrace_scope = None

    if ptrace_scope == 0:
        warnings.append("SECURITY_WARNING: kernel.yama.ptrace_scope==0 weakens process isolation (keep >= 1)")

    if governor_override is not None:
        governor = str(governor_override).strip()
    else:
        gp = pathlib.Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
        try:
            governor = gp.read_text(encoding="utf-8").strip() if gp.is_file() else "unknown"
        except Exception:
            governor = "unknown"

    if governor == "throughput-performance":
        warnings.append("LATENCY_WARNING: throughput-performance profile overrides deterministic latency mode")

    hugepages_mounted = pathlib.Path("/dev/hugepages").is_dir()
    resctrl_mounted = pathlib.Path("/sys/fs/resctrl/info").is_dir()

    return {
        "ptrace_scope": ptrace_scope,
        "ptrace_hardened": ptrace_scope is None or ptrace_scope >= 1,
        "scaling_governor": governor,
        "hugepages_dir_present": hugepages_mounted,
        "resctrl_mounted": resctrl_mounted,
        "warnings": warnings,
        "security_ok": not any(w.startswith("SECURITY_WARNING:") for w in warnings),
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Unified Core-3 Hardware Interlock Supervisor
# ---------------------------------------------------------------------------


class CernInterlockSupervisor:
    """Combines all 10 clean-room LHC-DAQ + TIM primitives into one Core-3 interlock guard."""

    def __init__(self) -> None:
        self.voter = TripleModularVoter()
        self.fsm = OneHotSafeFSM()
        self.ring: WupperParityRing[dict[str, Any]] = WupperParityRing(capacity=32)
        self.xoff = XoffMonitor(thresh_assert_free=4, thresh_negate_free=10)
        self.post_mortem = PostMortemFreezeRing(capacity=64)
        self.reorder: WupperReorderBuffer[dict[str, Any]] = WupperReorderBuffer(max_tags=16)
        self.lcb = LcbFastBypassChannel()
        self.regmap = IpbusCapabilityRegMap()
        self.regmap.define("SYSDAT_SNAPSHOT", 0x0000, "r", 0)
        self.regmap.define("SAFETY_LOCKOUT", 0x0004, "-", 1)
        self.regmap.define("AUDIT_COUNTER", 0x0008, "rw", 0)
        self.clock = ClockFailoverFSM()
        self.busy = BusyAggregator(rb_mask=0xFFFF)
        self.fftv = ResonantTriggerVeto(match_level=10, run_mode=True)
        self.seq = SyncCommandSequencer()
        self.kernel_identity = Ds2401Identity.build(b"\x47\x45\x4D\x4F\x53\x01", family_code=0x01)
        self._tick: int = 0

    def status(self) -> dict[str, Any]:
        return {
            "contract": CERN_INTERLOCK_CONTRACT,
            "fsm_state": self.fsm.state_name,
            "fsm_one_hot_ok": self.fsm.verify_one_hot(),
            "fsm_fault_resets": self.fsm.fault_resets,
            "xoff_active": self.xoff.xoff_active,
            "post_mortem_frozen": self.post_mortem.frozen,
            "active_clock": self.clock.active_clock,
            "tim_ok": self.clock.tim_ok and not self.fftv.lea_active,
            "fftv_lea_active": self.fftv.lea_active,
            "ds2401_rom": self.kernel_identity.hex_rom(),
            "ds2401_valid": self.kernel_identity.verify(),
            "overall_deadtime_48b": self.busy.overall_deadtime_48b,
            "constitutional": constitutional_metadata(),
        }


__all__ = [
    "BUSY_SOURCE_NAMES",
    "BUSY_SRC_BURST",
    "BUSY_SRC_CLK_SWITCH",
    "BUSY_SRC_DTB",
    "BUSY_SRC_FFTV",
    "BUSY_SRC_RB",
    "BUSY_SRC_TEST",
    "BUSY_SRC_VBUSY",
    "BUSY_SRC_VRB",
    "BUSY_SRC_XB",
    "BUSY_SRC_XRB",
    "BusyAggregator",
    "CERN_INTERLOCK_CONTRACT",
    "CRC20_POLY",
    "CRC32C_POLY_REFLECTED",
    "CernInterlockSupervisor",
    "ClockFailoverFSM",
    "Ds2401Identity",
    "EchoWatchdog",
    "FAST_CMD_BITS",
    "FAST_CMD_PRECEDENCE",
    "HccPriorityScheduler",
    "IpbusCapabilityRegMap",
    "IpbusRegister",
    "LcbFastBypassChannel",
    "OneHotSafeFSM",
    "PostMortemFreezeRing",
    "ResonantTriggerVeto",
    "SyncCommandSequencer",
    "TWO_KEY_A_MAGIC",
    "TWO_KEY_B_MAGIC",
    "TornWriteFrame",
    "TripleModularVoter",
    "TwoKeyKillSwitch",
    "WupperParityRing",
    "WupperReorderBuffer",
    "XoffMonitor",
    "check_intel_latency_posture",
    "crc20_lcb",
    "crc32c_castagnoli",
    "crc8_maxim",
    "decode_6b8b",
    "encode_6b8b",
]
