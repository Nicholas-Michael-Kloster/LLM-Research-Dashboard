"""Synchronous observers and bisimulation reduction for the conformal router kernel.

Follows Halbwachs, Synchronous Programming of Reactive Systems (1993):
  - Ch. 4.2.4 and 5.1: instantaneous cycles are causality errors; a `pre` delay breaks them.
  - Ch. 9: safety properties written as past-time Boolean observers, checked exhaustively
    over reachable (kernel state, observer memory) pairs under an environment assumption.
  - Ch. 10: hide internal actions as tau, saturate, refine to the coarsest weak bisimulation.

The kernel is a finite Mealy automaton. A transition reads one input event and emits one
output signal. Internal steps carry no input and a hidden output (label `tau`).
Everything here is pure standard library and deterministic.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable

TAU = "tau"

INPUTS = ("settled", "contested", "taint", "peer_disagree", "commit", "reset")
OBSERVABLE_OUTPUTS = frozenset(
    {"silent_pass", "peer_call", "await", "quarantine", "abstain", "emit_ok", "clear"}
)


@dataclass(frozen=True)
class Transition:
    src: str
    inp: str | None
    out: str
    dst: str

    @property
    def label(self) -> str:
        return TAU if self.inp is None else f"{self.inp}?/{self.out}!"


@dataclass
class FiniteAutomaton:
    states: tuple[str, ...]
    initial: str
    transitions: tuple[Transition, ...]
    name: str = "kernel"

    def out_edges(self, state: str) -> list[Transition]:
        return [t for t in self.transitions if t.src == state]

    def reachable(self) -> list[str]:
        seen = {self.initial}
        order = [self.initial]
        queue = deque([self.initial])
        while queue:
            s = queue.popleft()
            for t in self.out_edges(s):
                if t.dst not in seen:
                    seen.add(t.dst)
                    order.append(t.dst)
                    queue.append(t.dst)
        return order


# ---------------------------------------------------------------------------
# Kernel
# ---------------------------------------------------------------------------

def build_conformal_router_kernel(allow_unquarantined_emit: bool = False) -> FiniteAutomaton:
    """Six-state router and taint-quarantine kernel.

    Environment assumption (modular `assert C`): exactly one input per reaction, and
    `peer_disagree` occurs only while a peer call is outstanding (state S2_ESCALATE).

    With `allow_unquarantined_emit=True` the taint alert state is not yet latched and
    still accepts `commit`, so a tainted turn can be emitted. That is the flawed v1.
    """
    t: list[Transition] = []

    def add(src: str, inp: str | None, out: str, dst: str) -> None:
        t.append(Transition(src, inp, out, dst))

    # Ready class: S0_IDLE and S1_NO_TRADE behave alike; S0 enters S1 on `settled`.
    for ready in ("S0_IDLE", "S1_NO_TRADE"):
        add(ready, "settled", "silent_pass", "S1_NO_TRADE")
        add(ready, "contested", "peer_call", "S2_ESCALATE")
        add(ready, "taint", "quarantine", "S3_TAINT_ALERT")
        add(ready, "commit", "emit_ok", "S0_IDLE")
        add(ready, "reset", "clear", "S0_IDLE")

    # Escalated: a peer call is outstanding, no second call is issued.
    add("S2_ESCALATE", "settled", "await", "S2_ESCALATE")
    add("S2_ESCALATE", "contested", "await", "S2_ESCALATE")
    add("S2_ESCALATE", "commit", "emit_ok", "S0_IDLE")
    add("S2_ESCALATE", "taint", "quarantine", "S3_TAINT_ALERT")
    add("S2_ESCALATE", "peer_disagree", "quarantine", "S3_TAINT_ALERT")
    add("S2_ESCALATE", "reset", "clear", "S0_IDLE")

    # Taint alert: one internal latch step into quarantine.
    add("S3_TAINT_ALERT", None, "tau_latch", "S4_QUARANTINE")
    if allow_unquarantined_emit:
        add("S3_TAINT_ALERT", "commit", "emit_ok", "S0_IDLE")

    # Contained class: quarantine and abstain lock answer every input with `abstain`.
    for locked, again in (("S4_QUARANTINE", "S5_ABSTAIN_LOCK"), ("S5_ABSTAIN_LOCK", "S5_ABSTAIN_LOCK")):
        stay = locked
        add(locked, "settled", "abstain", stay)
        add(locked, "contested", "abstain", stay)
        add(locked, "commit", "abstain", stay)
        add(locked, "taint", "abstain", again)
        add(locked, "reset", "clear", "S0_IDLE")

    states = (
        "S0_IDLE", "S1_NO_TRADE", "S2_ESCALATE",
        "S3_TAINT_ALERT", "S4_QUARANTINE", "S5_ABSTAIN_LOCK",
    )
    name = "router_kernel_flawed_v1" if allow_unquarantined_emit else "router_kernel_v2"
    return FiniteAutomaton(states, "S0_IDLE", tuple(t), name)


# ---------------------------------------------------------------------------
# Causality (Halbwachs Ch. 5.1): instantaneous dependency cycles
# ---------------------------------------------------------------------------

def calibration_dependency_edges(zero_delay_cal_feedback: bool = False) -> list[tuple[str, str, bool]]:
    """Dependency edges (src, dst, has_pre_delay) of the calibration loop.

    Valid: the miscoverage error updates the threshold through a `pre` delay.
    Flawed (adaptive router, Example 1 of the paper): the error updates the
    threshold in the same instant that the threshold produced the decision.
    """
    return [
        ("test_input", "score", False),
        ("score", "decision", False),
        ("threshold", "decision", False),
        ("decision", "err", False),
        ("err", "threshold", not zero_delay_cal_feedback),
    ]


def check_causality_dag(edges: Iterable[tuple[str, str, bool]]) -> dict:
    """Return the instantaneous-cycle verdict for edges (src, dst, has_pre_delay)."""
    inst = [(a, b) for a, b, delayed in edges if not delayed]
    graph: dict[str, list[str]] = {}
    for a, b in inst:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, [])
    color: dict[str, int] = {}
    witness: list[str] = []

    def dfs(node: str, stack: list[str]) -> bool:
        color[node] = 1
        stack.append(node)
        for nxt in sorted(graph[node]):
            if color.get(nxt, 0) == 1:
                witness.extend(stack[stack.index(nxt):] + [nxt])
                return True
            if color.get(nxt, 0) == 0 and dfs(nxt, stack):
                return True
        stack.pop()
        color[node] = 2
        return False

    has_cycle = False
    for node in sorted(graph):
        if color.get(node, 0) == 0 and dfs(node, []):
            has_cycle = True
            break
    # Count instantaneous cycles through strongly connected components of size > 1 or self loops.
    cycle_count = _count_instantaneous_cycles(graph)
    return {
        "causality_ok": not has_cycle,
        "instantaneous_cycle_count": cycle_count,
        "cycle_witness": witness,
        "instantaneous_edges": len(inst),
    }


def _count_instantaneous_cycles(graph: dict[str, list[str]]) -> int:
    """Count strongly connected components that contain a cycle (Tarjan)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on: set[str] = set()
    stack: list[str] = []
    counter = [0]
    cycles = [0]

    def strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1 or v in graph[v]:
                cycles[0] += 1

    for v in sorted(graph):
        if v not in index:
            strong(v)
    return cycles[0]


