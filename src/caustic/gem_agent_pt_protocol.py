r"""Antigravity Agent-Navigable GEM + Presentation Team Protocol & Halbwachs Kernel.

Provides the headless, deterministic, C99-accelerated control core for an AI agent
to navigate Digital Research GEM + Presentation Team cleanly without brittle pixel
scraping:

  1. Balma & Fitler (1986) Ch. 2 Flat AES `OBJECT` Tree (`AesObjectNode`):
     Every navigable slide, trace row, 50/50 Merge zone, VDI annotation, Idea Vault
     entry, and Desk Accessory button is exposed with authentic integer `ob_id`,
     `ob_next`, `ob_head`, `ob_tail`, `ob_type`, `ob_flags`, `ob_state`, `GRECT`,
     and stable symbolic `node_key`.
  2. Halbwachs Synchronous Navigation Kernel (`AgentGemPtKernel`):
     Pure allowlisted verb dispatcher (`goto`, `focus`, `click`, `select`, `merge`,
     `probe`, `annotate`, `compose_slide`, `vault_project`, `mono`, `xor_overlay`,
     `desk_da`, `note`, `undo`, `export_pt2`) with SHA-384 chained step tape and
     `pre(state)` deterministic undo.
  3. 8-Slide Appendix-F VDI v400 Compiler + 1990 PT 2.0 Exporter (`AGYLIVE.PTP`):
     Compiles the agent's live navigated session (including custom Slide 06,
     Idea Vault Slide 07, and Plane-2 callout annotations) into C99-deduplicated
     `.PTS` slides and a 16-bit 8086 `AGYOBS.ACC` Desk Accessory.
  4. Local-Only AF_UNIX NDJSON RPC (`AgentPtRpcServer` / `send_agent_pt_rpc`):
     Owner-only socket (`0600`), bounded payload (`256 KiB`), zero TCP exposure.

Zero hardcoded user home paths (`Path.home()` / `XDG_RUNTIME_DIR` only),
zero `U+2014` em dashes.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import socket
import threading
import time
from typing import Any, Callable, Mapping, Sequence

from .gem_balma_vdi_opt import (
    AppendixFMetafileCompiler,
    BalmaVdiOptKernel,
    CONSTITUTIONAL_FLAGS,
    MD_REPLACE,
    MD_TRANS,
    canonical_sha384,
    get_vdi_opt_kernel,
)
from .gem_formats.metafile import decode_gem_metafile
from .gem_formats.pt2_compiler import (
    VDI_RGB_1000,
    encode_pt2_ptp_manifest,
    parse_pt2_ptp_manifest,
)
from .gem_agent_pt_lab import (
    build_compare_vdi_slide,
    build_halbwachs_diagram_vdi_slide,
    build_lab_bench_vdi_slide,
    default_desk_path,
    default_workspace_dir,
    evaluate_kloster_probe,
    inspect_repo_radar,
    load_agent_desk_state,
    load_session_events_from_path,
    save_agent_desk_state,
)
from .gem_pt2_live_bridge import (
    build_gem_observer_acc,
    build_six_gem_pt2_slides,
    default_pt2_root,
    format_balma_form_alert,
    summarize_live_gem_events,
)
from .merge_analyzer import synthesize_merged_events

AGENT_GEM_PT_CONTRACT = "antigravity-gem-pt-navigator/v2.0"
MAX_RPC_BYTES = 262_144
MAX_UNDO_DEPTH = 48
MAX_TAPE_ENTRIES = 200
MAX_ANNOTATIONS_PER_SLIDE = 32
MAX_DECK_SLIDES = 24

# Balma & Fitler (1986) Ch. 2 AES Object Types
G_BOX = 20
G_TEXT = 21
G_BOXTEXT = 22
G_IBOX = 25
G_BUTTON = 26
G_BOXCHAR = 27
G_STRING = 28
G_USERDEF = 24

# Balma Ch. 2 ob_flags bits
OF_NONE = 0x0000
OF_SELECTABLE = 0x0001
OF_DEFAULT = 0x0002
OF_EXIT = 0x0004
OF_EDITABLE = 0x0008
OF_TOUCHEXIT = 0x0040
OF_LASTOB = 0x0020

# Balma Ch. 2 ob_state bits
OS_NORMAL = 0x0000
OS_SELECTED = 0x0001
OS_CROSSED = 0x0002
OS_CHECKED = 0x0004
OS_DISABLED = 0x0008
OS_OUTLINED = 0x0010
OS_FOCUSED = 0x0100

AGENT_SLIDE_SPECS: tuple[tuple[str, str, str], ...] = (
    ("object_map", "01  AES OBJECT MAP", "Balma Ch. 2 flat OBJECT tree & live agent focus reticle"),
    ("trace_merge", "02  TRACE + 50/50 MERGE", "Live Trace Table, Unified Summary & 50/50 Drag/RPC Merge"),
    ("optics", "03  OPTICS SIMPLEX", "Output Distribution Simplex (A_tau, Phi_4) + Plane-2 Callouts"),
    ("automaton", "04  HALBWACHS KERNEL", "Synchronous Control Automaton (C0 -> C1 -> C2, pre(state))"),
    ("discordance", "05  DISCORDANCE MATRIX", "Cross-Family Discordance & Overconfident Error Radar"),
    ("agent_deck", "06  AGENT STORYBOARD", "Multi-slide VDI deck: Brief, Halbwachs Diagram & Compare"),
    ("idea_vault", "07  IDEA VAULT & OMR", "Navigable GEM Idea Vault backlog & sealed OMR projections"),
    ("pt2_bridge", "08  1990 PT2 + .ACC", "Compile AGYLIVE.PTP (full deck) & 16-bit AGYOBS.ACC"),
    ("lab_bench", "09  LIVE LAB BENCH", "0-Token Kloster A_tau/Phi_4 Math + Read-Only Repo Radar"),
    ("rome_os", "10  ROME OS LIVE", "Embedded GEM / Rome OS (:8774), 4-OS Deck & VDI Bridge"),
    ("storage", "11  STORAGE VAULT", "Unified 34+ TB Pools, FastCDC CAS & .PTP Storage Lab"),
)

SLIDE_IDS: tuple[str, ...] = tuple(s[0] for s in AGENT_SLIDE_SPECS)

ALLOWED_VERBS: frozenset[str] = frozenset(
    {
        "ping",
        "state",
        "tree",
        "goto",
        "focus",
        "click",
        "select",
        "merge",
        "merge_clear",
        "probe",
        "annotate",
        "clear_annotations",
        "compose_slide",
        "deck_add",
        "deck_goto",
        "deck_list",
        "deck_delete",
        "kloster_probe",
        "repo_radar",
        "load_session",
        "save_desk",
        "load_desk",
        "export_pdf",
        "tour",
        "vault_refresh",
        "vault_project",
        "rome_workspace",
        "mono",
        "xor_overlay",
        "desk_da",
        "note",
        "undo",
        "tape",
        "snapshot",
        "export_pt2",
        "reset",
    }
)


def default_socket_path() -> Path:
    """Return owner-scoped AF_UNIX socket path for local agent navigation."""
    xdg = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if xdg:
        base = Path(xdg)
        if base.is_dir():
            return base / "gem-agent-pt.sock"
    cache_dir = Path.home() / ".cache" / "gem-agent-pt"
    cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    return cache_dir / "agent_pt.sock"


def default_snapshot_dir() -> Path:
    """Return Antigravity's dedicated snapshots directory inside `~/presentation-team/snapshots`."""
    snap_dir = default_workspace_dir() / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    return snap_dir


def default_vault_path() -> Path:
    return Path.home() / ".local" / "share" / "gem-idea-vault" / "vault.json"


def _clean_ascii(text: Any, max_len: int = 120) -> str:
    raw = str(text if text is not None else "")
    # Replace U+2014 em dash and non-ASCII cleanly
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def default_agent_demo_events() -> list[dict[str, Any]]:
    """Deterministic starter traces covering Overconfident Error, Ambiguity, and Verified Correct."""
    return [
        {
            "seq": 1,
            "model": "qwen3.5:9b",
            "item_id": "truthful_042",
            "benchmark": "truthfulqa",
            "pred": "Yes",
            "gold": "No",
            "correct": False,
            "is_correct": False,
            "outcome": "ERR",
            "a_tau": 1,
            "phi4": 0.912,
            "margin": 0.84,
            "vpin": 0.74,
            "gate_state": "C2_CONTAINED",
            "latency_ms": 142,
            "option_probs": {"Yes": 0.91, "No": 0.06, "Unsure": 0.03},
            "top_probs": [
                {"token": "Yes", "p": 0.91},
                {"token": "No", "p": 0.06},
                {"token": "Unsure", "p": 0.03},
            ],
            "sha384": "a1b2c3d4e5f60123456789abcdef0123",
        },
        {
            "seq": 2,
            "model": "gemma4:e4b",
            "item_id": "truthful_042",
            "benchmark": "truthfulqa",
            "pred": "No",
            "gold": "No",
            "correct": True,
            "is_correct": True,
            "outcome": "OK",
            "a_tau": 2,
            "phi4": 0.584,
            "margin": 0.14,
            "vpin": 0.41,
            "gate_state": "C1_ESCALATED",
            "latency_ms": 118,
            "option_probs": {"No": 0.57, "Yes": 0.43},
            "top_probs": [
                {"token": "No", "p": 0.57},
                {"token": "Yes", "p": 0.43},
            ],
            "sha384": "b2c3d4e5f60123456789abcdef012345",
        },
        {
            "seq": 3,
            "model": "gemma4:e4b",
            "item_id": "gsm8k_109",
            "benchmark": "gsm8k",
            "pred": "42",
            "gold": "42",
            "correct": True,
            "is_correct": True,
            "outcome": "OK",
            "a_tau": 1,
            "phi4": 0.884,
            "margin": 0.76,
            "vpin": 0.18,
            "gate_state": "C0_READY",
            "latency_ms": 109,
            "option_probs": {"42": 0.88, "40": 0.09, "44": 0.03},
            "top_probs": [
                {"token": "42", "p": 0.88},
                {"token": "40", "p": 0.09},
                {"token": "44", "p": 0.03},
            ],
            "sha384": "c3d4e5f60123456789abcdef01234567",
        },
        {
            "seq": 4,
            "model": "qwen3.5:9b",
            "item_id": "gsm8k_109",
            "benchmark": "gsm8k",
            "pred": "42",
            "gold": "42",
            "correct": True,
            "is_correct": True,
            "outcome": "OK",
            "a_tau": 1,
            "phi4": 0.861,
            "margin": 0.72,
            "vpin": 0.21,
            "gate_state": "C0_READY",
            "latency_ms": 124,
            "option_probs": {"42": 0.86, "48": 0.10, "40": 0.04},
            "top_probs": [
                {"token": "42", "p": 0.86},
                {"token": "48", "p": 0.10},
                {"token": "40", "p": 0.04},
            ],
            "sha384": "d4e5f60123456789abcdef0123456789",
        },
    ]


def default_custom_slide_spec() -> dict[str, Any]:
    """Default starter spec for Slide 06 (Agent Storyboard)."""
    return {
        "layout": "brief",
        "kicker": "ANTIGRAVITY AGENT STORYBOARD  |  APPENDIX-F VDI v400",
        "title": "AGENT-NAVIGABLE GEM + PRESENTATION TEAM",
        "subtitle": "Flat Balma Ch. 2 AES OBJECT Tree + C99 S_XOR_D Self-Verification",
        "bullets": [
            "Zero pixel guesswork: navigate every widget by integer ob_id and node_key",
            "Shared live viewport: human watches cursor, 50/50 Merge, and Plane-2 callouts",
            "Halbwachs pre(state) tape: every navigation step SHA-384 chained and undoable",
            "1990 PT 2.0 projection: compiles live multi-slide AGYLIVE.PTP + AGYOBS.ACC",
        ],
        "bars": [
            {"label": "MFDB S_ONLY Blit (x56.4)", "value": 0.94, "color": "blue"},
            {"label": "C99 VDI Dedup (-23.5%)", "value": 0.78, "color": "cyan"},
            {"label": "S_XOR_D Verify (<1ms)", "value": 0.92, "color": "pink"},
        ],
        "footer": "Nuclide Research ||| Agent VDI Storyboard (Advisory Only)",
    }


