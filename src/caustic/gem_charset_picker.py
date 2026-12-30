"""Reusable 3-Tab GEM Appendix A Character Map & Live C99 Bitmap Glyph Picker.

Provides:
  1. Pure zero-GTK model helpers (`build_charset_grid_model`, `render_glyph_preview_argb32`)
     for deterministic headless testing and CLI inspection across:
       - International (32..126, 128..218 + PT 2.0 slot 225 sharp-s)
       - Symbol (Font ID 128; 187 math/Greek slots)
       - Wombats (Font ID 129 binary / 131 manual alias; 201 dingbat slots)
  2. Lazy-imported GTK3 `GemCharsetPickerDialog` with:
       - 3 clean tabs (International | Symbol 128 | Wombats 129/131)
       - Dual-Profile dialect switch (`PT 2.0 / Ventura` vs `Artline 2.0 Manual`)
       - `Shipped .AF4 Only` filter toggle + live search (dec / hex / name / glyph)
       - Live C99 clean-room bitmap strike preview rendered via `libgem_vdi.so`
       - 1-click Insert callback `(char, font_id, code)` for GEM Studios

Zero GTK imports at module top. Zero literal U+2014 em dashes.
Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import hashlib
from typing import Any, Callable

from .gem_formats.artline_charsets import (
    ARTLINE_CHARSET_INTERNATIONAL,
    ARTLINE_CHARSET_SYMBOL,
    ARTLINE_CHARSET_WOMBATS,
    ARTLINE_DIALECT_ARTLINE,
    ARTLINE_DIALECT_VENTURA_PT2,
    ARTLINE_SYMBOL_FONT_ID,
    ARTLINE_WOMBATS_BINARY_FONT_ID,
    CONSTITUTIONAL_INVARIANTS,
    lookup_artline_code,
)

CHARSET_PICKER_CONTRACT = "nuclide-gem-charset-picker/v1.0"

CHARSET_TAB_SPECS: tuple[tuple[str, str, int], ...] = (
    (ARTLINE_CHARSET_INTERNATIONAL, "International (32..218)", 1),
    (ARTLINE_CHARSET_SYMBOL, "Symbol (ID 128)", ARTLINE_SYMBOL_FONT_ID),
    (ARTLINE_CHARSET_WOMBATS, "Wombats (ID 129/131)", ARTLINE_WOMBATS_BINARY_FONT_ID),
)


def build_charset_grid_model(
    charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    *,
    dialect: str = ARTLINE_DIALECT_VENTURA_PT2,
    query: str = "",
    af4_only: bool = False,
) -> list[dict[str, Any]]:
    """Return filtered Appendix A slot descriptors for UI rendering or CLI inspection."""
    q = str(query or "").strip().lower()
    fid_map = {
        ARTLINE_CHARSET_INTERNATIONAL: 1,
        ARTLINE_CHARSET_SYMBOL: ARTLINE_SYMBOL_FONT_ID,
        ARTLINE_CHARSET_WOMBATS: ARTLINE_WOMBATS_BINARY_FONT_ID,
    }
    fid = fid_map.get(charset, 1)
    rows: list[dict[str, Any]] = []
    for code in range(32, 256):
        entry = lookup_artline_code(code, charset, dialect=dialect)
        if entry is None:
            continue
        if af4_only and not entry.in_shipped_af4:
            continue
        # Avoid emitting literal U+2014 in UI display labels (show U+2015 bar with U+2014 hex tag)
        display_char = "\u2015" if entry.codepoint == 0x2014 else entry.char
        rec = {
            "code": code,
            "hex": f"0x{code:02X}",
            "octal": f"8#{code:03o}",
            "charset": entry.charset,
            "dialect": dialect,
            "font_id": fid,
            "char": entry.char,
            "display_char": display_char,
            "codepoint": f"U+{entry.codepoint:04X}",
            "codepoint_int": entry.codepoint,
            "name": entry.name,
            "in_shipped_af4": entry.in_shipped_af4,
            "notes": entry.notes,
        }
        if q:
            hay = " ".join(
                (
                    str(code),
                    rec["hex"].lower(),
                    rec["octal"].lower(),
                    rec["codepoint"].lower(),
                    rec["name"].lower(),
                    rec["char"].lower(),
                    rec["notes"].lower(),
                )
            )
            if q not in hay:
                continue
        rows.append(rec)
    return rows


def render_glyph_preview_argb32(
    font_id: int,
    code: int,
    *,
    point_size: int = 16,
    width: int = 32,
    height: int = 32,
) -> dict[str, Any]:
    """Rasterize one clean-room GEM glyph via freestanding C99 VDI and return ARGB32 bytes + SHA-384."""
    from .gem_vdi import GemVdiEngine, VDI_DEV_SCREEN_ARGB32

    eng = GemVdiEngine()
    eng.register_charset_fonts()
    wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width, height)
    eng.v_clrwk(wk.handle)
    eng.vst_font(wk.handle, int(font_id))
    eng.vst_height(wk.handle, int(point_size))
    eng.vst_color(wk.handle, 1)
    x0 = max(2, (width - 8) // 2)
    y0 = max(8, (height + int(point_size)) // 2 - 2)
    eng.v_gtext(wk.handle, x0, y0, bytes([int(code) & 0xFF]))
    raw = eng.framebuffer_bytes(wk.handle)
    eng.close_workstation(wk.handle)
    bg = raw[:4]
    fg_pixels = sum(1 for off in range(0, len(raw), 4) if raw[off : off + 4] != bg)
    return {
        "contract": CHARSET_PICKER_CONTRACT,
        "font_id": int(font_id),
        "code": int(code),
        "width": width,
        "height": height,
        "fg_pixels": fg_pixels,
        "argb32": raw,
        "sha384": hashlib.sha384(raw).hexdigest(),
        **CONSTITUTIONAL_INVARIANTS,
    }


def open_charset_picker_dialog(
    parent: Any,
    *,
    on_insert: Callable[[str, int, int], None],
    initial_charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    initial_dialect: str = ARTLINE_DIALECT_VENTURA_PT2,
) -> Any:
    """Create and return a GTK3 3-tab GEM Appendix A Character Map picker dialog."""
    import cairo
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    dlg = Gtk.Dialog(
        title="GEM Appendix A Character Map (International | Symbol 128 | Wombats 129/131)",
        transient_for=parent if isinstance(parent, Gtk.Window) else None,
        modal=False,
    )
    dlg.set_default_size(680, 480)
    dlg.add_button("Close", Gtk.ResponseType.CLOSE)

    root = dlg.get_content_area()
    root.set_spacing(8)
    root.set_border_width(8)

    state: dict[str, Any] = {
        "charset": initial_charset,
        "dialect": initial_dialect,
        "af4_only": False,
        "selected": None,
        "preview_surface": None,
    }

    # Top controls: Search, Dialect toggle, AF4 filter
    ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    search_entry = Gtk.SearchEntry()
    search_entry.set_placeholder_text("Filter by name, dec, hex, or glyph...")
    ctrl.pack_start(search_entry, True, True, 0)

    dialect_cb = Gtk.ComboBoxText()
    dialect_cb.append(ARTLINE_DIALECT_VENTURA_PT2, "PT 2.0 / Ventura (200=A-circ, 225=ss)")
    dialect_cb.append(ARTLINE_DIALECT_ARTLINE, "Artline 2.0 Manual (200=A-ring)")
    dialect_cb.set_active_id(initial_dialect)
    ctrl.pack_start(dialect_cb, False, False, 0)

    af4_chk = Gtk.CheckButton(label="Shipped .AF4 Only")
    ctrl.pack_start(af4_chk, False, False, 0)
    root.pack_start(ctrl, False, False, 0)

    # 3-tab Notebook
    nb = Gtk.Notebook()
    flow_boxes: dict[str, Gtk.FlowBox] = {}
    for cid, clbl, _fid in CHARSET_TAB_SPECS:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(260)
        fb = Gtk.FlowBox()
        fb.set_valign(Gtk.Align.START)
        fb.set_max_children_per_line(14)
        fb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        fb.set_column_spacing(3)
        fb.set_row_spacing(3)
        sc.add(fb)
        nb.append_page(sc, Gtk.Label(label=clbl))
        flow_boxes[cid] = fb
    root.pack_start(nb, True, True, 0)

    # Inspector & live C99 bitmap strike preview strip
    insp = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    preview_da = Gtk.DrawingArea()
    preview_da.set_size_request(64, 64)
    insp.pack_start(preview_da, False, False, 0)

    meta_lbl = Gtk.Label(label="Select a glyph to inspect C99 bitmap strike and insert.", xalign=0)
    meta_lbl.set_line_wrap(True)
    insp.pack_start(meta_lbl, True, True, 0)

    btn_insert = Gtk.Button(label="Insert Glyph")
    btn_insert.set_sensitive(False)
    insp.pack_end(btn_insert, False, False, 0)
    root.pack_start(insp, False, False, 0)

    def _on_draw_preview(_widget: Any, cr: Any) -> bool:
        cr.set_source_rgb(0.98, 0.97, 0.96)
        cr.paint()
        surf = state["preview_surface"]
        if surf is not None:
            cr.save()
            cr.scale(2.0, 2.0)
            cr.set_source_surface(surf, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_NEAREST)
            cr.paint()
            cr.restore()
        return False

    preview_da.connect("draw", _on_draw_preview)

    def _select_rec(rec: dict[str, Any]) -> None:
        state["selected"] = rec
        af4_tag = "in .AF4" if rec["in_shipped_af4"] else "manual-only"
        note_str = f" | {rec['notes']}" if rec["notes"] else ""
        meta_lbl.set_text(
            f"{rec['display_char']}  {rec['name']}\n"
            f"Dec {rec['code']} | {rec['hex']} | {rec['octal']} | {rec['codepoint']} | "
            f"Font ID {rec['font_id']} ({af4_tag}){note_str}"
        )
        btn_insert.set_sensitive(True)
        try:
            prev = render_glyph_preview_argb32(rec["font_id"], rec["code"], point_size=16, width=32, height=32)
            buf = bytearray(prev["argb32"])
            state["preview_surface"] = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, 32, 32, 128)
            state["_preview_buf"] = buf
        except Exception:
            state["preview_surface"] = None
        preview_da.queue_draw()

    def _populate_tab(cid: str) -> None:
        fb = flow_boxes[cid]
        for child in list(fb.get_children()):
            fb.remove(child)
        rows = build_charset_grid_model(
            cid,
            dialect=state["dialect"],
            query=search_entry.get_text(),
            af4_only=state["af4_only"],
        )
        for rec in rows:
            btn = Gtk.Button(label=rec["display_char"])
            btn.set_size_request(36, 32)
            btn.set_tooltip_text(f"{rec['code']} ({rec['hex']}) {rec['codepoint']} {rec['name']}")
            btn.connect("clicked", lambda _b, r=rec: _select_rec(r))
            fb.add(btn)
        fb.show_all()

    def _refresh_active(*_args: Any) -> None:
        idx = max(0, nb.get_current_page())
        cid = CHARSET_TAB_SPECS[idx][0]
        state["charset"] = cid
        _populate_tab(cid)

    search_entry.connect("search-changed", _refresh_active)
    dialect_cb.connect("changed", lambda cb: (state.update(dialect=cb.get_active_id() or ARTLINE_DIALECT_VENTURA_PT2), _refresh_active()))
    af4_chk.connect("toggled", lambda chk: (state.update(af4_only=bool(chk.get_active())), _refresh_active()))
    nb.connect("switch-page", lambda _nb, _pg, pnum: _populate_tab(CHARSET_TAB_SPECS[pnum][0]))

    def _do_insert(*_args: Any) -> None:
        rec = state.get("selected")
        if rec is None:
            return
        # Never emit literal U+2014 in user prose via picker; pass ' - ' for 0xC5 or actual glyph otherwise
        ch_out = " - " if rec["codepoint_int"] == 0x2014 else rec["char"]
        on_insert(ch_out, int(rec["font_id"]), int(rec["code"]))

    btn_insert.connect("clicked", _do_insert)
    dlg.connect("response", lambda d, _r: d.destroy())

    init_idx = next((i for i, t in enumerate(CHARSET_TAB_SPECS) if t[0] == initial_charset), 0)
    nb.set_current_page(init_idx)
    _populate_tab(CHARSET_TAB_SPECS[init_idx][0])
    dlg.show_all()
    return dlg


__all__ = [
    "CHARSET_PICKER_CONTRACT",
    "CHARSET_TAB_SPECS",
    "build_charset_grid_model",
    "open_charset_picker_dialog",
    "render_glyph_preview_argb32",
]
