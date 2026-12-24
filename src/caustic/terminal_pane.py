"""Full-featured native multi-tab Linux terminal pane for GEM (Vte 2.91 + Gtk.Notebook).

Provides standard Ubuntu/GNOME terminal ergonomics right inside the center Black column:
  - Drag-reorderable multi-tab Gtk.Notebook sharing $GEM_SESSION across every tab
  - Live OSC title updates, per-tab close buttons, vertical scrollbar per tab
  - Tab-bar '+' new tab button and native menu (New Agent Tab, Find, Zoom, Preferences, Session, Layout)
  - Inline VTE regex search bar (Ctrl+Shift+F)
  - Clickable URLs (Ctrl+Click or right-click Open Link) and full right-click context menu
  - Persistent Terminal Preferences dialog (color scheme, font, cursor shape/blink, scrollback, bell, copy-on-select)
"""
from __future__ import annotations

import os
import shlex
import shutil
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("Vte", "2.91")
from gi.repository import GLib, Gdk, Gtk, Pango, Vte  # noqa: E402

# PCRE2 flags matching VTE's standard regex compile mode
_PCRE2_MULTILINE = 0x00000400
_PCRE2_CASELESS = 0x00000008
_URL_PATTERN = r"(https?|ftp|file)://[^\s<>\"'\)\]]+"

TERMINAL_SCHEMES: dict[str, tuple[str, str, tuple[str, ...]] | None] = {
    "System": None,
    "Pure Black": (
        "#eeeeec",
        "#000000",
        (
            "#2e3436", "#cc0000", "#4e9a06", "#c4a000", "#3465a4", "#75507b", "#06989a", "#d3d7cf",
            "#555753", "#ef2929", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
        ),
    ),
    "Tango Dark": (
        "#d3d7cf",
        "#1e1e1e",
        (
            "#2e3436", "#cc0000", "#4e9a06", "#c4a000", "#3465a4", "#75507b", "#06989a", "#d3d7cf",
            "#555753", "#ef2929", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
        ),
    ),
    "Solarized Dark": (
        "#839496",
        "#002b36",
        (
            "#073642", "#dc322f", "#859900", "#b58900", "#268bd2", "#d33682", "#2aa198", "#eee8d5",
            "#002b36", "#cb4b16", "#586e75", "#657b83", "#839496", "#6c71c4", "#93a1a1", "#fdf6e3",
        ),
    ),
    "Gruvbox Dark": (
        "#ebdbb2",
        "#282828",
        (
            "#282828", "#cc241d", "#98971a", "#d79921", "#458588", "#b16286", "#689d6a", "#a89984",
            "#928374", "#fb4934", "#b8bb26", "#fabd2f", "#83a598", "#d3869b", "#8ec07c", "#ebdbb2",
        ),
    ),
    "Light": (
        "#2e3436",
        "#fafafa",
        (
            "#2e3436", "#cc0000", "#4e9a06", "#c4a000", "#3465a4", "#75507b", "#06989a", "#d3d7cf",
            "#555753", "#ef2929", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
        ),
    ),
}

CURSOR_SHAPES: dict[str, Vte.CursorShape] = {
    "Block": Vte.CursorShape.BLOCK,
    "I-Beam": Vte.CursorShape.IBEAM,
    "Underline": Vte.CursorShape.UNDERLINE,
}

CURSOR_BLINKS: dict[str, Vte.CursorBlinkMode] = {
    "System": Vte.CursorBlinkMode.SYSTEM,
    "On": Vte.CursorBlinkMode.ON,
    "Off": Vte.CursorBlinkMode.OFF,
}

DEFAULT_TERMINAL_PREFS: dict[str, Any] = {
    "scheme": "System",
    "font": "",
    "cursor_shape": "Block",
    "cursor_blink": "System",
    "scrollback": 10000,
    "audible_bell": False,
    "copy_on_select": False,
    "allow_hyperlinks": True,
}


def _rgba(hex_str: str) -> Gdk.RGBA:
    c = Gdk.RGBA()
    c.parse(hex_str)
    return c


@dataclass
class TerminalTab:
    container: Gtk.Box
    terminal: Vte.Terminal
    title_label: Gtk.Label
    agent_key: str
    command: str | None
    pid: int | None = None
    url_tag: int = -1


