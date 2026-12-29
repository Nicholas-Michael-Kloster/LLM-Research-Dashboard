"""GTK3 Drag-and-Drop Merge Workspace for GEM Live bottom split pane.

Provides:
- MergeDropWorkspace: Right-hand 50/50 split pane displaying a centered muted-gray
  "Drag & drop" target when empty, removable trace pills when populated, and instant
  0-token Ground-Truth Relational Synthesis (with anti-gibberish Selective Abstention
  on disjoint rows) once 2+ rows are dropped.
"""
from __future__ import annotations

import json
import threading
from typing import Any, Callable, Mapping, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .merge_analyzer import (  # noqa: E402
    decode_merge_drag_payload,
    encode_merge_drag_payload,
    synthesize_merged_events,
)

MERGE_CSS = """
.gem-merge-workspace {
    background: alpha(@theme_fg_color, 0.015);
    border-left: 1px solid alpha(@theme_fg_color, 0.08);
}
.gem-merge-drop-hover {
    background: alpha(#ec4899, 0.07);
    border: 1px dashed alpha(#ec4899, 0.55);
    border-radius: 6px;
}
.gem-merge-placeholder {
    font-size: 14px;
    font-weight: 500;
    opacity: 0.44;
    letter-spacing: 0.3px;
}
.gem-merge-subhint {
    font-size: 11px;
    opacity: 0.48;
}
.gem-merge-chip {
    background: alpha(@theme_fg_color, 0.05);
    border: 1px solid alpha(@theme_fg_color, 0.14);
    border-radius: 5px;
    padding: 1px 4px;
}
.gem-merge-chip-btn {
    padding: 1px 4px;
    min-height: 20px;
    min-width: 18px;
    font-size: 11px;
}
"""


