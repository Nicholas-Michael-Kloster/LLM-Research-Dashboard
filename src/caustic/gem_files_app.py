"""Native GEM Files Manager (GNOME Files / Nautilus-inspired GTK3 File Browser).

Provides a full desktop file manager inside GEM with:
  - Sidebar locations: Home, Starred, Network, Trash, Documents, Music, Videos,
    Pictures, Downloads, plus live mounted volumes under /media and /mnt.
  - Navigation toolbar: Back, Forward, Up, Refresh, Search, Hidden toggle,
    Icon Grid vs List View toggle, New Folder, Open in Terminal, Open in Host Files.
  - Persistent Starred paths (~/.local/share/caustic/starred_files.json).
  - Test-safe external launch guard (PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH).
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable

FILES_APP_CSS = """
.gem-files-sidebar {
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
    padding: 8px 6px;
}
.gem-files-nav-btn {
    padding: 7px 10px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-files-nav-btn:hover {
    background: alpha(@theme_fg_color, 0.08);
}
.gem-files-nav-active {
    background: alpha(#EC4899, 0.16);
    border-color: alpha(#EC4899, 0.36);
    font-weight: 700;
}
.gem-files-toolbar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.11);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-files-tile {
    padding: 10px 8px;
    border-radius: 10px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    min-width: 108px;
    min-height: 92px;
}
.gem-files-tile:hover {
    background: alpha(@theme_fg_color, 0.08);
    border-color: alpha(@theme_fg_color, 0.14);
}
.gem-files-tile-selected {
    background: alpha(#EC4899, 0.16);
    border-color: alpha(#EC4899, 0.42);
}
.gem-files-tile-lbl {
    font-size: 11px;
    font-weight: 500;
}
.gem-files-status {
    padding: 5px 12px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.76;
}
"""

STARRED_STORE_PATH = Path.home() / ".local" / "share" / "caustic" / "starred_files.json"


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def load_starred_paths(store_path: Path | None = None) -> list[str]:
    p = store_path or STARRED_STORE_PATH
    try:
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(x) for x in data if isinstance(x, str) and x.strip()]
    except Exception:
        pass
    return []


def save_starred_paths(paths: list[str], store_path: Path | None = None) -> None:
    p = store_path or STARRED_STORE_PATH
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        uniq = list(dict.fromkeys(str(x) for x in paths if str(x).strip()))
        p.write_text(json.dumps(uniq, indent=2), encoding="utf-8")
    except Exception:
        pass


def discover_mounted_volumes() -> list[tuple[str, Path]]:
    """Return user-accessible mounted external volumes under /media and /mnt."""
    vols: list[tuple[str, Path]] = []
    seen: set[str] = set()
    user = os.environ.get("USER") or Path.home().name
    candidates = [Path("/media") / user, Path("/run/media") / user, Path("/mnt")]
    for base in candidates:
        try:
            if base.is_dir():
                for child in sorted(base.iterdir(), key=lambda x: x.name.lower()):
                    if child.is_dir() and str(child) not in seen:
                        seen.add(str(child))
                        vols.append((child.name, child))
        except Exception:
            continue
    return vols


def format_file_size(num_bytes: int) -> str:
    val = float(max(0, int(num_bytes)))
    if val < 1024.0:
        return f"{int(val)} B"
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        val /= 1024.0
        if val < 1024.0 or unit == "PB":
            return f"{val:.1f} {unit}"
    return f"{int(num_bytes)} B"


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _safe_resolve(path: Path) -> Path:
    try:
        return path.resolve()
    except Exception:
        return path


_FILES_ICON_CACHE: dict[tuple[bool, str, int, int], Any] = {}
_FILES_ICON_CACHE_MAX = 64


def _file_accent_group(ext: str) -> tuple[str, tuple[float, float, float]]:
    ext_l = ext.lower()
    if ext_l in (".csv", ".tsv", ".xlsx", ".xls", ".ods"):
        return "sheet", (0.16, 0.68, 0.42)
    if ext_l in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"):
        return "image", (0.93, 0.28, 0.60)
    if ext_l in (".py", ".c", ".h", ".rs", ".js", ".ts", ".sh", ".json", ".toml", ".md"):
        return "code", (0.23, 0.51, 0.96)
    if ext_l in (".pdf", ".doc", ".docx", ".odt"):
        return "doc", (0.86, 0.34, 0.28)
    return "generic", (0.42, 0.48, 0.58)


def _draw_folder_or_file_surface(is_dir: bool, ext: str, *, size: int = 44, scale: int = 1) -> Any:
    import cairo

    sz_i = max(16, int(size))
    sc_i = max(1, int(scale))
    group, col = ("folder", (0.93, 0.31, 0.59)) if is_dir else _file_accent_group(ext)
    cache_key = (bool(is_dir), group, sz_i, sc_i)
    cached = _FILES_ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached

    px = sz_i * sc_i
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
    surf.set_device_scale(float(sc_i), float(sc_i))
    cr = cairo.Context(surf)
    s = float(sz_i)

    if is_dir:
        # Clean GEM Pink folder silhouette matching user's desktop Files palette
        cr.new_path()
        cr.move_to(s * 0.10, s * 0.24)
        cr.line_to(s * 0.38, s * 0.24)
        cr.line_to(s * 0.46, s * 0.33)
        cr.line_to(s * 0.90, s * 0.33)
        cr.line_to(s * 0.90, s * 0.84)
        cr.line_to(s * 0.10, s * 0.84)
        cr.close_path()
        cr.set_source_rgba(0.93, 0.31, 0.59, 0.92)
        cr.fill()
        # Subtle top tab highlight
        cr.rectangle(s * 0.10, s * 0.36, s * 0.80, s * 0.04)
        cr.set_source_rgba(1.0, 0.80, 0.89, 0.36)
        cr.fill()
    else:
        # Document page silhouette with colored corner badge
        cr.new_path()
        cr.move_to(s * 0.18, s * 0.12)
        cr.line_to(s * 0.66, s * 0.12)
        cr.line_to(s * 0.84, s * 0.30)
        cr.line_to(s * 0.84, s * 0.88)
        cr.line_to(s * 0.18, s * 0.88)
        cr.close_path()
        cr.set_source_rgba(0.84, 0.87, 0.93, 0.92)
        cr.fill_preserve()
        cr.set_source_rgba(0.20, 0.24, 0.32, 0.55)
        cr.set_line_width(1.2)
        cr.stroke()

        cr.set_source_rgba(col[0], col[1], col[2], 0.92)
        cr.rectangle(s * 0.25, s * 0.42, s * 0.50, s * 0.10)
        cr.fill()
        cr.set_source_rgba(0.24, 0.28, 0.36, 0.42)
        cr.rectangle(s * 0.25, s * 0.59, s * 0.46, s * 0.05)
        cr.rectangle(s * 0.25, s * 0.70, s * 0.34, s * 0.05)
        cr.fill()
    if len(_FILES_ICON_CACHE) >= _FILES_ICON_CACHE_MAX:
        _FILES_ICON_CACHE.clear()
    _FILES_ICON_CACHE[cache_key] = surf
    return surf


class GemFilesAppView:
    """Native GTK3 Files Manager wired into GEM OS."""

    def __init__(
        self,
        *,
        initial_path: Path | None = None,
        on_open_in_terminal: Callable[[Path], None] | None = None,
        on_open_in_excel: Callable[[Path], None] | None = None,
        starred_store: Path | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, Pango

        self._Gtk = Gtk
        self._Pango = Pango
        self._on_open_in_terminal = on_open_in_terminal
        self._on_open_in_excel = on_open_in_excel
        self._starred_store = starred_store or STARRED_STORE_PATH

        home = Path.home()
        self.current_path: Path = initial_path if (initial_path and initial_path.is_dir()) else home
        self._virtual_mode: str | None = None  # None | "starred" | "network"
        self._history: list[tuple[str | None, Path]] = []
        self._forward: list[tuple[str | None, Path]] = []
        self._show_hidden = False
        self._view_mode = "grid"  # "grid" | "list"
        self._selected_path: Path | None = None
        self._nav_buttons: dict[str, Any] = {}
        self._entries: list[Path] = []
        self._entry_is_dir: dict[Path, bool] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # ---- Left Places Sidebar ----
        side_sw = Gtk.ScrolledWindow()
        side_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        side_sw.set_size_request(196, -1)
        side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        side_box.get_style_context().add_class("gem-files-sidebar")

        def _add_place(key: str, label: str, icon_name: str, callback: Callable[[], None]) -> None:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-files-nav-btn")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            img.set_pixel_size(15)
            lbl = Gtk.Label(label=label, xalign=0)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(img, False, False, 0)
            row.pack_start(lbl, True, True, 0)
            btn.add(row)
            btn.connect("clicked", lambda *_: callback())
            side_box.pack_start(btn, False, False, 0)
            self._nav_buttons[key] = btn

        trash_dir = home / ".local" / "share" / "Trash" / "files"
        _add_place("home", "Home", "user-home-symbolic", lambda: self.navigate_to(home))
        _add_place("starred", "Starred", "starred-symbolic", lambda: self.open_virtual("starred"))
        _add_place("network", "Network", "network-workgroup-symbolic", lambda: self.open_virtual("network"))
        _add_place("trash", "Trash", "user-trash-symbolic", lambda: self.navigate_to(trash_dir, allow_missing=True))
        side_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)

        for slug, lbl, ico in (
            ("Documents", "Documents", "folder-documents-symbolic"),
            ("Music", "Music", "folder-music-symbolic"),
            ("Videos", "Videos", "folder-videos-symbolic"),
            ("Pictures", "Pictures", "folder-pictures-symbolic"),
            ("Downloads", "Downloads", "folder-download-symbolic"),
        ):
            target = home / slug
            _add_place(slug.lower(), lbl, ico, lambda p=target: self.navigate_to(p, allow_missing=True))

        vols = discover_mounted_volumes()
        if vols:
            side_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
            vhdr = Gtk.Label(label="DRIVES & MOUNTS", xalign=0)
            vhdr.set_margin_start(8)
            vhdr.set_margin_top(2)
            vhdr.get_style_context().add_class("gem-os-settings-kicker")
            side_box.pack_start(vhdr, False, False, 0)
            for vname, vpath in vols[:8]:
                _add_place(f"vol:{vname}", vname, "drive-harddisk-symbolic", lambda p=vpath: self.navigate_to(p))

        side_sw.add(side_box)
        self.widget.pack_start(side_sw, False, False, 0)

        # ---- Right Main Content Column ----
        main_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Toolbar
        tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tb.get_style_context().add_class("gem-files-toolbar")

        def _tb_icon_btn(icon_name: str, tip: str, cb: Callable[[], None]) -> Any:
            b = Gtk.Button()
            b.set_can_focus(False)
            b.set_tooltip_text(tip)
            b.get_style_context().add_class("gem-os-seg-btn")
            im = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            im.set_pixel_size(14)
            b.add(im)
            b.connect("clicked", lambda *_: cb())
            return b

        tb.pack_start(_tb_icon_btn("go-previous-symbolic", "Back", self.go_back), False, False, 0)
        tb.pack_start(_tb_icon_btn("go-next-symbolic", "Forward", self.go_forward), False, False, 0)
        tb.pack_start(_tb_icon_btn("go-up-symbolic", "Parent Folder", self.go_up), False, False, 0)

        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.connect("activate", self._on_path_entry_activate)
        tb.pack_start(self.path_entry, True, True, 0)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Filter files...")
        self.search_entry.set_size_request(150, -1)
        self.search_entry.connect("changed", lambda *_: self._render_current_entries())
        tb.pack_start(self.search_entry, False, False, 0)

        self.view_toggle_btn = Gtk.Button(label="List")
        self.view_toggle_btn.set_can_focus(False)
        self.view_toggle_btn.get_style_context().add_class("gem-os-seg-btn")
        self.view_toggle_btn.connect("clicked", lambda *_: self.toggle_view_mode())
        tb.pack_start(self.view_toggle_btn, False, False, 0)

        self.hidden_btn = Gtk.ToggleButton(label=".*")
        self.hidden_btn.set_can_focus(False)
        self.hidden_btn.set_tooltip_text("Show hidden dotfiles")
        self.hidden_btn.get_style_context().add_class("gem-os-seg-btn")
        self.hidden_btn.connect("toggled", self._on_hidden_toggled)
        tb.pack_start(self.hidden_btn, False, False, 0)

        new_dir_btn = Gtk.Button(label="+ Folder")
        new_dir_btn.set_can_focus(False)
        new_dir_btn.get_style_context().add_class("gem-os-seg-btn")
        new_dir_btn.connect("clicked", self._on_new_folder_clicked)
        tb.pack_start(new_dir_btn, False, False, 0)

        term_btn = Gtk.Button(label="Terminal")
        term_btn.set_can_focus(False)
        term_btn.set_tooltip_text("Open current directory in GEM Terminal")
        term_btn.get_style_context().add_class("gem-os-seg-btn")
        term_btn.connect("clicked", lambda *_: self._open_current_in_terminal())
        tb.pack_start(term_btn, False, False, 0)

        main_col.pack_start(tb, False, False, 0)

        # Action strip for selected item
        act_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act_bar.set_border_width(4)
        self.sel_info_lbl = Gtk.Label(label="Select a file or double-click any folder", xalign=0)
        self.sel_info_lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.sel_info_lbl.get_style_context().add_class("gem-os-settings-sub")
        act_bar.pack_start(self.sel_info_lbl, True, True, 6)

        self.open_btn = Gtk.Button(label="Open")
        self.open_btn.set_can_focus(False)
        self.open_btn.get_style_context().add_class("gem-os-seg-btn")
        self.open_btn.connect("clicked", lambda *_: self._selected_path and self.open_item(self._selected_path))
        act_bar.pack_end(self.open_btn, False, False, 0)

        self.star_btn = Gtk.Button(label="Star")
        self.star_btn.set_can_focus(False)
        self.star_btn.get_style_context().add_class("gem-os-seg-btn")
        self.star_btn.connect("clicked", lambda *_: self._toggle_star_selected())
        act_bar.pack_end(self.star_btn, False, False, 0)

        main_col.pack_start(act_bar, False, False, 0)

        # Content Stack (Grid vs List)
        self.content_stack = Gtk.Stack()
        self.content_stack.set_transition_type(Gtk.StackTransitionType.NONE)

        # Grid page
        grid_sw = Gtk.ScrolledWindow()
        grid_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.flowbox = Gtk.FlowBox()
        self.flowbox.set_valign(Gtk.Align.START)
        self.flowbox.set_max_children_per_line(8)
        self.flowbox.set_min_children_per_line(2)
        self.flowbox.set_column_spacing(10)
        self.flowbox.set_row_spacing(10)
        self.flowbox.set_border_width(14)
        self.flowbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        grid_sw.add(self.flowbox)
        self.content_stack.add_named(grid_sw, "grid")

        # List page
        list_sw = Gtk.ScrolledWindow()
        list_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        # Columns: Name, Kind, Size, Modified, FullPath
        self.list_store = Gtk.ListStore(str, str, str, str, str)
        self.tree_view = Gtk.TreeView(model=self.list_store)
        for col_idx, col_title in enumerate(("Name", "Type", "Size", "Modified")):
            ren = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(col_title, ren, text=col_idx)
            col.set_resizable(True)
            col.set_sort_column_id(col_idx)
            if col_idx == 0:
                col.set_expand(True)
            self.tree_view.append_column(col)
        self.tree_view.connect("row-activated", self._on_tree_row_activated)
        self.tree_view.get_selection().connect("changed", self._on_tree_selection_changed)
        list_sw.add(self.tree_view)
        self.content_stack.add_named(list_sw, "list")

        main_col.pack_start(self.content_stack, True, True, 0)

        # Bottom Status Bar
        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-files-status")
        main_col.pack_end(self.status_lbl, False, False, 0)

        self.widget.pack_start(main_col, True, True, 0)
        self.refresh()

    def _sync_sidebar_highlight(self) -> None:
        home = Path.home()
        active_key = ""
        if self._virtual_mode:
            active_key = self._virtual_mode
        else:
            cur = _safe_resolve(self.current_path)
            if cur == _safe_resolve(home):
                active_key = "home"
            elif cur == _safe_resolve(home / ".local" / "share" / "Trash" / "files"):
                active_key = "trash"
            else:
                for slug in ("documents", "music", "videos", "pictures", "downloads"):
                    if cur == _safe_resolve(home / slug.title()):
                        active_key = slug
                        break
        for k, btn in self._nav_buttons.items():
            sc = btn.get_style_context()
            if k == active_key:
                sc.add_class("gem-files-nav-active")
            else:
                sc.remove_class("gem-files-nav-active")

    def navigate_to(self, path: Path, *, record_history: bool = True, allow_missing: bool = False) -> None:
        target = Path(path).expanduser()
        if not _safe_is_dir(target):
            if allow_missing:
                self._virtual_mode = None
                self.current_path = target
                self._entries = []
                self.path_entry.set_text(str(target))
                self._sync_sidebar_highlight()
                self._render_current_entries()
                self.status_lbl.set_text(f"{target} (folder empty or not created yet)")
                return
            self.status_lbl.set_text(f"Cannot open directory: {target}")
            return
        if record_history and (self._virtual_mode is not None or self.current_path != target):
            self._history.append((self._virtual_mode, self.current_path))
            if len(self._history) > 100:
                self._history = self._history[-100:]
            self._forward.clear()
        self._virtual_mode = None
        self.current_path = target
        self._selected_path = None
        self.refresh()

    def open_virtual(self, mode: str, *, record_history: bool = True) -> None:
        if record_history and self._virtual_mode != mode:
            self._history.append((self._virtual_mode, self.current_path))
            if len(self._history) > 100:
                self._history = self._history[-100:]
            self._forward.clear()
        self._virtual_mode = mode
        self._selected_path = None
        self.refresh()

    def go_back(self) -> None:
        if not self._history:
            return
        self._forward.append((self._virtual_mode, self.current_path))
        if len(self._forward) > 100:
            self._forward = self._forward[-100:]
        vmode, prev_p = self._history.pop()
        self._virtual_mode = vmode
        self.current_path = prev_p
        self.refresh()

    def go_forward(self) -> None:
        if not self._forward:
            return
        self._history.append((self._virtual_mode, self.current_path))
        if len(self._history) > 100:
            self._history = self._history[-100:]
        vmode, next_p = self._forward.pop()
        self._virtual_mode = vmode
        self.current_path = next_p
        self.refresh()

    def go_up(self) -> None:
        if self._virtual_mode:
            self.navigate_to(Path.home())
            return
        parent = self.current_path.parent
        if parent != self.current_path:
            self.navigate_to(parent)

    def toggle_view_mode(self) -> str:
        self._view_mode = "list" if self._view_mode == "grid" else "grid"
        self.view_toggle_btn.set_label("Grid" if self._view_mode == "list" else "List")
        self.content_stack.set_visible_child_name(self._view_mode)
        self._render_current_entries()
        return self._view_mode

    def _on_hidden_toggled(self, btn: Any) -> None:
        self._show_hidden = bool(btn.get_active())
        self.refresh()

    def _on_path_entry_activate(self, entry: Any) -> None:
        txt = entry.get_text().strip()
        if not txt:
            return
        p = Path(txt).expanduser()
        if p.is_dir():
            self.navigate_to(p)

    def _on_new_folder_clicked(self, _btn: Any) -> None:
        if self._virtual_mode is not None or not self.current_path.is_dir():
            return
        Gtk = self._Gtk
        pop = Gtk.Popover.new(_btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(10)
        lbl = Gtk.Label(label="New Folder Name", xalign=0)
        ent = Gtk.Entry()
        ent.set_placeholder_text("Untitled Folder")
        create_btn = Gtk.Button(label="Create")
        create_btn.get_style_context().add_class("gem-os-seg-btn")

        def _do_create(*_a: Any) -> None:
            name = ent.get_text().strip()
            bad = (
                not name
                or "/" in name
                or "\\" in name
                or "\x00" in name
                or "\n" in name
                or "\r" in name
                or name in (".", "..")
            )
            if bad:
                self.status_lbl.set_text("Invalid folder name (no slashes, control characters, or '..').")
            else:
                try:
                    (self.current_path / name).mkdir(exist_ok=True)
                    self.refresh()
                except Exception as exc:
                    self.status_lbl.set_text(f"Could not create folder '{name}': {exc}")
            pop.popdown()

        ent.connect("activate", _do_create)
        create_btn.connect("clicked", _do_create)
        box.pack_start(lbl, False, False, 0)
        box.pack_start(ent, False, False, 0)
        box.pack_start(create_btn, False, False, 0)
        box.show_all()
        pop.add(box)
        pop.connect("closed", lambda w: w.destroy())
        pop.popup()
        ent.grab_focus()

    def _open_current_in_terminal(self) -> None:
        target = self.current_path if self.current_path.is_dir() else Path.home()
        if self._on_open_in_terminal is not None:
            self._on_open_in_terminal(target)

    def _select_item(self, path: Path) -> None:
        self._selected_path = path
        starred = set(load_starred_paths(self._starred_store))
        self.star_btn.set_label("Unstar" if str(path) in starred else "Star")
        try:
            st = path.stat()
            kind = "Folder" if path.is_dir() else (path.suffix.upper().lstrip(".") + " file" if path.suffix else "File")
            sz = "" if path.is_dir() else f" · {format_file_size(st.st_size)}"
            self.sel_info_lbl.set_text(f"{path.name} ({kind}{sz})")
        except Exception:
            self.sel_info_lbl.set_text(str(path))

    def _toggle_star_selected(self) -> None:
        if self._selected_path is None:
            return
        cur = load_starred_paths(self._starred_store)
        key = str(self._selected_path)
        if key in cur:
            cur = [x for x in cur if x != key]
        else:
            cur.append(key)
        save_starred_paths(cur, self._starred_store)
        self._select_item(self._selected_path)
        if self._virtual_mode == "starred":
            self.refresh()

    def open_item(self, path: Path) -> str:
        if _safe_is_dir(path):
            self.navigate_to(path)
            return "dir"
        try:
            exists = path.exists()
        except OSError:
            exists = False
        if not exists:
            self.status_lbl.set_text(f"Broken symlink or missing file: {path.name}")
            return "broken_symlink"
        if path.suffix.lower() in (".csv", ".tsv", ".xlsx") and self._on_open_in_excel is not None:
            self._on_open_in_excel(path)
            return "excel"
        if _in_test_runner():
            self.status_lbl.set_text(f"Test guard active: skipped external open for {path.name}")
            return "test_guarded"
        opener = shutil.which("xdg-open")
        if opener:
            try:
                subprocess.Popen(
                    [opener, str(path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                self.status_lbl.set_text(f"Opened {path.name}")
                return "opened"
            except Exception as exc:
                self.status_lbl.set_text(f"Could not open {path.name}: {exc}")
        return "noop"

    def refresh(self) -> None:
        self._sync_sidebar_highlight()
        entries: list[Path] = []
        read_error = ""
        if self._virtual_mode == "starred":
            self.path_entry.set_text("starred:///")
            for raw in load_starred_paths(self._starred_store):
                p = Path(raw)
                try:
                    if p.exists():
                        entries.append(p)
                except OSError:
                    continue
        elif self._virtual_mode == "network":
            self.path_entry.set_text("network:///")
            gvfs = Path(f"/run/user/{os.getuid()}/gvfs")
            if _safe_is_dir(gvfs):
                try:
                    entries = sorted(gvfs.iterdir(), key=lambda x: x.name.lower())
                except Exception:
                    entries = []
        else:
            self.path_entry.set_text(str(self.current_path))
            try:
                if _safe_is_dir(self.current_path):
                    raw_items = list(self.current_path.iterdir())
                    if not self._show_hidden:
                        raw_items = [x for x in raw_items if not x.name.startswith(".")]
                    raw_items.sort(key=lambda x: (0 if _safe_is_dir(x) else 1, x.name.lower()))
                    entries = raw_items[:5000]
            except Exception as exc:
                read_error = f"Permission or read error: {exc}"
        self._entries = entries
        self._entry_is_dir = {p: _safe_is_dir(p) for p in entries}
        self._render_current_entries(read_error=read_error)

    def _render_current_entries(self, *, read_error: str = "") -> None:
        Gtk, Pango = self._Gtk, self._Pango
        q = self.search_entry.get_text().strip().lower()
        shown = [p for p in self._entries if not q or q in p.name.lower()]
        scale = max(1, int(self.widget.get_scale_factor() or 1))
        is_dir_map = self._entry_is_dir

        grid_cap = 160
        list_cap = 500
        if self._view_mode == "grid":
            for ch in list(self.flowbox.get_children()):
                self.flowbox.remove(ch)
            for item in shown[:grid_cap]:
                is_dir = is_dir_map.get(item, False)
                btn = Gtk.Button()
                btn.set_relief(Gtk.ReliefStyle.NONE)
                btn.set_can_focus(False)
                btn.get_style_context().add_class("gem-files-tile")
                vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                vb.set_halign(Gtk.Align.CENTER)
                surf = _draw_folder_or_file_surface(is_dir, item.suffix, size=44, scale=scale)
                vb.pack_start(Gtk.Image.new_from_surface(surf), False, False, 0)
                lbl = Gtk.Label(label=item.name)
                lbl.set_max_width_chars(14)
                lbl.set_ellipsize(Pango.EllipsizeMode.END)
                lbl.set_lines(2)
                lbl.set_line_wrap(True)
                lbl.set_justify(Gtk.Justification.CENTER)
                lbl.get_style_context().add_class("gem-files-tile-lbl")
                vb.pack_start(lbl, False, False, 0)
                btn.add(vb)
                btn.connect("clicked", lambda _b, p=item: self._on_tile_clicked(p))
                self.flowbox.add(btn)
            if not shown:
                empty_txt = (
                    read_error
                    if read_error
                    else (
                        "No mounted GVFS network shares detected (connect via Settings -> Sharing or Online Accounts)."
                        if self._virtual_mode == "network"
                        else ("No starred files yet. Select any file or folder and click Star." if self._virtual_mode == "starred" else "This folder is empty.")
                    )
                )
                elbl = Gtk.Label(label=empty_txt)
                elbl.get_style_context().add_class("gem-os-settings-sub")
                self.flowbox.add(elbl)
            self.flowbox.show_all()
        else:
            # Populate ListStore only when list view is active (avoids up to 500 stat() calls in grid mode)
            self.list_store.clear()
            for item in shown[:list_cap]:
                is_dir = is_dir_map.get(item, False)
                kind = "Folder" if is_dir else (item.suffix.upper().lstrip(".") or "File")
                try:
                    st = item.stat()
                    sz = "--" if is_dir else format_file_size(st.st_size)
                    mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    sz = "--"
                    mtime = "--"
                self.list_store.append([item.name, kind, sz, mtime, str(item)])

        self.content_stack.set_visible_child_name(self._view_mode)
        if read_error:
            self.status_lbl.set_text(read_error)
            return
        dirs_n = sum(1 for p in shown if is_dir_map.get(p, False))
        files_n = len(shown) - dirs_n
        cap_used = grid_cap if self._view_mode == "grid" else list_cap
        trunc_note = f" (showing first {cap_used})" if len(shown) > cap_used else ""
        self.status_lbl.set_text(
            f"{len(shown)} items{trunc_note} ({dirs_n} folders, {files_n} files) · {self.path_entry.get_text()}"
        )

    def _on_tile_clicked(self, path: Path) -> None:
        if self._selected_path == path:
            self.open_item(path)
        else:
            self._select_item(path)

    def _on_tree_selection_changed(self, sel: Any) -> None:
        model, it = sel.get_selected()
        if it is not None:
            raw = model.get_value(it, 4)
            if raw:
                self._select_item(Path(raw))

    def _on_tree_row_activated(self, _tv: Any, path_idx: Any, _col: Any) -> None:
        it = self.list_store.get_iter(path_idx)
        raw = self.list_store.get_value(it, 4)
        if raw:
            self.open_item(Path(raw))