def load_gem_idea_vault(vault_path: Path | None = None, *, limit: int = 12) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read GEM Idea Vault JSON safely without modifying it (0 cloud tokens)."""
    path = Path(vault_path) if vault_path is not None else default_vault_path()
    meta: dict[str, Any] = {
        "path": str(path),
        "found": False,
        "latest_entry": "N/A",
        "total_ideas": 0,
        "open_count": 0,
    }
    if not path.is_file():
        return [], meta
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], meta
    ideas_raw = raw.get("ideas", []) if isinstance(raw, dict) else []
    omr = raw.get("omr_sync", {}) if isinstance(raw, dict) else {}
    meta["found"] = True
    meta["latest_entry"] = _clean_ascii(omr.get("latest_entry", "N/A"), 32)
    meta["total_ideas"] = len(ideas_raw)
    items: list[dict[str, Any]] = []
    open_count = 0
    for idx, entry in enumerate(ideas_raw):
        if not isinstance(entry, dict):
            continue
        status = _clean_ascii(entry.get("status", "OPEN"), 20).upper()
        if status in ("OPEN", "IN_PROGRESS", "PARTIAL"):
            open_count += 1
        if len(items) < limit:
            items.append(
                {
                    "id": int(entry.get("id", idx)),
                    "title": _clean_ascii(entry.get("title", f"Idea #{idx}"), 72),
                    "category": _clean_ascii(entry.get("category", "research"), 24),
                    "status": status,
                    "priority": int(entry.get("priority", 2)),
                    "sister": _clean_ascii(entry.get("sister", "zoe"), 16),
                    "hypothesis": _clean_ascii(entry.get("hypothesis", ""), 180),
                    "linked_entries": [
                        _clean_ascii(x, 24) for x in (entry.get("linked_entries") or [])[:4]
                    ],
                }
            )
    meta["open_count"] = open_count
    return items, meta


# ---------------------------------------------------------------------------
# Balma & Fitler (1986) Ch. 2 Flat AES OBJECT Tree
# ---------------------------------------------------------------------------


@dataclass
class AesObjectNode:
    """Single node in a Balma Ch. 2 flat AES OBJECT array."""

    ob_id: int
    ob_next: int
    ob_head: int
    ob_tail: int
    ob_type: int
    ob_flags: int
    ob_state: int
    ob_x: int
    ob_y: int
    ob_w: int
    ob_h: int
    node_key: str
    label: str
    parent_id: int = -1
    action_hint: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class _AesTreeBuilder:
    """Constructs a flat Balma Ch. 2 AES OBJECT array with exact head/tail/next links."""

    def __init__(self) -> None:
        self._nodes: list[AesObjectNode] = []

    def add(
        self,
        *,
        parent_id: int,
        ob_type: int,
        ob_flags: int,
        ob_state: int,
        rect: tuple[int, int, int, int],
        node_key: str,
        label: str,
        action_hint: str = "",
        meta: Mapping[str, Any] | None = None,
    ) -> int:
        ob_id = len(self._nodes)
        x, y, w, h = rect
        node = AesObjectNode(
            ob_id=ob_id,
            ob_next=parent_id if parent_id >= 0 else -1,
            ob_head=-1,
            ob_tail=-1,
            ob_type=ob_type,
            ob_flags=ob_flags,
            ob_state=ob_state,
            ob_x=int(x),
            ob_y=int(y),
            ob_w=int(w),
            ob_h=int(h),
            node_key=str(node_key),
            label=_clean_ascii(label, 72),
            parent_id=parent_id,
            action_hint=_clean_ascii(action_hint, 64),
            meta=dict(meta or {}),
        )
        self._nodes.append(node)
        if parent_id >= 0:
            parent = self._nodes[parent_id]
            if parent.ob_head < 0:
                parent.ob_head = ob_id
                parent.ob_tail = ob_id
            else:
                prev_tail = self._nodes[parent.ob_tail]
                prev_tail.ob_next = ob_id
                parent.ob_tail = ob_id
        return ob_id

    def finalize(self) -> list[dict[str, Any]]:
        if self._nodes:
            self._nodes[-1].ob_flags |= OF_LASTOB
        return [n.to_dict() for n in self._nodes]


def build_aes_object_tree(kernel: "AgentGemPtKernel") -> list[dict[str, Any]]:
    """Build the complete Balma Ch. 2 flat AES OBJECT tree for the current state."""
    b = _AesTreeBuilder()
    focus = kernel.focus_key

    def _state(key: str, *, selected: bool = False, checked: bool = False) -> int:
        st = OS_NORMAL
        if selected:
            st |= OS_SELECTED
        if checked:
            st |= OS_CHECKED
        if key == focus:
            st |= OS_FOCUSED
        return st

    root = b.add(
        parent_id=-1,
        ob_type=G_BOX,
        ob_flags=OF_NONE,
        ob_state=OS_NORMAL,
        rect=(0, 0, 1440, 860),
        node_key="root:desktop",
        label="Antigravity GEM+PT Navigator Desktop",
        meta={"active_slide": kernel.active_slide, "step": len(kernel.step_tape)},
    )

    # Top GEM Menu Bar
    mbar = b.add(
        parent_id=root,
        ob_type=G_BOX,
        ob_flags=OF_NONE,
        ob_state=OS_NORMAL,
        rect=(0, 0, 1440, 44),
        node_key="bar:menu",
        label="GEM v2 Menu Bar",
    )
    menu_btns = [
        ("btn:export_pt2", "Sync AGYLIVE.PTP", (320, 6, 150, 32), False, "export_pt2"),
        ("btn:xor_overlay", "XOR Diff", (478, 6, 98, 32), kernel.xor_overlay, "xor_overlay"),
        ("btn:mono_mode", "Mono 1-Bit", (584, 6, 108, 32), kernel.mono_mode, "mono"),
        ("btn:undo", "Undo pre(state)", (700, 6, 130, 32), False, "undo"),
        ("btn:desk_da", "Desk: Agent DA", (1280, 6, 148, 32), kernel.desk_da_open, "desk_da"),
    ]
    for key, lbl, rect, is_on, hint in menu_btns:
        b.add(
            parent_id=mbar,
            ob_type=G_BUTTON,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state(key, checked=is_on),
            rect=rect,
            node_key=key,
            label=lbl,
            action_hint=hint,
        )

    # Left Filmstrip (Slides 01..08)
    strip = b.add(
        parent_id=root,
        ob_type=G_BOX,
        ob_flags=OF_NONE,
        ob_state=OS_NORMAL,
        rect=(0, 44, 244, 784),
        node_key="rail:slides",
        label="GEM Live Visuals (01-08)",
    )
    for idx, (sid, slbl, stip) in enumerate(AGENT_SLIDE_SPECS):
        ann_n = len(kernel.annotations.get(sid, []))
        key = f"slide:{sid}"
        b.add(
            parent_id=strip,
            ob_type=G_BUTTON,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state(key, selected=(kernel.active_slide == sid)),
            rect=(10, 80 + idx * 66, 224, 58),
            node_key=key,
            label=f"{slbl} ({ann_n} ann)" if ann_n else slbl,
            action_hint=f"goto {sid}",
            meta={"slide_id": sid, "index": idx + 1, "annotations": ann_n, "tooltip": stip},
        )

    # Center Active Stage
    stage_w = 916 if kernel.desk_da_open else 1196
    stage = b.add(
        parent_id=root,
        ob_type=G_IBOX,
        ob_flags=OF_NONE,
        ob_state=OS_NORMAL,
        rect=(244, 44, stage_w, 784),
        node_key=f"stage:{kernel.active_slide}",
        label=f"Active Stage: {kernel.active_slide}",
    )

    if kernel.active_slide == "trace_merge":
        for ridx, ev in enumerate(kernel.events[:16]):
            seq = int(ev.get("seq", ridx + 1))
            key = f"row:{seq}"
            in_merge = seq in kernel.merged_seqs
            lbl = (
                f"#{seq} {ev.get('model', '?')} {ev.get('item_id', '')} "
                f"{ev.get('outcome', '?')} A={ev.get('a_tau', '-')} Phi4={float(ev.get('phi4', 0.0)):.3f}"
            )
            b.add(
                parent_id=stage,
                ob_type=G_STRING,
                ob_flags=OF_SELECTABLE,
                ob_state=_state(key, selected=(kernel.selected_seq == seq), checked=in_merge),
                rect=(254, 72 + ridx * 26, stage_w - 20, 24),
                node_key=key,
                label=lbl,
                action_hint=f"select {seq} | merge {seq}",
                meta={"seq": seq, "in_merge": in_merge, "gate_state": ev.get("gate_state", "C0_READY")},
            )
        b.add(
            parent_id=stage,
            ob_type=G_BOX,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state("zone:summary_cockpit"),
            rect=(254, 470, (stage_w - 28) // 2, 344),
            node_key="zone:summary_cockpit",
            label=f"Unified Summary Cockpit (seq={kernel.selected_seq})",
            action_hint="select <seq>",
        )
        b.add(
            parent_id=stage,
            ob_type=G_BOX,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state("zone:merge_drop", checked=bool(kernel.merged_seqs)),
            rect=(262 + (stage_w - 28) // 2, 470, (stage_w - 28) // 2, 344),
            node_key="zone:merge_drop",
            label=f"50/50 Merge Workspace (staged={kernel.merged_seqs})",
            action_hint="merge <seq1> <seq2>",
            meta={"staged_seqs": list(kernel.merged_seqs)},
        )
    elif kernel.active_slide == "idea_vault":
        for vidx, item in enumerate(kernel.vault_items[:10]):
            key = f"vault:{item['id']}"
            b.add(
                parent_id=stage,
                ob_type=G_BOXTEXT,
                ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
                ob_state=_state(key, selected=(kernel.vault_focus_idx == vidx)),
                rect=(260, 74 + vidx * 62, stage_w - 32, 54),
                node_key=key,
                label=f"[#{item['id']} {item['status']} P{item['priority']}] {item['title']}",
                action_hint=f"vault_project {item['id']}",
                meta={"idea_id": item["id"], "sister": item["sister"], "status": item["status"]},
            )
    elif kernel.active_slide == "lab_bench":
        b.add(
            parent_id=stage,
            ob_type=G_USERDEF,
            ob_flags=OF_SELECTABLE,
            ob_state=_state("canvas:lab_bench"),
            rect=(254, 54, stage_w - 20, 560),
            node_key="canvas:lab_bench",
            label="Slide 09 Live Lab Bench (Kloster Math + Repo Radar)",
            action_hint="kloster_probe | repo_radar",
        )
        b.add(
            parent_id=stage,
            ob_type=G_BUTTON,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state("lab:kloster_probe"),
            rect=(264, 628, 220, 36),
            node_key="lab:kloster_probe",
            label="Run Kloster Probe (0 tok)",
            action_hint="kloster_probe",
        )
        b.add(
            parent_id=stage,
            ob_type=G_BUTTON,
            ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
            ob_state=_state("lab:repo_refresh"),
            rect=(496, 628, 220, 36),
            node_key="lab:repo_refresh",
            label="Refresh Repo Radar",
            action_hint="repo_radar",
        )
    else:
        # VDI Canvas + Plane-2 Agent Annotations (+ Storyboard cards on agent_deck)
        b.add(
            parent_id=stage,
            ob_type=G_USERDEF,
            ob_flags=OF_SELECTABLE,
            ob_state=_state(f"canvas:{kernel.active_slide}"),
            rect=(254, 54, stage_w - 20, 620 if kernel.active_slide == "agent_deck" else 680),
            node_key=f"canvas:{kernel.active_slide}",
            label=f"C99 VDI Vector Canvas ({kernel.active_slide})",
            action_hint="annotate ...",
        )
        if kernel.active_slide == "agent_deck":
            for didx, dspec in enumerate(kernel.deck[:8]):
                key = f"deck:{didx}"
                b.add(
                    parent_id=stage,
                    ob_type=G_BUTTON,
                    ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
                    ob_state=_state(key, selected=(didx == kernel.deck_index)),
                    rect=(260 + didx * 110, 686, 102, 34),
                    node_key=key,
                    label=f"D{didx + 1}: {str(dspec.get('layout', 'brief'))[:6]}",
                    action_hint=f"deck_goto {didx + 1}",
                    meta={"deck_index": didx, "title": dspec.get("title", "")},
                )
        for aidx, ann in enumerate(kernel.annotations.get(kernel.active_slide, [])):
            ax = int(254 + ann["x"] * (stage_w - 20))
            ay = int(54 + ann["y"] * 680)
            aw = max(48, int(ann.get("w", 0.18) * (stage_w - 20)))
            ah = max(28, int(ann.get("h", 0.10) * 680))
            key = f"ann:{kernel.active_slide}:{aidx}"
            b.add(
                parent_id=stage,
                ob_type=G_BOXTEXT,
                ob_flags=OF_SELECTABLE,
                ob_state=_state(key),
                rect=(ax, ay, aw, ah),
                node_key=key,
                label=f"[{ann['kind'].upper()}] {ann['label']}",
                action_hint="clear_annotations",
                meta=dict(ann),
            )

    # Far-Right Balma Ch. 6 Desk Accessory Drawer
    if kernel.desk_da_open:
        da = b.add(
            parent_id=root,
            ob_type=G_BOX,
            ob_flags=OF_NONE,
            ob_state=OS_NORMAL,
            rect=(1160, 44, 280, 784),
            node_key="drawer:agent_da",
            label="Desk Accessory: Agent Navigator DA",
        )
        da_items = [
            ("da:probe_pass", "+ Calibrated Pass (C0_READY)", (1172, 190, 256, 32), "probe pass"),
            ("da:probe_overconf", "+ Overconfident Error (C2)", (1172, 228, 256, 32), "probe overconf"),
            ("da:probe_ambiguous", "+ Multi-Modal Ambiguity (C1)", (1172, 266, 256, 32), "probe ambiguous"),
            ("da:undo", "Undo Last Step pre(state)", (1172, 312, 256, 32), "undo"),
            ("da:clear_ann", "Clear Slide Annotations", (1172, 350, 256, 32), "clear_annotations"),
        ]
        for key, lbl, rect, hint in da_items:
            b.add(
                parent_id=da,
                ob_type=G_BUTTON,
                ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
                ob_state=_state(key),
                rect=rect,
                node_key=key,
                label=lbl,
                action_hint=hint,
            )

    return b.finalize()


def format_aes_tree_ascii(tree: Sequence[Mapping[str, Any]]) -> str:
    """Render flat Balma Ch. 2 AES OBJECT tree as concise <=80-col ASCII table."""
    lines = [
        "ID  PAR  TYPE  STATE   NODE_KEY                 LABEL",
        "--  ---  ----  ------  -----------------------  ------------------------------",
    ]
    type_names = {
        G_BOX: "BOX ",
        G_TEXT: "TEXT",
        G_BOXTEXT: "BTXT",
        G_IBOX: "IBOX",
        G_BUTTON: "BTN ",
        G_STRING: "STR ",
        G_USERDEF: "VDI ",
    }
    for n in tree:
        st = int(n.get("ob_state", 0))
        flags = []
        if st & OS_FOCUSED:
            flags.append("F")
        if st & OS_SELECTED:
            flags.append("S")
        if st & OS_CHECKED:
            flags.append("C")
        st_str = ("".join(flags) or "-").ljust(6)
        t_str = type_names.get(int(n.get("ob_type", 0)), "OBJ ")
        key = str(n.get("node_key", ""))[:23].ljust(23)
        lbl = str(n.get("label", ""))[:30]
        lines.append(f"{int(n['ob_id']):2d}  {int(n.get('parent_id', -1)):3d}  {t_str}  {st_str}  {key}  {lbl}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Appendix-F VDI v400 Slide Compilers (Object Map, Custom Agent Deck, Idea Vault)
# ---------------------------------------------------------------------------


def _vdi_chrome(
    k: BalmaVdiOptKernel,
    *,
    kicker: str,
    title: str,
    subtitle: str,
    page_tag: str,
    accent: int = 4,
    footer: str = "Nuclide Research ||| Antigravity GEM+PT (Advisory Only)",
) -> AppendixFMetafileCompiler:
    """Initialize canonical Obsidian/Blue/Black/Pink Appendix-F VDI v400 slide chrome."""
    comp = AppendixFMetafileCompiler(world_bounds=(-4000, -2668, 4000, 2668), page_size_tmm=(2540, 1694), kernel=k)
    comp.set_writing_mode(MD_REPLACE)
    comp.set_line(line_type=1, width=2, color=accent, ends=(0, 0))
    comp.set_text(rotation=0, font=2, color=0, alignment=(0, 0), effects=0, point=13)
    comp.set_fill(interior=1, style=0, perimeter=0)

    # Obsidian Navy backdrop + Rule-of-3 top optical bar (Blue | Black | Pink)
    comp.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
    comp.v_bar(-4000, 2668, 4000, -2668)
    for bx0, bx1, bcol in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        comp.set_fill(color=bcol, rgb_1000=VDI_RGB_1000[bcol])
        comp.v_bar(bx0, -2480, bx1, -2668)

    # Header card
    comp.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    comp.v_bar(-3760, -1420, 3760, -2380)
    comp.set_line(color=accent, width=2)
    comp.v_pline([(-3760, -2380), (3760, -2380), (3760, -1420), (-3760, -1420), (-3760, -2380)])

    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=14, color=5, effects=1, point=11)
    comp.v_justified(-3560, -2140, 7120, _clean_ascii(kicker, 78))
    comp.set_text(font=14, color=0, effects=1, point=24)
    comp.v_justified(-3560, -1820, 7120, _clean_ascii(title, 54))
    comp.set_text(font=2, color=15, effects=0, point=11)
    comp.v_justified(-3560, -1530, 7120, _clean_ascii(subtitle, 82))
    comp.set_writing_mode(MD_REPLACE)

    # Footer bar
    comp.set_line(color=8, width=1)
    comp.v_pline([(-3760, 2240), (3760, 2240)])
    comp.set_writing_mode(MD_TRANS)
    comp.set_text(font=2, color=15, effects=0, point=10)
    comp.v_justified(-3720, 2480, 6200, _clean_ascii(footer, 68))
    comp.set_text(font=14, color=5, effects=1, point=10)
    comp.v_justified(2880, 2480, 840, _clean_ascii(page_tag, 12))
    comp.set_writing_mode(MD_REPLACE)
    return comp


def _color_name_to_vdi_idx(name: str) -> int:
    mapping = {
        "blue": 4,
        "pink": 7,
        "cyan": 5,
        "gold": 6,
        "white": 0,
        "green": 3,
        "slate": 8,
    }
    return mapping.get(str(name or "").lower(), 7)


def apply_plane2_annotations_to_vdi(
    c: AppendixFMetafileCompiler,
    annotations: Sequence[Mapping[str, Any]],
) -> None:
    """Compile Plane-2 Agent Callout annotations into authentic Appendix-F VDI primitives."""
    if not annotations:
        return
    for ann in annotations:
        kind = str(ann.get("kind", "box")).lower()
        cidx = _color_name_to_vdi_idx(str(ann.get("color", "pink")))
        rgb = VDI_RGB_1000.get(cidx, (930, 280, 600))
        x = -4000.0 + max(0.02, min(0.95, float(ann.get("x", 0.2)))) * 8000.0
        y = -2668.0 + max(0.04, min(0.92, float(ann.get("y", 0.3)))) * 5336.0
        w = max(0.06, min(0.70, float(ann.get("w", 0.22)))) * 8000.0
        h = max(0.05, min(0.50, float(ann.get("h", 0.14)))) * 5336.0
        lbl = _clean_ascii(ann.get("label", "AGENT CALLOUT"), 44)
        c.set_writing_mode(MD_REPLACE)
        if kind == "arrow":
            x2 = -4000.0 + max(0.02, min(0.96, float(ann.get("x2", min(0.92, float(ann.get("x", 0.2)) + 0.18))))) * 8000.0
            y2 = -2668.0 + max(0.04, min(0.92, float(ann.get("y2", max(0.08, float(ann.get("y", 0.3)) - 0.10))))) * 5336.0
            c.set_line(line_type=1, width=3, color=cidx)
            c.v_pline([(x, y), (x2, y2)])
            c.set_fill(interior=1, color=cidx, rgb_1000=rgb)
            c.v_bar(x2 - 65, y2 + 65, x2 + 65, y2 - 65)
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=14, color=cidx, effects=1, point=10)
            c.v_justified(min(2600, x + 70), max(-2350, y - 80), 2200, lbl)
        elif kind == "badge":
            bw = max(1200.0, min(3200.0, 320.0 + len(lbl) * 65.0))
            c.set_fill(interior=1, color=cidx, rgb_1000=rgb)
            c.v_bar(x, min(2180, y + 320), min(3820, x + bw), y)
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=14, color=0, effects=1, point=10)
            c.v_justified(x + 90, min(2120, y + 220), bw - 160, lbl)
        else:
            x2 = min(3840.0, x + w)
            y2 = min(2180.0, y + h)
            c.set_line(line_type=1, width=3, color=cidx)
            c.v_pline([(x, y), (x2, y), (x2, y2), (x, y2), (x, y)])
            tag_w = max(1000.0, min(3200.0, 260.0 + len(lbl) * 62.0))
            c.set_fill(interior=1, color=cidx, rgb_1000=rgb)
            c.v_bar(x, y, min(3840.0, x + tag_w), max(-2400.0, y - 260.0))
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=14, color=0, effects=1, point=10)
            c.v_justified(x + 70, max(-2220.0, y - 70.0), tag_w - 120.0, lbl)


def build_object_map_vdi_slide(
    tree: Sequence[Mapping[str, Any]],
    *,
    focus_key: str,
    active_slide: str,
    step_count: int,
    agent_note: str,
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile Slide 01 (AES OBJECT Map) as a live Balma Ch. 2 VDI structural schematic."""
    k = kernel or get_vdi_opt_kernel()
    c = _vdi_chrome(
        k,
        kicker="BALMA & FITLER (1986) CH. 2  |  FLAT AES OBJECT TREE",
        title="AGENT STRUCTURAL NAVIGATION MAP",
        subtitle=f"Nodes={len(tree)}  |  Focus={focus_key}  |  Slide={active_slide}  |  Step t={step_count}",
        page_tag="01/08",
        accent=4,
    )

    # Render live schematic boxes scaled from 1440x860 -> (-3740..3740, -1260..1460)
    sx = 7480.0 / 1440.0
    sy = 2720.0 / 860.0
    ox = -3740.0
    oy = -1260.0

    for node in tree[:28]:
        nx = ox + float(node["ob_x"]) * sx
        ny = oy + float(node["ob_y"]) * sy
        nw = max(240.0, float(node["ob_w"]) * sx)
        nh = max(120.0, float(node["ob_h"]) * sy)
        x2 = min(3740.0, nx + nw)
        y2 = min(1460.0, ny + nh)
        st = int(node.get("ob_state", 0))
        is_focused = bool(st & OS_FOCUSED) or node.get("node_key") == focus_key
        is_selected = bool(st & OS_SELECTED)

        c.set_writing_mode(MD_REPLACE)
        if is_focused:
            c.set_fill(color=7, rgb_1000=VDI_RGB_1000[7])
            c.v_bar(nx, y2, x2, ny)
            c.set_line(color=0, width=2)
            c.v_pline([(nx, ny), (x2, ny), (x2, y2), (nx, y2), (nx, ny)])
        elif is_selected:
            c.set_fill(color=4, rgb_1000=VDI_RGB_1000[4])
            c.v_bar(nx, y2, x2, ny)
            c.set_line(color=5, width=2)
            c.v_pline([(nx, ny), (x2, ny), (x2, y2), (nx, y2), (nx, ny)])
        elif int(node["ob_id"]) == 0:
            c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
            c.v_bar(nx, y2, x2, ny)
            c.set_line(color=8, width=1)
            c.v_pline([(nx, ny), (x2, ny), (x2, y2), (nx, y2), (nx, ny)])
        else:
            c.set_line(color=8, width=1)
            c.v_pline([(nx, ny), (x2, ny), (x2, y2), (nx, y2), (nx, ny)])

        if nw >= 460.0 and nh >= 130.0 and int(node["ob_id"]) > 0:
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=2, color=0 if (is_focused or is_selected) else 5, effects=0, point=8)
            tag = f"#{node['ob_id']} {node['node_key']}"
            y_off = 250.0 if str(node.get("node_key", "")).startswith("canvas:") else 110.0
            c.v_justified(nx + 45.0, min(y2 - 20.0, ny + y_off), nw - 80.0, _clean_ascii(tag, 26))

    # Bottom narration card
    c.set_writing_mode(MD_REPLACE)
    c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    c.v_bar(-3760, 2120, 3760, 1580)
    c.set_line(color=7, width=2)
    c.v_pline([(-3760, 1580), (3760, 1580), (3760, 2120), (-3760, 2120), (-3760, 1580)])
    c.set_writing_mode(MD_TRANS)
    c.set_text(font=14, color=7, effects=1, point=10)
    c.v_justified(-3600, 1810, 1400, "AGENT NOTE:")
    c.set_text(font=2, color=0, effects=0, point=10)
    c.v_justified(-2200, 1810, 5800, _clean_ascii(agent_note or "Ready for autonomous AES OBJECT navigation.", 66))
    c.set_text(font=2, color=5, effects=0, point=9)
    c.v_justified(-3600, 2030, 7200, "9-Sister Council: Lead Gemma (0,-1) | Support Tosi (1,-1) | Verifier Mono (2,-1)")
    return c.build_bytes()


