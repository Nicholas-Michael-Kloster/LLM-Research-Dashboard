"""Interactive Native GTK3 GEM VDI Studio (Canvas Plus Palette + Opcode Stepper).

Drives the freestanding zero-libc C99 Digital Research GEM VDI engine (`libgem_vdi.so`)
live at 60fps across all four built-in drivers:
  - Device  1: ARGB32 Screen Framebuffer (interactive direct manipulation + rubberband)
  - Device 21: 1-Bit Monochrome / Printer Raster live preview
  - Device 31: Binary 0xFFFF v400 .GEM Metafile export + bit-exact replay verifier
  - Device 41: Lossless SVG 1.1 Vector Stream export

Layout follows Tidwell's Canvas Plus Palette architecture:
  Left   : Iconic VDI Tool Palette (Inspect, Polyline, Bar, RBox, Circle, Ellipse,
           Pie, Polymarker, Cubic Bezier, GDOS Text, Contour Fill, Clip Rect)
  Center : Live C99 VDI Framebuffer Canvas (pixel-crisp NEAREST zoom, optional grid)
  Right  : Context Inspector (Attributes / Opcode Stepper & Command List / vq_extnd)

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable, Optional

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore

from .gem_vdi import (
    FILL_INTERIOR_NAMES,
    GEM_VDI_CONTRACT,
    GEM_VDI_PALETTE_HEX,
    GEM_VDI_PALETTE_NAMES,
    GemVdiEngine,
    VDI_DEV_METAFILE_GEM,
    VDI_DEV_SCREEN_ARGB32,
    VDI_FIS_HATCH,
    VDI_FIS_HOLLOW,
    VDI_FIS_PATTERN,
    VDI_FIS_SOLID,
    VDI_LE_ARROWED,
    VDI_LE_ROUNDED,
    VDI_LE_SQUARED,
    VDI_MD_ERASE,
    VDI_MD_REPLACE,
    VDI_MD_TRANS,
    VDI_MD_XOR,
    VDI_STUDIO_PRESETS,
    VDI_TF_LIGHT,
    VDI_TF_OUTLINED,
    VDI_TF_SKEWED,
    VDI_TF_THICKENED,
    VDI_TF_UNDERLINED,
    VdiCommandList,
    WRITING_MODE_NAMES,
    build_preset_commands,
    discover_uncompressed_gdos_fonts,
)

VDI_STUDIO_CSS: str = """
.gem-vdi-toolbar {
    padding: 6px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-vdi-palette {
    padding: 8px 6px;
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-vdi-inspector {
    padding: 8px;
    border-left: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-vdi-tool-btn {
    padding: 5px 8px;
    min-height: 30px;
    font-size: 12px;
}
.gem-vdi-status {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.12);
    font-family: monospace;
    font-size: 11px;
}
"""

VDI_TOOLS: tuple[tuple[str, str, str], ...] = (
    ("inspect", "Inspect", "Read live pixel RGB & palette index (v_get_pixel)"),
    ("pline", "Polyline", "Drag to draw line segment (v_pline)"),
    ("bar", "Bar / Rect", "Drag to draw filled rectangle (v_bar)"),
    ("rfbox", "Round Box", "Drag to draw rounded box (v_rfbox)"),
    ("circle", "Circle", "Drag center->edge to draw circle (v_circle)"),
    ("ellipse", "Ellipse", "Drag bounding box to draw ellipse (v_ellipse)"),
    ("pieslice", "Pie Slice", "Drag center->radius for 135-deg pie slice (v_pieslice)"),
    ("pmarker", "Marker", "Click to place VDI polymarker (v_pmarker)"),
    ("bez", "Bezier", "Drag start->end to add VDI 5 cubic Bezier (v_bez)"),
    ("gtext", "GDOS Text", "Click to place GDOS bitmap text (v_gtext)"),
    ("contour", "Contour Fill", "Click to boundary/flood fill (v_contourfill)"),
    ("clip", "Clip Rect", "Drag to apply active vs_clip viewport firewall"),
)

DEFAULT_VDI_EXPORT_DIR = Path.home() / ".local" / "share" / "gem-vdi" / "exports"


class GemVdiStudioView:
    """Embeddable or standalone GTK3 Interactive GEM VDI Studio."""

    def __init__(
        self,
        *,
        width: int = 640,
        height: int = 440,
        initial_preset: str = "dri_showcase",
        on_status: Optional[Callable[[str], None]] = None,
        on_open_aes_vdi_pt: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self._canvas_w = int(width)
        self._canvas_h = int(height)
        self._on_status = on_status
        self._on_open_aes_vdi_pt = on_open_aes_vdi_pt
        self._driver_view = "screen"  # "screen" | "mono" | "gpu_rtl"
        self._gpu_rtl_eng: Any = None
        self._last_rtl_telemetry: dict[str, Any] = {}
        self._last_rtl_sha384: str = ""
        self._show_grid = False
        self._active_tool = "bar"
        self._drag_start: tuple[int, int] | None = None
        self._drag_cur: tuple[int, int] | None = None
        self._cursor_rc: tuple[int, int] = (0, 0)
        self._loaded_gdos_fonts: list[Path] = []
        self._imported_meta_bytes: bytes | None = None
        self._last_bundle: dict[str, Any] = {}
        self._last_surface: cairo.ImageSurface | None = None

        # Active drawing attributes for newly drawn primitives
        self._wr_mode = VDI_MD_REPLACE
        self._color_idx = 4
        self._fill_interior = VDI_FIS_SOLID
        self._fill_style = 5
        self._fill_perimeter = 1
        self._line_type = 1
        self._line_width = 1
        self._line_end = VDI_LE_SQUARED
        self._text_height = 8
        self._text_effects = 0
        self._text_rotation = 0
        self._text_font = 1
        self._step_limit: int | None = None

        self.cmd_list = VdiCommandList(build_preset_commands(initial_preset))

        # Auto-discover optional uncompressed GDOS .VGA/.FNT fonts (non-fatal)
        discovered = discover_uncompressed_gdos_fonts()
        if discovered:
            self._loaded_gdos_fonts.append(discovered[0])

        self._build_ui(initial_preset)
        self._rerender()

    @property
    def widget(self) -> Gtk.Widget:
        return self._root

    def _emit_status(self, msg: str) -> None:
        if hasattr(self, "_status_lbl"):
            self._status_lbl.set_text(msg)
        if self._on_status:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _build_ui(self, initial_preset: str) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        self._root = root

        # ---- Top Compact Action Bar ----
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.get_style_context().add_class("gem-vdi-toolbar")

        title = Gtk.Label(label="GEM VDI 3.1")
        title.set_xalign(0.0)
        top.pack_start(title, False, False, 4)

        self._preset_combo = Gtk.ComboBoxText()
        for key, lbl in VDI_STUDIO_PRESETS.items():
            self._preset_combo.append(key, lbl)
        self._preset_combo.set_active_id(initial_preset)
        self._preset_combo.connect("changed", self._on_preset_changed)
        top.pack_start(self._preset_combo, False, False, 2)

        self._drv_combo = Gtk.ComboBoxText()
        self._drv_combo.append("screen", "[1] ARGB32 Screen")
        self._drv_combo.append("mono", "[21] 1-Bit Printer")
        self._drv_combo.append("gpu_rtl", "[71] GEM-G1 GPU (SV RTL)")
        self._drv_combo.set_active_id("screen")
        self._drv_combo.connect("changed", self._on_driver_view_changed)
        top.pack_start(self._drv_combo, False, False, 2)

        btn_grid = Gtk.ToggleButton(label="Grid 16px")
        btn_grid.connect("toggled", self._on_toggle_grid)
        top.pack_start(btn_grid, False, False, 2)

        self._btn_undo = Gtk.Button(label="Undo")
        self._btn_undo.connect("clicked", lambda *_: self.undo())
        top.pack_start(self._btn_undo, False, False, 2)

        self._btn_redo = Gtk.Button(label="Redo")
        self._btn_redo.connect("clicked", lambda *_: self.redo())
        top.pack_start(self._btn_redo, False, False, 2)

        btn_clear = Gtk.Button(label="Clear")
        btn_clear.connect("clicked", lambda *_: self.clear_canvas())
        top.pack_start(btn_clear, False, False, 2)

        btn_open = Gtk.Button(label="Replay .GEM")
        btn_open.connect("clicked", self._on_open_gem_dialog)
        top.pack_end(btn_open, False, False, 2)

        btn_pt_aes = Gtk.Button(label="PT AES Window")
        btn_pt_aes.set_tooltip_text("Launch Presentation Team 2.0 inside C99 GEM AES + VDI 3.1 multi-window desktop")
        btn_pt_aes.connect("clicked", self._on_open_pt_aes_window)
        top.pack_end(btn_pt_aes, False, False, 2)

        btn_verify = Gtk.Button(label="Verify Parity")
        btn_verify.get_style_context().add_class("suggested-action")
        btn_verify.connect("clicked", lambda *_: self.verify_and_report_parity())
        top.pack_end(btn_verify, False, False, 2)

        btn_svg = Gtk.Button(label="Export SVG")
        btn_svg.connect("clicked", lambda *_: self.export_artifact("svg"))
        top.pack_end(btn_svg, False, False, 2)

        btn_gem = Gtk.Button(label="Export .GEM")
        btn_gem.connect("clicked", lambda *_: self.export_artifact("gem"))
        top.pack_end(btn_gem, False, False, 2)

        btn_png = Gtk.Button(label="Export PNG")
        btn_png.connect("clicked", lambda *_: self.export_artifact("png"))
        top.pack_end(btn_png, False, False, 2)

        root.pack_start(top, False, False, 0)

        # ---- Main 3-Pane Body (Left Palette | Center Canvas | Right Inspector) ----
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_hexpand(True)
        body.set_vexpand(True)

        # Left Docked Tool Palette
        pal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pal.get_style_context().add_class("gem-vdi-palette")
        pal.set_size_request(132, -1)
        pal_hdr = Gtk.Label(label="VDI TOOLS")
        pal_hdr.set_xalign(0.0)
        pal.pack_start(pal_hdr, False, False, 2)

        self._tool_buttons: dict[str, Gtk.RadioButton] = {}
        grp: Gtk.RadioButton | None = None
        for tid, tlabel, ttip in VDI_TOOLS:
            rb = Gtk.RadioButton.new_with_label_from_widget(grp, tlabel)
            rb.set_mode(False)
            rb.set_tooltip_text(ttip)
            rb.get_style_context().add_class("gem-vdi-tool-btn")
            if grp is None:
                grp = rb
            if tid == self._active_tool:
                rb.set_active(True)
            rb.connect("toggled", self._on_tool_toggled, tid)
            pal.pack_start(rb, False, False, 0)
            self._tool_buttons[tid] = rb
        body.pack_start(pal, False, False, 0)

        # Center Stage Live VDI Canvas
        self._canvas = Gtk.DrawingArea()
        self._canvas.set_hexpand(True)
        self._canvas.set_vexpand(True)
        self._canvas.set_size_request(520, 360)
        self._canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self._canvas.connect("draw", self._on_canvas_draw)
        self._canvas.connect("button-press-event", self._on_canvas_press)
        self._canvas.connect("motion-notify-event", self._on_canvas_motion)
        self._canvas.connect("button-release-event", self._on_canvas_release)
        body.pack_start(self._canvas, True, True, 0)

        # Right Context Inspector Notebook
        insp = Gtk.Notebook()
        insp.get_style_context().add_class("gem-vdi-inspector")
        insp.set_size_request(300, -1)
        insp.append_page(self._build_attrs_tab(), Gtk.Label(label="Attributes"))
        insp.append_page(self._build_stepper_tab(), Gtk.Label(label="Opcodes"))
        insp.append_page(self._build_workstation_tab(), Gtk.Label(label="vq_extnd"))
        body.pack_end(insp, False, False, 0)

        root.pack_start(body, True, True, 0)

        # ---- Bottom Status & Telemetry Strip ----
        self._status_lbl = Gtk.Label(label="Ready.")
        self._status_lbl.set_xalign(0.0)
        self._status_lbl.set_ellipsize(3)
        self._status_lbl.get_style_context().add_class("gem-vdi-status")
        root.pack_end(self._status_lbl, False, False, 0)

    def _build_attrs_tab(self) -> Gtk.Widget:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(6)

        # Writing Mode
        row_wr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_wr.pack_start(Gtk.Label(label="vswr_mode:", xalign=0), False, False, 0)
        wr_cb = Gtk.ComboBoxText()
        for k, nm in WRITING_MODE_NAMES.items():
            wr_cb.append(str(k), f"{k}: {nm}")
        wr_cb.set_active_id(str(self._wr_mode))
        wr_cb.connect("changed", lambda cb: setattr(self, "_wr_mode", int(cb.get_active_id() or 1)))
        row_wr.pack_end(wr_cb, True, True, 0)
        box.pack_start(row_wr, False, False, 0)

        # Color index selector (0..15 with accessible names)
        row_col = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_col.pack_start(Gtk.Label(label="Color Index:", xalign=0), False, False, 0)
        col_cb = Gtk.ComboBoxText()
        for idx, nm in enumerate(GEM_VDI_PALETTE_NAMES):
            col_cb.append(str(idx), f"[{idx}] {nm} ({GEM_VDI_PALETTE_HEX[idx]})")
        col_cb.set_active_id(str(self._color_idx))
        col_cb.connect("changed", lambda cb: setattr(self, "_color_idx", int(cb.get_active_id() or 4)))
        row_col.pack_end(col_cb, True, True, 0)
        box.pack_start(row_col, False, False, 0)

        # Fill Interior & Style
        row_fi = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_fi.pack_start(Gtk.Label(label="vsf_interior:", xalign=0), False, False, 0)
        fi_cb = Gtk.ComboBoxText()
        for k, nm in FILL_INTERIOR_NAMES.items():
            fi_cb.append(str(k), f"{k}: {nm}")
        fi_cb.set_active_id(str(self._fill_interior))
        fi_cb.connect("changed", lambda cb: setattr(self, "_fill_interior", int(cb.get_active_id() or 1)))
        row_fi.pack_end(fi_cb, True, True, 0)
        box.pack_start(row_fi, False, False, 0)

        row_fs = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_fs.pack_start(Gtk.Label(label="vsf_style (1..24):", xalign=0), False, False, 0)
        fs_spin = Gtk.SpinButton.new_with_range(1, 24, 1)
        fs_spin.set_value(self._fill_style)
        fs_spin.connect("value-changed", lambda sp: setattr(self, "_fill_style", int(sp.get_value())))
        row_fs.pack_end(fs_spin, False, False, 0)
        box.pack_start(row_fs, False, False, 0)

        chk_perim = Gtk.CheckButton(label="vsf_perimeter (draw fill outline)")
        chk_perim.set_active(bool(self._fill_perimeter))
        chk_perim.connect("toggled", lambda cb: setattr(self, "_fill_perimeter", 1 if cb.get_active() else 0))
        box.pack_start(chk_perim, False, False, 0)

        # Line Style, Width, End Style
        row_lt = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_lt.pack_start(Gtk.Label(label="vsl_type:", xalign=0), False, False, 0)
        lt_cb = Gtk.ComboBoxText()
        for sid, snm in ((1, "1: Solid"), (2, "2: Long Dash"), (3, "3: Dot"), (4, "4: Dash-Dot"), (5, "5: Dash"), (6, "6: Dash-Dot-Dot")):
            lt_cb.append(str(sid), snm)
        lt_cb.set_active_id(str(self._line_type))
        lt_cb.connect("changed", lambda cb: setattr(self, "_line_type", int(cb.get_active_id() or 1)))
        row_lt.pack_end(lt_cb, True, True, 0)
        box.pack_start(row_lt, False, False, 0)

        row_lw = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_lw.pack_start(Gtk.Label(label="vsl_width (odd):", xalign=0), False, False, 0)
        lw_spin = Gtk.SpinButton.new_with_range(1, 15, 2)
        lw_spin.set_value(self._line_width)
        lw_spin.connect("value-changed", lambda sp: setattr(self, "_line_width", int(sp.get_value())))
        row_lw.pack_end(lw_spin, False, False, 0)
        box.pack_start(row_lw, False, False, 0)

        row_le = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_le.pack_start(Gtk.Label(label="vsl_ends:", xalign=0), False, False, 0)
        le_cb = Gtk.ComboBoxText()
        for eid, enm in ((VDI_LE_SQUARED, "0: Squared"), (VDI_LE_ARROWED, "1: Arrowed"), (VDI_LE_ROUNDED, "2: Rounded")):
            le_cb.append(str(eid), enm)
        le_cb.set_active_id(str(self._line_end))
        le_cb.connect("changed", lambda cb: setattr(self, "_line_end", int(cb.get_active_id() or 0)))
        row_le.pack_end(le_cb, True, True, 0)
        box.pack_start(row_le, False, False, 0)

        # GDOS Text Entry, Charset Font ID, Strike Size, Effects & Rotation
        box.pack_start(Gtk.Separator(), False, False, 2)
        row_txt = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._text_entry = Gtk.Entry()
        self._text_entry.set_text("GEM VDI 3.1")
        self._text_entry.set_placeholder_text("Text for v_gtext tool...")
        row_txt.pack_start(self._text_entry, True, True, 0)
        btn_chars = Gtk.Button(label="Chars...")
        btn_chars.set_tooltip_text("Open 3-Tab GEM Appendix A Character Map (International | Symbol 128 | Wombats 129/131)")
        btn_chars.connect("clicked", self._on_open_charset_picker)
        row_txt.pack_end(btn_chars, False, False, 0)
        box.pack_start(row_txt, False, False, 0)

        row_fid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_fid.pack_start(Gtk.Label(label="vst_font:", xalign=0), False, False, 0)
        self._font_cb = Gtk.ComboBoxText()
        for fid_v, fid_lbl in (
            (1, "[1] GEM International"),
            (128, "[128] GEM Symbol (Math)"),
            (129, "[129] GEM Wombats (Dingbats)"),
        ):
            self._font_cb.append(str(fid_v), fid_lbl)
        self._font_cb.set_active_id("1")
        self._font_cb.connect("changed", lambda cb: setattr(self, "_text_font", int(cb.get_active_id() or 1)))
        row_fid.pack_end(self._font_cb, True, True, 0)
        box.pack_start(row_fid, False, False, 0)

        row_th = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_th.pack_start(Gtk.Label(label="Strike Height:", xalign=0), False, False, 0)
        th_cb = Gtk.ComboBoxText()
        for hv, hlbl in ((6, "6px GEM Mini"), (8, "8px GEM System"), (16, "16px GEM High-Res")):
            th_cb.append(str(hv), hlbl)
        th_cb.set_active_id(str(self._text_height))
        th_cb.connect("changed", lambda cb: setattr(self, "_text_height", int(cb.get_active_id() or 8)))
        row_th.pack_end(th_cb, True, True, 0)
        box.pack_start(row_th, False, False, 0)

        eff_grid = Gtk.Grid(column_spacing=6, row_spacing=2)
        for i, (bit, lbl) in enumerate((
            (VDI_TF_THICKENED, "Bold"),
            (VDI_TF_LIGHT, "Light"),
            (VDI_TF_SKEWED, "Skew"),
            (VDI_TF_UNDERLINED, "Underline"),
            (VDI_TF_OUTLINED, "Outline"),
        )):
            chk = Gtk.CheckButton(label=lbl)
            chk.connect("toggled", self._on_effect_toggled, bit)
            eff_grid.attach(chk, i % 2, i // 2, 1, 1)
        box.pack_start(eff_grid, False, False, 0)

        row_rot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_rot.pack_start(Gtk.Label(label="vst_rotation:", xalign=0), False, False, 0)
        rot_cb = Gtk.ComboBoxText()
        for deg in (0, 900, 1800, 2700):
            rot_cb.append(str(deg), f"{deg // 10} deg")
        rot_cb.set_active_id("0")
        rot_cb.connect("changed", lambda cb: setattr(self, "_text_rotation", int(cb.get_active_id() or 0)))
        row_rot.pack_end(rot_cb, True, True, 0)
        box.pack_start(row_rot, False, False, 0)

        btn_fnt = Gtk.Button(label="Load GDOS .FNT / .VGA Font...")
        btn_fnt.connect("clicked", self._on_load_font_dialog)
        box.pack_start(btn_fnt, False, False, 2)

        sc.add(box)
        return sc

    def _build_stepper_tab(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)

        self._step_lbl = Gtk.Label(label="Opcode Stepper: All", xalign=0)
        box.pack_start(self._step_lbl, False, False, 0)

        self._step_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, max(1, len(self.cmd_list)), 1)
        self._step_scale.set_digits(0)
        self._step_scale.set_value(len(self.cmd_list))
        self._step_scale.connect("value-changed", self._on_step_changed)
        box.pack_start(self._step_scale, False, False, 0)

        self._cmd_store = Gtk.ListStore(int, str, str)
        tv = Gtk.TreeView(model=self._cmd_store)
        for i, col_title in enumerate(("#", "Opcode", "Summary")):
            r = Gtk.CellRendererText()
            c = Gtk.TreeViewColumn(col_title, r, text=i)
            tv.append_column(c)
        self._cmd_tree = tv

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        sc.add(tv)
        box.pack_start(sc, True, True, 0)

        btn_del = Gtk.Button(label="Delete Selected Command")
        btn_del.connect("clicked", self._on_delete_selected_cmd)
        box.pack_end(btn_del, False, False, 0)
        return box

    def _build_workstation_tab(self) -> Gtk.Widget:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._wk_buf = tv.get_buffer()
        sc.add(tv)
        return sc

    # ---- Signal Handlers ----

    def _on_open_pt_aes_window(self, *_args: Any) -> None:
        if self._on_open_aes_vdi_pt is not None:
            self._on_open_aes_vdi_pt("vdi")
            return
        from .gem_aes_vdi_wm import open_aes_vdi_presentation_window

        open_aes_vdi_presentation_window(app_id="vdi", on_status=self._emit_status)
        self._emit_status("Opened GEM VDI's dedicated Presentation Team C99 AES + VDI 3.1 window.")

    def _on_tool_toggled(self, btn: Gtk.RadioButton, tool_id: str) -> None:
        if btn.get_active():
            self._active_tool = tool_id
            self._emit_status(f"Active VDI tool: {tool_id}")

    def _on_effect_toggled(self, btn: Gtk.CheckButton, bit: int) -> None:
        if btn.get_active():
            self._text_effects |= bit
        else:
            self._text_effects &= ~bit

    def _on_preset_changed(self, cb: Gtk.ComboBoxText) -> None:
        pid = cb.get_active_id()
        if pid:
            self._imported_meta_bytes = None
            self._step_limit = None
            self.cmd_list.replace_all(build_preset_commands(pid))
            self._rerender()

    def _on_driver_view_changed(self, cb: Gtk.ComboBoxText) -> None:
        self._driver_view = cb.get_active_id() or "screen"
        self._rerender()

    def _on_toggle_grid(self, btn: Gtk.ToggleButton) -> None:
        self._show_grid = bool(btn.get_active())
        self._canvas.queue_draw()

    def _on_step_changed(self, scale: Gtk.Scale) -> None:
        val = int(scale.get_value())
        total = len(self.cmd_list)
        self._step_limit = None if val >= total else val
        self._step_lbl.set_text(f"Opcode Stepper: {val} / {total}")
        self._rerender(sync_stepper=False)

    def _on_delete_selected_cmd(self, _btn: Gtk.Button) -> None:
        sel = self._cmd_tree.get_selection()
        model, it = sel.get_selected()
        if it is not None:
            idx = int(model.get_value(it, 0))
            self.cmd_list.delete_at(idx)
            self._step_limit = None
            self._rerender()

    def _on_open_charset_picker(self, _btn: Gtk.Button) -> None:
        from .gem_charset_picker import open_charset_picker_dialog
        from .gem_formats.artline_charsets import charset_for_font_id

        def _insert(ch: str, fid: int, _code: int) -> None:
            pos = self._text_entry.get_position()
            cur = self._text_entry.get_text()
            self._text_entry.set_text(cur[:pos] + ch + cur[pos:])
            self._text_entry.set_position(pos + len(ch))
            self._emit_status(f"Inserted glyph {ch!r} (Font ID {fid})")

        open_charset_picker_dialog(
            self.widget.get_toplevel(),
            on_insert=_insert,
            initial_charset=charset_for_font_id(self._text_font),
        )

    def _on_load_font_dialog(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Load Uncompressed GDOS Bitmap Font (.FNT/.VGA/.EGA)",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        resp = dlg.run()
        fn = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and fn:
            fp = Path(fn)
            try:
                eng = GemVdiEngine()
                fid = eng.load_gdos_font(fp)
                self._loaded_gdos_fonts.append(fp)
                self._text_font = fid
                self._emit_status(f"Loaded GDOS font '{fp.name}' -> font_id={fid}")
                self._rerender()
            except Exception as exc:
                self._emit_status(f"GDOS font load failed: {exc}")

    def _on_open_gem_dialog(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Replay 0xFFFF .GEM Metafile Through C99 VDI",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("GEM VDI Metafiles (*.gem)")
        flt.add_pattern("*.gem")
        flt.add_pattern("*.GEM")
        dlg.add_filter(flt)
        resp = dlg.run()
        fn = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and fn:
            self.replay_metafile_path(Path(fn))

    # ---- Public Studio Operations ----

    def undo(self) -> None:
        if self.cmd_list.undo():
            self._step_limit = None
            self._rerender()

    def redo(self) -> None:
        if self.cmd_list.redo():
            self._step_limit = None
            self._rerender()

    def clear_canvas(self) -> None:
        self._imported_meta_bytes = None
        self._step_limit = None
        self.cmd_list.replace_all([{"op": "v_clrwk"}])
        self._rerender()

    def replay_metafile_path(self, path: Path) -> int:
        raw = path.read_bytes()
        if self._driver_view == "gpu_rtl":
            from .gem_gpu_rtl import GemGpuRtlEngine

            if self._gpu_rtl_eng is None:
                self._gpu_rtl_eng = GemGpuRtlEngine(self._canvas_w, self._canvas_h)
            else:
                self._gpu_rtl_eng.reset()
            self._gpu_rtl_eng.replay_metafile(raw, scale_to_canvas=True)
            self._gpu_rtl_eng.set_cursor(self._cursor_rc[0], self._cursor_rc[1], True)
            self._imported_meta_bytes = raw
            self._last_surface = self._gpu_rtl_eng.to_cairo_surface(include_cursor=True)
            self._last_rtl_telemetry = self._gpu_rtl_eng.telemetry()
            self._last_rtl_sha384 = self._gpu_rtl_eng.framebuffer_sha384(include_cursor=False)
            self._canvas.queue_draw()
            tel = self._last_rtl_telemetry
            self._emit_status(
                f"GEM-G1 RTL DMA replayed {path.name} ({tel['cmds_retired']} cmds | "
                f"{tel['cycles']} cycles | oob={tel['oob_writes']} | sha384={self._last_rtl_sha384[:16]})"
            )
            return int(tel["cmds_retired"])
        eng = GemVdiEngine()
        wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, self._canvas_w, self._canvas_h)
        eng.v_clrwk(wk.handle)
        recs = eng.replay_metafile(wk.handle, raw)
        self._imported_meta_bytes = raw
        self._last_surface = eng.to_cairo_surface(wk.handle)
        sha = eng.framebuffer_sha384(wk.handle)[:16]
        eng.close_workstation(wk.handle)
        self._canvas.queue_draw()
        self._emit_status(f"Replayed {path.name} natively via C99 gem_vdi_replay_metafile ({recs} records | sha384={sha})")
        return recs

    def export_artifact(self, fmt: str = "gem", out_dir: Path | None = None) -> Path:
        dest_dir = out_dir or DEFAULT_VDI_EXPORT_DIR
        dest_dir.mkdir(parents=True, exist_ok=True)
        bundle = self._last_bundle or self.cmd_list.render_all_backends(
            self._canvas_w, self._canvas_h, max_step=self._step_limit, gdos_fonts=self._loaded_gdos_fonts
        )
        if fmt == "gem":
            out = dest_dir / "gem_vdi_studio_plate.gem"
            out.write_bytes(bundle["meta_bytes"])
            self._emit_status(
                f"Exported .GEM ({len(bundle['meta_bytes'])} B, sha384={bundle['meta_sha384'][:12]}) -> {out}"
            )
            return out
        if fmt == "svg":
            out = dest_dir / "gem_vdi_studio_plate.svg"
            out.write_text(bundle["svg_text"], encoding="utf-8")
            self._emit_status(
                f"Exported SVG 1.1 ({len(bundle['svg_text'])} B, sha384={bundle['svg_sha384'][:12]}) -> {out}"
            )
            return out
        out = dest_dir / "gem_vdi_studio_plate.png"
        surf = bundle["prn_surface"] if self._driver_view == "mono" else bundle["fb_surface"]
        surf.write_to_png(str(out))
        sha = hashlib.sha384(out.read_bytes()).hexdigest()[:12]
        self._emit_status(f"Exported PNG ({out.stat().st_size} B, sha384={sha}) -> {out}")
        return out

    def verify_and_report_parity(self) -> dict[str, Any]:
        self._rerender()
        b = self._last_bundle
        exact = bool(b.get("meta_replay_bit_exact", False))
        badge = "BIT-EXACT OK" if exact else "MISMATCH"
        self._emit_status(
            f"Parity [{badge}] | FB={b['fb_sha384'][:12]} == Replay={b['meta_replay_sha384'][:12]} "
            f"| .GEM={len(b['meta_bytes'])}B ({b['meta_replayed_records']} recs) | SVG={len(b['svg_text'])}B"
        )
        return b

    # ---- Coordinate Mapping & Direct Manipulation ----

    def _canvas_transform(self) -> tuple[float, float, float]:
        alloc = self._canvas.get_allocation()
        aw, ah = max(1, alloc.width), max(1, alloc.height)
        scale = min(aw / float(self._canvas_w), ah / float(self._canvas_h))
        ox = (aw - self._canvas_w * scale) * 0.5
        oy = (ah - self._canvas_h * scale) * 0.5
        return scale, ox, oy

    def _widget_to_rc(self, wx: float, wy: float) -> tuple[int, int]:
        scale, ox, oy = self._canvas_transform()
        rx = int(round((wx - ox) / max(1e-6, scale)))
        ry = int(round((wy - oy) / max(1e-6, scale)))
        rx = max(0, min(self._canvas_w - 1, rx))
        ry = max(0, min(self._canvas_h - 1, ry))
        return rx, ry

    def _append_active_attrs(self, cmds: list[dict[str, Any]]) -> None:
        cmds.append({"op": "vswr_mode", "mode": self._wr_mode})
        cmds.append({"op": "vsl_type", "style": self._line_type})
        cmds.append({"op": "vsl_width", "width": self._line_width})
        cmds.append({"op": "vsl_color", "color": self._color_idx})
        cmds.append({"op": "vsl_ends", "beg": VDI_LE_SQUARED, "end": self._line_end})
        cmds.append({"op": "vsf_interior", "interior": self._fill_interior})
        cmds.append({"op": "vsf_style", "style": self._fill_style})
        cmds.append({"op": "vsf_color", "color": self._color_idx})
        cmds.append({"op": "vsf_perimeter", "vis": self._fill_perimeter})
        cmds.append({"op": "vsm_color", "color": self._color_idx})
        cmds.append({"op": "vst_font", "font": self._text_font})
        cmds.append({"op": "vst_height", "height": self._text_height})
        cmds.append({"op": "vst_color", "color": self._color_idx})
        cmds.append({"op": "vst_effects", "effects": self._text_effects})
        cmds.append({"op": "vst_rotation", "angle": self._text_rotation})

    def _on_canvas_press(self, _widget: Gtk.Widget, ev: Gdk.EventButton) -> bool:
        if ev.button != 1:
            return False
        rx, ry = self._widget_to_rc(ev.x, ev.y)
        self._cursor_rc = (rx, ry)
        if self._active_tool == "inspect":
            eng = GemVdiEngine()
            wk = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, self._canvas_w, self._canvas_h)
            self.cmd_list.execute_on(eng, wk.handle, max_step=self._step_limit)
            pel, idx = eng.v_get_pixel(wk.handle, rx, ry)
            eng.close_workstation(wk.handle)
            self._emit_status(f"v_get_pixel({rx}, {ry}) -> pel=0x{pel:04x} index={idx} ({GEM_VDI_PALETTE_NAMES[idx % 16]})")
            return True
        if self._active_tool in ("pmarker", "gtext", "contour"):
            new_cmds = self.cmd_list.commands
            self._append_active_attrs(new_cmds)
            if self._active_tool == "pmarker":
                new_cmds.append({"op": "v_pmarker", "points": [[rx, ry]]})
            elif self._active_tool == "gtext":
                txt = self._text_entry.get_text().strip() or "GEM VDI"
                if any(ord(c) >= 128 for c in txt):
                    new_cmds.append({"op": "v_gtext_unicode", "x": rx, "y": ry, "text": txt, "base_font_id": self._text_font})
                else:
                    new_cmds.append({"op": "v_gtext", "x": rx, "y": ry, "text": txt})
            else:
                new_cmds.append({"op": "v_contourfill", "x": rx, "y": ry, "index": -1})
            self.cmd_list.replace_all(new_cmds)
            self._step_limit = None
            self._rerender()
            return True
        self._drag_start = (rx, ry)
        self._drag_cur = (rx, ry)
        self._canvas.queue_draw()
        return True

    def _on_canvas_motion(self, _widget: Gtk.Widget, ev: Gdk.EventMotion) -> bool:
        rx, ry = self._widget_to_rc(ev.x, ev.y)
        self._cursor_rc = (rx, ry)
        if self._driver_view == "gpu_rtl" and self._gpu_rtl_eng is not None:
            self._gpu_rtl_eng.set_cursor(rx, ry, True)
            self._last_surface = self._gpu_rtl_eng.to_cairo_surface(include_cursor=True)
            self._canvas.queue_draw()
        if self._drag_start is not None:
            self._drag_cur = (rx, ry)
            self._canvas.queue_draw()
        return True

    def _on_canvas_release(self, _widget: Gtk.Widget, ev: Gdk.EventButton) -> bool:
        if ev.button != 1 or self._drag_start is None:
            return False
        x0, y0 = self._drag_start
        x1, y1 = self._widget_to_rc(ev.x, ev.y)
        self._drag_start = None
        self._drag_cur = None
        if abs(x1 - x0) < 2 and abs(y1 - y0) < 2:
            self._canvas.queue_draw()
            return True

        new_cmds = self.cmd_list.commands
        self._append_active_attrs(new_cmds)
        if self._active_tool == "pline":
            new_cmds.append({"op": "v_pline", "points": [[x0, y0], [x1, y1]]})
        elif self._active_tool == "bar":
            new_cmds.append({"op": "v_bar", "x0": min(x0, x1), "y0": min(y0, y1), "x1": max(x0, x1), "y1": max(y0, y1)})
        elif self._active_tool == "rfbox":
            new_cmds.append({"op": "v_rfbox", "x0": min(x0, x1), "y0": min(y0, y1), "x1": max(x0, x1), "y1": max(y0, y1)})
        elif self._active_tool == "circle":
            rad = max(3, int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5))
            new_cmds.append({"op": "v_circle", "xc": x0, "yc": y0, "r": rad})
        elif self._active_tool == "ellipse":
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            new_cmds.append({"op": "v_ellipse", "xc": cx, "yc": cy, "xrad": max(2, abs(x1 - x0) // 2), "yrad": max(2, abs(y1 - y0) // 2)})
        elif self._active_tool == "pieslice":
            rad = max(4, int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5))
            new_cmds.append({"op": "v_pieslice", "xc": x0, "yc": y0, "r": rad, "sang": 150, "eang": 1500})
        elif self._active_tool == "bez":
            mx, my = (x0 + x1) // 2, (y0 + y1) // 2
            dx, dy = (x1 - x0) // 3, (y1 - y0) // 3
            new_cmds.append({
                "op": "v_bez",
                "points": [[x0, y0], [mx - dy, my + dx], [mx + dy, my - dx], [x1, y1]],
                "bezarr": [1, 0, 0, 0],
            })
        elif self._active_tool == "clip":
            new_cmds.append({"op": "vs_clip", "enabled": True, "x0": min(x0, x1), "y0": min(y0, y1), "x1": max(x0, x1), "y1": max(y0, y1)})

        self.cmd_list.replace_all(new_cmds)
        self._step_limit = None
        self._rerender()
        return True

    # ---- Rendering & Inspector Sync ----

    def _rerender(self, *, sync_stepper: bool = True) -> None:
        if self._imported_meta_bytes is None:
            bundle = self.cmd_list.render_all_backends(
                self._canvas_w,
                self._canvas_h,
                max_step=self._step_limit,
                gdos_fonts=self._loaded_gdos_fonts,
                enable_charset_fonts=True,
            )
            self._last_bundle = bundle
            if self._driver_view == "gpu_rtl":
                from .gem_gpu_rtl import GemGpuRtlEngine, is_gpu_rtl_available

                if is_gpu_rtl_available():
                    if self._gpu_rtl_eng is None:
                        self._gpu_rtl_eng = GemGpuRtlEngine(self._canvas_w, self._canvas_h)
                    else:
                        self._gpu_rtl_eng.reset()
                    self._gpu_rtl_eng.execute_command_dicts(self.cmd_list.commands, max_step=self._step_limit)
                    self._gpu_rtl_eng.set_cursor(self._cursor_rc[0], self._cursor_rc[1], True)
                    self._last_surface = self._gpu_rtl_eng.to_cairo_surface(include_cursor=True)
                    self._last_rtl_telemetry = self._gpu_rtl_eng.telemetry()
                    self._last_rtl_sha384 = self._gpu_rtl_eng.framebuffer_sha384(include_cursor=False)
                else:
                    self._last_surface = bundle["fb_surface"]
                    self._last_rtl_telemetry = {}
                    self._last_rtl_sha384 = ""
            else:
                self._last_surface = bundle["prn_surface"] if self._driver_view == "mono" else bundle["fb_surface"]
            self._sync_inspector(bundle, sync_stepper=sync_stepper)
        self._btn_undo.set_sensitive(self.cmd_list.can_undo())
        self._btn_redo.set_sensitive(self.cmd_list.can_redo())
        self._canvas.queue_draw()

    def _sync_inspector(self, b: dict[str, Any], *, sync_stepper: bool) -> None:
        total = len(self.cmd_list)
        if sync_stepper:
            self._step_scale.set_range(0, max(1, total))
            self._step_scale.set_value(total if self._step_limit is None else self._step_limit)
            self._step_lbl.set_text(f"Opcode Stepper: {b['commands_executed']} / {total}")

        self._cmd_store.clear()
        for idx, cmd in enumerate(self.cmd_list.commands):
            op = str(cmd.get("op", ""))
            summary = ", ".join(f"{k}={v}" for k, v in cmd.items() if k != "op")[:48]
            self._cmd_store.append([idx, op, summary])

        st = b["fb_stats"]
        wo0 = b["work_out_std"]
        wo1 = b["work_out_ext"]
        fonts_txt = "\n".join(f"  [{f['index']}] id={f['font_id']} {f['name']}" for f in b["fonts"])
        parity = "BIT-EXACT (100%)" if b["meta_replay_bit_exact"] else "DIFFERS"
        info = (
            f"Contract : {GEM_VDI_CONTRACT}\n"
            f"Canvas   : {b['width']}x{b['height']} RC ({wo1[4]} planes)\n"
            f"GDPs     : {wo0[14]} | Patterns: {wo0[11]} | Hatches: {wo0[12]}\n"
            f"Bezier   : enabled={wo1[28]} | ContourFill={wo1[7]}\n"
            f"Clip On  : {wo1[19]} [{wo1[45]},{wo1[46]}..{wo1[47]},{wo1[48]}]\n\n"
            f"--- LIVE TELEMETRY ---\n"
            f"Opcodes  : {st['opcodes_executed']}\n"
            f"Spans    : {st['spans_drawn']}\n"
            f"Pixels   : {st['pixels_drawn']}\n"
            f"Clipped  : {st['clipped_rejects']}\n\n"
            f"--- 4-BACKEND SHA-384 ---\n"
            f"[1]  FB ARGB32 : {b['fb_sha384'][:16]}\n"
            f"[21] 1-Bit PRN : {b['prn_sha384'][:16]}\n"
            f"[31] .GEM v400 : {b['meta_sha384'][:16]} ({len(b['meta_bytes'])} B)\n"
            f"     Replay    : {b['meta_replay_sha384'][:16]} [{parity}]\n"
            f"[41] SVG 1.1   : {b['svg_sha384'][:16]} ({len(b['svg_text'])} B)\n\n"
            f"--- LOADED GDOS FONTS ({len(b['fonts'])}) ---\n"
            f"{fonts_txt}\n"
        )
        if self._driver_view == "gpu_rtl" and self._last_rtl_telemetry:
            rt = self._last_rtl_telemetry
            info += (
                f"\n--- GEM-G1 SV RTL GPU (DEV 71) ---\n"
                f"Magic    : {rt['magic']} | ABI {rt['abi_version']} | CMask {rt['constitutional_mask']}\n"
                f"Cycles   : {rt['cycles']} | Cmds: {rt['cmds_retired']} | Blits: {rt['blits_done']}\n"
                f"Pixels   : {rt['pixels_written']} | Spans: {rt['spans_emitted']} | Clips: {rt['clipped_rejects']}\n"
                f"OOB Guard: {rt['oob_writes']} violations | HW Cursor: ({rt['cursor_x']},{rt['cursor_y']})\n"
                f"RTL SHA  : {self._last_rtl_sha384[:16]}\n"
            )
        self._wk_buf.set_text(info)
        if self._driver_view == "gpu_rtl" and self._last_rtl_telemetry:
            rt = self._last_rtl_telemetry
            self._emit_status(
                f"GEM-G1 SV RTL [Dev 71] | cycles={rt['cycles']} cmds={rt['cmds_retired']} "
                f"px={rt['pixels_written']} oob={rt['oob_writes']} | RTL={self._last_rtl_sha384[:12]}"
            )
        else:
            self._emit_status(
                f"C99 libgem_vdi | ops={st['opcodes_executed']} spans={st['spans_drawn']} "
                f"px={st['pixels_drawn']} | .GEM replay={parity} | FB={b['fb_sha384'][:12]}"
            )

    def _on_canvas_draw(self, _widget: Gtk.Widget, cr: cairo.Context) -> bool:
        alloc = self._canvas.get_allocation()
        aw, ah = max(1, alloc.width), max(1, alloc.height)
        cr.set_source_rgb(0.06, 0.065, 0.085)
        cr.rectangle(0, 0, aw, ah)
        cr.fill()

        scale, ox, oy = self._canvas_transform()
        if self._last_surface is not None:
            cr.save()
            cr.translate(ox, oy)
            cr.scale(scale, scale)
            pat = cairo.SurfacePattern(self._last_surface)
            pat.set_filter(cairo.FILTER_NEAREST)
            cr.set_source(pat)
            cr.rectangle(0, 0, self._canvas_w, self._canvas_h)
            cr.fill()

            if self._show_grid:
                cr.set_source_rgba(0.45, 0.65, 0.95, 0.22)
                cr.set_line_width(1.0 / max(1e-6, scale))
                for gx in range(0, self._canvas_w + 1, 16):
                    cr.move_to(gx, 0)
                    cr.line_to(gx, self._canvas_h)
                for gy in range(0, self._canvas_h + 1, 16):
                    cr.move_to(0, gy)
                    cr.line_to(self._canvas_w, gy)
                cr.stroke()

            # Rubber-band drag preview
            if self._drag_start is not None and self._drag_cur is not None:
                x0, y0 = self._drag_start
                x1, y1 = self._drag_cur
                cr.set_source_rgba(0.95, 0.28, 0.62, 0.92)
                cr.set_line_width(1.5 / max(1e-6, scale))
                cr.set_dash([4.0, 3.0])
                if self._active_tool in ("pline", "bez"):
                    cr.move_to(x0, y0)
                    cr.line_to(x1, y1)
                elif self._active_tool in ("circle", "pieslice"):
                    rad = max(2.0, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
                    cr.arc(x0, y0, rad, 0.0, 6.2831853)
                else:
                    cr.rectangle(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
                cr.stroke()
            cr.restore()
        return False


def launch_gem_vdi_studio(*, initial_preset: str = "dri_showcase") -> int:
    """Open standalone GEM VDI Studio GTK3 window."""
    provider = Gtk.CssProvider()
    provider.load_from_data(VDI_STUDIO_CSS.encode("utf-8"))
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
    win = Gtk.Window(title="Nuclide Research ||| GEM VDI 3.1 Studio")
    win.set_default_size(1160, 680)
    view = GemVdiStudioView(initial_preset=initial_preset)
    win.add(view.widget)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0


__all__ = [
    "DEFAULT_VDI_EXPORT_DIR",
    "GemVdiStudioView",
    "VDI_STUDIO_CSS",
    "VDI_TOOLS",
    "launch_gem_vdi_studio",
]
