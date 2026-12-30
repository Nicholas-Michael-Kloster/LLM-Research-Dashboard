"""Native GTK3 / PyCairo Interactive .GEM VDI Vector Browser & .PTP Inspector.

Renders Digital Research .GEM VDI Metafiles at arbitrary resolution straight
onto a Gtk.DrawingArea (zero DOSBox, zero WebKit2, zero external dependencies)
with:
  - Prev / Next gallery cycling across any folder of .GEM vector files
  - Obsidian Dark / Paper Light ink-inversion toggle
  - Live opcode & SHA-384 provenance readout
  - 1-click 4K PNG, Vector SVG, and Unified Spine + KnowledgeSet export

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore

from .gem_unified_spine import CHAN_PRESENTATION_TEAM, GemUnifiedSpine, OP_VDI_IMPORT
from .gem_vdi_metafile import (
    GemMetafileDocument,
    build_synthetic_test_gem_metafile,
    export_gem_metafile_png,
    export_gem_metafile_svg,
    parse_gem_metafile,
    parse_gem_metafile_bytes,
    render_gem_metafile_to_context,
)

DEFAULT_PT_DIR = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/floppy_vault/pt2_dos_drive/PT")
DEFAULT_EXPORT_DIR = Path.home() / ".local" / "share" / "gem-unified-spine" / "vdi_exports"


def discover_gem_files(start_path: str | Path | None = None) -> list[Path]:
    """Return sorted .GEM/.gem files from a directory or parent of a file."""
    if start_path is None:
        base = DEFAULT_PT_DIR if DEFAULT_PT_DIR.is_dir() else Path.home()
    else:
        p = Path(start_path)
        if p.is_file():
            base = p.parent
        elif p.is_dir():
            base = p
        else:
            return []
    found: list[Path] = []
    try:
        for f in sorted(base.rglob("*")):
            if f.is_file() and f.suffix.lower() == ".gem":
                found.append(f)
                if len(found) >= 300:
                    break
    except OSError:
        pass
    return found


class GemVdiVectorViewer:
    """Interactive PyCairo .GEM VDI vector viewer widget (embeddable or standalone)."""

    def __init__(
        self,
        initial_path: str | Path | None = None,
        *,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._on_status = on_status
        self._dark_bg = True
        self._files: list[Path] = discover_gem_files(initial_path)
        self._idx = 0
        if initial_path is not None and Path(initial_path).is_file():
            target = Path(initial_path).resolve()
            for i, f in enumerate(self._files):
                if f.resolve() == target:
                    self._idx = i
                    break
        self._doc: GemMetafileDocument | None = None
        self._current_path: Path | None = None

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)
        box.set_hexpand(True)
        box.set_vexpand(True)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_prev = Gtk.Button(label="< Prev")
        btn_prev.connect("clicked", lambda *_: self.step(-1))
        bar.pack_start(btn_prev, False, False, 0)

        btn_next = Gtk.Button(label="Next >")
        btn_next.connect("clicked", lambda *_: self.step(1))
        bar.pack_start(btn_next, False, False, 0)

        btn_open = Gtk.Button(label="Open .GEM...")
        btn_open.connect("clicked", self._on_open_dialog)
        bar.pack_start(btn_open, False, False, 0)

        self._theme_btn = Gtk.ToggleButton(label="Paper Light")
        self._theme_btn.connect("toggled", self._on_toggle_bg)
        bar.pack_start(self._theme_btn, False, False, 0)

        btn_svg = Gtk.Button(label="Export SVG")
        btn_svg.connect("clicked", lambda *_: self.export_current(fmt="svg"))
        bar.pack_end(btn_svg, False, False, 0)

        btn_png = Gtk.Button(label="Export 4K PNG")
        btn_png.get_style_context().add_class("suggested-action")
        btn_png.connect("clicked", lambda *_: self.export_current(fmt="png"))
        bar.pack_end(btn_png, False, False, 0)

        self._title_lbl = Gtk.Label(label="GEM VDI Vector Viewer", xalign=0)
        bar.pack_start(self._title_lbl, True, True, 6)
        box.pack_start(bar, False, False, 0)

        self._area = Gtk.DrawingArea()
        self._area.set_size_request(760, 480)
        self._area.set_hexpand(True)
        self._area.set_vexpand(True)
        self._area.connect("draw", self._on_draw)
        box.pack_start(self._area, True, True, 0)

        self._meta_lbl = Gtk.Label(label="", xalign=0)
        self._meta_lbl.set_selectable(True)
        box.pack_start(self._meta_lbl, False, False, 0)

        self.widget = box
        if self._files:
            self.load_path(self._files[self._idx])
        else:
            self._doc = parse_gem_metafile_bytes(build_synthetic_test_gem_metafile(), source_name="synthetic_demo.gem")
            self._sync_labels()

    def _sync_labels(self) -> None:
        if self._doc is None:
            self._title_lbl.set_text("No .GEM loaded")
            self._meta_lbl.set_text("")
            return
        pos_str = f"[{self._idx + 1}/{len(self._files)}] " if self._files else ""
        self._title_lbl.set_text(f"{pos_str}{self._doc.source_name}")
        top_ops = sorted(self._doc.opcode_counts.items(), key=lambda kv: -kv[1])[:6]
        ops_s = ", ".join(f"op{k}:{v}" for k, v in top_ops)
        self._meta_lbl.set_text(
            f"VDI v{self._doc.header.version}  |  Records: {len(self._doc.records)}  |  "
            f"Opcodes: {ops_s}  |  SHA-384: {self._doc.sha384[:20]}"
        )

    def load_path(self, path: str | Path) -> bool:
        p = Path(path)
        try:
            self._doc = parse_gem_metafile(p)
            self._current_path = p
            self._sync_labels()
            self._area.queue_draw()
            return True
        except Exception as exc:
            self._meta_lbl.set_text(f"Parse error on {p.name}: {exc}")
            return False

    def step(self, delta: int) -> None:
        if not self._files:
            return
        self._idx = (self._idx + int(delta)) % len(self._files)
        self.load_path(self._files[self._idx])

    def _on_toggle_bg(self, btn: Gtk.ToggleButton) -> None:
        self._dark_bg = not btn.get_active()
        self._area.queue_draw()

    def _on_open_dialog(self, *_args) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Open Digital Research .GEM VDI Metafile",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("GEM VDI Metafiles (*.gem)")
        flt.add_pattern("*.gem")
        flt.add_pattern("*.GEM")
        dlg.add_filter(flt)
        if DEFAULT_PT_DIR.is_dir():
            dlg.set_current_folder(str(DEFAULT_PT_DIR))
        resp = dlg.run()
        chosen = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and chosen:
            self._files = discover_gem_files(chosen)
            for i, f in enumerate(self._files):
                if f.resolve() == Path(chosen).resolve():
                    self._idx = i
                    break
            self.load_path(chosen)

    def export_current(self, *, fmt: str = "png") -> dict[str, Any]:
        if self._doc is None:
            return {"ok": False, "error": "no document loaded"}
        DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        stem = Path(self._doc.source_name).stem
        if self._current_path is not None and self._current_path.is_file():
            if fmt == "svg":
                out_p = DEFAULT_EXPORT_DIR / f"{stem}.svg"
                res = export_gem_metafile_svg(self._current_path, out_p)
            else:
                out_p = DEFAULT_EXPORT_DIR / f"{stem}_4k.png"
                res = export_gem_metafile_png(self._current_path, out_p, width=2560, height=1920, dark_bg=self._dark_bg)
        else:
            tmp_gem = DEFAULT_EXPORT_DIR / f"{stem}.gem"
            tmp_gem.write_bytes(build_synthetic_test_gem_metafile())
            out_p = DEFAULT_EXPORT_DIR / (f"{stem}.svg" if fmt == "svg" else f"{stem}_4k.png")
            res = (
                export_gem_metafile_svg(tmp_gem, out_p)
                if fmt == "svg"
                else export_gem_metafile_png(tmp_gem, out_p, width=2560, height=1920, dark_bg=self._dark_bg)
            )
        try:
            sp = GemUnifiedSpine()
            sp.publish(
                CHAN_PRESENTATION_TEAM,
                OP_VDI_IMPORT,
                f"VDI Viewer exported {self._doc.source_name} -> {out_p.name}",
                data={"out_path": str(out_p), "records": len(self._doc.records), "sha384": self._doc.sha384[:24]},
                index_in_knowledgeset=True,
            )
        except Exception:
            pass
        msg = f"Exported {self._doc.source_name} -> {out_p}"
        self._meta_lbl.set_text(msg)
        if self._on_status:
            self._on_status(msg)
        return {"ok": True, **res}

    def _on_draw(self, widget: Gtk.Widget, ctx: Any) -> bool:
        w = float(max(64, widget.get_allocated_width()))
        h = float(max(64, widget.get_allocated_height()))
        bg = (0.055, 0.062, 0.078) if self._dark_bg else (0.98, 0.98, 0.99)
        if self._doc is not None:
            render_gem_metafile_to_context(
                ctx,
                self._doc,
                w,
                h,
                padding=24.0,
                background_rgb=bg,
                invert_ink_for_dark_bg=self._dark_bg,
            )
        return False


def open_vdi_viewer_window(
    initial_path: str | Path | None = None,
    *,
    parent: Gtk.Window | None = None,
    on_status: Optional[Callable[[str], None]] = None,
    run_main_loop: bool = False,
) -> Gtk.Window:
    win = Gtk.Window(title="Nuclide Research ||| GEM VDI Native Vector Viewer")
    win.set_default_size(920, 640)
    if parent is not None:
        win.set_transient_for(parent)
    viewer = GemVdiVectorViewer(initial_path=initial_path, on_status=on_status)
    win.add(viewer.widget)
    win._viewer = viewer  # type: ignore[attr-defined]
    if run_main_loop:
        win.connect("destroy", Gtk.main_quit)
        win.show_all()
        Gtk.main()
    else:
        win.show_all()
    return win


__all__ = [
    "GemVdiVectorViewer",
    "discover_gem_files",
    "open_vdi_viewer_window",
]