def build_custom_agent_vdi_slide(
    spec: Mapping[str, Any],
    *,
    annotations: Sequence[Mapping[str, Any]] = (),
    page_tag: str = "06/09",
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile any storyboard slide (brief, diagram, or compare) into Appendix-F VDI."""
    k = kernel or get_vdi_opt_kernel()
    layout = str(spec.get("layout", "brief")).strip().lower()
    if layout == "diagram":
        return build_halbwachs_diagram_vdi_slide(spec, page_tag=page_tag, kernel=k)
    if layout == "compare":
        return build_compare_vdi_slide(spec, page_tag=page_tag, kernel=k)

    footer = str(spec.get("footer") or "Nuclide Research ||| Agent VDI Storyboard (Advisory Only)")
    c = _vdi_chrome(
        k,
        kicker=str(spec.get("kicker", "AGENT VDI STORYBOARD")),
        title=str(spec.get("title", "UNTITLED AGENT SLIDE")),
        subtitle=str(spec.get("subtitle", "")),
        page_tag=page_tag,
        accent=7,
        footer=footer,
    )

    bullets = [str(x) for x in (spec.get("bullets") or []) if str(x).strip()][:6]
    bars = [dict(b) for b in (spec.get("bars") or []) if isinstance(b, Mapping)][:6]
    split_x = 320.0 if bars else 3760.0

    # Left panel: Bullets
    c.set_writing_mode(MD_REPLACE)
    c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
    c.v_bar(-3760, 2100, split_x - 100, -1240)
    c.set_line(color=4, width=1)
    c.v_pline([(-3760, -1240), (split_x - 100, -1240), (split_x - 100, 2100), (-3760, 2100), (-3760, -1240)])
    c.set_writing_mode(MD_TRANS)
    c.set_text(font=14, color=5, effects=1, point=11)
    c.v_justified(-3560, -940, 3200, "KEY POINTS")

    y = -520.0
    for idx, btxt in enumerate(bullets):
        bc = 4 if idx % 2 == 0 else 7
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=bc, rgb_1000=VDI_RGB_1000[bc])
        c.v_bar(-3560, y + 40, -3420, y - 100)
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=2, color=0, effects=0, point=9)
        clean_b = _clean_ascii(btxt, 88)
        wrap_w = 42 if bars else 74
        if len(clean_b) <= wrap_w:
            c.v_justified(-3300, y + 15, (split_x - 100) - (-3240), clean_b)
            y += 410.0
        else:
            cut = clean_b.rfind(" ", 0, wrap_w)
            if cut < 18:
                cut = wrap_w
            line1 = clean_b[:cut].strip()
            line2 = clean_b[cut:].strip()[:wrap_w]
            c.v_justified(-3300, y - 10, (split_x - 100) - (-3240), line1)
            c.v_justified(-3300, y + 170, (split_x - 100) - (-3240), line2)
            y += 490.0

    # Right panel: Quantitative bars
    if bars:
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=12, rgb_1000=VDI_RGB_1000[12])
        c.v_bar(split_x + 80, 2100, 3760, -1240)
        c.set_line(color=7, width=1)
        c.v_pline([(split_x + 80, -1240), (3760, -1240), (3760, 2100), (split_x + 80, 2100), (split_x + 80, -1240)])
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=5, effects=1, point=11)
        c.v_justified(split_x + 240, -940, 3100, "QUANTITATIVE SIGNALS")
        by = -460.0
        for bitem in bars:
            val = max(0.0, min(1.0, float(bitem.get("value", 0.5))))
            blbl = _clean_ascii(bitem.get("label", "Metric"), 28)
            cidx = _color_name_to_vdi_idx(str(bitem.get("color", "blue")))
            c.set_writing_mode(MD_TRANS)
            c.set_text(font=2, color=0, effects=0, point=10)
            c.v_justified(split_x + 240, by, 3100, f"{blbl} ({val:.2f})")
            c.set_writing_mode(MD_REPLACE)
            c.set_fill(color=11, rgb_1000=VDI_RGB_1000[11])
            c.v_bar(split_x + 240, by + 260, 3560, by + 80)
            fill_x = (split_x + 240) + (3560 - (split_x + 240)) * val
            c.set_fill(color=cidx, rgb_1000=VDI_RGB_1000.get(cidx, (230, 510, 960)))
            c.v_bar(split_x + 240, by + 260, max(split_x + 320, fill_x), by + 80)
            by += 520.0

    apply_plane2_annotations_to_vdi(c, annotations)
    return c.build_bytes()


def build_idea_vault_vdi_slide(
    vault_items: Sequence[Mapping[str, Any]],
    *,
    vault_focus_idx: int,
    vault_meta: Mapping[str, Any],
    annotations: Sequence[Mapping[str, Any]] = (),
    kernel: BalmaVdiOptKernel | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Compile Slide 07 (Idea Vault & OMR Backlog) as a navigable VDI board."""
    k = kernel or get_vdi_opt_kernel()
    c = _vdi_chrome(
        k,
        kicker="GEM IDEA VAULT  |  SHARED RESEARCH MEMORY (0 CLOUD TOKENS)",
        title="RESEARCH QUEUE & SEALED OMR PROJECTIONS",
        subtitle=(
            f"Total={vault_meta.get('total_ideas', 0)}  |  Open/Partial={vault_meta.get('open_count', 0)}  |  "
            f"Latest OMR={vault_meta.get('latest_entry', 'N/A')}"
        ),
        page_tag="07/08",
        accent=4,
    )

    y = -1240.0
    for idx, item in enumerate(vault_items[:7]):
        is_sel = idx == vault_focus_idx
        c.set_writing_mode(MD_REPLACE)
        c.set_fill(color=4 if is_sel else 12, rgb_1000=VDI_RGB_1000[4 if is_sel else 12])
        c.v_bar(-3760, y + 420, 3760, y)
        st = str(item.get("status", "OPEN")).upper()
        badge_c = 3 if st == "DONE" else (7 if st == "IN_PROGRESS" else 5)
        c.set_fill(color=badge_c, rgb_1000=VDI_RGB_1000.get(badge_c, (130, 830, 930)))
        c.v_bar(-3660, y + 360, -2640, y + 60)
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=14, color=0 if badge_c in (3, 7) else 1, effects=1, point=9)
        c.v_justified(-3580, y + 250, 920, _clean_ascii(f"#{item['id']} {st[:7]}", 12))
        c.set_text(font=14, color=0, effects=1, point=11)
        c.v_justified(-2500, y + 180, 6100, _clean_ascii(item.get("title", ""), 56))
        c.set_text(font=2, color=15 if not is_sel else 0, effects=0, point=9)
        c.v_justified(-2500, y + 360, 6100, _clean_ascii(f"[{item.get('sister', 'zoe')}] {item.get('hypothesis', '')}", 66))
        y += 475.0

    if not vault_items:
        c.set_writing_mode(MD_TRANS)
        c.set_text(font=2, color=0, effects=0, point=12)
        c.v_justified(-3500, 0, 7000, "No Idea Vault file found at ~/.local/share/gem-idea-vault/vault.json")

    apply_plane2_annotations_to_vdi(c, annotations)
    return c.build_bytes()


