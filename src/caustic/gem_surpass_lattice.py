"""Adapt-Advance-Surpass Boolean Join-Semilattice (B_2) Control Gate.

Formalizes the canonical Nuclide Research motto identity:

    adapt + advance + surpass
      = adapt + surpass
      = advance + surpass
      = advance + adapt
      = surpass

In any additive group/field (R, +), these equalities collapse trivially to
adapt = advance = surpass = 0. They admit a unique minimal non-degenerate
algebraic model as the 4-element Boolean join-semilattice B_2 = ({00, 01, 10, 11}, |):

    IDLE    = 0b00  (bottom)
    ADAPT   = 0b01  (epistemic boundary calibration, fail-closed safety, zero tail leak)
    ADVANCE = 0b10  (monotone verified capability gain, Lyapunov V(s_{t+1}) < V(s_t))
    SURPASS = 0b11  (unique supremum / absorbing top: ADAPT | ADVANCE)

Every identity holds identically under join (|), while neither ADAPT alone nor
ADVANCE alone equals SURPASS. Wired with a Halbwachs explicit `pre(state)` latch
for monotone release/research gating and fail-closed fault reset.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Iterable

from .ccpm_kernel import canonical_sha384, constitutional_metadata

SURPASS_LATTICE_CONTRACT: str = "nuclide-surpass-b2-lattice/v1.0"


class SurpassState(IntEnum):
    """Canonical 2-bit Boolean join-semilattice B_2."""

    IDLE = 0b00
    ADAPT = 0b01
    ADVANCE = 0b10
    SURPASS = 0b11

    @property
    def label(self) -> str:
        return {
            SurpassState.IDLE: "idle",
            SurpassState.ADAPT: "adapt",
            SurpassState.ADVANCE: "advance",
            SurpassState.SURPASS: "surpass",
        }[self]

    @property
    def optical_color(self) -> str:
        return {
            SurpassState.IDLE: "obsidian",
            SurpassState.ADAPT: "blue",
            SurpassState.ADVANCE: "pink",
            SurpassState.SURPASS: "blue+black+pink",
        }[self]


def lattice_join(*states: SurpassState | int) -> SurpassState:
    """Semilattice join operator (bitwise OR on B_2)."""
    acc = 0
    for st in states:
        val = int(st)
        if val not in (0, 1, 2, 3):
            raise ValueError(f"Invalid B_2 lattice element: {st!r}")
        acc |= val
    return SurpassState(acc)


def lattice_leq(a: SurpassState | int, b: SurpassState | int) -> bool:
    """Partial order a <= b iff (a | b) == b."""
    av = SurpassState(int(a))
    bv = SurpassState(int(b))
    return lattice_join(av, bv) == bv


def verify_motto_identities() -> dict[str, Any]:
    """Exhaustively check all motto identities and lattice axioms on B_2."""
    a = SurpassState.ADAPT
    v = SurpassState.ADVANCE
    s = SurpassState.SURPASS
    elems = (SurpassState.IDLE, a, v, s)

    motto_checks = {
        "adapt_plus_advance_plus_surpass_eq_surpass": lattice_join(a, v, s) == s,
        "adapt_plus_surpass_eq_surpass": lattice_join(a, s) == s,
        "advance_plus_surpass_eq_surpass": lattice_join(v, s) == s,
        "advance_plus_adapt_eq_surpass": lattice_join(v, a) == s,
        "adapt_ne_surpass": a != s,
        "advance_ne_surpass": v != s,
        "adapt_ne_advance": a != v,
    }

    commutative = all(lattice_join(x, y) == lattice_join(y, x) for x in elems for y in elems)
    associative = all(
        lattice_join(lattice_join(x, y), z) == lattice_join(x, lattice_join(y, z))
        for x in elems
        for y in elems
        for z in elems
    )
    idempotent = all(lattice_join(x, x) == x for x in elems)
    top_absorbing = all(lattice_join(x, s) == s for x in elems)
    bottom_identity = all(lattice_join(x, SurpassState.IDLE) == x for x in elems)

    all_ok = (
        all(motto_checks.values())
        and commutative
        and associative
        and idempotent
        and top_absorbing
        and bottom_identity
    )
    return {
        "contract": SURPASS_LATTICE_CONTRACT,
        "all_ok": all_ok,
        "motto_checks": motto_checks,
        "axioms": {
            "commutative": commutative,
            "associative": associative,
            "idempotent": idempotent,
            "top_absorbing": top_absorbing,
            "bottom_identity": bottom_identity,
        },
        "constitutional": constitutional_metadata(),
    }


@dataclass(frozen=True)
class GateEvaluation:
    """Single step observation mapped into B_2."""

    adapt_ok: bool
    advance_ok: bool
    integrity_fault: bool
    observed_state: SurpassState
    pre_state: SurpassState
    next_state: SurpassState
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapt_ok": self.adapt_ok,
            "advance_ok": self.advance_ok,
            "integrity_fault": self.integrity_fault,
            "observed_state": self.observed_state.label,
            "observed_bits": int(self.observed_state),
            "pre_state": self.pre_state.label,
            "next_state": self.next_state.label,
            "next_bits": int(self.next_state),
            "optical_color": self.next_state.optical_color,
            "note": self.note,
        }


def classify_observation(*, adapt_ok: bool, advance_ok: bool) -> SurpassState:
    """Map verified boolean predicates into B_2."""
    bits = (0b01 if adapt_ok else 0) | (0b10 if advance_ok else 0)
    return SurpassState(bits)


class SurpassLatticeLatch:
    """Halbwachs synchronous latch: state_t = IDLE if fault else pre(state) | Phi(obs_t)."""

    def __init__(self, initial_state: SurpassState = SurpassState.IDLE) -> None:
        self._state: SurpassState = SurpassState(int(initial_state))
        self._history: list[GateEvaluation] = []

    @property
    def state(self) -> SurpassState:
        return self._state

    @property
    def history(self) -> tuple[GateEvaluation, ...]:
        return tuple(self._history)

    def step(
        self,
        *,
        adapt_ok: bool,
        advance_ok: bool,
        integrity_fault: bool = False,
        note: str = "",
    ) -> GateEvaluation:
        pre = self._state
        obs = classify_observation(adapt_ok=adapt_ok, advance_ok=advance_ok)
        if integrity_fault:
            nxt = SurpassState.IDLE
        else:
            nxt = lattice_join(pre, obs)
        self._state = nxt
        ev = GateEvaluation(
            adapt_ok=bool(adapt_ok),
            advance_ok=bool(advance_ok),
            integrity_fault=bool(integrity_fault),
            observed_state=obs,
            pre_state=pre,
            next_state=nxt,
            note=str(note),
        )
        self._history.append(ev)
        return ev

    def summary(self) -> dict[str, Any]:
        payload = {
            "contract": SURPASS_LATTICE_CONTRACT,
            "final_state": self._state.label,
            "final_bits": int(self._state),
            "surpass_achieved": self._state == SurpassState.SURPASS,
            "n_steps": len(self._history),
            "trace": [ev.to_dict() for ev in self._history],
            "constitutional": constitutional_metadata(),
        }
        payload["receipt_sha384"] = canonical_sha384(payload)
        return payload


def evaluate_release_wave(checks: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Fold a sequence of verified release/research milestones through the B_2 latch."""
    latch = SurpassLatticeLatch()
    for item in checks:
        latch.step(
            adapt_ok=bool(item.get("adapt_ok", False)),
            advance_ok=bool(item.get("advance_ok", False)),
            integrity_fault=bool(item.get("integrity_fault", False)),
            note=str(item.get("note", "")),
        )
    return latch.summary()