# ---------------------------------------------------------------------------
# Lustre-style past-time observers (Halbwachs Ch. 9.1)
# ---------------------------------------------------------------------------

def never(b: bool) -> bool:
    """Safe value of `never(B)` at one instant: B must be false."""
    return not b


def implies(a: bool, b: bool) -> bool:
    return (not a) or b


def since(prev_state: bool, x: bool, y: bool) -> bool:
    """`since(X, Y)`: X has held at every instant after the last Y (inclusive of Y instant)."""
    return y or (prev_state and x)


def once_b_from_a_to_c(pending: bool, a: bool, b: bool, c: bool) -> tuple[bool, bool]:
    """Return (ok, pending') for `onceBfromAtoC`.

    `pending` is true when A occurred and no B has been seen at a strictly later instant.
    At an instant with C, the property holds iff not pending, or B holds in the same instant.
    A B in the same instant as A does not clear `pending`: containment must be confirmed
    by a later reaction before the next commit.
    """
    ok = not (c and pending and not b)
    new_pending = a or (pending and not b)
    return ok, new_pending


@dataclass(frozen=True)
class ObserverMemory:
    tainted: bool = False   # taint input seen since the last `clear` output
    pending: bool = False   # taint seen and no quarantine/abstain output since


OBSERVER_NAMES = (
    "OBS_1_NO_TAINTED_EMIT",
    "OBS_2_NO_TRADE_SILENCE",
    "OBS_3_BOUNDED_CONTAINMENT",
    "OBS_4_PRE_DELAY_CAUSALITY",
)