class MergeDropWorkspace(Gtk.Box):
    """Drag-and-drop multi-trace synthesis bucket with 100% SHA-384 ground truth."""

    def __init__(
        self,
        *,
        event_resolver: Callable[[int], Mapping[str, Any] | None],
        on_focus_seq: Callable[[int], None] | None = None,
        on_count_changed: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._resolve_event = event_resolver
        self._on_focus_seq = on_focus_seq
        self._on_count_changed = on_count_changed
        self._staged_seqs: list[int] = []
        self._last_synthesis: dict[str, Any] = synthesize_merged_events([])
        self._verifier_note: str | None = None
        self._verifier_bundle_hash: str = ""

        self.get_style_context().add_class("gem-merge-workspace")
        self.set_hexpand(True)
        self.set_vexpand(True)

        # Register Wayland & X11 text drag-and-drop target across the entire Merge pane
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.drag_dest_add_text_targets()
        self.connect("drag-data-received", self._on_drag_data_received)
        self.connect("drag-motion", self._on_drag_motion)
        self.connect("drag-leave", self._on_drag_leave)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.pack_start(self._stack, True, True, 0)

        # Page 1: Empty centered light-gray "Drag & drop" canvas
        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        empty_box.set_valign(Gtk.Align.CENTER)
        empty_box.set_halign(Gtk.Align.CENTER)
        empty_box.set_vexpand(True)
        empty_box.set_hexpand(True)
        self.placeholder_lbl = Gtk.Label(label="Drag & drop", xalign=0.5)
        self.placeholder_lbl.get_style_context().add_class("gem-merge-placeholder")
        empty_box.pack_start(self.placeholder_lbl, False, False, 0)
        self._stack.add_named(empty_box, "empty")

        # Page 2: Populated synthesis view (chip strip + grounded relational card + row matrix)
        self._content_scroll = Gtk.ScrolledWindow()
        self._content_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._content_scroll.set_min_content_width(0)
        self._content_scroll.set_min_content_height(90)
        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._body.set_border_width(6)
        self._content_scroll.add(self._body)
        self._stack.add_named(self._content_scroll, "active")

        self._stack.set_visible_child_name("empty")

    @property
    def staged_seqs(self) -> list[int]:
        return list(self._staged_seqs)

    @property
    def last_synthesis(self) -> dict[str, Any]:
        return self._last_synthesis

    def clear(self) -> None:
        if not self._staged_seqs and self._stack.get_visible_child_name() == "empty":
            return
        self._staged_seqs.clear()
        self._verifier_note = None
        self._verifier_bundle_hash = ""
        self.refresh()

    def remove_seq(self, seq: int) -> None:
        target = int(seq)
        if target in self._staged_seqs:
            self._staged_seqs = [s for s in self._staged_seqs if s != target]
            self._verifier_note = None
            self.refresh()

    def add_seqs(self, seqs: Sequence[int], *, max_batch: int = 24) -> int:
        added = 0
        for raw in seqs:
            if added >= max_batch:
                break
            try:
                val = int(raw)
            except (TypeError, ValueError):
                continue
            if val <= 0 or val in self._staged_seqs:
                continue
            if self._resolve_event(val) is None:
                continue
            self._staged_seqs.append(val)
            added += 1
        if added > 0:
            self._verifier_note = None
            self.refresh()
        return added

    def _on_drag_motion(self, _widget: Gtk.Widget, _ctx: Gdk.DragContext, _x: int, _y: int, _time: int) -> bool:
        self.get_style_context().add_class("gem-merge-drop-hover")
        return False

    def _on_drag_leave(self, _widget: Gtk.Widget, _ctx: Gdk.DragContext, _time: int) -> None:
        self.get_style_context().remove_class("gem-merge-drop-hover")

    def _on_drag_data_received(
        self,
        _widget: Gtk.Widget,
        context: Gdk.DragContext,
        _x: int,
        _y: int,
        data: Gtk.SelectionData,
        _info: int,
        time: int,
    ) -> None:
        self.get_style_context().remove_class("gem-merge-drop-hover")
        txt = data.get_text()
        if txt is None:
            raw_bytes = data.get_data()
            if raw_bytes:
                try:
                    txt = raw_bytes.decode("utf-8", errors="ignore")
                except Exception:
                    txt = ""
        seqs = decode_merge_drag_payload(txt)
        ok = self.add_seqs(seqs) > 0 or bool(seqs)
        Gtk.drag_finish(context, ok, False, time)

    def refresh(self) -> dict[str, Any]:
        events: list[Mapping[str, Any]] = []
        valid_seqs: list[int] = []
        for s in self._staged_seqs:
            ev = self._resolve_event(s)
            if ev is not None:
                events.append(ev)
                valid_seqs.append(s)
        self._staged_seqs = valid_seqs
        syn = synthesize_merged_events(events)
        self._last_synthesis = syn

        if callable(self._on_count_changed):
            self._on_count_changed(len(self._staged_seqs))

        if syn["count"] == 0:
            self._stack.set_visible_child_name("empty")
            return syn

        for ch in list(self._body.get_children()):
            self._body.remove(ch)

        # 1. Header bar: Staged trace chips + Verifier Note + Clear button
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        chips_flow = Gtk.FlowBox()
        chips_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        chips_flow.set_max_children_per_line(8)
        chips_flow.set_row_spacing(4)
        chips_flow.set_column_spacing(4)
        chips_flow.set_hexpand(True)

        for row in syn["rows"]:
            seq = int(row["seq"])
            m_short = (row["model"] or row["phase"] or "row").split("/")[-1][:16]
            chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            chip.get_style_context().add_class("gem-merge-chip")

            focus_btn = Gtk.Button(label=f"#{seq} {m_short} ({row['verdict']})")
            focus_btn.set_relief(Gtk.ReliefStyle.NONE)
            focus_btn.set_can_focus(False)
            focus_btn.get_style_context().add_class("gem-merge-chip-btn")
            focus_btn.set_tooltip_text(
                f"Focus #{seq} in Summary ({row['item_id'] or row['benchmark'] or '-'}, sha384:{row['sha384'][:12]}..)"
            )
            if self._on_focus_seq is not None:
                focus_btn.connect("clicked", lambda _b, s=seq: self._on_focus_seq(s))

            rm_btn = Gtk.Button(label="\u00d7")
            rm_btn.set_relief(Gtk.ReliefStyle.NONE)
            rm_btn.set_can_focus(False)
            rm_btn.get_style_context().add_class("gem-merge-chip-btn")
            rm_btn.set_tooltip_text(f"Remove #{seq} from Merge")
            rm_btn.connect("clicked", lambda _b, s=seq: self.remove_seq(s))

            chip.pack_start(focus_btn, False, False, 0)
            chip.pack_start(rm_btn, False, False, 0)
            chips_flow.add(chip)

        hdr.pack_start(chips_flow, True, True, 0)

        if syn.get("allow_llm_narration"):
            narr_btn = Gtk.Button(label="Analyze")
            narr_btn.set_relief(Gtk.ReliefStyle.NONE)
            narr_btn.set_can_focus(False)
            narr_btn.get_style_context().add_class("burp-chip-flat-toggle")
            narr_btn.set_tooltip_text("Run grounded Local Verifier Analysis locked strictly to these SHA-384 invariants")
            narr_btn.connect("clicked", lambda b: self._request_grounded_narration(b))
            hdr.pack_end(narr_btn, False, False, 0)

        clr_btn = Gtk.Button(label="Clear")
        clr_btn.set_relief(Gtk.ReliefStyle.NONE)
        clr_btn.set_can_focus(False)
        clr_btn.get_style_context().add_class("burp-chip-flat-toggle")
        clr_btn.set_tooltip_text("Clear all rows from Merge")
        clr_btn.connect("clicked", lambda *_: self.clear())
        hdr.pack_end(clr_btn, False, False, 0)
        self._body.pack_start(hdr, False, False, 0)

        if syn["count"] == 1:
            hint = Gtk.Label(label="Drag & drop another row here to synthesize", xalign=0.5)
            hint.get_style_context().add_class("gem-merge-subhint")
            hint.set_margin_top(18)
            hint.set_margin_bottom(18)
            self._body.pack_start(hint, True, True, 0)
            self._body.show_all()
            self._stack.set_visible_child_name("active")
            return syn

        # 2. Ground-Truth Relational Synthesis Card (k >= 2)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        card.get_style_context().add_class("burp-plain-card-pink")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pill = Gtk.Label(label=str(syn["verdict_tag"]), xalign=0.5)
        pill.set_valign(Gtk.Align.CENTER)
        pill.get_style_context().add_class("burp-verdict-pill")
        tone_cls = {
            "ok": "burp-verdict-ok",
            "warn": "burp-verdict-warn",
            "danger": "burp-verdict-danger",
        }.get(str(syn["verdict_tone"]), "burp-verdict-info")
        pill.get_style_context().add_class(tone_cls)

        hl = Gtk.Label(label=str(syn["headline"]), xalign=0, yalign=0.5)
        hl.get_style_context().add_class("burp-plain-headline")
        hl.set_selectable(True)
        hl.set_line_wrap(True)
        hl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        hl.set_hexpand(True)
        top_row.pack_start(pill, False, False, 0)
        top_row.pack_start(hl, True, True, 0)
        card.pack_start(top_row, False, False, 0)

        grid = Gtk.Grid(row_spacing=4, column_spacing=10)
        for r_i, (k_txt, v_txt) in enumerate((
            ("Shared Invariant", str(syn["shared_invariant"])),
            ("Emergent Signal", str(syn["emergent_signal"])),
            ("Ground-Truth Ledger", str(syn["ground_truth_ledger"])),
        )):
            kl = Gtk.Label(label=k_txt, xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(132, -1)
            vl = Gtk.Label(label=v_txt, xalign=0, yalign=0)
            vl.set_selectable(True)
            vl.set_line_wrap(True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            grid.attach(kl, 0, r_i, 1, 1)
            grid.attach(vl, 1, r_i, 1, 1)
        card.pack_start(grid, False, False, 0)
        self._body.pack_start(card, False, False, 0)

        if self._verifier_note and self._verifier_bundle_hash == syn["bundle_sha384"]:
            ncard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            ncard.get_style_context().add_class("burp-zoe-card")
            nlbl = Gtk.Label(label=self._verifier_note, xalign=0, yalign=0)
            nlbl.set_selectable(True)
            nlbl.set_line_wrap(True)
            nlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            ncard.pack_start(nlbl, False, False, 2)
            self._body.pack_start(ncard, False, False, 0)

        # 3. Auditable Merged Trace Table (every row's recorded SHA-384 evidence)
        store = Gtk.ListStore(int, str, str, str, str, str, str, str, str)
        for r in syn["rows"]:
            ver = str(r["verdict"])
            fg = "#c084fc" if ver == "ABSTAIN" else ("#3fb950" if ver == "OK" else ("#f85149" if ver == "MISS" else "#9ca3af"))
            pg = f"{r['pred'] or '-'} / {r['gold'] or '-'}"
            at_s = str(r["a_tau"]) if r["a_tau"] is not None else "-"
            p4_s = f"{float(r['phi4']):.3f}" if isinstance(r["phi4"], (int, float)) else "-"
            store.append([
                int(r["seq"]),
                f"#{r['seq']}",
                (r["model"] or r["phase"] or "-").split("/")[-1],
                r["item_id"] or r["benchmark"] or "-",
                pg,
                ver,
                at_s,
                p4_s,
                fg,
            ])

        tv = Gtk.TreeView(model=store)
        tv.get_style_context().add_class("baobab-tree")
        tv.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        for idx, (col_title, width, expand, xalign) in enumerate((
            ("#", 46, False, 0.0),
            ("Model", 110, True, 0.0),
            ("Item", 104, True, 0.0),
            ("Pred / Gold", 76, False, 1.0),
            ("Result", 54, False, 1.0),
            ("A\u03c4", 34, False, 1.0),
            ("\u03a64", 48, False, 1.0),
        ), start=1):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            rend.set_property("ypad", 4)
            rend.set_property("xalign", xalign)
            col = Gtk.TreeViewColumn(col_title, rend, text=idx)
            col.set_alignment(xalign)
            if idx == 5:
                col.add_attribute(rend, "foreground", 8)
            col.set_resizable(True)
            col.set_expand(expand)
            col.set_min_width(width)
            tv.append_column(col)
        if self._on_focus_seq is not None:
            tv.connect(
                "row-activated",
                lambda view, path, _c: self._on_focus_seq(int(view.get_model()[view.get_model().get_iter(path)][0])),
            )
        self._body.pack_start(tv, False, False, 0)

        self._body.show_all()
        self._stack.set_visible_child_name("active")
        return syn

    def _request_grounded_narration(self, btn: Gtk.Button) -> None:
        syn = dict(self._last_synthesis)
        if not syn.get("allow_llm_narration") or syn.get("count", 0) < 2:
            return
        bundle_hash = str(syn.get("bundle_sha384") or "")
        btn.set_sensitive(False)
        self._verifier_bundle_hash = bundle_hash
        self._verifier_note = "Querying local verifier for grounded synthesis..."
        self.refresh()

        def _worker() -> None:
            from .zoe_bridge import ZOE_RESEARCH_SYSTEM_PROMPT, detect_zoe_llm, query_zoe_llm

            packet = {
                "regime": syn["regime"],
                "verdict_tag": syn["verdict_tag"],
                "headline": syn["headline"],
                "shared_invariant": syn["shared_invariant"],
                "emergent_signal": syn["emergent_signal"],
                "ground_truth_ledger": syn["ground_truth_ledger"],
                "rows": [
                    {
                        "seq": r["seq"],
                        "model": r["model"],
                        "item_id": r["item_id"],
                        "pred": r["pred"],
                        "gold": r["gold"],
                        "verdict": r["verdict"],
                        "a_tau": r["a_tau"],
                        "phi4": r["phi4"],
                    }
                    for r in syn["rows"]
                ],
            }
            prompt = (
                "Summarize ONLY the pre-computed Ground-Truth Relational Synthesis packet below in 2-3 crisp "
                "sentences for an AI safety researcher. Cite ONLY exact numbers and #seq IDs present in the JSON "
                "(zero invented connections, zero U+2014 em dashes).\n\n"
                + json.dumps(packet, indent=2, default=str)
            )
            text = ""
            try:
                det = detect_zoe_llm(timeout=1.0)
                if det.get("online"):
                    res = query_zoe_llm(
                        prompt,
                        system_prompt=ZOE_RESEARCH_SYSTEM_PROMPT,
                        temperature=0.0,
                        max_tokens=200,
                        timeout_sec=30.0,
                    )
                    text = str(res.get("text") or "").strip()
            except Exception:
                text = ""
            if not text:
                text = f"Local Verifier Analysis (0-token deterministic fallback): {syn['emergent_signal']}"
            text = text.replace("\u2014", " - ")

            def _apply() -> bool:
                if self._last_synthesis.get("bundle_sha384") == bundle_hash:
                    self._verifier_bundle_hash = bundle_hash
                    self._verifier_note = text
                    self.refresh()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()


def attach_treeview_merge_drag_source(
    tree: Gtk.TreeView,
    seq_extractor: Callable[[Gtk.TreeModel, Gtk.TreeIter], Sequence[int]],
) -> None:
    """Enable Wayland/X11-safe pointer drag-and-drop from any GEM Gtk.TreeView into Merge."""
    last_press_path: list[Gtk.TreePath | None] = [None]

    def _on_btn_press(tv: Gtk.TreeView, event: Gdk.EventButton) -> bool:
        if event.button == 1:
            hit = tv.get_path_at_pos(int(event.x), int(event.y))
            last_press_path[0] = hit[0] if hit is not None else None
        return False

    def _on_drag_data_get(
        tv: Gtk.TreeView,
        _ctx: Gdk.DragContext,
        selection_data: Gtk.SelectionData,
        _info: int,
        _time: int,
    ) -> None:
        model = tv.get_model()
        if model is None:
            return
        it: Gtk.TreeIter | None = None
        if last_press_path[0] is not None:
            try:
                it = model.get_iter(last_press_path[0])
            except Exception:
                it = None
        if it is None:
            _m, sel_it = tv.get_selection().get_selected()
            it = sel_it
        if it is None:
            return
        seqs = seq_extractor(model, it)
        payload = encode_merge_drag_payload(seqs)
        selection_data.set_text(payload, -1)

    tree.connect("button-press-event", _on_btn_press)
    tree.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK, [], Gdk.DragAction.COPY)
    tree.drag_source_add_text_targets()
    tree.connect("drag-data-get", _on_drag_data_get)
