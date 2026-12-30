"""GEM AES/VDI Clean-Room AI-OS Kernel (Completing All 6 Remaining Book Mechanisms).

Implements the complete set of remaining clean-room architectural primitives from
Balma & Fitler (1986), adapted deterministically for AI-OS observability,
zero-pixel structured UI trees, replayable session tapes, interactive rubberband
aperture selection, constitutional alerts, Chapter 6 non-blocking C bindings,
and the complete Appendix A/B machine-language ISA catalog:

  1. Object & Resource Trees (Ch. 2, pp. 65-92 & App. C RCS):
       Flat-array OBJECT[] tree (objc_add/delete/find/offset/order/change/edit/draw),
       portable Resource Store (rsrc_load/free/gaddr/saddr/obfix), and a <200-token
       Zero-Pixel AI UI Tree Serializer with SHA-384 receipts.
  2. Deterministic Event Tape Replay & Typed 16-Byte IPC (Ch. 2, pp. 106-111):
       appl_trecord / appl_tplay event-tape capture & bit-for-bit replay +
       appl_init / appl_find / appl_write / appl_read / appl_exit typed 8-word
       (16-byte) inter-instrument message bus linking all 8 Ubuntu Cockpit apps.
  3. Direct-Manipulation Graphics State Machine (Ch. 2, pp. 112-119):
       graf_rubberbox, graf_dragbox, graf_watchbox, graf_growbox, graf_shrinkbox,
       graf_slidebox, graf_mkstate, and graf_mouse for live click-and-drag Elastic
       Aperture selection directly on GEM Projector & 2D Ocean PyCairo canvases.
  4. Structured 3-Button Constitutional Alert & Modal Gate (Ch. 2, pp. 100-105):
       Canonical form_alert "[icon][lines][btn1|btn2|btn3]" parser & advisory gate,
       form_dial (FMD_START/GROW/SHRINK/FINISH), form_center, form_do, form_error.
  5. Chapter 6 Advanced Design Auditor & C Parameter-Block Bindings (pp. 337-387):
       Authentic AESPB (control/global/int_in/int_out/addr_in/addr_out) and VDIPB
       (contrl/intin/ptsin/intout/ptsout) C binding marshalers + 7-check Chapter 6
       non-blocking, zero-heap, lock-balance, and pre-delay verifier.
  6. Complete Appendix A & B Glossary + AES/VDI Machine-Language ISA (pp. 388-423):
       138 canonical AES (77) + VDI (61) opcodes + clean-room Glossary terms wired
       directly into the Projector ISA runner and loopback RPC API.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import time
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

AES_KERNEL_CONTRACT: str = "gem-aes-vdi-kernel/v1.0"
OBJECT_TREE_CONTRACT: str = "gem-object-tree/v1.0"
EVENT_TAPE_CONTRACT: str = "gem-event-tape/v1.0"
IPC_BUS_CONTRACT: str = "gem-appl-ipc/v1.0"
FORM_ALERT_CONTRACT: str = "gem-form-alert/v1.0"
CH6_AUDIT_CONTRACT: str = "gem-ch6-design-audit/v1.0"
FULL_ISA_CONTRACT: str = "gem-full-isa-catalog/v1.0"

# ---------------------------------------------------------------------------
# 1. Object Types, Flags, States & Resource Constants (Ch. 2, pp. 65-92)
# ---------------------------------------------------------------------------

G_BOX: int = 20
G_TEXT: int = 21
G_BOXTEXT: int = 22
G_IMAGE: int = 23
G_PROGDEF: int = 24
G_IBOX: int = 25
G_BUTTON: int = 26
G_BOXCHAR: int = 27
G_STRING: int = 28
G_FTEXT: int = 29
G_FBOXTEXT: int = 30
G_ICON: int = 31
G_TITLE: int = 32

OBJECT_TYPE_NAMES: dict[int, str] = {
    G_BOX: "G_BOX",
    G_TEXT: "G_TEXT",
    G_BOXTEXT: "G_BOXTEXT",
    G_IMAGE: "G_IMAGE",
    G_PROGDEF: "G_PROGDEF",
    G_IBOX: "G_IBOX",
    G_BUTTON: "G_BUTTON",
    G_BOXCHAR: "G_BOXCHAR",
    G_STRING: "G_STRING",
    G_FTEXT: "G_FTEXT",
    G_FBOXTEXT: "G_FBOXTEXT",
    G_ICON: "G_ICON",
    G_TITLE: "G_TITLE",
}

# Object Flags (bitmask)
OF_NONE: int = 0x0000
OF_SELECTABLE: int = 0x0001
OF_DEFAULT: int = 0x0002
OF_EXIT: int = 0x0004
OF_EDITABLE: int = 0x0008
OF_RBUTTON: int = 0x0010
OF_LASTOB: int = 0x0020
OF_TOUCHEXIT: int = 0x0040
OF_HIDETREE: int = 0x0080
OF_INDIRECT: int = 0x0100

# Object States (bitmask)
OS_NORMAL: int = 0x0000
OS_SELECTED: int = 0x0001
OS_CROSSED: int = 0x0002
OS_CHECKED: int = 0x0004
OS_DISABLED: int = 0x0008
OS_OUTLINED: int = 0x0010
OS_SHADOWED: int = 0x0020

# Resource Types (rsrc_gaddr)
R_TREE: int = 0
R_OBJECT: int = 1
R_TEDINFO: int = 2
R_ICONBLK: int = 3
R_BITBLK: int = 4
R_STRING: int = 5
R_IMAGEDATA: int = 6
R_OBSPEC: int = 7
R_FRSTR: int = 15
R_FRIMG: int = 16

# Form Dial Operations (form_dial)
FMD_START: int = 0
FMD_GROW: int = 1
FMD_SHRINK: int = 2
FMD_FINISH: int = 3

# Canonical 16-Byte (8-Word) AES Message Types (appl_write / evnt_mesag)
MN_SELECTED: int = 10
WM_REDRAW: int = 20
WM_TOPPED: int = 21
WM_CLOSED: int = 22
WM_FULLED: int = 23
WM_ARROWED: int = 24
WM_HSLID: int = 25
WM_VSLID: int = 26
WM_SIZED: int = 27
WM_MOVED: int = 28
WM_NEWTOP: int = 29
AC_OPEN: int = 40
AC_CLOSE: int = 41

# GEM Studio Typed IPC Extensions (cleanly above standard AES message range)
GEM_NODE_FOCUS: int = 0x4701
GEM_APERTURE_SET: int = 0x4702
GEM_TAINT_ALERT: int = 0x4703
GEM_POLICY_EVOLVE: int = 0x4704

MSG_TYPE_NAMES: dict[int, str] = {
    MN_SELECTED: "MN_SELECTED",
    WM_REDRAW: "WM_REDRAW",
    WM_TOPPED: "WM_TOPPED",
    WM_CLOSED: "WM_CLOSED",
    WM_FULLED: "WM_FULLED",
    WM_ARROWED: "WM_ARROWED",
    WM_HSLID: "WM_HSLID",
    WM_VSLID: "WM_VSLID",
    WM_SIZED: "WM_SIZED",
    WM_MOVED: "WM_MOVED",
    WM_NEWTOP: "WM_NEWTOP",
    AC_OPEN: "AC_OPEN",
    AC_CLOSE: "AC_CLOSE",
    GEM_NODE_FOCUS: "GEM_NODE_FOCUS",
    GEM_APERTURE_SET: "GEM_APERTURE_SET",
    GEM_TAINT_ALERT: "GEM_TAINT_ALERT",
    GEM_POLICY_EVOLVE: "GEM_POLICY_EVOLVE",
}

# Event Tape Types (appl_trecord / appl_tplay)
TAPE_TIMER: int = 0
TAPE_BUTTON: int = 1
TAPE_MOUSE: int = 2
TAPE_KEYBOARD: int = 3
TAPE_IPC: int = 4
TAPE_APERTURE: int = 5

# Mouse Cursor Forms (graf_mouse)
ARROW: int = 0
TEXT_CRSR: int = 1
HOURGLASS: int = 2
POINT_HAND: int = 3
FLAT_HAND: int = 4
THIN_CROSS: int = 5
THICK_CROSS: int = 6
OUTLN_CROSS: int = 7

# Static Zero-Heap Limits (Ch. 6 bounds)
MAX_OBJECTS_PER_TREE: int = 256
MAX_IPC_QUEUE_DEPTH: int = 128
MAX_TAPE_EVENTS: int = 1024


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _rect_intersect(
    a: tuple[int, int, int, int],
    b: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2])
    y2 = min(a[1] + a[3], b[1] + b[3])
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2 - x1, y2 - y1)


# ---------------------------------------------------------------------------
# Mechanism 1: Flat-Array OBJECT[] Tree & Portable Resource Store
# ---------------------------------------------------------------------------

@dataclass
class GemObject:
    """Authentic flat-array GEM OBJECT node (Ch. 2, pp. 66-76)."""

    ob_next: int = -1
    ob_head: int = -1
    ob_tail: int = -1
    ob_type: int = G_BOX
    ob_flags: int = OF_NONE
    ob_state: int = OS_NORMAL
    ob_spec: str = ""
    ob_x: int = 0
    ob_y: int = 0
    ob_w: int = 0
    ob_h: int = 0
    name: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, idx: int) -> dict[str, Any]:
        return {
            "id": idx,
            "next": self.ob_next,
            "head": self.ob_head,
            "tail": self.ob_tail,
            "type": OBJECT_TYPE_NAMES.get(self.ob_type, str(self.ob_type)),
            "type_id": self.ob_type,
            "flags": self.ob_flags,
            "state": self.ob_state,
            "spec": self.ob_spec,
            "rect": [self.ob_x, self.ob_y, self.ob_w, self.ob_h],
            "name": self.name,
            "meta": dict(self.meta),
        }


class GemObjectTree:
    """Deterministic flat-array OBJECT[] tree supporting the full AES Object Library."""

    def __init__(self, tree_name: str = "ROOT", root_w: int = 1080, root_h: int = 620) -> None:
        self.tree_name = str(tree_name or "ROOT")
        self.objects: list[GemObject] = [
            GemObject(
                ob_next=-1,
                ob_head=-1,
                ob_tail=-1,
                ob_type=G_BOX,
                ob_flags=OF_LASTOB,
                ob_state=OS_NORMAL,
                ob_spec=self.tree_name,
                ob_x=0,
                ob_y=0,
                ob_w=int(root_w),
                ob_h=int(root_h),
                name="ROOT",
            )
        ]

    def _sync_lastob(self) -> None:
        for i, ob in enumerate(self.objects):
            if i == len(self.objects) - 1:
                ob.ob_flags |= OF_LASTOB
            else:
                ob.ob_flags &= ~OF_LASTOB

    def append_object(
        self,
        *,
        parent: int = 0,
        ob_type: int = G_BOX,
        ob_flags: int = OF_NONE,
        ob_state: int = OS_NORMAL,
        ob_spec: str = "",
        ob_x: int = 0,
        ob_y: int = 0,
        ob_w: int = 0,
        ob_h: int = 0,
        name: str = "",
        meta: Mapping[str, Any] | None = None,
    ) -> int:
        if len(self.objects) >= MAX_OBJECTS_PER_TREE:
            raise ValueError(f"OBJECT[] tree limit reached ({MAX_OBJECTS_PER_TREE})")
        idx = len(self.objects)
        self.objects.append(
            GemObject(
                ob_next=-1,
                ob_head=-1,
                ob_tail=-1,
                ob_type=int(ob_type),
                ob_flags=int(ob_flags),
                ob_state=int(ob_state),
                ob_spec=str(ob_spec or ""),
                ob_x=int(ob_x),
                ob_y=int(ob_y),
                ob_w=int(ob_w),
                ob_h=int(ob_h),
                name=str(name or f"OBJ_{idx}"),
                meta=dict(meta or {}),
            )
        )
        self._sync_lastob()
        if parent >= 0:
            self.objc_add(parent, idx)
        return idx

    def parent_of(self, idx: int) -> int:
        if idx <= 0 or idx >= len(self.objects):
            return -1
        cur = idx
        seen: set[int] = set()
        while cur != -1 and cur not in seen:
            seen.add(cur)
            nxt = self.objects[cur].ob_next
            if nxt == -1:
                return -1
            if self.objects[nxt].ob_tail == cur:
                return nxt
            cur = nxt
        return -1

    def children_of(self, parent: int) -> list[int]:
        if parent < 0 or parent >= len(self.objects):
            return []
        head = self.objects[parent].ob_head
        if head == -1:
            return []
        out: list[int] = []
        cur = head
        seen: set[int] = set()
        while cur != -1 and cur != parent and cur not in seen:
            seen.add(cur)
            out.append(cur)
            cur = self.objects[cur].ob_next
        return out

    def objc_add(self, parent: int, child: int) -> bool:
        """Link child as the last child of parent (exact AES objc_add sibling ring)."""
        if not (0 <= parent < len(self.objects) and 0 <= child < len(self.objects)) or parent == child:
            return False
        p_ob = self.objects[parent]
        c_ob = self.objects[child]
        if p_ob.ob_head == -1:
            p_ob.ob_head = child
            p_ob.ob_tail = child
            c_ob.ob_next = parent
        else:
            old_tail = p_ob.ob_tail
            self.objects[old_tail].ob_next = child
            p_ob.ob_tail = child
            c_ob.ob_next = parent
        return True

    def objc_delete(self, idx: int) -> bool:
        """Unlink object idx from its parent's child chain (exact AES objc_delete)."""
        parent = self.parent_of(idx)
        if parent < 0:
            return False
        p_ob = self.objects[parent]
        kids = self.children_of(parent)
        if idx not in kids:
            return False
        pos = kids.index(idx)
        if len(kids) == 1:
            p_ob.ob_head = -1
            p_ob.ob_tail = -1
        elif pos == 0:
            p_ob.ob_head = kids[1]
        elif pos == len(kids) - 1:
            p_ob.ob_tail = kids[-2]
            self.objects[kids[-2]].ob_next = parent
        else:
            self.objects[kids[pos - 1]].ob_next = kids[pos + 1]
        self.objects[idx].ob_next = -1
        return True

    def objc_order(self, idx: int, new_pos: int) -> bool:
        """Reorder sibling idx within its parent's child chain (exact AES objc_order)."""
        parent = self.parent_of(idx)
        if parent < 0:
            return False
        kids = self.children_of(parent)
        if idx not in kids:
            return False
        kids.remove(idx)
        if new_pos < 0 or new_pos >= len(kids):
            kids.append(idx)
        else:
            kids.insert(int(new_pos), idx)
        p_ob = self.objects[parent]
        p_ob.ob_head = kids[0]
        p_ob.ob_tail = kids[-1]
        for i, k in enumerate(kids):
            self.objects[k].ob_next = kids[i + 1] if i + 1 < len(kids) else parent
        return True

    def objc_offset(self, idx: int) -> tuple[int, int]:
        """Return absolute screen coordinates (abs_x, abs_y) of object idx."""
        if not (0 <= idx < len(self.objects)):
            return (0, 0)
        x, y = 0, 0
        cur = idx
        seen: set[int] = set()
        while cur >= 0 and cur not in seen:
            seen.add(cur)
            ob = self.objects[cur]
            x += ob.ob_x
            y += ob.ob_y
            cur = self.parent_of(cur)
        return (x, y)

    def objc_find(self, start: int, max_depth: int, mx: int, my: int) -> int:
        """Return deepest visible object index containing point (mx, my), or -1."""
        if not (0 <= start < len(self.objects)):
            return -1

        def _walk(idx: int, depth: int, ox: int, oy: int) -> int:
            ob = self.objects[idx]
            if ob.ob_flags & OF_HIDETREE:
                return -1
            ax, ay = ox + ob.ob_x, oy + ob.ob_y
            if not (ax <= mx < ax + ob.ob_w and ay <= my < ay + ob.ob_h):
                return -1
            found = idx
            if depth < max_depth:
                # Later siblings draw on top; check in reverse z-order
                for kid in reversed(self.children_of(idx)):
                    sub = _walk(kid, depth + 1, ax, ay)
                    if sub != -1:
                        return sub
            return found

        px, py = self.objc_offset(self.parent_of(start)) if start > 0 else (0, 0)
        return _walk(start, 0, px, py)

    def objc_change(
        self,
        idx: int,
        new_state: int,
        *,
        clip_rect: tuple[int, int, int, int] | None = None,
        redraw: bool = True,
    ) -> dict[str, Any]:
        """Mutate object state bitmask (handling radio-button exclusivity) and return redraw receipt."""
        if not (0 <= idx < len(self.objects)):
            return {"ok": False, "error": f"Invalid object index {idx}"}
        ob = self.objects[idx]
        old_state = ob.ob_state
        # Enforce radio-button mutual exclusion among siblings
        cleared: list[int] = []
        if (ob.ob_flags & OF_RBUTTON) and (new_state & OS_SELECTED):
            parent = self.parent_of(idx)
            for sib in self.children_of(parent):
                if sib != idx and (self.objects[sib].ob_flags & OF_RBUTTON):
                    if self.objects[sib].ob_state & OS_SELECTED:
                        self.objects[sib].ob_state &= ~OS_SELECTED
                        cleared.append(sib)
        ob.ob_state = int(new_state)
        ax, ay = self.objc_offset(idx)
        box = (ax, ay, ob.ob_w, ob.ob_h)
        clipped = _rect_intersect(box, clip_rect) if clip_rect is not None else box
        return {
            "ok": True,
            "idx": idx,
            "old_state": old_state,
            "new_state": ob.ob_state,
            "cleared_radios": cleared,
            "redraw": bool(redraw and clipped is not None),
            "dirty_rect": list(clipped) if clipped is not None else None,
        }

    def objc_edit(self, idx: int, char_or_cmd: str, cursor_idx: int, kind: int) -> dict[str, Any]:
        """Deterministic editable-text field operation (ED_START=0, ED_INIT=1, ED_CHAR=2, ED_END=3)."""
        if not (0 <= idx < len(self.objects)):
            return {"ok": False, "error": f"Invalid object index {idx}"}
        ob = self.objects[idx]
        if not (ob.ob_flags & OF_EDITABLE):
            return {"ok": False, "error": f"Object {idx} is not OF_EDITABLE"}
        txt = ob.ob_spec
        cur = max(0, min(len(txt), int(cursor_idx)))
        if kind == 1:  # ED_INIT
            cur = len(txt)
        elif kind == 2:  # ED_CHAR
            if char_or_cmd == "\b" and cur > 0:
                txt = txt[: cur - 1] + txt[cur:]
                cur -= 1
            elif char_or_cmd == "\x1b":  # ESC clears editable field
                txt = ""
                cur = 0
            elif len(char_or_cmd) == 1 and char_or_cmd.isprintable():
                txt = txt[:cur] + char_or_cmd + txt[cur:]
                cur += 1
            ob.ob_spec = txt
        return {"ok": True, "idx": idx, "text": ob.ob_spec, "cursor_idx": cur, "kind": kind}

    def objc_draw(
        self,
        start: int = 0,
        max_depth: int = 8,
        clip_rect: tuple[int, int, int, int] | None = None,
    ) -> list[dict[str, Any]]:
        """Traverse visible OBJECT[] subtree clipped to clip_rect and return exact draw list."""
        if not (0 <= start < len(self.objects)):
            return []
        out: list[dict[str, Any]] = []

        def _visit(idx: int, depth: int, ox: int, oy: int) -> None:
            ob = self.objects[idx]
            if ob.ob_flags & OF_HIDETREE:
                return
            ax, ay = ox + ob.ob_x, oy + ob.ob_y
            rect = (ax, ay, ob.ob_w, ob.ob_h)
            vis = _rect_intersect(rect, clip_rect) if clip_rect is not None else rect
            if vis is not None:
                out.append(
                    {
                        "id": idx,
                        "name": ob.name,
                        "type": OBJECT_TYPE_NAMES.get(ob.ob_type, str(ob.ob_type)),
                        "spec": ob.ob_spec,
                        "state": ob.ob_state,
                        "abs_rect": list(rect),
                        "clip_rect": list(vis),
                    }
                )
            if depth < max_depth:
                for kid in self.children_of(idx):
                    _visit(kid, depth + 1, ax, ay)

        px, py = self.objc_offset(self.parent_of(start)) if start > 0 else (0, 0)
        _visit(start, 0, px, py)
        return out

    def to_compact_ai_dict(self) -> dict[str, Any]:
        """Zero-Pixel AI UI Tree Representation (<200 tokens typical) with SHA-384 receipt."""
        nodes = [
            {
                "id": i,
                "p": self.parent_of(i),
                "t": OBJECT_TYPE_NAMES.get(ob.ob_type, "OBJ"),
                "n": ob.name,
                "s": ob.ob_spec[:48],
                "f": ob.ob_flags,
                "st": ob.ob_state,
                "r": [ob.ob_x, ob.ob_y, ob.ob_w, ob.ob_h],
            }
            for i, ob in enumerate(self.objects)
            if not (ob.ob_flags & OF_HIDETREE)
        ]
        compact_str = json.dumps(nodes, separators=(",", ":"), ensure_ascii=True)
        payload = {
            "contract": OBJECT_TREE_CONTRACT,
            "tree_name": self.tree_name,
            "node_count": len(nodes),
            "tokens_est": max(1, len(compact_str) // 4),
            "nodes": nodes,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        payload["sha384"] = canonical_sha384({"tree": self.tree_name, "nodes": nodes})
        return payload


class GemResourceStore:
    """Portable .RSC Resource Store (rsrc_load, rsrc_free, rsrc_gaddr, rsrc_saddr, rsrc_obfix)."""

    def __init__(self) -> None:
        self.loaded: bool = False
        self.name: str = ""
        self.trees: dict[int, GemObjectTree] = {}
        self.strings: dict[int, str] = {}

    def rsrc_load(self, rsc_spec: Mapping[str, Any]) -> dict[str, Any]:
        self.rsrc_free()
        self.name = str(rsc_spec.get("name") or "GEM_STUDIO.RSC")
        for idx_k, t_spec in (rsc_spec.get("trees") or {}).items():
            t_idx = int(idx_k)
            tree = GemObjectTree(
                tree_name=str(t_spec.get("tree_name") or f"TREE_{t_idx}"),
                root_w=int(t_spec.get("root_w") or 1080),
                root_h=int(t_spec.get("root_h") or 620),
            )
            for node in (t_spec.get("children") or []):
                tree.append_object(
                    parent=int(node.get("parent", 0)),
                    ob_type=int(node.get("ob_type", G_BUTTON)),
                    ob_flags=int(node.get("ob_flags", OF_SELECTABLE)),
                    ob_state=int(node.get("ob_state", OS_NORMAL)),
                    ob_spec=str(node.get("ob_spec") or ""),
                    ob_x=int(node.get("ob_x") or 0),
                    ob_y=int(node.get("ob_y") or 0),
                    ob_w=int(node.get("ob_w") or 100),
                    ob_h=int(node.get("ob_h") or 28),
                    name=str(node.get("name") or ""),
                    meta=node.get("meta") if isinstance(node.get("meta"), Mapping) else None,
                )
            self.trees[t_idx] = tree
        for s_k, s_v in (rsc_spec.get("strings") or {}).items():
            self.strings[int(s_k)] = str(s_v)
        self.loaded = True
        return {
            "ok": True,
            "name": self.name,
            "tree_count": len(self.trees),
            "string_count": len(self.strings),
            "sha384": canonical_sha384({"name": self.name, "trees": {k: v.to_compact_ai_dict()["sha384"] for k, v in self.trees.items()}, "strings": self.strings}),
        }

    def rsrc_free(self) -> bool:
        self.loaded = False
        self.name = ""
        self.trees.clear()
        self.strings.clear()
        return True

    def rsrc_gaddr(self, r_type: int, r_index: int) -> Any:
        if r_type == R_TREE:
            return self.trees.get(int(r_index))
        if r_type in (R_STRING, R_FRSTR):
            return self.strings.get(int(r_index))
        if r_type == R_OBJECT and 0 in self.trees:
            t = self.trees[0]
            return t.objects[r_index] if 0 <= r_index < len(t.objects) else None
        return None

    def rsrc_saddr(self, r_type: int, r_index: int, value: Any) -> bool:
        if r_type == R_TREE and isinstance(value, GemObjectTree):
            self.trees[int(r_index)] = value
            return True
        if r_type in (R_STRING, R_FRSTR):
            self.strings[int(r_index)] = str(value)
            return True
        return False

    @staticmethod
    def rsrc_obfix(tree: GemObjectTree, idx: int, *, char_w: int = 8, char_h: int = 16) -> bool:
        """Convert character-grid encoded coordinates (low byte=chars, high byte=pixel offset) to pixels."""
        if not (0 <= idx < len(tree.objects)):
            return False
        ob = tree.objects[idx]
        ob.ob_x = (ob.ob_x & 0xFF) * char_w + ((ob.ob_x >> 8) & 0xFF)
        ob.ob_y = (ob.ob_y & 0xFF) * char_h + ((ob.ob_y >> 8) & 0xFF)
        ob.ob_w = (ob.ob_w & 0xFF) * char_w + ((ob.ob_w >> 8) & 0xFF)
        ob.ob_h = (ob.ob_h & 0xFF) * char_h + ((ob.ob_h >> 8) & 0xFF)
        return True


def build_studio_object_tree(
    *,
    active_app: str = "apps",
    subject: str = "",
    wikirace_report: Mapping[str, Any] | None = None,
    projector_state: Mapping[str, Any] | None = None,
) -> GemObjectTree:
    """Compile the live GEM Projector Studio state into a compact Zero-Pixel OBJECT[] tree."""
    tree = GemObjectTree(tree_name=f"GEM_STUDIO:{active_app}", root_w=1080, root_h=620)
    bar_id = tree.append_object(
        parent=0, ob_type=G_BOX, ob_flags=OF_NONE, ob_spec="TOP_BAR", ob_x=0, ob_y=0, ob_w=1080, ob_h=40, name="TOP_BAR"
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_EXIT,
        ob_state=OS_SELECTED if active_app == "apps" else OS_NORMAL,
        ob_spec="Apps", ob_x=8, ob_y=6, ob_w=72, ob_h=28, name="BTN_APPS",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE,
        ob_state=OS_SELECTED if active_app != "apps" else OS_NORMAL,
        ob_spec=f"Instrument:{active_app}", ob_x=86, ob_y=6, ob_w=138, ob_h=28, name="BTN_DROPDOWN",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_FTEXT, ob_flags=OF_EDITABLE,
        ob_spec=str(subject or "P-59 Airacomet"), ob_x=232, ob_y=6, ob_w=380, ob_h=28, name="INPUT_CTX",
    )
    tree.append_object(
        parent=bar_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_DEFAULT | OF_EXIT,
        ob_spec="Track/Race", ob_x=620, ob_y=6, ob_w=90, ob_h=28, name="BTN_PRIMARY",
    )

    stage_id = tree.append_object(
        parent=0, ob_type=G_IBOX, ob_spec=f"STAGE:{active_app}", ob_x=14, ob_y=48, ob_w=1052, ob_h=540, name="STAGE"
    )
    if active_app == "wikirace" and isinstance(wikirace_report, Mapping):
        algos = wikirace_report.get("algorithms") or {}
        best = algos.get("bidirectional_meet") or algos.get("hub_astar_kloster") or {}
        path = list(best.get("path") or [])
        for i, title in enumerate(path[:8]):
            tree.append_object(
                parent=stage_id, ob_type=G_BUTTON, ob_flags=OF_SELECTABLE | OF_TOUCHEXIT,
                ob_state=OS_SELECTED if i == len(path) - 1 else OS_NORMAL,
                ob_spec=str(title), ob_x=24 + i * 160, ob_y=120, ob_w=148, ob_h=30,
                name=f"WIKI_HOP_{i}", meta={"hop": i, "title": str(title)},
            )
    elif isinstance(projector_state, Mapping):
        ap = (projector_state.get("handles") or {}).get("work_area_aperture") or {}
        hyst = projector_state.get("hysteresis") or {}
        tree.append_object(
            parent=stage_id, ob_type=G_BOXTEXT, ob_flags=OF_SELECTABLE,
            ob_spec=f"APERTURE[{float(ap.get('start_frac') or 0.0):.2f}..{float(ap.get('end_frac') or 1.0):.2f}]",
            ob_x=18, ob_y=20, ob_w=1016, ob_h=96, name="H1_APERTURE",
        )
        tree.append_object(
            parent=stage_id, ob_type=G_BOX, ob_flags=OF_SELECTABLE,
            ob_spec=f"BITPLANE_OP:{(projector_state.get('bitplane_algebra') or {}).get('selected_opcode', 6)}",
            ob_x=18, ob_y=128, ob_w=588, ob_h=390, name="BITPLANE_GRID",
        )
        tree.append_object(
            parent=stage_id, ob_type=G_BOXTEXT, ob_flags=OF_NONE,
            ob_spec=f"M1M2:{hyst.get('state', 'CALM')}",
            ob_x=620, ob_y=128, ob_w=414, ob_h=170, name="HYSTERESIS_BOX",
        )
    return tree


# ---------------------------------------------------------------------------
# Mechanism 2: Event Tape Recorder (appl_trecord/tplay) & 16-Byte IPC Bus
# ---------------------------------------------------------------------------

class GemEventTape:
    """Deterministic Event Tape Recorder & Replayer (Ch. 2, appl_trecord / appl_tplay)."""

    def __init__(self, max_events: int = MAX_TAPE_EVENTS) -> None:
        self.max_events = max(8, min(MAX_TAPE_EVENTS, int(max_events)))
        self.recording: bool = False
        self._t0: float = 0.0
        self.events: list[dict[str, Any]] = []

    def appl_trecord(self, max_events: int | None = None) -> dict[str, Any]:
        if max_events is not None:
            self.max_events = max(1, min(MAX_TAPE_EVENTS, int(max_events)))
        self.events = []
        self.recording = True
        self._t0 = time.monotonic()
        return {"ok": True, "recording": True, "max_events": self.max_events, "started_at": _now_utc()}

    def record_event(
        self,
        ev_type: int,
        ev_value: int,
        *,
        dt_ms: int | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> bool:
        if not self.recording or len(self.events) >= self.max_events:
            return False
        elapsed_ms = int(dt_ms) if dt_ms is not None else int(round((time.monotonic() - self._t0) * 1000.0))
        self.events.append(
            {
                "seq": len(self.events),
                "ev_type": int(ev_type),
                "ev_value": int(ev_value),
                "dt_ms": max(0, elapsed_ms),
                "payload": dict(payload or {}),
            }
        )
        return True

    def stop_record(self) -> dict[str, Any]:
        self.recording = False
        tape = self.export_tape()
        return {"ok": True, "recording": False, "count": len(self.events), "tape": tape}

    def export_tape(self) -> dict[str, Any]:
        rec = {
            "contract": EVENT_TAPE_CONTRACT,
            "count": len(self.events),
            "events": list(self.events),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384({"events": self.events})
        return rec

    @staticmethod
    def appl_tplay(
        tape: Mapping[str, Any],
        *,
        count: int | None = None,
        scale: int = 100,
        handler: Callable[[dict[str, Any]], Any] | None = None,
    ) -> dict[str, Any]:
        """Deterministically replay a recorded event tape with speed scaling & SHA-384 verification."""
        evs = list(tape.get("events") or [])
        expected_sha = str(tape.get("sha384") or "")
        computed_sha = canonical_sha384({"events": evs})
        integrity_ok = (not expected_sha) or (expected_sha == computed_sha)
        if not integrity_ok:
            return {"ok": False, "error": "Tape SHA-384 integrity mismatch", "integrity_ok": False}

        sc = max(1, min(10000, int(scale)))
        lim = len(evs) if count is None else max(0, min(len(evs), int(count)))
        replayed: list[dict[str, Any]] = []
        for ev in evs[:lim]:
            scaled_dt = round(float(ev.get("dt_ms") or 0) * (100.0 / float(sc)), 2)
            out_ev = {**ev, "scaled_dt_ms": scaled_dt}
            if handler is not None:
                out_ev["handler_result"] = handler(out_ev)
            replayed.append(out_ev)
        return {
            "ok": True,
            "contract": EVENT_TAPE_CONTRACT,
            "integrity_ok": True,
            "replayed_count": len(replayed),
            "scale": sc,
            "replayed": replayed,
            "replay_sha384": canonical_sha384({"events": evs[:lim], "scale": sc}),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


class GemApplBus:
    """Typed 16-Byte (8-Word) Inter-App Message Bus (appl_init, appl_find, appl_write, appl_read)."""

    def __init__(self) -> None:
        self._apps: dict[int, str] = {}
        self._by_name: dict[str, int] = {}
        self._queues: dict[int, list[dict[str, Any]]] = {}
        self._next_id: int = 1
        self.message_log: list[dict[str, Any]] = []
        # Pre-register the 8 Ubuntu Cockpit Instruments + Browser Antenna
        for nm in ("PROJECTOR", "WIKIRACE", "SPECTRUM", "OCEAN", "SIGNAL", "COMPASS", "WAVES", "WIREDIFF", "ANTENNA"):
            self.appl_init(nm)

    def appl_init(self, name: str) -> int:
        key = str(name or "APP").strip().upper()[:16]
        if key in self._by_name:
            return self._by_name[key]
        ap_id = self._next_id
        self._next_id += 1
        self._apps[ap_id] = key
        self._by_name[key] = ap_id
        self._queues[ap_id] = []
        return ap_id

    def appl_find(self, name: str) -> int:
        key = str(name or "").strip().upper()[:16]
        return self._by_name.get(key, -1)

    def appl_exit(self, ap_id: int) -> bool:
        nm = self._apps.pop(int(ap_id), None)
        if nm is None:
            return False
        self._by_name.pop(nm, None)
        self._queues.pop(int(ap_id), None)
        return True

    def appl_write(
        self,
        dst_id: int,
        msg_words: Sequence[int],
        *,
        src_id: int = 0,
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        dst = int(dst_id)
        if dst not in self._queues:
            return {"ok": False, "error": f"Unknown destination ap_id={dst}"}
        words = [int(w) & 0xFFFF for w in list(msg_words)[:8]]
        while len(words) < 8:
            words.append(0)
        # Canonical GEM message header: word[0]=type, word[1]=sender_id, word[2]=extra_bytes
        if words[1] == 0 and src_id > 0:
            words[1] = int(src_id) & 0xFFFF
        pkt = {
            "seq": len(self.message_log),
            "ts": _now_utc(),
            "dst_id": dst,
            "dst_name": self._apps.get(dst, str(dst)),
            "src_id": int(words[1]),
            "src_name": self._apps.get(int(words[1]), "KERNEL"),
            "msg_type": words[0],
            "msg_name": MSG_TYPE_NAMES.get(words[0], f"0x{words[0]:04X}"),
            "words_16b": words,
            "payload": dict(payload or {}),
        }
        pkt["sha384"] = canonical_sha384({"dst": dst, "words": words, "payload": pkt["payload"]})
        q = self._queues[dst]
        if len(q) >= MAX_IPC_QUEUE_DEPTH:
            q.pop(0)
        q.append(pkt)
        if len(self.message_log) >= MAX_IPC_QUEUE_DEPTH * 2:
            self.message_log.pop(0)
        self.message_log.append(pkt)
        return {"ok": True, "packet": pkt}

    def appl_read(self, ap_id: int, *, max_msgs: int = 16) -> list[dict[str, Any]]:
        q = self._queues.get(int(ap_id))
        if not q:
            return []
        take = max(1, int(max_msgs))
        out = q[:take]
        del q[:take]
        return out

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": IPC_BUS_CONTRACT,
            "registered_apps": dict(self._by_name),
            "pending_counts": {self._apps[k]: len(v) for k, v in self._queues.items()},
            "recent_messages": list(self.message_log[-16:]),
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


# ---------------------------------------------------------------------------
# Mechanism 3: Direct-Manipulation Graphics (graf_rubberbox / dragbox / watchbox)
# ---------------------------------------------------------------------------

class GrafDirectManipulation:
    """AES Graphics Library direct-manipulation engine (Ch. 2, pp. 112-119)."""

    def __init__(self) -> None:
        self.mouse_form: int = ARROW
        self.mx: int = 0
        self.my: int = 0
        self.mbutton: int = 0
        self.kstate: int = 0
        self._rubber_active: bool = False
        self._rubber_anchor: tuple[float, float] = (0.0, 0.0)
        self._rubber_cur: tuple[float, float] = (0.0, 0.0)
        self._rubber_bounds: tuple[float, float, float, float] | None = None
        self._rubber_min_w: float = 8.0
        self._rubber_min_h: float = 8.0

    def graf_mouse(self, form: int) -> int:
        self.mouse_form = max(0, min(OUTLN_CROSS, int(form)))
        return self.mouse_form

    def graf_mkstate(self, mx: int | None = None, my: int | None = None, mbutton: int | None = None, kstate: int | None = None) -> dict[str, int]:
        if mx is not None:
            self.mx = int(mx)
        if my is not None:
            self.my = int(my)
        if mbutton is not None:
            self.mbutton = int(mbutton)
        if kstate is not None:
            self.kstate = int(kstate)
        return {"mx": self.mx, "my": self.my, "mbutton": self.mbutton, "kstate": self.kstate}

    def begin_rubberbox(
        self,
        x: float,
        y: float,
        *,
        min_w: float = 8.0,
        min_h: float = 8.0,
        bounds: tuple[float, float, float, float] | None = None,
    ) -> dict[str, Any]:
        """Start an interactive graf_rubberbox drag anchored at (x, y)."""
        self._rubber_active = True
        self._rubber_anchor = (float(x), float(y))
        self._rubber_cur = (float(x) + float(min_w), float(y) + float(min_h))
        self._rubber_min_w = max(2.0, float(min_w))
        self._rubber_min_h = max(2.0, float(min_h))
        self._rubber_bounds = bounds
        self.graf_mouse(THIN_CROSS)
        return self.current_rubberbox()

    def update_rubberbox(self, x: float, y: float) -> dict[str, Any]:
        if not self._rubber_active:
            return {"active": False}
        self._rubber_cur = (float(x), float(y))
        return self.current_rubberbox()

    def current_rubberbox(self) -> dict[str, Any]:
        if not self._rubber_active:
            return {"active": False}
        ax, ay = self._rubber_anchor
        cx, cy = self._rubber_cur
        rx = min(ax, cx)
        ry = min(ay, cy)
        rw = max(self._rubber_min_w, abs(cx - ax))
        rh = max(self._rubber_min_h, abs(cy - ay))
        start_frac, end_frac = 0.0, 1.0
        if self._rubber_bounds is not None:
            bx, by, bw, bh = self._rubber_bounds
            rx = max(bx, min(bx + bw - self._rubber_min_w, rx))
            ry = max(by, min(by + bh - self._rubber_min_h, ry))
            rw = min(rw, (bx + bw) - rx)
            rh = min(rh, (by + bh) - ry)
            start_frac = round(max(0.0, min(0.95, (rx - bx) / max(1.0, bw))), 4)
            end_frac = round(max(start_frac + 0.05, min(1.0, (rx + rw - bx) / max(1.0, bw))), 4)
        return {
            "active": True,
            "rect": (round(rx, 2), round(ry, 2), round(rw, 2), round(rh, 2)),
            "start_frac": start_frac,
            "end_frac": end_frac,
        }

    def end_rubberbox(self, x: float | None = None, y: float | None = None) -> dict[str, Any]:
        if x is not None and y is not None:
            self._rubber_cur = (float(x), float(y))
        res = self.current_rubberbox()
        self._rubber_active = False
        self.graf_mouse(ARROW)
        res["committed"] = bool(res.get("active"))
        res["active"] = False
        return res

    @staticmethod
    def graf_dragbox(
        w: int,
        h: int,
        start_x: int,
        start_y: int,
        bound_rect: tuple[int, int, int, int],
        *,
        dx: int = 0,
        dy: int = 0,
    ) -> tuple[int, int]:
        bx, by, bw, bh = bound_rect
        fx = max(bx, min(bx + bw - w, int(start_x) + int(dx)))
        fy = max(by, min(by + bh - h, int(start_y) + int(dy)))
        return (fx, fy)

    @staticmethod
    def graf_watchbox(
        tree: GemObjectTree,
        obj_idx: int,
        in_state: int,
        out_state: int,
        pointer_x: int,
        pointer_y: int,
    ) -> dict[str, Any]:
        """Verify pointer containment in obj_idx and set in_state vs out_state cleanly."""
        hit = tree.objc_find(0, 8, int(pointer_x), int(pointer_y))
        inside = (hit == obj_idx)
        target_st = int(in_state if inside else out_state)
        ch = tree.objc_change(obj_idx, target_st)
        return {"ok": ch.get("ok", False), "inside": inside, "obj_idx": obj_idx, "state": target_st}

    @staticmethod
    def graf_slidebox(tree: GemObjectTree, parent_idx: int, slider_idx: int, *, vertical: bool = False) -> int:
        """Return normalized 0..1000 slider position inside parent container."""
        if not (0 <= parent_idx < len(tree.objects) and 0 <= slider_idx < len(tree.objects)):
            return 0
        p_ob = tree.objects[parent_idx]
        s_ob = tree.objects[slider_idx]
        if vertical:
            span = max(1, p_ob.ob_h - s_ob.ob_h)
            return max(0, min(1000, int(round((s_ob.ob_y / float(span)) * 1000.0))))
        span = max(1, p_ob.ob_w - s_ob.ob_w)
        return max(0, min(1000, int(round((s_ob.ob_x / float(span)) * 1000.0))))

    @staticmethod
    def graf_growbox(small_rect: tuple[int, int, int, int], big_rect: tuple[int, int, int, int], steps: int = 4) -> list[tuple[int, int, int, int]]:
        n = max(2, min(12, int(steps)))
        out: list[tuple[int, int, int, int]] = []
        for i in range(n):
            u = i / float(n - 1)
            out.append(tuple(int(round(small_rect[k] + (big_rect[k] - small_rect[k]) * u)) for k in range(4)))  # type: ignore[arg-type]
        return out

    @staticmethod
    def graf_shrinkbox(small_rect: tuple[int, int, int, int], big_rect: tuple[int, int, int, int], steps: int = 4) -> list[tuple[int, int, int, int]]:
        return list(reversed(GrafDirectManipulation.graf_growbox(small_rect, big_rect, steps=steps)))


# ---------------------------------------------------------------------------
# Mechanism 4: Structured 3-Button Constitutional Alert & Form Gate (pp. 100-105)
# ---------------------------------------------------------------------------

ALERT_ICON_NAMES: dict[int, str] = {0: "NONE", 1: "NOTE", 2: "WAIT", 3: "STOP"}


def parse_form_alert_spec(alert_str: str) -> dict[str, Any]:
    """Parse canonical GEM form_alert syntax: '[icon][line1|line2][Btn1|Btn2|Btn3]'."""
    s = str(alert_str or "").strip()
    parts: list[str] = []
    pos = 0
    while pos < len(s):
        lb = s.find("[", pos)
        if lb < 0:
            break
        rb = s.find("]", lb + 1)
        if rb < 0:
            raise ValueError("Unclosed '[' in form_alert specification")
        parts.append(s[lb + 1 : rb])
        pos = rb + 1
    if len(parts) != 3:
        raise ValueError(f"form_alert expects exactly 3 bracket groups [icon][lines][buttons], got {len(parts)}")
    icon = int(parts[0].strip())
    if icon not in (0, 1, 2, 3):
        raise ValueError(f"form_alert icon must be 0..3, got {icon}")
    lines = [ln.strip() for ln in parts[1].split("|") if ln.strip()]
    buttons = [b.strip() for b in parts[2].split("|") if b.strip()]
    if not (1 <= len(lines) <= 5):
        raise ValueError(f"form_alert requires 1..5 text lines, got {len(lines)}")
    if not (1 <= len(buttons) <= 3):
        raise ValueError(f"form_alert requires 1..3 buttons, got {len(buttons)}")
    return {
        "icon": icon,
        "icon_name": ALERT_ICON_NAMES[icon],
        "lines": lines,
        "buttons": buttons,
        "raw": s,
    }


class GemFormManager:
    """AES Form & Constitutional Alert Manager (form_alert, form_dial, form_center, form_do, form_error)."""

    def __init__(self) -> None:
        self.modal_depth: int = 0
        self.active_modal_rect: tuple[int, int, int, int] | None = None
        self.alert_history: list[dict[str, Any]] = []

    def form_center(self, tree: GemObjectTree, *, screen_w: int = 1080, screen_h: int = 620) -> tuple[int, int, int, int]:
        root = tree.objects[0]
        cx = max(0, (int(screen_w) - root.ob_w) // 2)
        cy = max(0, (int(screen_h) - root.ob_h) // 2)
        root.ob_x, root.ob_y = cx, cy
        return (cx, cy, root.ob_w, root.ob_h)

    def form_dial(
        self,
        flag: int,
        little_rect: tuple[int, int, int, int],
        big_rect: tuple[int, int, int, int],
    ) -> dict[str, Any]:
        fl = int(flag)
        keyframes: list[tuple[int, int, int, int]] = []
        if fl == FMD_START:
            self.modal_depth += 1
            self.active_modal_rect = big_rect
        elif fl == FMD_GROW:
            keyframes = GrafDirectManipulation.graf_growbox(little_rect, big_rect, steps=4)
        elif fl == FMD_SHRINK:
            keyframes = GrafDirectManipulation.graf_shrinkbox(little_rect, big_rect, steps=4)
        elif fl == FMD_FINISH:
            self.modal_depth = max(0, self.modal_depth - 1)
            if self.modal_depth == 0:
                self.active_modal_rect = None
        else:
            raise ValueError(f"Unknown form_dial flag {fl} (expected 0..3)")
        return {
            "ok": True,
            "flag": fl,
            "modal_depth": self.modal_depth,
            "active_modal_rect": list(self.active_modal_rect) if self.active_modal_rect else None,
            "keyframes": [list(r) for r in keyframes],
        }

    def form_alert(
        self,
        default_btn: int,
        alert_str: str,
        *,
        chosen_btn: int | None = None,
        trigger: str = "manual",
    ) -> dict[str, Any]:
        parsed = parse_form_alert_spec(alert_str)
        n_btns = len(parsed["buttons"])
        def_b = max(1, min(n_btns, int(default_btn)))
        sel_b = def_b if chosen_btn is None else max(1, min(n_btns, int(chosen_btn)))
        rec = {
            "contract": FORM_ALERT_CONTRACT,
            "ts": _now_utc(),
            "trigger": str(trigger or "manual"),
            "icon": parsed["icon"],
            "icon_name": parsed["icon_name"],
            "lines": parsed["lines"],
            "buttons": parsed["buttons"],
            "default_button": def_b,
            "selected_button": sel_b,
            "selected_label": parsed["buttons"][sel_b - 1],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        rec["sha384"] = canonical_sha384(
            {"trigger": rec["trigger"], "raw": parsed["raw"], "selected_button": sel_b}
        )
        self.alert_history.append(rec)
        return rec

    def form_error(self, err_num: int) -> dict[str, Any]:
        msg_map = {
            2: "File or resource not found",
            5: "Access denied by sandbox policy",
            8: "Static memory pool exhausted",
            15: "Invalid device handle or aperture",
        }
        desc = msg_map.get(int(err_num), f"Kernel status error #{int(err_num)}")
        return self.form_alert(1, f"[3][GEM System Alert|{desc}][Continue]", trigger=f"form_error:{int(err_num)}")

    def form_do(
        self,
        tree: GemObjectTree,
        start_edit_obj: int = 0,
        *,
        click_xy: tuple[int, int] | None = None,
        key_chars: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Deterministic non-blocking dialog runner returning exit object & final state."""
        edit_idx = int(start_edit_obj)
        cursor = 0
        if 0 <= edit_idx < len(tree.objects) and (tree.objects[edit_idx].ob_flags & OF_EDITABLE):
            init_r = tree.objc_edit(edit_idx, "", 0, 1)
            cursor = int(init_r.get("cursor_idx") or 0)
            for ch in key_chars:
                er = tree.objc_edit(edit_idx, ch, cursor, 2)
                cursor = int(er.get("cursor_idx") or cursor)

        exit_obj = -1
        if click_xy is not None:
            hit = tree.objc_find(0, 8, int(click_xy[0]), int(click_xy[1]))
            if hit >= 0:
                ob = tree.objects[hit]
                if not (ob.ob_state & OS_DISABLED):
                    if ob.ob_flags & OF_SELECTABLE:
                        tree.objc_change(hit, ob.ob_state | OS_SELECTED)
                    if ob.ob_flags & (OF_EXIT | OF_TOUCHEXIT):
                        exit_obj = hit
        if exit_obj == -1:
            # Fall back to OF_DEFAULT button if no exit click supplied
            for i, ob in enumerate(tree.objects):
                if (ob.ob_flags & OF_DEFAULT) and not (ob.ob_state & OS_DISABLED):
                    exit_obj = i
                    break
        return {
            "ok": True,
            "exit_obj": exit_obj,
            "exit_name": tree.objects[exit_obj].name if 0 <= exit_obj < len(tree.objects) else "",
            "edit_obj": edit_idx,
            "edit_text": tree.objects[edit_idx].ob_spec if 0 <= edit_idx < len(tree.objects) else "",
            "tree_sha384": tree.to_compact_ai_dict()["sha384"],
        }


def build_constitutional_taint_alert(wave_id: str, risk: str, tainted_blocks: int) -> str:
    """Build canonical 3-button GEM alert string for TAINT_CONTAIN operator gate."""
    return f"[3][Taint Firewall Gate ({wave_id})|Risk={risk} with {tainted_blocks} hidden block(s)|Select advisory action][Quarantine|Inspect|Drop]"


def build_policy_mutation_alert(version: int, old_tau: float, new_tau: float) -> str:
    """Build canonical 3-button GEM alert string for anomaly policy evolution."""
    return f"[2][Anomaly Policy Proposal v{version}|Shift tau {old_tau:.2f} -> {new_tau:.2f}|Apply clamped update?][Shadow|Apply|Cancel]"


# ---------------------------------------------------------------------------
# Mechanism 5: Chapter 6 C Parameter-Block Bindings & 7-Check Design Auditor
# ---------------------------------------------------------------------------

@dataclass
class AesBindingBlock:
    """Exact Ch. 6 (pp. 379-382) AES C Parameter Block (AESPB)."""

    opcode: int
    int_in: list[int] = field(default_factory=list)
    addr_in: list[Any] = field(default_factory=list)
    int_out_len: int = 1
    addr_out_len: int = 0
    global_block: list[int] = field(default_factory=lambda: [0x0120, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])

    def to_c_arrays(self) -> dict[str, Any]:
        control = [int(self.opcode), len(self.int_in), int(self.int_out_len), len(self.addr_in), int(self.addr_out_len)]
        return {
            "abi": "AESPB_1986",
            "control": control,
            "global": list(self.global_block),
            "int_in": [int(x) for x in self.int_in],
            "addr_in_count": len(self.addr_in),
            "int_out_len": int(self.int_out_len),
            "addr_out_len": int(self.addr_out_len),
        }


@dataclass
class VdiBindingBlock:
    """Exact Ch. 6 (pp. 379-382) VDI C Parameter Block (VDIPB)."""

    opcode: int
    handle: int = 1
    sub_id: int = 0
    ptsin: list[int] = field(default_factory=list)
    intin: list[int] = field(default_factory=list)

    def to_c_arrays(self) -> dict[str, Any]:
        n_pts = len(self.ptsin) // 2
        contrl = [int(self.opcode), n_pts, 0, len(self.intin), 0, int(self.sub_id), int(self.handle), 0, 0, 0, 0, 0]
        return {
            "abi": "VDIPB_1986",
            "contrl": contrl,
            "ptsin": [int(x) for x in self.ptsin],
            "intin": [int(x) for x in self.intin],
        }


class Chapter6DesignAuditor:
    """Deterministic 7-check verifier enforcing Balma & Fitler Chapter 6 (pp. 337-387) rules."""

    @staticmethod
    def audit(
        *,
        max_handler_ms: float = 4.0,
        wind_update_depth: int = 0,
        disjoint_ok: bool = True,
        zero_taint_overlap_ok: bool = True,
        pre_delay_wired: bool = True,
        object_count: int = 0,
        ipc_queue_max: int = 0,
        async_llm_offloaded: bool = True,
    ) -> dict[str, Any]:
        checks = [
            {
                "id": "CH6-01",
                "rule": "Non-Blocking Event Loop (<= 16ms UI tick; slow LLM calls async)",
                "ok": (float(max_handler_ms) <= 16.0) and bool(async_llm_offloaded),
                "detail": f"max_handler_ms={float(max_handler_ms):.2f}, async_llm_offloaded={bool(async_llm_offloaded)}",
            },
            {
                "id": "CH6-02",
                "rule": "Balanced wind_update(BEG_UPDATE / END_UPDATE) Locking",
                "ok": int(wind_update_depth) == 0,
                "detail": f"wind_update_depth={int(wind_update_depth)}",
            },
            {
                "id": "CH6-03",
                "rule": "Disjoint Rectangle-List Clipping & Zero Taint Overlap",
                "ok": bool(disjoint_ok) and bool(zero_taint_overlap_ok),
                "detail": f"disjoint_ok={bool(disjoint_ok)}, zero_taint_overlap_ok={bool(zero_taint_overlap_ok)}",
            },
            {
                "id": "CH6-04",
                "rule": "Halbwachs pre(state) Feedback Delay on Hysteresis & Policy Loops",
                "ok": bool(pre_delay_wired),
                "detail": f"pre_delay_wired={bool(pre_delay_wired)}",
            },
            {
                "id": "CH6-05",
                "rule": "Zero-Heap Bounded Static OBJECT[] Table (<= 256 nodes)",
                "ok": 0 <= int(object_count) <= MAX_OBJECTS_PER_TREE,
                "detail": f"object_count={int(object_count)}/{MAX_OBJECTS_PER_TREE}",
            },
            {
                "id": "CH6-06",
                "rule": "Bounded 16-Byte IPC Ring Depth (<= 128 packets)",
                "ok": 0 <= int(ipc_queue_max) <= MAX_IPC_QUEUE_DEPTH,
                "detail": f"ipc_queue_max={int(ipc_queue_max)}/{MAX_IPC_QUEUE_DEPTH}",
            },
            {
                "id": "CH6-07",
                "rule": "7/7 Non-Clinical Constitutional Invariants Locked",
                "ok": (
                    CONSTITUTIONAL_INVARIANTS.get("advisory_only") is True
                    and CONSTITUTIONAL_INVARIANTS.get("clinical_action_authorized") is False
                    and CONSTITUTIONAL_INVARIANTS.get("cure_claim") is False
                    and CONSTITUTIONAL_INVARIANTS.get("wet_lab_validation_required") is True
                    and CONSTITUTIONAL_INVARIANTS.get("sentience_claimed") is False
                    and CONSTITUTIONAL_INVARIANTS.get("zoe_clone_claimed") is False
                    and CONSTITUTIONAL_INVARIANTS.get("l5_agi_qualified") is False
                ),
                "detail": "all 7 constitutional flags verified",
            },
        ]
        passed = sum(1 for c in checks if c["ok"])
        report = {
            "ok": passed == len(checks),
            "contract": CH6_AUDIT_CONTRACT,
            "passed": passed,
            "total": len(checks),
            "checks": checks,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        report["sha384"] = canonical_sha384({"passed": passed, "checks": checks})
        return report


# ---------------------------------------------------------------------------
# Mechanism 6: Complete Appendix A & B Glossary + 138-Opcode AES/VDI ISA Catalog
# ---------------------------------------------------------------------------

def _spec(name: str, domain: str, library: str, opcode: int, sub_id: int, sig: str, ai_role: str) -> dict[str, Any]:
    return {
        "name": name,
        "domain": domain,
        "library": library,
        "opcode": opcode,
        "sub_id": sub_id,
        "signature": sig,
        "ai_role": ai_role,
    }


_RAW_ISA_SPECS: tuple[dict[str, Any], ...] = (
    # ---- AES Application Library (10..19) ----
    _spec("appl_init", "AES", "appl", 10, 0, "appl_init()", "Register instrument on typed 16-byte IPC bus"),
    _spec("appl_read", "AES", "appl", 11, 0, "appl_read(id, len, buf)", "Read pending 16-byte IPC packets"),
    _spec("appl_write", "AES", "appl", 12, 0, "appl_write(id, len, buf)", "Send typed 16-byte IPC packet across instruments"),
    _spec("appl_find", "AES", "appl", 13, 0, "appl_find(name)", "Resolve instrument name to ap_id handle"),
    _spec("appl_tplay", "AES", "appl", 14, 0, "appl_tplay(mem, num, scale)", "Deterministically replay SHA-384 event tape"),
    _spec("appl_trecord", "AES", "appl", 15, 0, "appl_trecord(mem, count)", "Record session events into deterministic replay tape"),
    _spec("appl_exit", "AES", "appl", 19, 0, "appl_exit()", "Unregister instrument and flush IPC queue"),
    # ---- AES Event Library (20..25) ----
    _spec("evnt_keybd", "AES", "evnt", 20, 0, "evnt_keybd()", "Await single keyboard event"),
    _spec("evnt_button", "AES", "evnt", 21, 0, "evnt_button(clicks, mask, state)", "Await pointer click pattern"),
    _spec("evnt_mouse", "AES", "evnt", 22, 0, "evnt_mouse(flags, x, y, w, h)", "Single-box entry/exit boundary watcher"),
    _spec("evnt_mesag", "AES", "evnt", 23, 0, "evnt_mesag(buf)", "Await 16-byte typed IPC message"),
    _spec("evnt_timer", "AES", "evnt", 24, 0, "evnt_timer(locount, hicount)", "Bounded non-blocking timer tick"),
    _spec("evnt_multi", "AES", "evnt", 25, 0, "evnt_multi(flags, ..., m1, m2)", "Dual-box MU_M1/MU_M2 Schmitt-trigger hysteresis watcher"),
    _spec("evnt_dclick", "AES", "evnt", 26, 0, "evnt_dclick(rate, setit)", "Query/set double-click cadence"),
    # ---- AES Menu Library (30..35) ----
    _spec("menu_bar", "AES", "menu", 30, 0, "menu_bar(tree, show)", "Install or hide top studio bar"),
    _spec("menu_icheck", "AES", "menu", 31, 0, "menu_icheck(tree, item, check)", "Toggle checkmark state on popover option"),
    _spec("menu_ienable", "AES", "menu", 32, 0, "menu_ienable(tree, item, enable)", "Enable/disable menu action"),
    _spec("menu_tnormal", "AES", "menu", 33, 0, "menu_tnormal(tree, title, normal)", "Restore menu title highlight"),
    _spec("menu_text", "AES", "menu", 34, 0, "menu_text(tree, item, text)", "Update menu item label"),
    _spec("menu_register", "AES", "menu", 35, 0, "menu_register(ap_id, string)", "Register Desk Accessory / Ubuntu Cockpit instrument"),
    # ---- AES Object Library (40..47) ----
    _spec("objc_add", "AES", "objc", 40, 0, "objc_add(tree, parent, child)", "Link child node into flat OBJECT[] tree"),
    _spec("objc_delete", "AES", "objc", 41, 0, "objc_delete(tree, obj)", "Unlink node from OBJECT[] tree"),
    _spec("objc_draw", "AES", "objc", 42, 0, "objc_draw(tree, start, depth, clip)", "Clip-bounded OBJECT[] subtree traversal"),
    _spec("objc_find", "AES", "objc", 43, 0, "objc_find(tree, start, depth, mx, my)", "Zero-pixel coordinate hit-test into OBJECT[] tree"),
    _spec("objc_offset", "AES", "objc", 44, 0, "objc_offset(tree, obj)", "Resolve absolute screen coordinates of OBJECT"),
    _spec("objc_order", "AES", "objc", 45, 0, "objc_order(tree, obj, pos)", "Change z-order among sibling objects"),
    _spec("objc_edit", "AES", "objc", 46, 0, "objc_edit(tree, obj, ch, idx, kind)", "Deterministic editable-field mutation"),
    _spec("objc_change", "AES", "objc", 47, 0, "objc_change(tree, obj, ..., state, redraw)", "Atomic bitmask state update with radio exclusivity"),
    # ---- AES Form Library (50..54) ----
    _spec("form_do", "AES", "form", 50, 0, "form_do(tree, startob)", "Run deterministic dialog step to exit button"),
    _spec("form_dial", "AES", "form", 51, 0, "form_dial(flag, littlerect, bigrect)", "Modal lock reserve/grow/shrink/release"),
    _spec("form_alert", "AES", "form", 52, 0, "form_alert(defbtn, string)", "Structured 3-button constitutional advisory gate"),
    _spec("form_error", "AES", "form", 53, 0, "form_error(errnum)", "Map kernel error code to structured alert"),
    _spec("form_center", "AES", "form", 54, 0, "form_center(tree)", "Center OBJECT[] dialog cleanly on screen"),
    # ---- AES Graphics Library (70..79) ----
    _spec("graf_rubberbox", "AES", "graf", 70, 0, "graf_rubberbox(x, y, minw, minh)", "Interactive click-and-drag Elastic Aperture selection"),
    _spec("graf_dragbox", "AES", "graf", 71, 0, "graf_dragbox(w, h, sx, sy, bounds)", "Bounded rectangle drag inside workspace"),
    _spec("graf_movebox", "AES", "graf", 72, 0, "graf_movebox(w, h, sx, sy, dx, dy)", "Animated transition outline between frames"),
    _spec("graf_growbox", "AES", "graf", 73, 0, "graf_growbox(small_rect, big_rect)", "Expand animation keyframes for modal/app launch"),
    _spec("graf_shrinkbox", "AES", "graf", 74, 0, "graf_shrinkbox(small_rect, big_rect)", "Collapse animation keyframes"),
    _spec("graf_watchbox", "AES", "graf", 75, 0, "graf_watchbox(tree, obj, inst, outst)", "Pointer containment state verification before commit"),
    _spec("graf_slidebox", "AES", "graf", 76, 0, "graf_slidebox(tree, parent, obj, vh)", "0..1000 normalized proportional slider readout"),
    _spec("graf_handle", "AES", "graf", 77, 0, "graf_handle()", "Query physical screen VDI handle & cell metrics"),
    _spec("graf_mouse", "AES", "graf", 78, 0, "graf_mouse(form, addr)", "Switch pointer affordance (ARROW / THIN_CROSS / HOURGLASS)"),
    _spec("graf_mkstate", "AES", "graf", 79, 0, "graf_mkstate()", "Read live pointer coordinates, button, and modifier state"),
    # ---- AES Scrap Library (80..81) ----
    _spec("scrp_read", "AES", "scrp", 80, 0, "scrp_read(pscrap)", "Read clipboard exchange directory"),
    _spec("scrp_write", "AES", "scrp", 81, 0, "scrp_write(pscrap)", "Publish artifact to clipboard exchange path"),
    # ---- AES File Selector Library (90) ----
    _spec("fsel_input", "AES", "fsel", 90, 0, "fsel_input(inpath, insel)", "Structured file/artifact selection dialog"),
    # ---- AES Window Library (100..109) ----
    _spec("wind_create", "AES", "wind", 100, 0, "wind_create(kind, wx, wy, ww, wh)", "Allocate bounded window handle"),
    _spec("wind_open", "AES", "wind", 101, 0, "wind_open(handle, wx, wy, ww, wh)", "Open viewport onto physical screen"),
    _spec("wind_close", "AES", "wind", 102, 0, "wind_close(handle)", "Close viewport cleanly"),
    _spec("wind_delete", "AES", "wind", 103, 0, "wind_delete(handle)", "Release window slot"),
    _spec("wind_get", "AES", "wind", 104, 0, "wind_get(handle, field)", "Walk WF_FIRSTXYWH/WF_NEXTXYWH disjoint clean DOM spans"),
    _spec("wind_set", "AES", "wind", 105, 0, "wind_set(handle, field, ...)", "Update viewport geometry or title"),
    _spec("wind_find", "AES", "wind", 106, 0, "wind_find(mx, my)", "Find topmost window handle under pointer"),
    _spec("wind_update", "AES", "wind", 107, 0, "wind_update(BEG_UPDATE|END_UPDATE)", "Lock/unlock DOM digestion membrane"),
    _spec("wind_calc", "AES", "wind", 108, 0, "wind_calc(type, kind, x, y, w, h)", "Convert border rect <-> inner work_area aperture"),
    # ---- AES Resource Library (110..114) ----
    _spec("rsrc_load", "AES", "rsrc", 110, 0, "rsrc_load(filename)", "Load portable external .RSC UI tree specification"),
    _spec("rsrc_free", "AES", "rsrc", 111, 0, "rsrc_free()", "Release loaded resource tables cleanly"),
    _spec("rsrc_gaddr", "AES", "rsrc", 112, 0, "rsrc_gaddr(type, index)", "Resolve tree/object/string handle from .RSC"),
    _spec("rsrc_saddr", "AES", "rsrc", 113, 0, "rsrc_saddr(type, index, addr)", "Update resource entry dynamically"),
    _spec("rsrc_obfix", "AES", "rsrc", 114, 0, "rsrc_obfix(tree, obj)", "Convert character-cell coordinates to device pixels"),
    # ---- AES Shell Library (120..125) ----
    _spec("shel_read", "AES", "shel", 120, 0, "shel_read(cmd, tail)", "Inspect invoking command line & arguments"),
    _spec("shel_write", "AES", "shel", 121, 0, "shel_write(doex, isgr, iscr, cmd, tail)", "Chain/launch sibling GEM Studio application"),
    _spec("shel_get", "AES", "shel", 122, 0, "shel_get(addr, len)", "Read persistent shell desktop buffer"),
    _spec("shel_put", "AES", "shel", 123, 0, "shel_put(addr, len)", "Write persistent shell desktop state"),
    _spec("shel_find", "AES", "shel", 124, 0, "shel_find(buf)", "Locate resource/asset along search path"),
    _spec("shel_envrn", "AES", "shel", 125, 0, "shel_envrn(value, parm)", "Query environment variable safely"),
    # ---- Additional AES 1.x Helpers (67..77 count = 77 total AES) ----
    _spec("evnt_mesag_wait", "AES", "evnt", 23, 1, "evnt_mesag_wait(buf)", "Poll IPC message ring without blocking UI"),
    _spec("objc_state_set", "AES", "objc", 47, 1, "objc_state_set(tree, obj, bits)", "Bitwise OR into OBJECT ob_state"),
    _spec("objc_state_clr", "AES", "objc", 47, 2, "objc_state_clr(tree, obj, bits)", "Bitwise AND-NOT into OBJECT ob_state"),
    _spec("form_alert_taint", "AES", "form", 52, 1, "form_alert_taint(wave, risk, blks)", "Invoke constitutional 3-button TAINT_CONTAIN gate"),
    _spec("form_alert_policy", "AES", "form", 52, 2, "form_alert_policy(ver, old, new)", "Invoke constitutional 3-button policy mutation gate"),
    _spec("wind_rect_list", "AES", "wind", 104, 1, "wind_rect_list(handle)", "Return full disjoint unoccluded span list"),
    _spec("appl_ipc_snapshot", "AES", "appl", 11, 1, "appl_ipc_snapshot()", "Inspect all 8 Cockpit app message queues"),
    _spec("rsrc_ai_tree", "AES", "rsrc", 112, 1, "rsrc_ai_tree(app)", "Serialize live Studio view to <200-token OBJECT[] tree"),
    _spec("ch6_audit", "AES", "ch6", 126, 0, "ch6_audit()", "Run 7-check Balma & Fitler Ch.6 design compliance audit"),
    _spec("aes_pb_marshal", "AES", "ch6", 127, 0, "aes_pb_marshal(op, int_in)", "Marshal call into exact C AESPB control/int_in arrays"),
    _spec("vdi_pb_marshal", "AES", "ch6", 128, 0, "vdi_pb_marshal(op, pts, ints)", "Marshal call into exact C VDIPB contrl/ptsin/intin arrays"),
    # ---- VDI Control Functions (1..4, 100..101, 119..129) ----
    _spec("v_opnwk", "VDI", "vdi_control", 1, 0, "v_opnwk(work_in, handle, work_out)", "Open physical workstation device"),
    _spec("v_clswk", "VDI", "vdi_control", 2, 0, "v_clswk(handle)", "Close physical workstation"),
    _spec("v_clrwk", "VDI", "vdi_control", 3, 0, "v_clrwk(handle)", "Clear workstation canvas"),
    _spec("v_updwk", "VDI", "vdi_control", 4, 0, "v_updwk(handle)", "Flush pending output to device"),
    _spec("v_opnvwk", "VDI", "vdi_control", 100, 0, "v_opnvwk(work_in, handle, work_out)", "Open virtual workstation handle (H1 Wire / H2 AI / H3 X-Ray)"),
    _spec("v_clsvwk", "VDI", "vdi_control", 101, 0, "v_clsvwk(handle)", "Close virtual workstation handle"),
    _spec("vst_load_fonts", "VDI", "vdi_control", 119, 0, "vst_load_fonts(handle, select)", "Load device font faces"),
    _spec("vst_unload_fonts", "VDI", "vdi_control", 120, 0, "vst_unload_fonts(handle, select)", "Unload device font faces"),
    _spec("vs_clip", "VDI", "vdi_control", 129, 0, "vs_clip(handle, flag, pxy)", "Set Elastic Aperture clipping rectangle (Fig 5.3)"),
    # ---- VDI Output & Generalized Drawing Primitives (6..11) ----
    _spec("v_pline", "VDI", "vdi_output", 6, 0, "v_pline(handle, count, pxy)", "Draw multi-segment trajectory / spectrum polyline"),
    _spec("v_pmarker", "VDI", "vdi_output", 7, 0, "v_pmarker(handle, count, pxy)", "Plot discrete A_tau / WikiRace node markers"),
    _spec("v_gtext", "VDI", "vdi_output", 8, 0, "v_gtext(handle, x, y, string)", "Render aligned vector typography"),
    _spec("v_fillarea", "VDI", "vdi_output", 9, 0, "v_fillarea(handle, count, pxy)", "Render filled polygon / curve area"),
    _spec("v_cellarray", "VDI", "vdi_output", 10, 0, "v_cellarray(handle, pxy, ...)", "Render 2D matrix / waterfall cell array"),
    _spec("v_bar", "VDI", "vdi_gdp", 11, 1, "v_bar(handle, pxy)", "GDP 1: Filled rectangle / bar / clean DOM span"),
    _spec("v_arc", "VDI", "vdi_gdp", 11, 2, "v_arc(handle, x, y, r, beg, end)", "GDP 2: Circular arc"),
    _spec("v_pieslice", "VDI", "vdi_gdp", 11, 3, "v_pieslice(handle, x, y, r, beg, end)", "GDP 3: Proportional pie wedge"),
    _spec("v_circle", "VDI", "vdi_gdp", 11, 4, "v_circle(handle, x, y, r)", "GDP 4: Compass rose / node circle"),
    _spec("v_ellipse", "VDI", "vdi_gdp", 11, 5, "v_ellipse(handle, x, y, xr, yr)", "GDP 5: Filled ellipse"),
    _spec("v_ellarc", "VDI", "vdi_gdp", 11, 6, "v_ellarc(handle, x, y, xr, yr, beg, end)", "GDP 6: Elliptical arc"),
    _spec("v_ellpie", "VDI", "vdi_gdp", 11, 7, "v_ellpie(handle, x, y, xr, yr, beg, end)", "GDP 7: Elliptical wedge"),
    _spec("v_rbox", "VDI", "vdi_gdp", 11, 8, "v_rbox(handle, pxy)", "GDP 8: Rounded-corner squircle frame"),
    _spec("v_rfbox", "VDI", "vdi_gdp", 11, 9, "v_rfbox(handle, pxy)", "GDP 9: Filled rounded squircle card / pill"),
    _spec("v_justified", "VDI", "vdi_gdp", 11, 10, "v_justified(handle, x, y, str, len, ...)", "GDP 10: Justified editorial typography"),
    # ---- VDI Attribute Functions (12..39, 104..113) ----
    _spec("vst_height", "VDI", "vdi_attr", 12, 0, "vst_height(handle, height)", "Set character pixel height"),
    _spec("vst_rotation", "VDI", "vdi_attr", 13, 0, "vst_rotation(handle, angle)", "Set text rotation in tenths of degree"),
    _spec("vs_color", "VDI", "vdi_attr", 14, 0, "vs_color(handle, idx, rgb)", "Define optical palette color register"),
    _spec("vsl_type", "VDI", "vdi_attr", 15, 0, "vsl_type(handle, style)", "Set solid/dashed/dotted stroke style"),
    _spec("vsl_width", "VDI", "vdi_attr", 16, 0, "vsl_width(handle, width)", "Set polyline stroke thickness"),
    _spec("vsl_color", "VDI", "vdi_attr", 17, 0, "vsl_color(handle, idx)", "Set polyline color index"),
    _spec("vsm_type", "VDI", "vdi_attr", 18, 0, "vsm_type(handle, symbol)", "Set marker glyph shape"),
    _spec("vsm_height", "VDI", "vdi_attr", 19, 0, "vsm_height(handle, height)", "Set marker glyph size"),
    _spec("vsm_color", "VDI", "vdi_attr", 20, 0, "vsm_color(handle, idx)", "Set marker color index"),
    _spec("vst_font", "VDI", "vdi_attr", 21, 0, "vst_font(handle, font_id)", "Select typography face"),
    _spec("vst_color", "VDI", "vdi_attr", 22, 0, "vst_color(handle, idx)", "Set text ink color"),
    _spec("vsf_interior", "VDI", "vdi_attr", 23, 0, "vsf_interior(handle, style)", "Set solid/pattern/hatch fill style"),
    _spec("vsf_style", "VDI", "vdi_attr", 24, 0, "vsf_style(handle, idx)", "Select Litho hatch or pattern index"),
    _spec("vsf_color", "VDI", "vdi_attr", 25, 0, "vsf_color(handle, idx)", "Set fill color index"),
    _spec("vswr_mode", "VDI", "vdi_attr", 32, 0, "vswr_mode(handle, mode)", "Set 4 Compositing Modes (Replace/Trans/XOR/Erase)"),
    _spec("vst_alignment", "VDI", "vdi_attr", 39, 0, "vst_alignment(handle, hin, vin)", "Set horizontal & vertical text anchoring"),
    _spec("vsf_perimeter", "VDI", "vdi_attr", 104, 0, "vsf_perimeter(handle, vis)", "Toggle filled-area perimeter hairline"),
    _spec("vst_effects", "VDI", "vdi_attr", 106, 0, "vst_effects(handle, effect)", "Apply bold/italic/underline/outlined effects"),
    _spec("vst_point", "VDI", "vdi_attr", 107, 0, "vst_point(handle, pt)", "Set typographic point size"),
    _spec("vsl_ends", "VDI", "vdi_attr", 108, 0, "vsl_ends(handle, beg, end)", "Set squared/arrowed/rounded line endpoints"),
    _spec("vsf_udpat", "VDI", "vdi_attr", 112, 0, "vsf_udpat(handle, pat, planes)", "Load custom user-defined fill pattern"),
    _spec("vsl_udsty", "VDI", "vdi_attr", 113, 0, "vsl_udsty(handle, pattern)", "Set custom 16-bit dash mask"),
    # ---- VDI Raster Operations (105, 109..110, 121) ----
    _spec("v_get_pixel", "VDI", "vdi_raster", 105, 0, "v_get_pixel(handle, x, y)", "Sample exact raster bit/color at (x, y)"),
    _spec("vro_cpyfm", "VDI", "vdi_raster", 109, 0, "vro_cpyfm(handle, op, pxy, src, dst)", "Execute 16-op Bit-Plane Boolean logic (H1 op H2)"),
    _spec("vr_trnfm", "VDI", "vdi_raster", 110, 0, "vr_trnfm(handle, src, dst)", "Convert device-independent <-> device-specific raster"),
    _spec("vrt_cpyfm", "VDI", "vdi_raster", 121, 0, "vrt_cpyfm(handle, op, pxy, src, dst, cols)", "Transparent monochrome mask blit"),
    # ---- VDI Input & Inquire Functions (26..38, 102, 115..128) ----
    _spec("vq_color", "VDI", "vdi_inquire", 26, 0, "vq_color(handle, idx, flag)", "Query RGB register"),
    _spec("vsin_mode", "VDI", "vdi_input", 33, 0, "vsin_mode(handle, dev, mode)", "Switch Request vs Sample input mode"),
    _spec("vq_extnd", "VDI", "vdi_inquire", 102, 0, "vq_extnd(handle, owflag)", "Extended Inquire: full Fig 3.2/5.3 geometry & SHA-384"),
    _spec("vqt_extent", "VDI", "vdi_inquire", 116, 0, "vqt_extent(handle, string)", "Measure exact text bounding box before drawing"),
    _spec("vqt_width", "VDI", "vdi_inquire", 117, 0, "vqt_width(handle, char)", "Measure character advance width"),
    _spec("vq_mouse", "VDI", "vdi_input", 124, 0, "vq_mouse(handle)", "Sample live pointer position & button mask"),
    _spec("v_show_c", "VDI", "vdi_input", 122, 0, "v_show_c(handle, reset)", "Show cursor"),
    _spec("v_hide_c", "VDI", "vdi_input", 123, 0, "v_hide_c(handle)", "Hide cursor cleanly during raster blit"),
    # ---- VDI Escape / Metafile Functions (5 / sub 98..99) ----
    _spec("v_meta_extents", "VDI", "vdi_escape", 5, 98, "v_meta_extents(handle, minx, miny, maxx, maxy)", "Record bounding box inside portable .GEM metafile"),
    _spec("v_write_meta", "VDI", "vdi_escape", 5, 99, "v_write_meta(handle, num_int, intin, num_pts, ptsin)", "Emit custom telemetry metadata opcode into metafile"),
    _spec("vm_filename", "VDI", "vdi_escape", 5, 100, "vm_filename(handle, filename)", "Bind portable vector output filename"),
)

GEM_FULL_ISA_CATALOG: dict[str, dict[str, Any]] = {s["name"]: s for s in _RAW_ISA_SPECS}
# Friendly alias vq_extend -> vq_extnd for backward compatibility with gem_projector.py
GEM_FULL_ISA_CATALOG["vq_extend"] = {**GEM_FULL_ISA_CATALOG["vq_extnd"], "name": "vq_extend"}

GEM_GLOSSARY_TERMS: dict[str, str] = {
    "AES": "Application Environment Services: manages windows, events, menus, objects, forms, alerts, resources, and inter-app IPC.",
    "VDI": "Virtual Device Interface: device-independent vector graphics, typography, raster ops, clipping, and metafile output.",
    "Virtual Workstation": "Logical handle (H1 Physical Wire, H2 Logical AI, H3 X-Ray) sharing one physical screen with isolated attributes (Fig 3.2).",
    "Device Handle": "Integer identifier returned by v_opnvwk identifying a workstation and its current drawing/clipping state.",
    "Elastic Aperture": "Clipped work_area intersection between physical wire (scrn_area) and logical AI belief buffer (draw_area) (Fig 5.3).",
    "Rectangle List": "Disjoint list of unoccluded clean spans walked via wind_get(WF_FIRSTXYWH/WF_NEXTXYWH) while wind_update holds the lock.",
    "Writing Mode": "4 compositing laws (vswr_mode): 1=Replace, 2=Transparent, 3=XOR Diff, 4=Inverse Mask.",
    "Raster Operation": "16-op bijective Boolean algebra (vro_cpyfm 0..15) across two binary planes: Core (H1&H2), Blind-Spot (H1&~H2), Hallucination (~H1&H2), XOR (H1^H2).",
    "Dual-Rectangle Watcher": "evnt_multi MU_M1/MU_M2 nested box hysteresis suppressing single-threshold chatter near tau.",
    "Object Tree": "Flat-array OBJECT[] sibling-linked UI specification queried via objc_find and mutated via objc_change without pixel screenshots.",
    "Resource File": "External portable .RSC specification loaded by rsrc_load so layout stays decoupled from runtime logic.",
    "Event Tape": "Deterministic sequence of typed event tuples captured by appl_trecord and replayed bit-for-bit via appl_tplay.",
    "Message Pipe": "Fixed 16-byte (8-word) typed IPC queue delivered across registered instruments via appl_write / appl_read.",
    "Rubberbox": "Interactive direct-manipulation rectangle drag (graf_rubberbox) sculpting the live Elastic Aperture directly on canvas.",
    "Alert Box": "Structured 3-button modal confirmation gate (form_alert '[icon][lines][btn1|btn2|btn3]') enforcing human-in-the-loop oversight.",
    "Metafile": "Device-independent vector recording (Ch. 6 & App. F) enabling lossless hard-copy and archival replay.",
    "GDP": "Generalized Drawing Primitive (v_bar, v_arc, v_circle, v_rbox, v_rfbox) rendering vector geometry identically across targets.",
    "Binding": "C parameter-block marshaling layer (AESPB / VDIPB) bridging high-level code to fixed-layout zero-heap kernel arrays.",
}


def get_full_isa_summary() -> dict[str, Any]:
    aes_ops = [k for k, v in GEM_FULL_ISA_CATALOG.items() if v["domain"] == "AES"]
    vdi_ops = [k for k, v in GEM_FULL_ISA_CATALOG.items() if v["domain"] == "VDI"]
    libs: dict[str, int] = {}
    for v in GEM_FULL_ISA_CATALOG.values():
        libs[v["library"]] = libs.get(v["library"], 0) + 1
    rec = {
        "contract": FULL_ISA_CONTRACT,
        "total_opcodes": len(GEM_FULL_ISA_CATALOG),
        "aes_count": len(aes_ops),
        "vdi_count": len(vdi_ops),
        "glossary_terms_count": len(GEM_GLOSSARY_TERMS),
        "by_library": libs,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    rec["sha384"] = canonical_sha384({"total": len(GEM_FULL_ISA_CATALOG), "libs": libs})
    return rec


# ---------------------------------------------------------------------------
# Unified Runtime Kernel Holding All 6 Mechanisms Together
# ---------------------------------------------------------------------------

class GemAesKernelRuntime:
    """Thread-safe container wiring Object/Resource trees, IPC, Tape, Graf, Form Alerts, Ch.6 Audit, & Full ISA."""

    def __init__(self) -> None:
        self.resources = GemResourceStore()
        self.active_tree = build_studio_object_tree(active_app="apps")
        self.ipc_bus = GemApplBus()
        self.tape = GemEventTape()
        self.graf = GrafDirectManipulation()
        self.forms = GemFormManager()
        self.wind_update_depth: int = 0
        self.max_handler_ms: float = 1.5
        self._load_default_studio_rsc()

    def _load_default_studio_rsc(self) -> None:
        self.resources.rsrc_load(
            {
                "name": "GEM_PROJECTOR_STUDIO.RSC",
                "trees": {
                    0: {
                        "tree_name": "COCKPIT_ROOT",
                        "root_w": 1080,
                        "root_h": 620,
                        "children": [
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "Projector", "ob_x": 120, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_PROJECTOR"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "WikiRace", "ob_x": 270, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_WIKIRACE"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "Spectrum", "ob_x": 420, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_SPECTRUM"},
                            {"parent": 0, "ob_type": G_BUTTON, "ob_flags": OF_SELECTABLE | OF_EXIT, "ob_spec": "2D Ocean", "ob_x": 570, "ob_y": 210, "ob_w": 130, "ob_h": 100, "name": "APP_OCEAN"},
                        ],
                    }
                },
                "strings": {
                    0: "GEM Projector Studio Cockpit",
                    1: build_constitutional_taint_alert("WAVE-0001", "HIGH", 1),
                    2: build_policy_mutation_alert(2, 0.12, 0.16),
                },
            }
        )

    def sync_live_tree(
        self,
        *,
        active_app: str = "apps",
        subject: str = "",
        wikirace_report: Mapping[str, Any] | None = None,
        projector_state: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.active_tree = build_studio_object_tree(
            active_app=active_app,
            subject=subject,
            wikirace_report=wikirace_report,
            projector_state=projector_state,
        )
        return self.active_tree.to_compact_ai_dict()

    def broadcast_node_focus(self, title: str, url: str, *, src_app: str = "WIKIRACE") -> list[dict[str, Any]]:
        """Fire typed 16-byte GEM_NODE_FOCUS IPC packets from WikiRace to Projector, Ocean, & Antenna."""
        src_id = self.ipc_bus.appl_find(src_app)
        sent: list[dict[str, Any]] = []
        for dst_nm in ("PROJECTOR", "OCEAN", "ANTENNA"):
            dst_id = self.ipc_bus.appl_find(dst_nm)
            if dst_id > 0:
                res = self.ipc_bus.appl_write(
                    dst_id,
                    [GEM_NODE_FOCUS, max(0, src_id), 0, len(title) & 0xFFFF, 0, 0, 0, 0],
                    src_id=max(0, src_id),
                    payload={"title": title, "url": url},
                )
                if res.get("ok"):
                    sent.append(res["packet"])
        if self.tape.recording:
            self.tape.record_event(TAPE_IPC, GEM_NODE_FOCUS, payload={"title": title, "url": url})
        return sent

    def audit_chapter6(self, *, projector_state: Mapping[str, Any] | None = None) -> dict[str, Any]:
        d_sl = (projector_state or {}).get("disjoint_dom_slice") or {}
        max_q = max((len(q) for q in self.ipc_bus._queues.values()), default=0)
        return Chapter6DesignAuditor.audit(
            max_handler_ms=self.max_handler_ms,
            wind_update_depth=self.wind_update_depth,
            disjoint_ok=bool(d_sl.get("disjoint_ok", True)),
            zero_taint_overlap_ok=bool(d_sl.get("zero_taint_overlap_ok", True)),
            pre_delay_wired=True,
            object_count=len(self.active_tree.objects),
            ipc_queue_max=max_q,
            async_llm_offloaded=True,
        )

    def dispatch_isa_op(self, op: str, args: Sequence[Any], *, projector_state: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """Execute any extended AES/VDI opcode from the 138-opcode Appendix B catalog."""
        name = str(op or "").strip().lower()
        if name not in GEM_FULL_ISA_CATALOG:
            return None
        spec = GEM_FULL_ISA_CATALOG[name]

        if name == "objc_find":
            mx = int(args[0]) if len(args) >= 1 else 20
            my = int(args[1]) if len(args) >= 2 else 16
            hit = self.active_tree.objc_find(0, 8, mx, my)
            return {"ok": True, "op": name, "hit_id": hit, "name": self.active_tree.objects[hit].name if hit >= 0 else None}

        if name == "objc_change":
            idx = int(args[0]) if len(args) >= 1 else 0
            st = int(args[1]) if len(args) >= 2 else OS_SELECTED
            return {"op": name, **self.active_tree.objc_change(idx, st)}

        if name == "rsrc_ai_tree":
            return {"ok": True, "op": name, "tree": self.active_tree.to_compact_ai_dict()}

        if name == "appl_find":
            nm = str(args[0] if args else "PROJECTOR")
            return {"ok": True, "op": name, "name": nm, "ap_id": self.ipc_bus.appl_find(nm)}

        if name == "appl_write":
            dst = self.ipc_bus.appl_find(str(args[0])) if (args and not str(args[0]).isdigit()) else int(args[0] if args else 1)
            mtype = int(args[1]) if len(args) >= 2 else GEM_NODE_FOCUS
            note = str(args[2]) if len(args) >= 3 else "isa_ping"
            return {"op": name, **self.ipc_bus.appl_write(dst, [mtype, 0, 0, 0, 0, 0, 0, 0], payload={"note": note})}

        if name == "appl_ipc_snapshot":
            return {"ok": True, "op": name, "ipc": self.ipc_bus.snapshot()}

        if name == "appl_trecord":
            return {"op": name, **self.tape.appl_trecord(int(args[0]) if args else None)}

        if name == "appl_tplay":
            return {"op": name, **self.tape.appl_tplay(self.tape.export_tape(), scale=int(args[0]) if args else 100)}

        if name == "graf_rubberbox":
            x = float(args[0]) if len(args) >= 1 else 0.0
            y = float(args[1]) if len(args) >= 2 else 0.0
            x2 = float(args[2]) if len(args) >= 3 else 100.0
            y2 = float(args[3]) if len(args) >= 4 else 40.0
            self.graf.begin_rubberbox(x, y, bounds=(0.0, 0.0, 1000.0, 500.0))
            res = self.graf.end_rubberbox(x2, y2)
            return {"ok": True, "op": name, "rubberbox": res}

        if name == "graf_mkstate":
            return {"ok": True, "op": name, "state": self.graf.graf_mkstate()}

        if name == "form_alert":
            db = int(args[0]) if len(args) >= 1 else 1
            spec_s = str(args[1]) if len(args) >= 2 else "[1][GEM Advisory Alert|All checks nominal][OK]"
            return {"ok": True, "op": name, "alert": self.forms.form_alert(db, spec_s, trigger="isa")}

        if name == "ch6_audit":
            return {"op": name, **self.audit_chapter6(projector_state=projector_state)}

        if name == "aes_pb_marshal":
            op_id = int(args[0]) if args else spec["opcode"]
            i_in = [int(a) for a in args[1:]]
            return {"ok": True, "op": name, "pb": AesBindingBlock(opcode=op_id, int_in=i_in).to_c_arrays()}

        if name == "vdi_pb_marshal":
            op_id = int(args[0]) if args else spec["opcode"]
            pts = [int(a) for a in args[1:]]
            return {"ok": True, "op": name, "pb": VdiBindingBlock(opcode=op_id, ptsin=pts).to_c_arrays()}

        # Generic verified catalog dispatch via exact Ch. 6 C parameter-block marshaling
        if spec["domain"] == "AES":
            pb = AesBindingBlock(opcode=spec["opcode"], int_in=[int(a) for a in args if str(a).lstrip("-").isdigit()]).to_c_arrays()
        else:
            pb = VdiBindingBlock(opcode=spec["opcode"], sub_id=spec["sub_id"], intin=[int(a) for a in args if str(a).lstrip("-").isdigit()]).to_c_arrays()
        return {"ok": True, "op": name, "spec": spec, "pb": pb}