def step_observers(mem: ObserverMemory, inp: str, out: str) -> tuple[dict[str, bool], ObserverMemory]:
    taint_now = inp == "taint"
    tainted_now = mem.tainted or taint_now
    contain_out = out in ("quarantine", "abstain")
    obs1 = never(tainted_now and out == "emit_ok")
    obs2 = never(inp == "settled" and out == "peer_call")
    obs3, pending = once_b_from_a_to_c(mem.pending, taint_now, contain_out, inp == "commit")
    if out == "clear":
        tainted_now = False
        pending = False
    return (
        {"OBS_1_NO_TAINTED_EMIT": obs1, "OBS_2_NO_TRADE_SILENCE": obs2, "OBS_3_BOUNDED_CONTAINMENT": obs3},
        ObserverMemory(tainted_now, pending),
    )


def verify_safety_exhaustive(
    automaton: FiniteAutomaton,
    causality_edges: Iterable[tuple[str, str, bool]] | None = None,
) -> dict:
    """Breadth-first search of every reachable (kernel state, observer memory) pair.

    Returns exact counts, a pass/fail verdict per observer, and the shortest
    counterexample trace (list of transition labels) for each failed observer.
    """
    start = (automaton.initial, ObserverMemory())
    seen = {start}
    parent: dict[tuple[str, ObserverMemory], tuple[tuple[str, ObserverMemory], str] | None] = {start: None}
    queue = deque([start])
    edges_seen = 0
    failures: dict[str, list[str]] = {}

    def trace_to(node: tuple[str, ObserverMemory], last: str | None) -> list[str]:
        path: list[str] = [last] if last else []
        cur: tuple[str, ObserverMemory] | None = node
        while cur is not None and parent[cur] is not None:
            prev, label = parent[cur]  # type: ignore[misc]
            path.append(label)
            cur = prev
        return list(reversed(path))

    while queue:
        node = queue.popleft()
        state, mem = node
        for tr in automaton.out_edges(state):
            edges_seen += 1
            if tr.inp is None:
                nxt = (tr.dst, mem)
            else:
                verdicts, new_mem = step_observers(mem, tr.inp, tr.out)
                for name, ok in verdicts.items():
                    if not ok and name not in failures:
                        failures[name] = trace_to(node, tr.label)
                nxt = (tr.dst, new_mem)
            if nxt not in seen:
                seen.add(nxt)
                parent[nxt] = (node, tr.label)
                queue.append(nxt)

    causality = check_causality_dag(causality_edges) if causality_edges is not None else None
    if causality is not None and not causality["causality_ok"]:
        failures["OBS_4_PRE_DELAY_CAUSALITY"] = causality["cycle_witness"]
    per_observer = {name: name not in failures for name in OBSERVER_NAMES}
    if causality is None:
        per_observer["OBS_4_PRE_DELAY_CAUSALITY"] = True
    return {
        "kernel": automaton.name,
        "reachable_states": len(seen),
        "reachable_kernel_states": len({s for s, _ in seen}),
        "reachable_transitions": edges_seen,
        "all_safe": all(per_observer.values()),
        "per_observer": per_observer,
        "counterexamples": failures,
        "causality": causality,
    }


# ---------------------------------------------------------------------------
# Weak bisimulation reduction (Halbwachs Ch. 10)
# ---------------------------------------------------------------------------

def _hidden_label(tr: Transition, observable: frozenset[str]) -> str:
    if tr.inp is None or tr.out not in observable:
        return TAU
    return tr.label


def _tau_closure(automaton: FiniteAutomaton, observable: frozenset[str]) -> dict[str, set[str]]:
    closure = {s: {s} for s in automaton.states}
    for s in automaton.states:
        queue = deque([s])
        while queue:
            cur = queue.popleft()
            for tr in automaton.out_edges(cur):
                if _hidden_label(tr, observable) == TAU and tr.dst not in closure[s]:
                    closure[s].add(tr.dst)
                    queue.append(tr.dst)
    return closure