class TerminalPane(Gtk.Box):
    """Native multi-tab VTE terminal with search bar, context menu, URLs, and preferences."""

    def __init__(
        self,
        *,
        env_provider: Callable[[], list[str]],
        agents_provider: Callable[[], list[tuple[str, str, list[str]]]],
        bridge_prompt: str,
        cwd: str,
        mono_font: Pango.FontDescription,
        prefs: dict[str, Any],
        on_save_prefs: Callable[[dict[str, Any]], None],
        on_new_session: Callable[[], None],
        on_apply_layout: Callable[[str, bool], None],
        on_reset_order: Callable[[], None],
        on_scale_delta: Callable[[float | None], None],
        on_toggle_proprioception: Callable[[bool], None],
        on_open_setup: Callable[[], None] | None = None,
        on_absorb_cli: Callable[[], None] | None = None,
        on_active_changed: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("panel-center")
        self._env_provider = env_provider
        self._agents_provider = agents_provider
        self._bridge_prompt = bridge_prompt
        self._cwd = cwd or os.getcwd()
        self._system_mono_font = mono_font
        self._font_scale = 1.0
        self._on_save_prefs = on_save_prefs
        self._on_new_session = on_new_session
        self._on_apply_layout = on_apply_layout
        self._on_reset_order = on_reset_order
        self._on_scale_delta = on_scale_delta
        self._on_toggle_proprioception = on_toggle_proprioception
        self._on_open_setup = on_open_setup
        self._on_absorb_cli = on_absorb_cli
        self._on_active_changed = on_active_changed

        self.term_prefs: dict[str, Any] = dict(DEFAULT_TERMINAL_PREFS)
        if isinstance(prefs, dict):
            self.term_prefs.update({k: v for k, v in prefs.items() if k in DEFAULT_TERMINAL_PREFS})

        self.tabs: list[TerminalTab] = []
        self._url_regex = self._compile_url_regex()

        # Inline search bar (Ctrl+Shift+F)
        self.search_revealer = Gtk.Revealer()
        self.search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.search_revealer.set_reveal_child(False)
        sbar = Gtk.Box(spacing=4)
        sbar.set_border_width(4)
        self.search_entry = Gtk.SearchEntry(placeholder_text="Find in terminal...")
        self.search_entry.connect("search-changed", lambda *_: self._apply_search())
        self.search_entry.connect("activate", lambda *_: self.find_next())
        self.search_entry.connect("key-press-event", self._on_search_key)
        self.search_case = Gtk.CheckButton(label="Aa")
        self.search_case.set_tooltip_text("Match case")
        self.search_case.connect("toggled", lambda *_: self._apply_search())
        b_prev = Gtk.Button(label="Prev")
        b_prev.get_style_context().add_class("term-tb-btn")
        b_prev.connect("clicked", lambda *_: self.find_prev())
        b_next = Gtk.Button(label="Next")
        b_next.get_style_context().add_class("term-tb-btn")
        b_next.connect("clicked", lambda *_: self.find_next())
        b_close = Gtk.Button(label="x")
        b_close.get_style_context().add_class("term-tb-btn")
        b_close.connect("clicked", lambda *_: self.set_search_visible(False))
        sbar.pack_start(self.search_entry, True, True, 0)
        sbar.pack_start(self.search_case, False, False, 0)
        sbar.pack_start(b_prev, False, False, 0)
        sbar.pack_start(b_next, False, False, 0)
        sbar.pack_start(b_close, False, False, 0)
        self.search_revealer.add(sbar)
        self.pack_start(self.search_revealer, False, False, 0)

        # Multi-tab Notebook with native '+' and menu on tab bar right edge
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.set_show_border(False)
        self.notebook.connect("switch-page", self._on_switch_page)

        actions = Gtk.Box(spacing=2)
        self.new_tab_btn = Gtk.Button(label="+")
        self.new_tab_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.new_tab_btn.get_style_context().add_class("term-tb-btn")
        self.new_tab_btn.set_tooltip_text("New terminal tab (Ctrl+Shift+T)")
        self.new_tab_btn.connect("clicked", lambda *_: self.new_tab("shell"))
        actions.pack_start(self.new_tab_btn, False, False, 0)

        self.menu_btn = Gtk.MenuButton(label="\u2261")
        self.menu_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.menu_btn.get_style_context().add_class("term-tb-btn")
        self.menu_btn.set_tooltip_text("Terminal & GEM menu")
        self.menu_btn.set_popup(self._build_menu())
        actions.pack_start(self.menu_btn, False, False, 0)
        actions.show_all()
        self.notebook.set_action_widget(actions, Gtk.PackType.END)
        self.pack_start(self.notebook, True, True, 0)

    def _compile_url_regex(self) -> Any:
        try:
            return Vte.Regex.new_for_match(_URL_PATTERN, len(_URL_PATTERN), _PCRE2_MULTILINE)
        except Exception:
            return None

    # -------------------------------------------------------------- tab bar menu
    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()

        # New Agent Tab submenu
        new_item = Gtk.MenuItem(label="New Tab")
        sub = Gtk.Menu()
        for key, label, _argv in self._agents_provider():
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _w, k=key: self.new_tab(k))
            sub.append(mi)
        new_item.set_submenu(sub)
        menu.append(new_item)

        if self._on_absorb_cli is not None:
            absorb_item = Gtk.MenuItem(label="Absorb Running CLI...")
            absorb_item.connect("activate", lambda *_: self._on_absorb_cli())
            menu.append(absorb_item)

        find_item = Gtk.MenuItem(label="Find in Terminal (Ctrl+Shift+F)")
        find_item.connect("activate", lambda *_: self.set_search_visible(True))
        menu.append(find_item)

        reset_item = Gtk.MenuItem(label="Reset & Clear Tab")
        reset_item.connect("activate", lambda *_: self.reset_active_terminal())
        menu.append(reset_item)

        # Zoom submenu
        zoom_item = Gtk.MenuItem(label="Zoom")
        zsub = Gtk.Menu()
        for lbl, delta in (("Zoom In (Ctrl++)", 0.1), ("Zoom Out (Ctrl+-)", -0.1), ("Reset 100% (Ctrl+0)", None)):
            zi = Gtk.MenuItem(label=lbl)
            zi.connect("activate", lambda _w, d=delta: self._on_scale_delta(d))
            zsub.append(zi)
        zoom_item.set_submenu(zsub)
        menu.append(zoom_item)

        pref_item = Gtk.MenuItem(label="Terminal Preferences...")
        pref_item.connect("activate", lambda *_: self.open_preferences_dialog())
        menu.append(pref_item)

        menu.append(Gtk.SeparatorMenuItem())

        ns_item = Gtk.MenuItem(label="New GEM Session")
        ns_item.connect("activate", lambda *_: self._on_new_session())
        menu.append(ns_item)

        if self._on_open_setup is not None:
            setup_item = Gtk.MenuItem(label="Model & Provider Setup...")
            setup_item.connect("activate", lambda *_: self._on_open_setup())
            menu.append(setup_item)

        lay_item = Gtk.MenuItem(label="Layout")
        lsub = Gtk.Menu()
        for lbl, key in (("3-Column Symmetric", "3col"), ("2-Column Blue / Pink", "2col")):
            li = Gtk.MenuItem(label=lbl)
            li.connect("activate", lambda _w, k=key: self._on_apply_layout(k, True))
            lsub.append(li)
        ro = Gtk.MenuItem(label="Reset Order (Blue | Black | Pink)")
        ro.connect("activate", lambda *_: self._on_reset_order())
        lsub.append(ro)
        lay_item.set_submenu(lsub)
        menu.append(lay_item)

        tools_item = Gtk.MenuItem(label="Quick CLI Commands")
        tsub = Gtk.Menu()
        for lbl, cmd in (
            ("Run Offline Demo", "gem-dashboard demo"),
            ("Zoe Mode: Observe", 'gem-dashboard observe --options \'{"A":0.55,"B":0.35,"C":0.08,"D":0.02}\' --tau 0.12'),
            ("Taint Proxy Self-Test", "gem-dashboard proxy --self-test --session-taint"),
            ("Verify Halbwachs Proof", "gem-dashboard proofs"),
        ):
            ti = Gtk.MenuItem(label=lbl)
            ti.connect("activate", lambda _w, c=cmd: self.run_in_active(c))
            tsub.append(ti)
        tools_item.set_submenu(tsub)
        menu.append(tools_item)

        self.pro_item = Gtk.CheckMenuItem(label="Proprioception on Probes")
        self.pro_item.connect("toggled", lambda it: self._on_toggle_proprioception(bool(it.get_active())))
        menu.append(self.pro_item)

        menu.show_all()
        return menu

    # ------------------------------------------------------------ tab lifecycle
    @property
    def active_tab(self) -> TerminalTab | None:
        if not self.tabs:
            return None
        idx = self.notebook.get_current_page()
        if 0 <= idx < len(self.tabs):
            return self.tabs[idx]
        return self.tabs[0]

    @property
    def active_terminal(self) -> Vte.Terminal | None:
        tab = self.active_tab
        return tab.terminal if tab is not None else None

    @property
    def active_pid(self) -> int | None:
        tab = self.active_tab
        return tab.pid if tab is not None else None

    def tab_count(self) -> int:
        return len(self.tabs)

    def _resolve_argv(self, agent_key: str, command: str | None) -> tuple[list[str], str]:
        if command:
            argv = shlex.split(command)
            return argv, Path(argv[0]).name if argv else "cmd"
        agents = self._agents_provider()
        table = {k: (lbl, a) for k, lbl, a in agents}
        lbl, argv = table.get(agent_key) or table["shell"]
        argv = list(argv)
        if agent_key == "claude":
            argv += ["--append-system-prompt", self._bridge_prompt]
        return argv, lbl

    def new_tab(
        self,
        agent_key: str = "shell",
        *,
        command: str | None = None,
        cwd: str | None = None,
        title: str | None = None,
        switch_to: bool = True,
    ) -> TerminalTab:
        argv, default_title = self._resolve_argv(agent_key, command)
        if title:
            default_title = str(title).strip()[:28] or default_title
        spawn_cwd = cwd if (cwd and Path(cwd).is_dir()) else self._cwd
        term = Vte.Terminal()
        term.get_accessible().set_name("Embedded CLI")
        term.set_hexpand(True)
        term.set_vexpand(True)
        term.set_size_request(120, 120)

        url_tag = -1
        if self._url_regex is not None:
            try:
                url_tag = term.match_add_regex(self._url_regex, 0)
                term.match_set_cursor_name(url_tag, "pointer")
            except Exception:
                url_tag = -1

        page_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        vscroll = Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=term.get_vadjustment())
        page_box.pack_start(term, True, True, 0)
        page_box.pack_end(vscroll, False, False, 0)
        page_box.show_all()

        tab_hdr = Gtk.Box(spacing=4)
        lbl = Gtk.Label(label=default_title)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_width_chars(12)
        lbl.set_max_width_chars(20)
        close_btn = Gtk.Button(label="\u00d7")
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.get_style_context().add_class("term-tb-btn")
        close_btn.set_tooltip_text("Close tab (Ctrl+Shift+W)")
        tab_hdr.pack_start(lbl, True, True, 0)
        tab_hdr.pack_end(close_btn, False, False, 0)
        tab_hdr.show_all()

        tab = TerminalTab(
            container=page_box,
            terminal=term,
            title_label=lbl,
            agent_key=agent_key,
            command=command,
            url_tag=url_tag,
        )
        self._apply_prefs_to_terminal(term)

        close_btn.connect("clicked", lambda *_: self.close_tab_obj(tab))
        term.connect("child-exited", lambda _t, _st, tb=tab: self._on_child_exit(tb))
        term.connect("window-title-changed", lambda t, tb=tab: self._on_title_changed(tb, t))
        term.connect("key-press-event", lambda w, ev, tb=tab: self._on_terminal_key(tb, ev))
        term.connect("button-press-event", lambda w, ev, tb=tab: self._on_terminal_click(tb, ev))
        term.connect("selection-changed", lambda t: self._on_selection_changed(t))
        term.drag_dest_set(Gtk.DestDefaults.ALL, [Gtk.TargetEntry.new("text/uri-list", 0, 0)], Gdk.DragAction.COPY)
        term.connect("drag-data-received", lambda _w, _c, _x, _y, d, _i, _t, tm=term: self._on_drop(tm, d))

        try:
            ok, pid = term.spawn_sync(
                Vte.PtyFlags.DEFAULT,
                spawn_cwd,
                argv,
                self._env_provider(),
                GLib.SpawnFlags.SEARCH_PATH,
                None,
                None,
                None,
            )
        except (GLib.Error, OSError):
            ok, pid = False, None
        tab.pid = pid if ok else None

        self.tabs.append(tab)
        page_idx = self.notebook.append_page(page_box, tab_hdr)
        self.notebook.set_tab_reorderable(page_box, True)
        if switch_to:
            self.notebook.set_current_page(page_idx)
            term.grab_focus()
        if self._on_active_changed is not None:
            self._on_active_changed(agent_key if not command else argv[0])
        return tab

    def restart_active_tab(self, agent_key: str | None = None, command: str | None = None) -> int | None:
        tab = self.active_tab
        if tab is not None:
            key = agent_key or tab.agent_key
            cmd = command if command is not None else (None if agent_key else tab.command)
            self._kill_tab(tab)
            idx = self.notebook.page_num(tab.container)
            if idx >= 0:
                self.notebook.remove_page(idx)
            if tab in self.tabs:
                self.tabs.remove(tab)
            return self.new_tab(key, command=cmd).pid
        return self.new_tab(agent_key or "shell", command=command).pid

    def close_tab_obj(self, tab: TerminalTab) -> None:
        self._kill_tab(tab)
        idx = self.notebook.page_num(tab.container)
        if idx >= 0:
            self.notebook.remove_page(idx)
        if tab in self.tabs:
            self.tabs.remove(tab)
        if not self.tabs:
            # Keep at least one live shell tab so the terminal column is never empty.
            self.new_tab("shell")

    def close_active_tab(self) -> None:
        tab = self.active_tab
        if tab is not None:
            self.close_tab_obj(tab)

    def _kill_tab(self, tab: TerminalTab) -> None:
        pid, tab.pid = tab.pid, None
        if pid:
            try:
                os.kill(pid, signal.SIGHUP)
            except OSError:
                pass

    def stop_all(self) -> None:
        for tab in list(self.tabs):
            self._kill_tab(tab)

    def _on_child_exit(self, tab: TerminalTab) -> None:
        tab.pid = None
        try:
            tab.terminal.feed(b"\r\n[Process exited. Press Ctrl+Shift+T for a new tab or close this tab.]\r\n")
        except Exception:
            pass

    def _on_title_changed(self, tab: TerminalTab, term: Vte.Terminal) -> None:
        title = (term.get_window_title() or "").strip()
        if title:
            tab.title_label.set_text(title)
            tab.title_label.set_tooltip_text(title)

    def _on_switch_page(self, _nb: Gtk.Notebook, page: Gtk.Widget, _page_num: int) -> None:
        for tab in self.tabs:
            if tab.container is page:
                if self._on_active_changed is not None:
                    self._on_active_changed(tab.agent_key)
                break

    # ----------------------------------------------------- input, links & menus
    def _on_terminal_key(self, tab: TerminalTab, ev: Gdk.EventKey) -> bool:
        mods = ev.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = Gdk.ModifierType.CONTROL_MASK
        shift = Gdk.ModifierType.SHIFT_MASK
        alt = Gdk.ModifierType.MOD1_MASK
        if mods == (ctrl | shift):
            if ev.keyval in (Gdk.KEY_C, Gdk.KEY_c):
                tab.terminal.copy_clipboard_format(Vte.Format.TEXT)
                return True
            if ev.keyval in (Gdk.KEY_V, Gdk.KEY_v):
                tab.terminal.paste_clipboard()
                return True
            if ev.keyval in (Gdk.KEY_T, Gdk.KEY_t):
                self.new_tab("shell")
                return True
            if ev.keyval in (Gdk.KEY_W, Gdk.KEY_w):
                self.close_tab_obj(tab)
                return True
            if ev.keyval in (Gdk.KEY_F, Gdk.KEY_f):
                self.set_search_visible(True)
                return True
        if mods == ctrl:
            if ev.keyval == Gdk.KEY_Page_Down:
                self.notebook.next_page()
                return True
            if ev.keyval == Gdk.KEY_Page_Up:
                self.notebook.prev_page()
                return True
        if mods == alt and Gdk.KEY_1 <= ev.keyval <= Gdk.KEY_9:
            target = ev.keyval - Gdk.KEY_1
            if target < self.notebook.get_n_pages():
                self.notebook.set_current_page(target)
                return True
        return False

    def _matched_url(self, tab: TerminalTab, ev: Gdk.EventButton) -> str | None:
        try:
            hl = tab.terminal.hyperlink_check_event(ev)
            if hl:
                return str(hl)
        except Exception:
            pass
        if tab.url_tag >= 0:
            try:
                matched, tag = tab.terminal.match_check_event(ev)
                if matched and tag == tab.url_tag:
                    return str(matched)
            except Exception:
                pass
        return None

    def _open_url(self, uri: str) -> None:
        try:
            top = self.get_toplevel()
            Gtk.show_uri_on_window(top if isinstance(top, Gtk.Window) else None, uri, Gdk.CURRENT_TIME)
        except Exception:
            pass

    def _on_terminal_click(self, tab: TerminalTab, ev: Gdk.EventButton) -> bool:
        if ev.button == 1 and (ev.state & Gdk.ModifierType.CONTROL_MASK):
            uri = self._matched_url(tab, ev)
            if uri:
                self._open_url(uri)
                return True
        if ev.button == 3:
            self._show_context_menu(tab, ev)
            return True
        return False

    def _show_context_menu(self, tab: TerminalTab, ev: Gdk.EventButton) -> None:
        menu = Gtk.Menu()
        uri = self._matched_url(tab, ev)
        if uri:
            open_i = Gtk.MenuItem(label="Open Link")
            open_i.connect("activate", lambda *_a, u=uri: self._open_url(u))
            menu.append(open_i)
            copy_u = Gtk.MenuItem(label="Copy Link")
            copy_u.connect("activate", lambda *_a, u=uri: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(u, -1))
            menu.append(copy_u)
            menu.append(Gtk.SeparatorMenuItem())

        for lbl, cb in (
            ("Copy (Ctrl+Shift+C)", lambda: tab.terminal.copy_clipboard_format(Vte.Format.TEXT)),
            ("Paste (Ctrl+Shift+V)", lambda: tab.terminal.paste_clipboard()),
            ("Find... (Ctrl+Shift+F)", lambda: self.set_search_visible(True)),
        ):
            mi = Gtk.MenuItem(label=lbl)
            mi.connect("activate", lambda *_a, fn=cb: fn())
            menu.append(mi)

        menu.append(Gtk.SeparatorMenuItem())
        ctx_items: list[tuple[str, Callable[[], Any]]] = [
            ("New Tab (Ctrl+Shift+T)", lambda: self.new_tab("shell")),
        ]
        if self._on_absorb_cli is not None:
            ctx_items.append(("Absorb Running CLI...", self._on_absorb_cli))
        ctx_items.extend([
            ("Close Tab (Ctrl+Shift+W)", lambda: self.close_tab_obj(tab)),
            ("Reset & Clear", lambda: tab.terminal.reset(True, True)),
            ("Terminal Preferences...", lambda: self.open_preferences_dialog()),
        ])
        for lbl, cb in ctx_items:
            mi = Gtk.MenuItem(label=lbl)
            mi.connect("activate", lambda *_a, fn=cb: fn())
            menu.append(mi)

        menu.show_all()
        menu.popup_at_pointer(ev)

    def _on_selection_changed(self, term: Vte.Terminal) -> None:
        if self.term_prefs.get("copy_on_select") and term.get_has_selection():
            term.copy_clipboard_format(Vte.Format.TEXT)

    def _on_drop(self, term: Vte.Terminal, data: Gtk.SelectionData) -> None:
        paths = []
        for uri in (data.get_uris() or []):
            u = urlparse(uri)
            if u.scheme == "file":
                paths.append(shlex.quote(unquote(u.path)))
        if paths:
            term.feed_child((" ".join(paths) + " ").encode("utf-8"))

    # ------------------------------------------------------------ inline search
    def set_search_visible(self, visible: bool) -> None:
        self.search_revealer.set_reveal_child(bool(visible))
        if visible:
            self.search_entry.grab_focus()
            self._apply_search()
        else:
            term = self.active_terminal
            if term is not None:
                term.search_set_regex(None, 0)
                term.grab_focus()

    def _on_search_key(self, _w: Gtk.Widget, ev: Gdk.EventKey) -> bool:
        if ev.keyval == Gdk.KEY_Escape:
            self.set_search_visible(False)
            return True
        return False

    def _apply_search(self) -> None:
        term = self.active_terminal
        if term is None:
            return
        q = self.search_entry.get_text()
        if not q:
            term.search_set_regex(None, 0)
            return
        flags = _PCRE2_MULTILINE | (0 if self.search_case.get_active() else _PCRE2_CASELESS)
        try:
            escaped = GLib.Regex.escape_string(q)
            rx = Vte.Regex.new_for_search(escaped, len(escaped), flags)
            term.search_set_regex(rx, 0)
            term.search_set_wrap_around(True)
        except Exception:
            term.search_set_regex(None, 0)

    def find_next(self) -> bool:
        term = self.active_terminal
        return bool(term.search_find_next()) if term is not None else False

    def find_prev(self) -> bool:
        term = self.active_terminal
        return bool(term.search_find_previous()) if term is not None else False

    # --------------------------------------------------------- preferences & IO
    def _effective_font(self) -> Pango.FontDescription:
        custom = str(self.term_prefs.get("font") or "").strip()
        if custom:
            return Pango.FontDescription.from_string(custom)
        return self._system_mono_font

    def _apply_prefs_to_terminal(self, term: Vte.Terminal) -> None:
        scheme_name = str(self.term_prefs.get("scheme", "System"))
        scheme = TERMINAL_SCHEMES.get(scheme_name)
        if scheme is None:
            term.set_colors(None, None, [])
        else:
            fg, bg, pal = scheme
            term.set_colors(_rgba(fg), _rgba(bg), [_rgba(c) for c in pal])
        term.set_font(self._effective_font())
        term.set_font_scale(self._font_scale)
        term.set_scrollback_lines(int(self.term_prefs.get("scrollback", 10000)))
        term.set_scroll_on_keystroke(True)
        term.set_scroll_on_output(False)
        term.set_cursor_shape(CURSOR_SHAPES.get(str(self.term_prefs.get("cursor_shape", "Block")), Vte.CursorShape.BLOCK))
        term.set_cursor_blink_mode(CURSOR_BLINKS.get(str(self.term_prefs.get("cursor_blink", "System")), Vte.CursorBlinkMode.SYSTEM))
        term.set_audible_bell(bool(self.term_prefs.get("audible_bell", False)))
        term.set_allow_hyperlink(bool(self.term_prefs.get("allow_hyperlinks", True)))

    def apply_prefs(self, updates: dict[str, Any] | None = None, *, persist: bool = True) -> dict[str, Any]:
        if updates:
            self.term_prefs.update({k: v for k, v in updates.items() if k in DEFAULT_TERMINAL_PREFS})
        for tab in self.tabs:
            self._apply_prefs_to_terminal(tab.terminal)
        if persist:
            self._on_save_prefs(dict(self.term_prefs))
        return dict(self.term_prefs)

    def set_system_mono_font(self, font: Pango.FontDescription) -> None:
        self._system_mono_font = font
        for tab in self.tabs:
            tab.terminal.set_font(self._effective_font())

    def set_font_scale(self, scale: float) -> None:
        self._font_scale = float(scale)
        for tab in self.tabs:
            tab.terminal.set_font_scale(self._font_scale)

    def run_in_active(self, text: str) -> None:
        term = self.active_terminal
        if term is not None:
            term.feed_child((text + "\n").encode("utf-8"))
            term.grab_focus()

    def reset_active_terminal(self) -> None:
        term = self.active_terminal
        if term is not None:
            term.reset(True, True)

    def focus_active(self) -> None:
        term = self.active_terminal
        if term is not None:
            term.grab_focus()

    def open_preferences_dialog(self) -> None:
        top = self.get_toplevel()
        dlg = Gtk.Dialog(
            title="Terminal Preferences",
            transient_for=top if isinstance(top, Gtk.Window) else None,
            modal=True,
        )
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        area = dlg.get_content_area()
        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        grid.set_border_width(12)
        area.pack_start(grid, True, True, 0)

        # Scheme
        grid.attach(Gtk.Label(label="Color Scheme", xalign=0), 0, 0, 1, 1)
        cb_scheme = Gtk.ComboBoxText()
        names = list(TERMINAL_SCHEMES.keys())
        for n in names:
            cb_scheme.append_text(n)
        cur_s = str(self.term_prefs.get("scheme", "System"))
        cb_scheme.set_active(names.index(cur_s) if cur_s in names else 0)
        cb_scheme.connect("changed", lambda w: self.apply_prefs({"scheme": w.get_active_text()}))
        grid.attach(cb_scheme, 1, 0, 1, 1)

        # Font
        grid.attach(Gtk.Label(label="Terminal Font", xalign=0), 0, 1, 1, 1)
        fb = Gtk.FontButton()
        fb.set_font_desc(self._effective_font())
        fb.connect("font-set", lambda w: self.apply_prefs({"font": w.get_font()}))
        grid.attach(fb, 1, 1, 1, 1)

        # Cursor shape
        grid.attach(Gtk.Label(label="Cursor Shape", xalign=0), 0, 2, 1, 1)
        cb_cur = Gtk.ComboBoxText()
        c_names = list(CURSOR_SHAPES.keys())
        for n in c_names:
            cb_cur.append_text(n)
        cur_c = str(self.term_prefs.get("cursor_shape", "Block"))
        cb_cur.set_active(c_names.index(cur_c) if cur_c in c_names else 0)
        cb_cur.connect("changed", lambda w: self.apply_prefs({"cursor_shape": w.get_active_text()}))
        grid.attach(cb_cur, 1, 2, 1, 1)

        # Cursor blink
        grid.attach(Gtk.Label(label="Cursor Blink", xalign=0), 0, 3, 1, 1)
        cb_blk = Gtk.ComboBoxText()
        b_names = list(CURSOR_BLINKS.keys())
        for n in b_names:
            cb_blk.append_text(n)
        cur_b = str(self.term_prefs.get("cursor_blink", "System"))
        cb_blk.set_active(b_names.index(cur_b) if cur_b in b_names else 0)
        cb_blk.connect("changed", lambda w: self.apply_prefs({"cursor_blink": w.get_active_text()}))
        grid.attach(cb_blk, 1, 3, 1, 1)

        # Scrollback
        grid.attach(Gtk.Label(label="Scrollback Lines", xalign=0), 0, 4, 1, 1)
        cb_sb = Gtk.ComboBoxText()
        sb_opts = [("5,000", 5000), ("10,000", 10000), ("50,000", 50000), ("Unlimited", -1)]
        for lbl, _v in sb_opts:
            cb_sb.append_text(lbl)
        cur_sb = int(self.term_prefs.get("scrollback", 10000))
        sb_idx = next((i for i, (_l, v) in enumerate(sb_opts) if v == cur_sb), 1)
        cb_sb.set_active(sb_idx)
        cb_sb.connect("changed", lambda w: self.apply_prefs({"scrollback": sb_opts[max(0, w.get_active())][1]}))
        grid.attach(cb_sb, 1, 4, 1, 1)

        # Checkboxes
        for row_idx, (key, lbl) in enumerate(
            (
                ("audible_bell", "Audible Bell"),
                ("copy_on_select", "Copy on Select"),
                ("allow_hyperlinks", "Clickable URLs (Ctrl+Click)"),
            ),
            start=5,
        ):
            chk = Gtk.CheckButton(label=lbl)
            chk.set_active(bool(self.term_prefs.get(key, False)))
            chk.connect("toggled", lambda w, k=key: self.apply_prefs({k: bool(w.get_active())}))
            grid.attach(chk, 0, row_idx, 2, 1)

        dlg.show_all()
        dlg.run()
        dlg.destroy()