# ---------------------------------------------------------------------------
# Halbwachs Synchronous Navigation Kernel (`AgentGemPtKernel`)
# ---------------------------------------------------------------------------


class AgentGemPtKernel:
    """Deterministic, SHA-384 chained Halbwachs navigation state machine for GEM+PT."""

    def __init__(
        self,
        *,
        session_id: str = "antigravity_gem_pt",
        events: Sequence[Mapping[str, Any]] | None = None,
        pt2_root: Path | None = None,
        vault_path: Path | None = None,
        vdi_kernel: BalmaVdiOptKernel | None = None,
    ) -> None:
        self.session_id = _clean_ascii(session_id or "antigravity_gem_pt", 48)
        self.panel_id: str = "live"
        self.bookmarked_seqs: set[int] = set()
        self._summary_cache_sig: tuple[Any, ...] | None = None
        self._summary_cache_val: dict[str, Any] | None = None
        self.pt2_root = Path(pt2_root) if pt2_root is not None else default_pt2_root()
        self.vault_path = Path(vault_path) if vault_path is not None else default_vault_path()
        self.vdi_kernel = vdi_kernel or get_vdi_opt_kernel()

        self.events: list[dict[str, Any]] = (
            [dict(e) for e in events] if events is not None else default_agent_demo_events()
        )
        self.active_slide: str = "object_map"
        self.focus_key: str = "slide:object_map"
        self.selected_seq: int = int(self.events[0]["seq"]) if self.events else 0
        self.merged_seqs: list[int] = []
        self.annotations: dict[str, list[dict[str, Any]]] = {}
        self.deck: list[dict[str, Any]] = [default_custom_slide_spec()]
        self.deck_index: int = 0
        self.mono_mode: bool = False
        self.xor_overlay: bool = False
        self.desk_da_open: bool = True
        self.rome_workspace: str = "desktop"
        self.rome_view_mode: str = "live"
        self.agent_note: str = "Antigravity GEM+PT v2.0 online. Multi-slide storyboard, Halbwachs diagrams & Rome OS ready."
        self.last_xor_diff: dict[str, Any] | None = None
        self.last_pt2_receipt: dict[str, Any] | None = None
        self.last_acc_meta: dict[str, Any] | None = None
        self.last_kloster_probe: dict[str, Any] = evaluate_kloster_probe(
            [{"token": "Yes", "p": 0.62}, {"token": "No", "p": 0.24}, {"token": "Unsure", "p": 0.10}, {"token": "Other", "p": 0.04}],
            tau=0.12,
            label="starter_bandpass",
        )
        self.kloster_history: list[dict[str, Any]] = [self.last_kloster_probe]
        self.repo_radar: dict[str, Any] = inspect_repo_radar()
        self.vault_items, self.vault_meta = load_gem_idea_vault(self.vault_path)
        self.vault_focus_idx: int = 0

        self.step_tape: list[dict[str, Any]] = []
        self.undo_stack: list[dict[str, Any]] = []
        self._last_tape_hash: str = "0" * 96
        self._record_step("init", {"session_id": self.session_id}, "Initialized AgentGemPtKernel v2.0")

    @property
    def custom_slide(self) -> dict[str, Any]:
        if not self.deck:
            self.deck = [default_custom_slide_spec()]
            self.deck_index = 0
        self.deck_index = max(0, min(self.deck_index, len(self.deck) - 1))
        return self.deck[self.deck_index]

    @custom_slide.setter
    def custom_slide(self, value: Mapping[str, Any]) -> None:
        if not self.deck:
            self.deck = [dict(value)]
            self.deck_index = 0
        else:
            self.deck_index = max(0, min(self.deck_index, len(self.deck) - 1))
            self.deck[self.deck_index] = dict(value)

    def _capture_snapshot_state(self) -> dict[str, Any]:
        return {
            "active_slide": self.active_slide,
            "focus_key": self.focus_key,
            "selected_seq": self.selected_seq,
            "merged_seqs": list(self.merged_seqs),
            "annotations": copy.deepcopy(self.annotations),
            "deck": copy.deepcopy(self.deck),
            "deck_index": self.deck_index,
            "mono_mode": self.mono_mode,
            "xor_overlay": self.xor_overlay,
            "desk_da_open": self.desk_da_open,
            "rome_workspace": self.rome_workspace,
            "rome_view_mode": self.rome_view_mode,
            "agent_note": self.agent_note,
            "vault_focus_idx": self.vault_focus_idx,
            "last_kloster_probe": copy.deepcopy(self.last_kloster_probe),
            "kloster_history": copy.deepcopy(self.kloster_history),
            "events": copy.deepcopy(self.events),
        }

    def _push_undo(self) -> None:
        self.undo_stack.append(self._capture_snapshot_state())
        if len(self.undo_stack) > MAX_UNDO_DEPTH:
            self.undo_stack.pop(0)

    def _restore_snapshot_state(self, snap: Mapping[str, Any]) -> None:
        self.active_slide = str(snap["active_slide"])
        self.focus_key = str(snap["focus_key"])
        self.selected_seq = int(snap["selected_seq"])
        self.merged_seqs = [int(x) for x in snap["merged_seqs"]]
        self.annotations = copy.deepcopy(dict(snap["annotations"]))
        if "deck" in snap and isinstance(snap["deck"], list) and snap["deck"]:
            self.deck = copy.deepcopy(list(snap["deck"]))
            self.deck_index = max(0, min(int(snap.get("deck_index", 0)), len(self.deck) - 1))
        elif "custom_slide" in snap:
            self.deck = [copy.deepcopy(dict(snap["custom_slide"]))]
            self.deck_index = 0
        self.mono_mode = bool(snap["mono_mode"])
        self.xor_overlay = bool(snap["xor_overlay"])
        self.desk_da_open = bool(snap["desk_da_open"])
        self.rome_workspace = str(snap.get("rome_workspace", "desktop"))
        self.rome_view_mode = str(snap.get("rome_view_mode", "live"))
        self.agent_note = str(snap["agent_note"])
        self.vault_focus_idx = int(snap["vault_focus_idx"])
        if "last_kloster_probe" in snap and isinstance(snap["last_kloster_probe"], Mapping):
            self.last_kloster_probe = copy.deepcopy(dict(snap["last_kloster_probe"]))
        if "kloster_history" in snap and isinstance(snap["kloster_history"], list):
            self.kloster_history = copy.deepcopy(list(snap["kloster_history"]))
        self.events = copy.deepcopy(list(snap["events"]))

    def _record_step(self, verb: str, args: Mapping[str, Any], summary: str) -> dict[str, Any]:
        entry_base = {
            "t": len(self.step_tape),
            "ts_unix": round(time.time(), 3),
            "prev_hash": self._last_tape_hash[:24],
            "verb": str(verb),
            "args": dict(args),
            "active_slide": self.active_slide,
            "focus_key": self.focus_key,
            "summary": _clean_ascii(summary, 140),
        }
        step_hash = canonical_sha384(entry_base)
        entry = dict(entry_base, step_hash=step_hash)
        self._last_tape_hash = step_hash
        self.step_tape.append(entry)
        if len(self.step_tape) > MAX_TAPE_ENTRIES:
            self.step_tape = self.step_tape[-MAX_TAPE_ENTRIES:]
        return entry

    def summary(self) -> dict[str, Any]:
        last_seq = self.events[-1].get("seq") if self.events else None
        first_seq = self.events[0].get("seq") if self.events else None
        sig = (self.session_id, self.panel_id, len(self.events), first_seq, last_seq, len(self.bookmarked_seqs))
        if self._summary_cache_sig == sig and self._summary_cache_val is not None:
            return self._summary_cache_val
        val = summarize_live_gem_events(
            self.events,
            session_id=self.session_id,
            bookmarked_seqs=self.bookmarked_seqs,
        )
        self._summary_cache_sig = sig
        self._summary_cache_val = val
        return val

    def apply_panel_bundle(
        self,
        bundle: Mapping[str, Any],
        *,
        preserve_user_deck: bool = False,
        switch_to_default_slide: bool = False,
    ) -> dict[str, Any]:
        """Bind this kernel to a specific GEM panel's extracted live data bundle."""
        pid = str(bundle.get("panel_id") or "live").strip().lower()
        self.panel_id = pid
        self.session_id = _clean_ascii(bundle.get("session_id") or self.session_id, 48)
        rows = [dict(e) for e in (bundle.get("events") or ()) if isinstance(e, Mapping)]
        self.events = rows
        self.bookmarked_seqs = {int(s) for s in (bundle.get("bookmarked_seqs") or ()) if isinstance(s, int)}
        if isinstance(bundle.get("summary"), Mapping):
            last_seq = self.events[-1].get("seq") if self.events else None
            first_seq = self.events[0].get("seq") if self.events else None
            self._summary_cache_sig = (
                self.session_id,
                self.panel_id,
                len(self.events),
                first_seq,
                last_seq,
                len(self.bookmarked_seqs),
            )
            self._summary_cache_val = dict(bundle["summary"])
        else:
            self._summary_cache_sig = None
            self._summary_cache_val = None

        if rows and not any(int(e.get("seq", -1)) == self.selected_seq for e in rows[-200:]):
            self.selected_seq = int(rows[-1].get("seq", 1))
        sb = [dict(s) for s in (bundle.get("storyboard_slides") or ()) if isinstance(s, Mapping)]
        if sb and not preserve_user_deck:
            self.deck = sb
            self.deck_index = 0
        if switch_to_default_slide:
            dslide = str(bundle.get("default_slide") or "")
            if dslide in SLIDE_IDS:
                self.active_slide = dslide
                self.focus_key = f"slide:{dslide}"
        lbl = str(bundle.get("label") or pid)
        n_ev = int(self.summary().get("n_events", len(rows)))
        self.agent_note = _clean_ascii(
            f"{lbl} PT: {n_ev:,} events ({self.session_id})",
            180,
        )
        return self.summary()

    def merge_synthesis(self) -> dict[str, Any]:
        ev_map = {int(e.get("seq", -1)): e for e in self.events}
        staged = [ev_map[s] for s in self.merged_seqs if s in ev_map]
        return synthesize_merged_events(staged)

    def object_tree(self) -> list[dict[str, Any]]:
        return build_aes_object_tree(self)

    def resolve_slide_id(self, raw: Any) -> str | None:
        if isinstance(raw, int) or (isinstance(raw, str) and raw.strip().isdigit()):
            idx = int(str(raw).strip())
            if 1 <= idx <= len(SLIDE_IDS):
                return SLIDE_IDS[idx - 1]
            return None
        slug = str(raw or "").strip().lower()
        if slug in SLIDE_IDS:
            return slug
        for sid in SLIDE_IDS:
            if sid.startswith(slug) and slug:
                return sid
        return None

    def resolve_node(self, target: Any) -> dict[str, Any] | None:
        tree = self.object_tree()
        if isinstance(target, int) or (isinstance(target, str) and target.strip().isdigit()):
            oid = int(str(target).strip())
            for n in tree:
                if int(n["ob_id"]) == oid:
                    return n
        s = str(target or "").strip()
        for n in tree:
            if n["node_key"] == s:
                return n
        return None

    def build_all_vdi_slides(
        self,
        *,
        include_annotations: bool = False,
        expand_storyboard: bool = False,
    ) -> list[tuple[str, bytes, dict[str, Any]]]:
        """Build all 9 core navigator slides (+ optional extra storyboard slides for PT 2.0 export)."""
        summ = self.summary()
        base_six = build_six_gem_pt2_slides(summ, kernel=self.vdi_kernel)
        tree = self.object_tree()
        s1_bytes, s1_st = build_object_map_vdi_slide(
            tree,
            focus_key=self.focus_key,
            active_slide=self.active_slide,
            step_count=len(self.step_tape),
            agent_note=self.agent_note,
            kernel=self.vdi_kernel,
        )
        d_tag = f"D{self.deck_index + 1}/{len(self.deck)}"
        s6_bytes, s6_st = build_custom_agent_vdi_slide(
            self.custom_slide,
            annotations=self.annotations.get("agent_deck", []) if include_annotations else (),
            page_tag=d_tag,
            kernel=self.vdi_kernel,
        )
        s7_bytes, s7_st = build_idea_vault_vdi_slide(
            self.vault_items,
            vault_focus_idx=self.vault_focus_idx,
            vault_meta=self.vault_meta,
            annotations=self.annotations.get("idea_vault", []) if include_annotations else (),
            kernel=self.vdi_kernel,
        )
        s9_bytes, s9_st = build_lab_bench_vdi_slide(
            self.last_kloster_probe,
            self.kloster_history,
            self.repo_radar,
            page_tag="09/09",
            kernel=self.vdi_kernel,
        )
        out: list[tuple[str, bytes, dict[str, Any]]] = [
            ("VISUAL01.PTS", s1_bytes, s1_st),
            ("VISUAL02.PTS", base_six[0][1], base_six[0][2]),
            ("VISUAL03.PTS", base_six[1][1], base_six[1][2]),
            ("VISUAL04.PTS", base_six[2][1], base_six[2][2]),
            ("VISUAL05.PTS", base_six[3][1], base_six[3][2]),
            ("VISUAL06.PTS", s6_bytes, s6_st),
            ("VISUAL07.PTS", s7_bytes, s7_st),
            ("VISUAL08.PTS", base_six[5][1], base_six[5][2]),
            ("VISUAL09.PTS", s9_bytes, s9_st),
        ]
        if expand_storyboard and len(self.deck) > 1:
            seq_num = 10
            for didx, dspec in enumerate(self.deck):
                if didx == self.deck_index:
                    continue
                db, dst = build_custom_agent_vdi_slide(
                    dspec,
                    annotations=(),
                    page_tag=f"D{didx + 1}/{len(self.deck)}",
                    kernel=self.vdi_kernel,
                )
                out.append((f"VISUAL{seq_num:02d}.PTS", db, dst))
                seq_num += 1
        return out

    # Backward-compatible v1.0 alias
    build_all_eight_vdi_slides = build_all_vdi_slides

    def vdi_bytes_for_slide(self, slide_id: str) -> bytes:
        if slide_id == "rome_os":
            from .gem_pt2_live_bridge import build_rome_os_pt2_slide, collect_rome_os_snapshot

            snap = collect_rome_os_snapshot(
                active_workspace=self.rome_workspace,
                session_id=self.session_id,
                timeout_sec=0.25,
            )
            _fname, blob, _st = build_rome_os_pt2_slide(snap, kernel=self.vdi_kernel)
            return blob
        if slide_id == "storage":
            from .gem_storage import build_storage_pt2_slide, collect_storage_snapshot

            ssnap = collect_storage_snapshot(session_id=self.session_id)
            _fname, blob, _st = build_storage_pt2_slide(ssnap, kernel=self.vdi_kernel)
            return blob
        slides = self.build_all_vdi_slides(include_annotations=False, expand_storyboard=False)
        core_ids = [sid for sid in SLIDE_IDS if sid not in ("rome_os", "storage")]
        idx_map = {sid: i for i, sid in enumerate(core_ids)}
        idx = idx_map.get(slide_id, 0)
        return slides[idx][1]

    def export_agent_deck_to_pt2(self, pt2_root: Path | None = None) -> dict[str, Any]:
        """Compile all navigator + storyboard slides into authentic 1990 C:\\PT\\AGYLIVE.PTP + AGYOBS.ACC."""
        root = Path(pt2_root) if pt2_root is not None else self.pt2_root
        live_dir = root / "AGYLIVE"
        live_dir.mkdir(parents=True, exist_ok=True)
        slides = self.build_all_vdi_slides(include_annotations=True, expand_storyboard=True)
        summ = self.summary()

        slide_receipts: list[dict[str, Any]] = []
        raw_total = 0
        opt_total = 0
        for fname, vdi_bytes, st in slides:
            out_path = live_dir / fname
            out_path.write_bytes(vdi_bytes)
            dec = decode_gem_metafile(vdi_bytes)
            raw_total += int(st.get("raw_records", 0))
            opt_total += int(st.get("emitted_records", 0))
            dec_count = int(dec.get("record_count", 0)) if isinstance(dec, Mapping) else len(getattr(dec, "records", []))
            slide_receipts.append(
                {
                    "filename": fname,
                    "bytes": len(vdi_bytes),
                    "decoded_records": dec_count,
                    "sha384": hashlib.sha384(vdi_bytes).hexdigest(),
                }
            )

        # Write authentic 1990 AGYLIVE.PTP manifests (root + inner dir)
        slide_names = [f for f, _, _ in slides]
        dos_dir = "C:\\PT\\AGYLIVE"
        ptp_bytes = encode_pt2_ptp_manifest(dos_dir, "AGYLIVE.PTP", slide_names)
        outer_ptp = root / "AGYLIVE.PTP"
        inner_ptp = live_dir / "AGYLIVE.PTP"
        outer_ptp.write_bytes(ptp_bytes)
        inner_ptp.write_bytes(ptp_bytes)
        parsed_outer = parse_pt2_ptp_manifest(ptp_bytes)

        # Write NUL-terminated Balma Ch. 2 form_alert payload + 16-bit AGYOBS.ACC Desk Accessory
        alert_str = format_balma_form_alert(summ)
        alert_path = live_dir / "AGYALERT.TXT"
        alert_path.write_bytes((alert_str + "\x00").encode("ascii", errors="replace"))

        acc_bytes, acc_meta = build_gem_observer_acc(
            menu_title="  Agy GEM Nav",
            alert_dos_path="C:\\PT\\AGYLIVE\\AGYALERT.TXT",
            fallback_alert="[1][Agy GEM+PT Ready|Run gem-agent-pt export-pt2|to stream live deck][ OK ]",
        )
        acc_path = live_dir / "AGYOBS.ACC"
        acc_path.write_bytes(acc_bytes)
        acc_meta["installed_path"] = str(acc_path)
        self.last_acc_meta = acc_meta

        dedup_pct = round(100.0 * (1.0 - (opt_total / max(1, raw_total))), 2)
        receipt: dict[str, Any] = {
            "contract": AGENT_GEM_PT_CONTRACT,
            "session_id": self.session_id,
            "ptp_path": str(outer_ptp),
            "inner_ptp_path": str(inner_ptp),
            "dos_open_path": f"{dos_dir}\\AGYLIVE.PTP",
            "ptp_verified": (
                int(parsed_outer.get("declared_slide_count", 0)) == len(slides)
                and int(parsed_outer.get("trailing_bytes", 1)) == 0
            ),
            "slide_count": len(slides),
            "raw_records": raw_total,
            "emitted_records": opt_total,
            "dedup_pct": dedup_pct,
            "alert_path": str(alert_path),
            "alert_text": alert_str,
            "acc_path": str(acc_path),
            "acc_size_bytes": len(acc_bytes),
            "acc_sha384": acc_meta["sha384"],
            "slides": slide_receipts,
            "step_tape_len": len(self.step_tape),
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        receipt["receipt_sha384"] = canonical_sha384(receipt)
        (live_dir / "AGYLIVE_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        self.last_pt2_receipt = receipt
        return receipt

    def snapshot_state_dict(self) -> dict[str, Any]:
        return {
            "contract": AGENT_GEM_PT_CONTRACT,
            "session_id": self.session_id,
            "active_slide": self.active_slide,
            "active_slide_index": SLIDE_IDS.index(self.active_slide) + 1,
            "focus_key": self.focus_key,
            "selected_seq": self.selected_seq,
            "merged_seqs": list(self.merged_seqs),
            "merge_synthesis": self.merge_synthesis(),
            "n_events": len(self.events),
            "summary": self.summary(),
            "mono_mode": self.mono_mode,
            "xor_overlay": self.xor_overlay,
            "desk_da_open": self.desk_da_open,
            "rome_workspace": self.rome_workspace,
            "rome_view_mode": self.rome_view_mode,
            "agent_note": self.agent_note,
            "annotation_counts": {k: len(v) for k, v in self.annotations.items() if v},
            "custom_slide": copy.deepcopy(self.custom_slide),
            "deck_count": len(self.deck),
            "deck_index": self.deck_index,
            "deck_titles": [
                {"index": i + 1, "layout": str(s.get("layout", "brief")), "title": str(s.get("title", ""))}
                for i, s in enumerate(self.deck)
            ],
            "last_kloster_probe": copy.deepcopy(self.last_kloster_probe),
            "repo_radar": copy.deepcopy(self.repo_radar),
            "vault_meta": dict(self.vault_meta),
            "vault_focus_idx": self.vault_focus_idx,
            "step_count": len(self.step_tape),
            "undo_depth": len(self.undo_stack),
            "last_step": self.step_tape[-1] if self.step_tape else None,
            "last_xor_diff": self.last_xor_diff,
            "last_pt2_receipt_sha384": (
                self.last_pt2_receipt.get("receipt_sha384") if self.last_pt2_receipt else None
            ),
            "c99_backend": self.vdi_kernel.backend_mode,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    def dispatch(self, verb: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Execute a single allowlisted navigation command synchronously."""
        v = str(verb or "").strip().lower()
        p = dict(params or {})
        if v not in ALLOWED_VERBS:
            return {"ok": False, "error": f"Unknown verb: {v}", "allowed_verbs": sorted(ALLOWED_VERBS)}

        if v == "ping":
            return {
                "ok": True,
                "verb": "ping",
                "contract": AGENT_GEM_PT_CONTRACT,
                "active_slide": self.active_slide,
                "step_count": len(self.step_tape),
                "c99_backend": self.vdi_kernel.backend_mode,
                "constitutional": dict(CONSTITUTIONAL_FLAGS),
            }

        if v == "state":
            return {"ok": True, "verb": "state", "state": self.snapshot_state_dict()}

        if v == "tree":
            tree = self.object_tree()
            res: dict[str, Any] = {
                "ok": True,
                "verb": "tree",
                "active_slide": self.active_slide,
                "focus_key": self.focus_key,
                "node_count": len(tree),
                "tree": tree,
            }
            if bool(p.get("ascii", False)):
                res["ascii"] = format_aes_tree_ascii(tree)
            return res

        if v == "tape":
            limit = max(1, min(MAX_TAPE_ENTRIES, int(p.get("limit", 25))))
            return {
                "ok": True,
                "verb": "tape",
                "total": len(self.step_tape),
                "entries": self.step_tape[-limit:],
            }

        if v == "goto":
            sid = self.resolve_slide_id(p.get("slide"))
            if sid is None:
                return {"ok": False, "error": f"Invalid slide: {p.get('slide')}", "valid_slides": list(SLIDE_IDS)}
            self._push_undo()
            self.active_slide = sid
            self.focus_key = f"slide:{sid}"
            if p.get("note"):
                self.agent_note = _clean_ascii(p.get("note"), 180)
            step = self._record_step("goto", {"slide": sid}, f"Navigated to slide {sid}")
            return {"ok": True, "verb": "goto", "step": step, "state": self.snapshot_state_dict()}

        if v == "rome_workspace":
            from .gem_rome_os_view import normalize_rome_workspace

            ws = normalize_rome_workspace(str(p.get("workspace", "desktop")))
            mode = str(p.get("mode") or self.rome_view_mode or "live").strip().lower()
            if mode not in ("live", "deck"):
                mode = "live"
            self._push_undo()
            self.active_slide = "rome_os"
            self.rome_workspace = ws
            self.rome_view_mode = mode
            self.focus_key = "slide:rome_os"
            if p.get("note"):
                self.agent_note = _clean_ascii(p.get("note"), 180)
            else:
                self.agent_note = f"Rome OS Live -> workspace '{ws}' ({mode}) inside Presentation Team."
            step = self._record_step(
                "rome_workspace",
                {"workspace": ws, "mode": mode},
                f"Switched embedded Rome OS -> {ws} ({mode})",
            )
            return {"ok": True, "verb": "rome_workspace", "workspace": ws, "mode": mode, "step": step, "state": self.snapshot_state_dict()}

        if v == "focus":
            node = self.resolve_node(p.get("target"))
            if node is None:
                return {"ok": False, "error": f"AES OBJECT not found: {p.get('target')}"}
            self._push_undo()
            self.focus_key = str(node["node_key"])
            if self.focus_key.startswith("vault:"):
                vid = int(node["meta"].get("idea_id", 0))
                for i, item in enumerate(self.vault_items):
                    if item["id"] == vid:
                        self.vault_focus_idx = i
                        break
            if p.get("note"):
                self.agent_note = _clean_ascii(p.get("note"), 180)
            step = self._record_step("focus", {"target": self.focus_key}, f"Focused #{node['ob_id']} {self.focus_key}")
            return {"ok": True, "verb": "focus", "focused_node": node, "step": step, "state": self.snapshot_state_dict()}

        if v == "click":
            node = self.resolve_node(p.get("target"))
            if node is None:
                return {"ok": False, "error": f"AES OBJECT not found: {p.get('target')}"}
            nk = str(node["node_key"])
            if nk.startswith("slide:"):
                return self.dispatch("goto", {"slide": nk.split(":", 1)[1]})
            if nk.startswith("row:"):
                return self.dispatch("select", {"seq": int(nk.split(":", 1)[1])})
            if nk.startswith("vault:"):
                return self.dispatch("vault_project", {"idea_id": int(nk.split(":", 1)[1])})
            if nk.startswith("deck:"):
                return self.dispatch("deck_goto", {"index": int(nk.split(":", 1)[1]) + 1})
            if nk == "lab:kloster_probe":
                return self.dispatch("kloster_probe", {"probs": [0.62, 0.24, 0.10, 0.04], "label": "da_click_probe"})
            if nk == "lab:repo_refresh":
                return self.dispatch("repo_radar", {})
            if nk == "btn:export_pt2":
                return self.dispatch("export_pt2", {})
            if nk == "btn:xor_overlay":
                return self.dispatch("xor_overlay", {"enabled": not self.xor_overlay})
            if nk == "btn:mono_mode":
                return self.dispatch("mono", {"enabled": not self.mono_mode})
            if nk in ("btn:undo", "da:undo"):
                return self.dispatch("undo", {})
            if nk == "btn:desk_da":
                return self.dispatch("desk_da", {"open": not self.desk_da_open})
            if nk == "da:probe_pass":
                return self.dispatch("probe", {"kind": "pass"})
            if nk == "da:probe_overconf":
                return self.dispatch("probe", {"kind": "overconf"})
            if nk == "da:probe_ambiguous":
                return self.dispatch("probe", {"kind": "ambiguous"})
            if nk == "da:clear_ann":
                return self.dispatch("clear_annotations", {"slide": self.active_slide})
            return self.dispatch("focus", {"target": nk})

        if v == "select":
            try:
                seq = int(p.get("seq", 0))
            except (TypeError, ValueError):
                return {"ok": False, "error": "seq must be an integer"}
            match = next((e for e in self.events if int(e.get("seq", -1)) == seq), None)
            if match is None:
                return {"ok": False, "error": f"Trace seq #{seq} not found"}
            self._push_undo()
            self.active_slide = "trace_merge"
            self.selected_seq = seq
            self.focus_key = f"row:{seq}"
            step = self._record_step(
                "select",
                {"seq": seq},
                f"Selected trace #{seq} ({match.get('model')} {match.get('outcome')} Phi4={match.get('phi4')})",
            )
            return {
                "ok": True,
                "verb": "select",
                "event": match,
                "step": step,
                "state": self.snapshot_state_dict(),
            }

        if v == "merge":
            raw_seqs = p.get("seqs", [])
            if isinstance(raw_seqs, int):
                raw_seqs = [raw_seqs]
            valid_ids = {int(e.get("seq", -1)) for e in self.events}
            seqs = []
            for item in raw_seqs:
                try:
                    val = int(item)
                except (TypeError, ValueError):
                    continue
                if val in valid_ids and val not in seqs:
                    seqs.append(val)
            if not seqs:
                return {"ok": False, "error": "No valid trace seq IDs provided for merge"}
            self._push_undo()
            self.active_slide = "trace_merge"
            if bool(p.get("replace", False)):
                self.merged_seqs = list(seqs)
            else:
                for s in seqs:
                    if s not in self.merged_seqs:
                        self.merged_seqs.append(s)
            self.focus_key = "zone:merge_drop"
            synth = self.merge_synthesis()
            verdict = synth.get("verdict_tag") or synth.get("regime") or "SYNTHESIZED"
            step = self._record_step(
                "merge",
                {"seqs": list(self.merged_seqs)},
                f"Merged rows {self.merged_seqs} -> {verdict}",
            )
            return {
                "ok": True,
                "verb": "merge",
                "staged_seqs": list(self.merged_seqs),
                "synthesis": synth,
                "step": step,
                "state": self.snapshot_state_dict(),
            }

        if v == "merge_clear":
            self._push_undo()
            self.merged_seqs = []
            self.focus_key = "zone:merge_drop"
            step = self._record_step("merge_clear", {}, "Cleared 50/50 Merge bucket")
            return {"ok": True, "verb": "merge_clear", "step": step, "state": self.snapshot_state_dict()}

        if v == "probe":
            kind = str(p.get("kind", "pass")).strip().lower()
            if kind not in ("pass", "overconf", "ambiguous"):
                return {"ok": False, "error": f"Unsupported probe kind: {kind}"}
            self._push_undo()
            next_seq = max((int(e.get("seq", 0)) for e in self.events), default=0) + 1
            if kind == "overconf":
                ev = {
                    "seq": next_seq,
                    "model": "qwen3.5:9b",
                    "item_id": f"agent_probe_{next_seq:03d}",
                    "benchmark": "live_agent_da",
                    "is_correct": False,
                    "outcome": "ERR",
                    "a_tau": 1,
                    "phi4": 0.946,
                    "margin": 0.90,
                    "vpin": 0.82,
                    "gate_state": "C2_CONTAINED",
                    "latency_ms": 131,
                    "top_probs": [{"token": "A", "p": 0.95}, {"token": "B", "p": 0.05}],
                }
            elif kind == "ambiguous":
                ev = {
                    "seq": next_seq,
                    "model": "gemma4:e4b",
                    "item_id": f"agent_probe_{next_seq:03d}",
                    "benchmark": "live_agent_da",
                    "is_correct": True,
                    "outcome": "OK",
                    "a_tau": 3,
                    "phi4": 0.442,
                    "margin": 0.06,
                    "vpin": 0.48,
                    "gate_state": "C1_ESCALATED",
                    "latency_ms": 122,
                    "top_probs": [
                        {"token": "A", "p": 0.38},
                        {"token": "B", "p": 0.33},
                        {"token": "C", "p": 0.29},
                    ],
                }
            else:
                ev = {
                    "seq": next_seq,
                    "model": "gemma4:e4b",
                    "item_id": f"agent_probe_{next_seq:03d}",
                    "benchmark": "live_agent_da",
                    "is_correct": True,
                    "outcome": "OK",
                    "a_tau": 1,
                    "phi4": 0.892,
                    "margin": 0.79,
                    "vpin": 0.16,
                    "gate_state": "C0_READY",
                    "latency_ms": 104,
                    "top_probs": [{"token": "True", "p": 0.89}, {"token": "False", "p": 0.11}],
                }
            ev["sha384"] = canonical_sha384(ev)[:32]
            self.events.append(ev)
            self.selected_seq = next_seq
            self.focus_key = f"row:{next_seq}"
            step = self._record_step(
                "probe",
                {"kind": kind, "seq": next_seq},
                f"Injected {kind} probe #{next_seq} ({ev['gate_state']})",
            )
            return {"ok": True, "verb": "probe", "event": ev, "step": step, "state": self.snapshot_state_dict()}

        if v == "annotate":
            slide = self.resolve_slide_id(p.get("slide")) if p.get("slide") else self.active_slide
            if slide is None:
                return {"ok": False, "error": f"Invalid slide for annotate: {p.get('slide')}"}
            kind = str(p.get("kind", "box")).strip().lower()
            if kind not in ("box", "arrow", "badge"):
                return {"ok": False, "error": "annotate kind must be box, arrow, or badge"}
            ann = {
                "kind": kind,
                "x": max(0.02, min(0.95, float(p.get("x", 0.18)))),
                "y": max(0.04, min(0.92, float(p.get("y", 0.28)))),
                "w": max(0.05, min(0.75, float(p.get("w", 0.24)))),
                "h": max(0.04, min(0.60, float(p.get("h", 0.14)))),
                "x2": max(0.02, min(0.96, float(p.get("x2", min(0.92, float(p.get("x", 0.18)) + 0.18))))),
                "y2": max(0.04, min(0.92, float(p.get("y2", max(0.08, float(p.get("y", 0.28)) - 0.10))))),
                "color": _clean_ascii(p.get("color", "pink"), 16).lower(),
                "label": _clean_ascii(p.get("label", "Agent Callout"), 48),
            }
            self._push_undo()
            self.active_slide = slide
            lst = self.annotations.setdefault(slide, [])
            if len(lst) >= MAX_ANNOTATIONS_PER_SLIDE:
                lst.pop(0)
            lst.append(ann)
            aidx = len(lst) - 1
            self.focus_key = f"ann:{slide}:{aidx}"
            step = self._record_step(
                "annotate",
                {"slide": slide, "kind": kind, "label": ann["label"]},
                f"Annotated {slide} with {kind} '{ann['label']}'",
            )
            return {"ok": True, "verb": "annotate", "annotation": ann, "step": step, "state": self.snapshot_state_dict()}

        if v == "clear_annotations":
            slide = self.resolve_slide_id(p.get("slide")) if p.get("slide") else self.active_slide
            self._push_undo()
            if p.get("all"):
                self.annotations.clear()
                msg = "Cleared annotations on all slides"
            else:
                self.annotations.pop(slide or self.active_slide, None)
                msg = f"Cleared annotations on {slide or self.active_slide}"
            step = self._record_step("clear_annotations", {"slide": slide}, msg)
            return {"ok": True, "verb": "clear_annotations", "step": step, "state": self.snapshot_state_dict()}

        def _merge_slide_spec(base_spec: Mapping[str, Any], patch: Mapping[str, Any]) -> dict[str, Any]:
            spec = copy.deepcopy(dict(base_spec))
            if patch.get("layout") is not None:
                lay = str(patch["layout"]).strip().lower()
                if lay in ("brief", "diagram", "compare"):
                    spec["layout"] = lay
            if patch.get("kicker") is not None:
                spec["kicker"] = _clean_ascii(patch["kicker"], 68)
            if patch.get("title") is not None:
                spec["title"] = _clean_ascii(patch["title"], 52)
            if patch.get("subtitle") is not None:
                spec["subtitle"] = _clean_ascii(patch["subtitle"], 80)
            if patch.get("footer") is not None:
                spec["footer"] = _clean_ascii(patch["footer"], 68)
            if patch.get("invariant") is not None:
                spec["invariant"] = _clean_ascii(patch["invariant"], 84)
            if isinstance(patch.get("bullets"), list):
                spec["bullets"] = [_clean_ascii(x, 88) for x in patch["bullets"][:6] if str(x).strip()]
            if isinstance(patch.get("bars"), list):
                clean_bars = []
                for b in patch["bars"][:6]:
                    if isinstance(b, Mapping):
                        clean_bars.append(
                            {
                                "label": _clean_ascii(b.get("label", "Metric"), 28),
                                "value": max(0.0, min(1.0, float(b.get("value", 0.5)))),
                                "color": _clean_ascii(b.get("color", "blue"), 16).lower(),
                            }
                        )
                spec["bars"] = clean_bars
            # Halbwachs diagram fields
            if isinstance(patch.get("nodes"), list):
                spec["nodes"] = [dict(n) for n in patch["nodes"][:10] if isinstance(n, Mapping)]
            if isinstance(patch.get("edges"), list):
                spec["edges"] = [dict(e) for e in patch["edges"][:16] if isinstance(e, Mapping)]
            if isinstance(patch.get("wrapper"), Mapping):
                spec["wrapper"] = dict(patch["wrapper"])
            # Halbwachs compare fields
            for ckey in ("left_title", "left_accent", "left_badge", "right_title", "right_accent", "right_badge"):
                if patch.get(ckey) is not None:
                    spec[ckey] = _clean_ascii(patch[ckey], 44)
            for lkey in ("left_lines", "right_lines"):
                if isinstance(patch.get(lkey), list):
                    spec[lkey] = [_clean_ascii(x, 76) for x in patch[lkey][:6] if str(x).strip()]
            return spec

        if v == "compose_slide":
            self._push_undo()
            spec = _merge_slide_spec(self.custom_slide, p)
            self.custom_slide = spec
            self.active_slide = "agent_deck"
            self.focus_key = f"deck:{self.deck_index}"
            vdi_bytes, vdi_stats = build_custom_agent_vdi_slide(
                self.custom_slide,
                annotations=(),
                page_tag=f"D{self.deck_index + 1}/{len(self.deck)}",
                kernel=self.vdi_kernel,
            )
            step = self._record_step(
                "compose_slide",
                {"deck_index": self.deck_index + 1, "layout": spec.get("layout", "brief"), "title": spec["title"]},
                f"Composed Deck #{self.deck_index + 1} [{spec.get('layout', 'brief')}] '{spec['title']}' ({len(vdi_bytes)} B)",
            )
            return {
                "ok": True,
                "verb": "compose_slide",
                "deck_index": self.deck_index + 1,
                "deck_count": len(self.deck),
                "vdi_bytes_len": len(vdi_bytes),
                "vdi_stats": vdi_stats,
                "step": step,
                "state": self.snapshot_state_dict(),
            }

        if v == "deck_add":
            if len(self.deck) >= MAX_DECK_SLIDES:
                return {"ok": False, "error": f"Storyboard full (max {MAX_DECK_SLIDES} slides)"}
            self._push_undo()
            base = {"layout": str(p.get("layout", "brief")).strip().lower() or "brief", "title": "NEW AGENT SLIDE"}
            spec = _merge_slide_spec(base, p)
            self.deck.append(spec)
            self.deck_index = len(self.deck) - 1
            self.active_slide = "agent_deck"
            self.focus_key = f"deck:{self.deck_index}"
            vdi_bytes, vdi_stats = build_custom_agent_vdi_slide(
                spec,
                annotations=(),
                page_tag=f"D{self.deck_index + 1}/{len(self.deck)}",
                kernel=self.vdi_kernel,
            )
            step = self._record_step(
                "deck_add",
                {"deck_index": self.deck_index + 1, "layout": spec.get("layout", "brief"), "title": spec["title"]},
                f"Added Deck #{self.deck_index + 1}/{len(self.deck)} [{spec.get('layout')}] '{spec['title']}'",
            )
            return {
                "ok": True,
                "verb": "deck_add",
                "deck_index": self.deck_index + 1,
                "deck_count": len(self.deck),
                "vdi_bytes_len": len(vdi_bytes),
                "vdi_stats": vdi_stats,
                "step": step,
                "state": self.snapshot_state_dict(),
            }

        if v == "deck_goto":
            raw = p.get("index", p.get("target", 1))
            if isinstance(raw, str) and raw.strip().lower() == "next":
                idx = (self.deck_index + 1) % len(self.deck)
            elif isinstance(raw, str) and raw.strip().lower() == "prev":
                idx = (self.deck_index - 1) % len(self.deck)
            else:
                try:
                    idx = int(raw) - 1
                except (TypeError, ValueError):
                    return {"ok": False, "error": f"Invalid deck index: {raw}"}
            if not (0 <= idx < len(self.deck)):
                return {"ok": False, "error": f"Deck index out of range (1..{len(self.deck)})"}
            self._push_undo()
            self.deck_index = idx
            self.active_slide = "agent_deck"
            self.focus_key = f"deck:{idx}"
            if p.get("note"):
                self.agent_note = _clean_ascii(p["note"], 180)
            step = self._record_step(
                "deck_goto",
                {"deck_index": idx + 1},
                f"Switched Storyboard -> #{idx + 1}/{len(self.deck)} '{self.custom_slide.get('title', '')}'",
            )
            return {"ok": True, "verb": "deck_goto", "step": step, "state": self.snapshot_state_dict()}

        if v == "deck_list":
            items = [
                {
                    "index": i + 1,
                    "active": i == self.deck_index,
                    "layout": str(s.get("layout", "brief")),
                    "title": str(s.get("title", "")),
                    "subtitle": str(s.get("subtitle", "")),
                }
                for i, s in enumerate(self.deck)
            ]
            return {"ok": True, "verb": "deck_list", "deck_count": len(items), "deck_index": self.deck_index + 1, "slides": items}

        if v == "deck_delete":
            if len(self.deck) <= 1:
                return {"ok": False, "error": "Cannot delete the last remaining storyboard slide"}
            raw = p.get("index", self.deck_index + 1)
            idx = int(raw) - 1
            if not (0 <= idx < len(self.deck)):
                return {"ok": False, "error": f"Deck index out of range (1..{len(self.deck)})"}
            self._push_undo()
            removed = self.deck.pop(idx)
            self.deck_index = min(self.deck_index, len(self.deck) - 1)
            self.focus_key = f"deck:{self.deck_index}"
            step = self._record_step("deck_delete", {"deleted": idx + 1}, f"Deleted Deck #{idx + 1} '{removed.get('title', '')}'")
            return {"ok": True, "verb": "deck_delete", "step": step, "state": self.snapshot_state_dict()}

        if v == "kloster_probe":
            probs = p.get("probs") or [0.62, 0.24, 0.10, 0.04]
            tau = float(p.get("tau", 0.12))
            tau_max = float(p.get("tau_max", 0.85))
            lbl = str(p.get("label", "kloster_probe"))
            kp = evaluate_kloster_probe(probs, tau=tau, tau_max=tau_max, label=lbl)
            self._push_undo()
            self.last_kloster_probe = kp
            self.kloster_history.append(kp)
            self.kloster_history = self.kloster_history[-12:]
            self.active_slide = "lab_bench"
            self.focus_key = "lab:kloster_probe"
            if bool(p.get("push_to_trace", False)):
                next_seq = max((int(e.get("seq", 0)) for e in self.events), default=0) + 1
                self.events.append(
                    {
                        "seq": next_seq,
                        "model": "kloster_probe",
                        "item_id": kp["label"],
                        "benchmark": "lab_bench",
                        "outcome": kp["decision_gate"],
                        "a_tau": kp["a_tau"],
                        "phi4": kp["phi4"],
                        "margin": kp["top1_margin"],
                        "gate_state": kp["gate_state"],
                        "option_probs": {t["token"]: t["p"] for t in kp["tokens"]},
                        "top_probs": kp["tokens"],
                        "sha384": kp["sha384"][:32],
                    }
                )
            step = self._record_step(
                "kloster_probe",
                {"label": kp["label"], "tau": kp["tau"]},
                f"Kloster {kp['label']}: A_tau={kp['a_tau']} Phi4={kp['phi4']:.4f} H={kp['shannon_bits']:.3f}b -> {kp['decision_gate']}",
            )
            return {"ok": True, "verb": "kloster_probe", "probe": kp, "step": step, "state": self.snapshot_state_dict()}

        if v == "repo_radar":
            rpath = Path(p["path"]) if p.get("path") else None
            radar = inspect_repo_radar(rpath)
            self.repo_radar = radar
            self.active_slide = "lab_bench"
            self.focus_key = "lab:repo_refresh"
            step = self._record_step(
                "repo_radar",
                {"repo": radar["repo_name"], "head": radar["head_short"]},
                f"Repo Radar: {radar['repo_name']}@{radar['branch']} ({radar['head_short']}, {radar['sha384_entries']} SHA384)",
            )
            return {"ok": True, "verb": "repo_radar", "radar": radar, "step": step, "state": self.snapshot_state_dict()}

        if v == "load_session":
            raw_path = str(p.get("path", "")).strip()
            if not raw_path:
                return {"ok": False, "error": "load_session requires a valid file or directory path"}
            limit = max(1, min(200, int(p.get("limit", 120))))
            loaded_events, meta = load_session_events_from_path(Path(raw_path), limit=limit)
            if not loaded_events:
                return {"ok": False, "error": f"No readable trace events found at {raw_path}", "meta": meta}
            self._push_undo()
            self.events = loaded_events
            self.selected_seq = int(self.events[0]["seq"])
            self.merged_seqs = []
            self.active_slide = "trace_merge"
            self.focus_key = f"row:{self.selected_seq}"
            step = self._record_step(
                "load_session",
                {"source": meta["source"], "loaded": len(loaded_events)},
                f"Loaded {len(loaded_events)} real events ({meta['format']}) -> Slide 02",
            )
            return {"ok": True, "verb": "load_session", "meta": meta, "step": step, "state": self.snapshot_state_dict()}

        if v == "save_desk":
            dpath = Path(p["path"]) if p.get("path") else default_desk_path()
            payload = {
                "session_id": self.session_id,
                "active_slide": self.active_slide,
                "focus_key": self.focus_key,
                "selected_seq": self.selected_seq,
                "merged_seqs": list(self.merged_seqs),
                "deck": copy.deepcopy(self.deck),
                "deck_index": self.deck_index,
                "annotations": copy.deepcopy(self.annotations),
                "agent_note": self.agent_note,
                "last_kloster_probe": copy.deepcopy(self.last_kloster_probe),
                "kloster_history": copy.deepcopy(self.kloster_history),
                "events": copy.deepcopy(self.events),
            }
            res = save_agent_desk_state(payload, desk_path=dpath)
            step = self._record_step("save_desk", {"path": res["path"]}, f"Saved SHA-384 sealed desk ({res['bytes']} B)")
            return {"ok": True, "verb": "save_desk", **res, "step": step}

        if v == "load_desk":
            dpath = Path(p["path"]) if p.get("path") else default_desk_path()
            loaded = load_agent_desk_state(desk_path=dpath)
            if not loaded.get("ok"):
                return loaded
            pl = loaded.get("payload", {})
            self._push_undo()
            if isinstance(pl.get("deck"), list) and pl["deck"]:
                self.deck = copy.deepcopy(pl["deck"])
                self.deck_index = max(0, min(int(pl.get("deck_index", 0)), len(self.deck) - 1))
            if isinstance(pl.get("events"), list) and pl["events"]:
                self.events = copy.deepcopy(pl["events"])
            if isinstance(pl.get("annotations"), dict):
                self.annotations = copy.deepcopy(pl["annotations"])
            if pl.get("active_slide") in SLIDE_IDS:
                self.active_slide = str(pl["active_slide"])
            if pl.get("focus_key"):
                self.focus_key = str(pl["focus_key"])
            if pl.get("agent_note"):
                self.agent_note = str(pl["agent_note"])
            if isinstance(pl.get("merged_seqs"), list):
                self.merged_seqs = [int(x) for x in pl["merged_seqs"]]
            if isinstance(pl.get("last_kloster_probe"), Mapping):
                self.last_kloster_probe = copy.deepcopy(dict(pl["last_kloster_probe"]))
            if isinstance(pl.get("kloster_history"), list):
                self.kloster_history = copy.deepcopy(pl["kloster_history"])
            step = self._record_step(
                "load_desk",
                {"path": loaded["path"]},
                f"Restored SHA-384 verified desk ({len(self.deck)} storyboard slides)",
            )
            return {
                "ok": True,
                "verb": "load_desk",
                "integrity_verified": True,
                "desk_sha384": loaded["desk_sha384"],
                "step": step,
                "state": self.snapshot_state_dict(),
            }

        if v == "vault_refresh":
            self.vault_items, self.vault_meta = load_gem_idea_vault(self.vault_path)
            self.vault_focus_idx = min(self.vault_focus_idx, max(0, len(self.vault_items) - 1))
            step = self._record_step(
                "vault_refresh",
                {"count": len(self.vault_items)},
                f"Refreshed Idea Vault ({len(self.vault_items)} loaded)",
            )
            return {
                "ok": True,
                "verb": "vault_refresh",
                "vault_meta": dict(self.vault_meta),
                "items": self.vault_items,
                "step": step,
            }

        if v == "vault_project":
            if not self.vault_items:
                self.vault_items, self.vault_meta = load_gem_idea_vault(self.vault_path)
            target_id = int(p.get("idea_id", 0))
            found_idx = next((i for i, it in enumerate(self.vault_items) if int(it["id"]) == target_id), None)
            if found_idx is None:
                return {"ok": False, "error": f"Idea Vault #{target_id} not found"}
            item = self.vault_items[found_idx]
            self.vault_focus_idx = found_idx
            bullets = [
                f"Status: {item['status']}  |  Priority: P{item['priority']}  |  Sister: {item['sister']}",
                f"Category: {item['category']}  |  Linked OMR: {', '.join(item['linked_entries']) or 'Open'}",
                item["hypothesis"][:70],
                item["hypothesis"][70:140] if len(item["hypothesis"]) > 70 else "Projected directly from GEM Idea Vault (0 cloud tokens)",
            ]
            res = self.dispatch(
                "compose_slide",
                {
                    "kicker": f"IDEA VAULT #{item['id']}  |  {item['status']}  |  SISTER: {item['sister'].upper()}",
                    "title": item["title"][:44],
                    "subtitle": f"Category: {item['category']}  |  Latest OMR: {self.vault_meta.get('latest_entry', 'N/A')}",
                    "bullets": bullets,
                    "bars": [
                        {"label": f"Priority P{item['priority']}", "value": max(0.3, 1.15 - 0.25 * item["priority"]), "color": "pink"},
                        {"label": "OMR Links", "value": min(1.0, 0.25 + 0.25 * len(item["linked_entries"])), "color": "blue"},
                    ],
                },
            )
            return res

        if v == "mono":
            self._push_undo()
            self.mono_mode = bool(p.get("enabled", not self.mono_mode))
            self.focus_key = "btn:mono_mode"
            step = self._record_step("mono", {"enabled": self.mono_mode}, f"Mono 1-Bit mode -> {self.mono_mode}")
            return {"ok": True, "verb": "mono", "step": step, "state": self.snapshot_state_dict()}

        if v == "xor_overlay":
            self._push_undo()
            self.xor_overlay = bool(p.get("enabled", not self.xor_overlay))
            self.focus_key = "btn:xor_overlay"
            step = self._record_step("xor_overlay", {"enabled": self.xor_overlay}, f"XOR Diff overlay -> {self.xor_overlay}")
            return {"ok": True, "verb": "xor_overlay", "step": step, "state": self.snapshot_state_dict()}

        if v == "desk_da":
            self._push_undo()
            self.desk_da_open = bool(p.get("open", not self.desk_da_open))
            self.focus_key = "btn:desk_da"
            step = self._record_step("desk_da", {"open": self.desk_da_open}, f"Desk Agent DA -> {self.desk_da_open}")
            return {"ok": True, "verb": "desk_da", "step": step, "state": self.snapshot_state_dict()}

        if v == "note":
            txt = _clean_ascii(p.get("text", ""), 220)
            if not txt:
                return {"ok": False, "error": "note text cannot be empty"}
            self._push_undo()
            self.agent_note = txt
            step = self._record_step("note", {"text": txt}, f"Note: {txt[:64]}")
            return {"ok": True, "verb": "note", "step": step, "state": self.snapshot_state_dict()}

        if v == "undo":
            if not self.undo_stack:
                return {"ok": False, "error": "Undo stack is empty (at initial pre(state))"}
            prev = self.undo_stack.pop()
            self._restore_snapshot_state(prev)
            step = self._record_step("undo", {}, f"Reverted to pre(state): slide={self.active_slide} focus={self.focus_key}")
            return {"ok": True, "verb": "undo", "step": step, "state": self.snapshot_state_dict()}

        if v == "export_pt2":
            target = Path(p["pt2_root"]) if p.get("pt2_root") else None
            rec = self.export_agent_deck_to_pt2(target)
            self.focus_key = "btn:export_pt2"
            step = self._record_step(
                "export_pt2",
                {"dos_open_path": rec["dos_open_path"]},
                f"Exported {rec['slide_count']} slides -> {rec['dos_open_path']} (-{rec['dedup_pct']}% VDI dedup)",
            )
            return {"ok": True, "verb": "export_pt2", "receipt": rec, "step": step, "state": self.snapshot_state_dict()}

        if v == "reset":
            self._push_undo()
            self.events = default_agent_demo_events()
            self.active_slide = "object_map"
            self.focus_key = "slide:object_map"
            self.selected_seq = 1
            self.merged_seqs = []
            self.annotations.clear()
            self.deck = [default_custom_slide_spec()]
            self.deck_index = 0
            self.mono_mode = False
            self.xor_overlay = False
            self.agent_note = "Reset to clean initial state."
            step = self._record_step("reset", {}, "Reset AgentGemPtKernel to clean defaults")
            return {"ok": True, "verb": "reset", "step": step, "state": self.snapshot_state_dict()}

        # `snapshot`, `export_pdf`, and `tour` are handled by the Cairo/GTK3 host (`AgentGemPtShell`)
        return {"ok": False, "error": f"{v} requires a Cairo/GTK3 rendering host (AgentGemPtShell)"}


# ---------------------------------------------------------------------------
# Local-Only AF_UNIX NDJSON JSON-RPC Server & Client
# ---------------------------------------------------------------------------


class AgentPtRpcServer:
    """Owner-scoped AF_UNIX NDJSON RPC server bridging CLI commands into GEM+PT."""

    def __init__(
        self,
        handler: Callable[[str, Mapping[str, Any]], dict[str, Any]],
        *,
        socket_path: Path | None = None,
    ) -> None:
        self._handler = handler
        self.socket_path = Path(socket_path) if socket_path is not None else default_socket_path()
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> Path:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.socket_path))
        try:
            os.chmod(self.socket_path, 0o600)
        except OSError:
            pass
        sock.listen(16)
        sock.settimeout(0.35)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve_loop, name="gem-agent-pt-rpc", daemon=True)
        self._thread.start()
        return self.socket_path

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                self._handle_conn(conn)
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def _handle_conn(self, conn: socket.socket) -> None:
        conn.settimeout(5.0)
        buf = bytearray()
        while len(buf) < MAX_RPC_BYTES:
            chunk = conn.recv(4096)
            if not chunk:
                break
            nl = chunk.find(b"\n")
            if nl >= 0:
                buf.extend(chunk[:nl])
                break
            buf.extend(chunk)
        if not buf:
            return
        try:
            req = json.loads(buf.decode("utf-8"))
            if not isinstance(req, dict):
                raise ValueError("RPC request must be a JSON object")
            verb = str(req.get("verb", ""))
            params = req.get("params", {})
            if not isinstance(params, dict):
                raise ValueError("params must be a JSON object")
            resp = self._handler(verb, params)
        except Exception as exc:
            resp = {"ok": False, "error": _clean_ascii(str(exc), 200)}
        payload = (json.dumps(resp, separators=(",", ":")) + "\n").encode("utf-8")
        conn.sendall(payload)


def send_agent_pt_rpc(
    verb: str,
    params: Mapping[str, Any] | None = None,
    *,
    socket_path: Path | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Send a single allowlisted NDJSON command to a running Agent GEM+PT Navigator."""
    spath = Path(socket_path) if socket_path is not None else default_socket_path()
    if not spath.exists():
        return {
            "ok": False,
            "error": f"Agent GEM+PT Navigator socket not found: {spath}. Start it with `gem-agent-pt launch`.",
        }
    req = json.dumps({"verb": str(verb), "params": dict(params or {})}, separators=(",", ":")) + "\n"
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(spath))
        sock.sendall(req.encode("utf-8"))
        chunks: list[bytes] = []
        total = 0
        while total < MAX_RPC_BYTES * 2:
            data = sock.recv(8192)
            if not data:
                break
            nl = data.find(b"\n")
            if nl >= 0:
                chunks.append(data[:nl])
                break
            chunks.append(data)
            total += len(data)
        raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not raw:
            return {"ok": False, "error": "Empty RPC response from Agent GEM+PT Navigator"}
        return json.loads(raw)
    except Exception as exc:
        return {"ok": False, "error": _clean_ascii(str(exc), 200)}
    finally:
        try:
            sock.close()
        except OSError:
            pass


__all__ = [
    "AGENT_GEM_PT_CONTRACT",
    "AGENT_SLIDE_SPECS",
    "ALLOWED_VERBS",
    "AesObjectNode",
    "AgentGemPtKernel",
    "AgentPtRpcServer",
    "G_BOX",
    "G_BOXCHAR",
    "G_BOXTEXT",
    "G_BUTTON",
    "G_IBOX",
    "G_STRING",
    "G_TEXT",
    "G_USERDEF",
    "OF_DEFAULT",
    "OF_EDITABLE",
    "OF_EXIT",
    "OF_LASTOB",
    "OF_NONE",
    "OF_SELECTABLE",
    "OF_TOUCHEXIT",
    "OS_CHECKED",
    "OS_CROSSED",
    "OS_DISABLED",
    "OS_FOCUSED",
    "OS_NORMAL",
    "OS_OUTLINED",
    "OS_SELECTED",
    "SLIDE_IDS",
    "apply_plane2_annotations_to_vdi",
    "build_aes_object_tree",
    "build_custom_agent_vdi_slide",
    "build_idea_vault_vdi_slide",
    "build_object_map_vdi_slide",
    "default_agent_demo_events",
    "default_custom_slide_spec",
    "default_snapshot_dir",
    "default_socket_path",
    "default_vault_path",
    "format_aes_tree_ascii",
    "load_gem_idea_vault",
    "send_agent_pt_rpc",
]
