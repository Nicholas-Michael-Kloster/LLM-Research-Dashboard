"""32-Square Cairo Draughts Silicon Resource Board for GEM SYSTAT (`Memory & HW (M)`).

Clean-room theme-neutral GTK3/Cairo hardware resource map displaying the
zero-heap C99 `dri_draughts_alloc_t` 32-square dark bitboard (`1..32`):
  - Strictly theme-neutral (`@theme_fg_color` ink on transparent surface; zero
    hardcoded hex backgrounds, matching `LogicTraceCanvas`)
  - 8x8 checkerboard with numbered dark squares `1..32`:
      * Double concentric ring = Crowned King (Pinned Base Trunk / LoRA Bank / Core 3)
      * Single ring = Man (Streaming KV / ephemeral slab, evictable)
      * Dashed ring = Expired lease eligible for Law 16-17 Huff reclamation
      * Corner glyphs: `DC` on Double Corners (`1, 5, 28, 32` - 2-exit King refuges),
        `SC` on Single Corners (`4, 29` - 1-exit quarantined staging)
  - Live telemetry readout: Even/Odd parity delta, KV Transposition Folding %,
    Huff reclaims, atomic Exchanges, and Law 19 40-Move Thrash Clock (`N/40`)
  - Interactive 1-click simulation controls: `Alloc Man`, `Pin King`, `Huff`, `Exchange`

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .draughts_allocator import (
    DRI_DRAUGHTS_DOUBLE_CORNERS,
    DRI_DRAUGHTS_DRAW_LIMIT,
    DRI_DRAUGHTS_SINGLE_CORNERS,
    DraughtsBitboardAllocator,
    DraughtsTranspositionDAG,
)


def _sq_to_board_rc(sq: int) -> tuple[int, int]:
    """Map canonical dark square `1..32` onto 8x8 `(row, col)` coordinates."""
    idx = sq - 1
    r = idx // 4
    c = idx % 4
    col = (2 * c) if (r & 1) else (2 * c + 1)
    return r, col


class DraughtsBoardCanvas:
    """GTK3 theme-neutral 32-square Cairo Draughts Silicon Resource Board."""

    def __init__(
        self,
        allocator: DraughtsBitboardAllocator | None = None,
        *,
        kv_savings_pct: float = 0.0,
    ) -> None:
        self.allocator = allocator or DraughtsBitboardAllocator()
        self.kv_savings_pct: float = float(kv_savings_pct)
        self._next_owner: int = 300

        # Seed realistic silicon layout if freshly created empty
        if (self.allocator.men_mask | self.allocator.kings_mask) == 0:
            self._seed_default_silicon_board()

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.widget.get_style_context().add_class("gem-systat-card")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.title_lbl = Gtk.Label(xalign=0)
        self.title_lbl.get_style_context().add_class("gem-systat-badge")
        self.title_lbl.set_line_wrap(True)
        hdr.pack_start(self.title_lbl, True, True, 0)

        for lbl, cb in (
            ("Alloc Man", self._on_alloc_man),
            ("Pin King", self._on_pin_king),
            ("Huff", self._on_huff),
            ("Exchange", self._on_exchange),
        ):
            btn = Gtk.Button(label=lbl)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("burp-mini-btn")
            btn.connect("clicked", cb)
            hdr.pack_end(btn, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(248, 248)
        self.area.connect("draw", self._on_draw)
        body.pack_start(self.area, False, False, 0)

        self.legend_lbl = Gtk.Label(xalign=0, yalign=0)
        self.legend_lbl.set_line_wrap(True)
        self.legend_lbl.get_style_context().add_class("gem-systat-mono")
        body.pack_start(self.legend_lbl, True, True, 0)

        self.widget.pack_start(body, False, False, 0)
        self._sync_labels()

    def _seed_default_silicon_board(self) -> None:
        # Pin 4 diverse Base Trunks in Double Corners (1, 5, 28, 32) + LoRA Bank King
        self.allocator.alloc_slab(101, want_king=True, label="gemma4:e4b (Q8_0)")
        self.allocator.alloc_slab(102, want_king=True, label="nemotron-3-nano:4b")
        self.allocator.alloc_slab(103, want_king=True, label="qwen3.5:4b")
        self.allocator.alloc_slab(104, want_king=True, label="granite4:3b (Q4_K_M)")
        self.allocator.alloc_slab(105, want_king=True, label="qwen2.5:0.5b+16xLoRA")
        # Quarantine untrusted staging in Single Corner 4
        self.allocator.alloc_slab(250, want_king=False, quarantine=True, label="quarantine:SC4")
        # Balanced streaming KV slabs
        for i in range(6):
            self.allocator.alloc_slab(200 + i, want_king=False, label=f"kv_stream_{i}")
        self.allocator.step_age(expired_threshold=0)

        dag = DraughtsTranspositionDAG()
        base = "BICAMERAL_GEM_OS_CONSTITUTION_AND_BNF " * 24
        sysdat = "SYSDAT_SNAPSHOT_WILLOW_COVE_4P8T " * 12
        for sister in ("zoe", "gemma", "tosi", "mono", "tetra", "eliza", "sage", "flora", "lumen"):
            dag.register_prompt_chain([base, sysdat, f"ROLE:{sister}", f"TASK:{sister}"], agent_label=sister)
        self.kv_savings_pct = float(dag.stats()["kv_dedup_savings_pct"])

    def load_plan(self, plan_doc: Mapping[str, Any]) -> None:
        """Load bitboard masks and KV savings from a `build_draughts_trunk_plan` output."""
        bb = plan_doc.get("bitboard") or {}
        self.allocator.men_mask = int(bb.get("men_mask", self.allocator.men_mask))
        self.allocator.kings_mask = int(bb.get("kings_mask", self.allocator.kings_mask))
        self.allocator.host_reserve_mask = int(bb.get("host_reserve_mask", self.allocator.host_reserve_mask))
        self.allocator.expired_mask = int(bb.get("expired_mask", self.allocator.expired_mask))
        if isinstance(bb.get("owner_id"), list) and len(bb["owner_id"]) == 32:
            self.allocator.owner_id = [int(x) for x in bb["owner_id"]]
        if isinstance(bb.get("age_ticks"), list) and len(bb["age_ticks"]) == 32:
            self.allocator.age_ticks = [int(x) for x in bb["age_ticks"]]
        self.allocator.moves_without_progress = int(bb.get("moves_without_progress", 0))
        self.allocator.draw_lock_active = 1 if bb.get("draw_lock_active") else 0
        self.allocator.huff_reclaims = int(bb.get("huff_reclaims", 0))
        self.allocator.exchanges = int(bb.get("exchanges", 0))
        self.allocator.promotions = int(bb.get("promotions", 0))
        kv = plan_doc.get("kv_transposition_dag") or {}
        if "kv_dedup_savings_pct" in kv:
            self.kv_savings_pct = float(kv["kv_dedup_savings_pct"])
        self._sync_labels()
        self.area.queue_draw()

    def _on_alloc_man(self, *_args: Any) -> None:
        self._next_owner += 1
        self.allocator.step_age(expired_threshold=8)
        self.allocator.alloc_slab(self._next_owner, want_king=False, label=f"kv_{self._next_owner}")
        self._sync_labels()
        self.area.queue_draw()

    def _on_pin_king(self, *_args: Any) -> None:
        self._next_owner += 1
        self.allocator.alloc_slab(self._next_owner, want_king=True, label=f"trunk_{self._next_owner}")
        self._sync_labels()
        self.area.queue_draw()

    def _on_huff(self, *_args: Any) -> None:
        # Age and reclaim expired non-King leases via Law 16-17 Huff
        if self.allocator.expired_mask == 0 and self.allocator.men_mask != 0:
            # Mark oldest man expired for live interactive demonstration
            self.allocator.step_age(expired_threshold=1)
        self.allocator.huff_reclaim()
        self._sync_labels()
        self.area.queue_draw()

    def _on_exchange(self, *_args: Any) -> None:
        self._next_owner += 1
        self.allocator.step_age(expired_threshold=0)
        self.allocator.exchange(self._next_owner, want_king=False, label=f"exch_{self._next_owner}")
        self._sync_labels()
        self.area.queue_draw()

    def _sync_labels(self) -> None:
        s = self.allocator.snapshot()
        lock_txt = "DRAW_LOCK(40/40)" if s["draw_lock_active"] else f"DrawClock {s['moves_without_progress']}/{DRI_DRAUGHTS_DRAW_LIMIT}"
        self.title_lbl.set_text(
            f"Draughts 32-Sq Silicon Board | Active {s['active_slabs']}/32 "
            f"(Kings {s['king_slabs']}, Men {s['man_slabs']}) | "
            f"Parity d={s['parity_delta']:+d} (E={s['even_rank_slabs']}/O={s['odd_rank_slabs']}) | "
            f"KV Fold {self.kv_savings_pct:.1f}% | Huff {s['huff_reclaims']} | {lock_txt}"
        )
        lines = [
            "32 x 512 MiB Slabs (16.0 GiB Zero-Swap Arena)",
            f"  Even/Odd Ranks : {s['even_rank_slabs']} / {s['odd_rank_slabs']} (delta={s['parity_delta']:+d}, balanced={s['parity_balanced']})",
            f"  Pinned Kings   : {s['king_slabs']}  [Double Corners 1, 5, 28, 32 = 2-exit refuges]",
            f"  Streaming Men  : {s['man_slabs']}  [Single Corners 4, 29 = 1-exit quarantine]",
            f"  KV Transp. DAG : {self.kv_savings_pct:.1f}% prefix KV dedup savings (CRC-32C + SHA-256)",
            f"  Law 16-17 Huff : {s['huff_reclaims']} zero-tick reclaims  |  Exchanges: {s['exchanges']}",
            f"  Law 19 Clock   : {s['moves_without_progress']}/{DRI_DRAUGHTS_DRAW_LIMIT} ({'THRASH LOCKED' if s['draw_lock_active'] else 'healthy'})",
            "  Entry 037 Floor: Qwen3B>=F16 | Granite4>=Q4_K_M | Gemma4>=Q8_0",
            "  Legend         : (()) King  () Man  .. Expired  DC Refuge  SC Quarantine",
        ]
        self.legend_lbl.set_text("\n".join(lines))

    def _on_draw(self, area: Gtk.DrawingArea, cr: Any) -> bool:
        alloc = area.get_allocation()
        side = float(max(160, min(alloc.width, alloc.height) - 8))
        x0 = (alloc.width - side) * 0.5
        y0 = (alloc.height - side) * 0.5
        cell = side / 8.0

        sc = area.get_style_context()
        fg = sc.get_color(Gtk.StateFlags.NORMAL)
        ink_r, ink_g, ink_b = fg.red, fg.green, fg.blue

        # Outer monochrome border
        cr.set_line_width(1.1)
        cr.set_source_rgba(ink_r, ink_g, ink_b, 0.72)
        cr.rectangle(x0, y0, side, side)
        cr.stroke()

        # Shade dark playable squares subtly (pure alpha ink, zero hardcoded hex)
        for r in range(8):
            for c in range(8):
                if ((r + c) & 1) == 1:
                    cr.set_source_rgba(ink_r, ink_g, ink_b, 0.11)
                    cr.rectangle(x0 + c * cell, y0 + r * cell, cell, cell)
                    cr.fill()

        # Subtle grid lines
        cr.set_line_width(0.5)
        cr.set_source_rgba(ink_r, ink_g, ink_b, 0.22)
        for i in range(1, 8):
            cr.move_to(x0 + i * cell, y0)
            cr.line_to(x0 + i * cell, y0 + side)
            cr.move_to(x0, y0 + i * cell)
            cr.line_to(x0 + side, y0 + i * cell)
        cr.stroke()

        cr.select_font_face("monospace", 0, 0)

        for sq in range(1, 33):
            r, c = _sq_to_board_rc(sq)
            bit = 1 << (sq - 1)
            cx = x0 + (c + 0.5) * cell
            cy = y0 + (r + 0.5) * cell
            sx = x0 + c * cell
            sy = y0 + r * cell

            # Square number (top-left of dark square)
            cr.set_font_size(max(7.0, cell * 0.24))
            cr.set_source_rgba(ink_r, ink_g, ink_b, 0.62)
            cr.move_to(sx + 2.0, sy + max(7.5, cell * 0.27))
            cr.show_text(str(sq))

            # Corner geometry markers (DC = Double Corner refuge, SC = Single Corner quarantine)
            if (DRI_DRAUGHTS_DOUBLE_CORNERS & bit) != 0:
                cr.set_source_rgba(ink_r, ink_g, ink_b, 0.55)
                cr.move_to(sx + cell - 13.0, sy + cell - 2.0)
                cr.show_text("DC")
            elif (DRI_DRAUGHTS_SINGLE_CORNERS & bit) != 0:
                cr.set_source_rgba(ink_r, ink_g, ink_b, 0.55)
                cr.move_to(sx + cell - 13.0, sy + cell - 2.0)
                cr.show_text("SC")

            is_king = (self.allocator.kings_mask & bit) != 0
            is_man = (self.allocator.men_mask & bit) != 0
            is_exp = (self.allocator.expired_mask & bit) != 0
            is_res = (self.allocator.host_reserve_mask & bit) != 0

            rad = cell * 0.31
            if is_res:
                cr.set_line_width(0.8)
                cr.set_source_rgba(ink_r, ink_g, ink_b, 0.35)
                cr.move_to(sx + 4.0, sy + 4.0)
                cr.line_to(sx + cell - 4.0, sy + cell - 4.0)
                cr.stroke()
            elif is_king:
                # Double concentric ring = Crowned King (pinned trunk)
                cr.set_line_width(1.4)
                cr.set_source_rgba(ink_r, ink_g, ink_b, 0.95)
                cr.arc(cx, cy, rad, 0.0, 2.0 * math.pi)
                cr.stroke()
                cr.set_line_width(1.0)
                cr.arc(cx, cy, rad * 0.60, 0.0, 2.0 * math.pi)
                cr.stroke()
                cr.set_font_size(max(7.0, cell * 0.25))
                cr.move_to(cx - 2.8, cy + 2.8)
                cr.show_text("K")
            elif is_man:
                # Single ring = Streaming Man (dashed if expired / Huff-eligible)
                cr.set_line_width(1.1)
                cr.set_source_rgba(ink_r, ink_g, ink_b, 0.85 if not is_exp else 0.55)
                if is_exp:
                    cr.set_dash([2.5, 2.0])
                cr.arc(cx, cy, rad * 0.86, 0.0, 2.0 * math.pi)
                cr.stroke()
                cr.set_dash([])

        return False


__all__ = ["DraughtsBoardCanvas"]