def saturate(automaton: FiniteAutomaton, observable: frozenset[str] = OBSERVABLE_OUTPUTS) -> dict[str, set[tuple[str, str]]]:
    """Weak transitions: s =a=> t iff s tau* a tau* t (a visible); s =tau=> t iff s tau* t."""
    closure = _tau_closure(automaton, observable)
    weak: dict[str, set[tuple[str, str]]] = {s: set() for s in automaton.states}
    for s in automaton.states:
        for mid in closure[s]:
            weak[s].add((TAU, mid))
            for tr in automaton.out_edges(mid):
                lab = _hidden_label(tr, observable)
                if lab == TAU:
                    continue
                for end in closure[tr.dst]:
                    weak[s].add((lab, end))
    return weak


def reduce_automaton_bisimulation(
    automaton: FiniteAutomaton,
    observable: frozenset[str] = OBSERVABLE_OUTPUTS,
    names: dict[str, str] | None = None,
) -> dict:
    """Coarsest weak-bisimulation quotient by iterative partition refinement.

    `names` maps a representative kernel state to a block name.
    """
    reach = automaton.reachable()
    restricted = FiniteAutomaton(
        tuple(reach), automaton.initial,
        tuple(t for t in automaton.transitions if t.src in reach), automaton.name,
    )
    weak = saturate(restricted, observable)
    block_of = {s: 0 for s in reach}
    iterations = [{"iteration": 0, "blocks": 1}]
    while True:
        sigs: dict[str, tuple] = {}
        for s in reach:
            sigs[s] = (block_of[s], tuple(sorted({(lab, block_of[d]) for lab, d in weak[s]})))
        ids: dict[tuple, int] = {}
        new_block = {}
        for s in reach:
            new_block[s] = ids.setdefault(sigs[s], len(ids))
        iterations.append({"iteration": len(iterations), "blocks": len(ids)})
        if len(ids) == len(set(block_of.values())):
            block_of = new_block
            break
        block_of = new_block
    groups: dict[int, list[str]] = {}
    for s in reach:
        groups.setdefault(block_of[s], []).append(s)

    def block_name(members: list[str], bid: int) -> str:
        if names:
            for m in members:
                if m in names:
                    return names[m]
        return f"C{bid}"

    # Number blocks so the initial block is first.
    order = sorted(groups, key=lambda b: (automaton.initial not in groups[b], min(groups[b])))
    label = {b: block_name(groups[b], i) for i, b in enumerate(order)}
    quotient: set[tuple[str, str, str, str]] = set()
    for s in reach:
        for tr in restricted.out_edges(s):
            lab = _hidden_label(tr, observable)
            if lab == TAU and block_of[tr.dst] == block_of[s]:
                continue
            quotient.add((label[block_of[s]], tr.inp or "", tr.out, label[block_of[tr.dst]]))
    q_transitions = tuple(
        Transition(a, inp or None, out, b) for a, inp, out, b in sorted(quotient)
    )
    q_states = tuple(label[b] for b in order)
    q_aut = FiniteAutomaton(q_states, label[block_of[automaton.initial]], q_transitions, automaton.name + "_quotient")
    seen_pairs: dict[tuple[str, str | None], set[tuple[str, str]]] = {}
    for tr in q_transitions:
        seen_pairs.setdefault((tr.src, tr.inp), set()).add((tr.out, tr.dst))
    deterministic = all(len(v) == 1 for v in seen_pairs.values())
    return {
        "quotient": q_aut,
        "blocks": {label[b]: sorted(groups[b]) for b in order},
        "iterations": iterations,
        "refinement_rounds": len(iterations) - 1,
        "deterministic": deterministic,
        "full_states": len(reach),
        "quotient_states": len(q_states),
    }


def weak_traces(automaton: FiniteAutomaton, depth: int, observable: frozenset[str] = OBSERVABLE_OUTPUTS) -> set[tuple[str, ...]]:
    """All weak (tau-skipping) visible traces up to `depth`."""
    weak = saturate(automaton, observable)
    traces: set[tuple[str, ...]] = {()}
    frontier: set[tuple[tuple[str, ...], str]] = {((), automaton.initial)}
    for _ in range(depth):
        nxt: set[tuple[tuple[str, ...], str]] = set()
        for trace, state in frontier:
            for lab, dst in weak[state]:
                if lab == TAU:
                    continue
                nxt.add((trace + (lab,), dst))
        traces |= {t for t, _ in nxt}
        frontier = nxt
    return traces


QUOTIENT_NAMES = {
    "S0_IDLE": "C0_READY",
    "S2_ESCALATE": "C1_ESCALATED",
    "S4_QUARANTINE": "C2_CONTAINED",
}
