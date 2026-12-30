"""Full-featured native multi-tab Linux terminal pane for GEM (Vte 2.91 + Gtk.Notebook).

Inspired directly by Ubuntu's native Ptyxis and GNOME Terminal preferences:
  - Drag-reorderable multi-tab Gtk.Notebook sharing $GEM_SESSION across every tab
  - Direct gear button (Ctrl+,) opening a non-blocking Ubuntu Settings-style 4-section window:
      1. Appearance (12 palettes, custom fg/bg/cursor/selection/bold + 16 ANSI colors, profiles, Sync from Ubuntu)
      2. Text & Layout (Ubuntu system font toggle, custom font, zoom, char width, line height, padding, scrollbar, tab bar position)
      3. Behavior (cursor shape/blink, scrollback + unlimited, scroll on output/keystroke, rewrap, copy-on-select, URLs, bell, word chars)
      4. Shell & Startup (default shell, login shell, starting folder, startup command, extra KEY=VALUE env vars)
  - Live instant apply across every open tab without blocking the terminal
  - Tab ergonomics: F2 / right-click Rename Tab, Duplicate Tab (in live cwd), middle-click close, inline regex search (Ctrl+Shift+F)
"""
from __future__ import annotations

import copy
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gio", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("Vte", "2.91")
from gi.repository import GLib, Gdk, Gio, Gtk, Pango, Vte  # noqa: E402

# PCRE2 flags matching VTE's standard regex compile mode
_PCRE2_MULTILINE = 0x00000400
_PCRE2_CASELESS = 0x00000008
_URL_PATTERN = r"(https?|ftp|file)://[^\s<>\"'\)\]]+"

_DEFAULT_ANSI_16: tuple[str, ...] = (
    "#2e3436", "#cc0000", "#4e9a06", "#c4a000", "#3465a4", "#75507b", "#06989a", "#d3d7cf",
    "#555753", "#ef2929", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
)

TERMINAL_SCHEMES: dict[str, tuple[str, str, tuple[str, ...]] | None] = {
    "System": None,
    "Ubuntu (Aubergine)": (
        "#ffffff",
        "#300a24",
        (
            "#1b1b1b", "#cc1a12", "#4e9a06", "#c4a000", "#3667a6", "#7f5985", "#06989a", "#d5d5d5",
            "#838383", "#f93632", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
        ),
    ),
    "Ubuntu Yaru Dark": (
        "#f7f7f7",
        "#1d1d20",
        (
            "#2e3436", "#cc0000", "#4e9a06", "#c4a000", "#3465a4", "#75507b", "#06989a", "#d3d7cf",
            "#555753", "#ef2929", "#8ae234", "#fce94f", "#729fcf", "#ad7fa8", "#34e2e2", "#eeeeec",
        ),
    ),
    "Pure Black": (
        "#eeeeec",
        "#000000",
        _DEFAULT_ANSI_16,
    ),
    "Nuclide Obsidian": (
        "#e6edf3",
        "#0b0b0d",
        (
            "#1c2128", "#f85149", "#3fb950", "#d29922", "#3b82f6", "#ec4899", "#38bdf8", "#cbd5e1",
            "#64748b", "#ff7b72", "#56d364", "#e3b341", "#60a5fa", "#f472b6", "#7dd3fc", "#f8fafc",
        ),
    ),
    "Catppuccin Mocha": (
        "#cdd6f4",
        "#1e1e2e",
        (
            "#45475a", "#f38ba8", "#a6e3a1", "#f9e2af", "#89b4fa", "#f5c2e7", "#94e2d5", "#bac2de",
            "#585b70", "#f38ba8", "#a6e3a1", "#f9e2af", "#89b4fa", "#f5c2e7", "#94e2d5", "#a6adc8",
        ),
    ),
    "Dracula": (
        "#f8f8f2",
        "#282a36",
        (
            "#21222c", "#ff5555", "#50fa7b", "#f1fa8c", "#bd93f9", "#ff79c6", "#8be9fd", "#f8f8f2",
            "#6272a4", "#ff6e6e", "#69ff94", "#ffffa5", "#d6acff", "#ff92df", "#a4ffff", "#ffffff",
        ),
    ),
    "Tokyo Night": (
        "#c0caf5",
        "#1a1b26",
        (
            "#15161e", "#f7768e", "#9ece6a", "#e0af68", "#7aa2f7", "#bb9af7", "#7dcfff", "#a9b1d6",
            "#414868", "#f7768e", "#9ece6a", "#e0af68", "#7aa2f7", "#bb9af7", "#7dcfff", "#c0caf5",
        ),
    ),
    "Nord": (
        "#d8dee9",
        "#2e3440",
        (
            "#3b4252", "#bf616a", "#a3be8c", "#ebcb8b", "#81a1c1", "#b48ead", "#88c0d0", "#e5e9f0",
            "#4c566a", "#bf616a", "#a3be8c", "#ebcb8b", "#81a1c1", "#b48ead", "#8fbcbb", "#eceff4",
        ),
    ),
    "Tango Dark": (
        "#d3d7cf",
        "#1e1e1e",
        _DEFAULT_ANSI_16,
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
        _DEFAULT_ANSI_16,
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

DEFAULT_WORD_CHARS = "-A-Za-z0-9,./?%&#:_=+@~"

DEFAULT_TERMINAL_PREFS: dict[str, Any] = {
    # Appearance
    "scheme": "System",
    "custom_colors": False,
    "fg_color": "#eeeeec",
    "bg_color": "#131316",
    "cursor_color": "",
    "highlight_bg": "",
    "highlight_fg": "",
    "bold_color": "",
    "palette_16": [],
    "bg_opacity": 100,
    "bold_is_bright": True,
    "allow_bold": True,
    # Text & Layout
    "use_system_font": True,
    "font": "",
    "cell_width_scale": 1.0,
    "cell_height_scale": 1.05,
    "padding_px": 6,
    "show_scrollbar": True,
    "tab_position": "top",
    "middle_click_close": True,
    # Behavior & Scrolling
    "cursor_shape": "Block",
    "cursor_blink": "System",
    "scrollback": 10000,
    "scroll_on_output": False,
    "scroll_on_keystroke": True,
    "rewrap_on_resize": True,
    "audible_bell": False,
    "copy_on_select": False,
    "allow_hyperlinks": True,
    "confirm_close_running": False,
    "word_char_exceptions": DEFAULT_WORD_CHARS,
    # Shell & Startup
    "shell_path": "",
    "login_shell": False,
    "start_cwd": "",
    "startup_command": "",
    "custom_env": "",
    # Profiles
    "active_profile": "Default",
    "profiles": {},
}

_PROFILE_SKIP_KEYS = frozenset({"active_profile", "profiles"})


def _rgba(hex_str: str, alpha: float | None = None) -> Gdk.RGBA:
    c = Gdk.RGBA()
    if not c.parse(hex_str or "#ffffff"):
        c.parse("#ffffff")
    if alpha is not None:
        c.alpha = max(0.25, min(1.0, float(alpha)))
    return c


def _rgba_to_hex(c: Gdk.RGBA) -> str:
    return "#%02x%02x%02x" % (
        max(0, min(255, round(c.red * 255))),
        max(0, min(255, round(c.green * 255))),
        max(0, min(255, round(c.blue * 255))),
    )


def parse_custom_env_text(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines (ignoring blanks and # comments) into an env dict."""
    out: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if key:
            out[key] = val.strip()
    return out


def detect_installed_shells() -> list[tuple[str, str]]:
    """Return available Linux shells as (label, path) pairs starting with System Default."""
    out: list[tuple[str, str]] = [("System Default ($SHELL)", "")]
    seen: set[str] = set()
    candidates = [
        os.environ.get("SHELL") or "",
        "/bin/bash",
        "/usr/bin/bash",
        "/bin/zsh",
        "/usr/bin/zsh",
        "/usr/bin/fish",
        "/bin/sh",
    ]
    for path in candidates:
        if not path or not os.path.isfile(path) or not os.access(path, os.X_OK):
            continue
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        out.append((f"{Path(path).name} ({path})", path))
    return out


def read_ubuntu_terminal_settings() -> dict[str, Any]:
    """Read live Ubuntu Ptyxis / GNOME Terminal / desktop interface settings via Gio.Settings."""
    updates: dict[str, Any] = {}
    src = Gio.SettingsSchemaSource.get_default()
    if src is None:
        return updates

    def _schema(name: str) -> Gio.Settings | None:
        return Gio.Settings.new(name) if src.lookup(name, True) is not None else None

    def _has(gs: Gio.Settings | None, key: str) -> bool:
        if gs is None:
            return False
        sc = gs.props.settings_schema
        return sc is not None and sc.has_key(key)

    ptyxis = _schema("org.gnome.Ptyxis")
    gterm = _schema("org.gnome.Terminal.Legacy.Settings")
    iface = _schema("org.gnome.desktop.interface")

    if ptyxis is not None:
        if _has(ptyxis, "use-system-font"):
            use_sys = bool(ptyxis.get_boolean("use-system-font"))
            updates["use_system_font"] = use_sys
            if not use_sys and _has(ptyxis, "font-name"):
                fn = ptyxis.get_string("font-name").strip()
                if fn:
                    updates["font"] = fn
        if _has(ptyxis, "cursor-shape"):
            cs = ptyxis.get_string("cursor-shape").lower()
            updates["cursor_shape"] = {"block": "Block", "ibeam": "I-Beam", "underline": "Underline"}.get(cs, "Block")
        if _has(ptyxis, "cursor-blink-mode"):
            cb = ptyxis.get_string("cursor-blink-mode").lower()
            updates["cursor_blink"] = {"system": "System", "on": "On", "off": "Off"}.get(cb, "System")
        if _has(ptyxis, "audible-bell"):
            updates["audible_bell"] = bool(ptyxis.get_boolean("audible-bell"))
        if _has(ptyxis, "disable-padding"):
            updates["padding_px"] = 0 if ptyxis.get_boolean("disable-padding") else 6
        if _has(ptyxis, "scrollbar-policy"):
            pol = ptyxis.get_string("scrollbar-policy").lower()
            updates["show_scrollbar"] = pol != "never"
        if _has(ptyxis, "tab-middle-click"):
            updates["middle_click_close"] = ptyxis.get_string("tab-middle-click").lower() == "close"
        if _has(ptyxis, "prompt-on-close"):
            updates["confirm_close_running"] = bool(ptyxis.get_boolean("prompt-on-close"))
        if _has(ptyxis, "interface-style"):
            st = ptyxis.get_string("interface-style").lower()
            if st == "light":
                updates["scheme"] = "Light"
            elif st == "dark":
                updates["scheme"] = "Ubuntu Yaru Dark"
            else:
                updates["scheme"] = "System"

    if gterm is not None:
        if "tab_position" not in updates and _has(gterm, "tab-position"):
            tp = gterm.get_string("tab-position").lower()
            updates["tab_position"] = "bottom" if tp == "bottom" else "top"
        if "confirm_close_running" not in updates and _has(gterm, "confirm-close"):
            updates["confirm_close_running"] = bool(gterm.get_boolean("confirm-close"))

    if "scheme" not in updates and iface is not None and _has(iface, "color-scheme"):
        cs = iface.get_string("color-scheme").lower()
        updates["scheme"] = "Ubuntu Yaru Dark" if "dark" in cs else "System"

    updates["custom_colors"] = False
    return updates


def _sanitize_btw_prompt(prompt_text: str) -> str:
    """Normalize a /btw handoff prompt to a single clean ASCII-safe line (zero U+2014)."""
    cleaned = str(prompt_text or "").replace("\u2014", " -- ")
    cleaned = cleaned.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", cleaned).strip()


_BTW_INBOX_CACHE: dict[str, tuple[tuple[int, tuple[tuple[str, int, int], ...]], dict[str, Any]]] = {}


def scan_pending_btw_inbox(inbox_dir: str | Path | None = None) -> dict[str, Any]:
    """Zero-subprocess read-only scan of pending `/btw` merge packets for live GEM badge updates.

    Uses `os.scandir()` + mtime/size fingerprinting so steady-state 2s polling avoids
    re-reading or re-parsing unchanged JSON inbox files.
    """
    if inbox_dir is not None:
        root = Path(inbox_dir).expanduser()
    else:
        override = str(os.environ.get("AGY_BTW_MERGE_DIR") or "").strip()
        root = Path(override).expanduser() if override else (Path.home() / ".gemini" / "config" / "btw_merge_inbox")
    try:
        dir_st = os.stat(root)
    except OSError:
        return {"pending_count": 0, "titles": [], "merge_ids": []}
    file_sig_list: list[tuple[str, int, int]] = []
    json_paths: list[Path] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                nm = entry.name
                if nm.startswith(".") or not nm.endswith(".json"):
                    continue
                try:
                    est = entry.stat()
                except OSError:
                    continue
                file_sig_list.append((nm, est.st_mtime_ns, est.st_size))
                json_paths.append(Path(entry.path))
    except OSError:
        return {"pending_count": 0, "titles": [], "merge_ids": []}
    file_sig_list.sort()
    sig = (dir_st.st_mtime_ns, tuple(file_sig_list))
    cache_key = str(root)
    cached = _BTW_INBOX_CACHE.get(cache_key)
    if cached is not None and cached[0] == sig:
        res = cached[1]
        return {
            "pending_count": res["pending_count"],
            "titles": list(res["titles"]),
            "merge_ids": list(res["merge_ids"]),
        }
    json_paths.sort(key=lambda p: p.name)
    titles: list[str] = []
    merge_ids: list[str] = []
    for qpath in json_paths:
        try:
            raw = json.loads(qpath.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict):
            continue
        for pkt in raw.get("packets") or []:
            if isinstance(pkt, dict) and pkt.get("status") == "pending":
                mid = str(pkt.get("merge_id") or "").strip()
                ttl = str(pkt.get("title") or mid or "Pending /btw").strip()
                if mid:
                    merge_ids.append(mid)
                titles.append(ttl)
    result = {
        "pending_count": len(titles),
        "titles": titles,
        "merge_ids": merge_ids,
    }
    if len(_BTW_INBOX_CACHE) > 32:
        _BTW_INBOX_CACHE.clear()
    _BTW_INBOX_CACHE[cache_key] = (sig, result)
    return {
        "pending_count": result["pending_count"],
        "titles": list(titles),
        "merge_ids": list(merge_ids),
    }


def fetch_btw_merge_payload(
    bin_path: str | Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    timeout_s: float = 5.0,
) -> dict[str, Any]:
    """Invoke `agy-btw-merge gui-payload --json` safely (shell=False, fail-open)."""
    run_env = dict(os.environ if env is None else env)
    candidate: str | None = None
    if bin_path is not None:
        candidate = str(Path(bin_path).expanduser())
    else:
        env_override = str(run_env.get("AGY_BTW_MERGE_BIN") or "").strip()
        default_bin = Path.home() / "bin" / "agy-btw-merge"
        if env_override:
            candidate = str(Path(env_override).expanduser())
        elif default_bin.is_file():
            candidate = str(default_bin)
        else:
            candidate = shutil.which("agy-btw-merge")

    if not candidate or not Path(candidate).is_file():
        return {"ok": False, "error": "agy-btw-merge CLI not found (set AGY_BTW_MERGE_BIN or install into ~/bin/agy-btw-merge)."}

    try:
        proc = subprocess.run(
            [candidate, "gui-payload", "--json"],
            capture_output=True,
            text=True,
            timeout=max(0.5, float(timeout_s)),
            env=run_env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"agy-btw-merge timed out after {timeout_s:.1f}s."}
    except OSError as exc:
        return {"ok": False, "error": f"Failed to run agy-btw-merge: {exc}"}

    raw = (proc.stdout or "").strip()
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                if proc.returncode != 0 and "ok" not in data:
                    data["ok"] = False
                return data
        except ValueError:
            pass

    err = (proc.stderr or raw or f"exit status {proc.returncode}").strip()
    return {"ok": False, "error": err[:240]}


@dataclass
class TerminalTab:
    container: Gtk.Box
    terminal: Vte.Terminal
    scrollbar: Gtk.Scrollbar
    title_label: Gtk.Label
    agent_key: str
    command: str | None
    pid: int | None = None
    url_tag: int = -1
    custom_title: str | None = None
    vc_id: int = 0
    vc_mode: str = "DYNAMIC"


class TerminalPane(Gtk.Box):
    """Native multi-tab VTE terminal with live 4-section Ubuntu-style settings, search bar, and URLs."""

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
        on_toggle_detach: Callable[[], None] | None = None,
        on_merge_btw: Callable[[], Any] | None = None,
        lume_engine: Any | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("panel-center")
        self.set_border_width(8)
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
        self._on_toggle_detach = on_toggle_detach
        self._on_merge_btw = on_merge_btw
        self._lume_engine = lume_engine
        self._prefs_stack: Gtk.Stack | None = None
        self._prefs_lume_panel: Any = None
        self._detached_ui = False

        self.term_prefs: dict[str, Any] = copy.deepcopy(DEFAULT_TERMINAL_PREFS)
        if isinstance(prefs, dict):
            self._merge_prefs_dict(prefs)

        self.tabs: list[TerminalTab] = []
        self._url_regex = self._compile_url_regex()
        self._prefs_window: Gtk.Window | None = None
        self._prefs_ui_syncing = False
        self._pad_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            self._pad_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2,
        )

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

        # Multi-tab Notebook with native '+', direct Settings gear, and menu on tab bar right edge
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.set_show_border(False)
        self.notebook.connect("switch-page", self._on_switch_page)
        self._apply_notebook_tab_pos()

        actions = Gtk.Box(spacing=2)
        self.new_tab_btn = Gtk.Button(label="+")
        self.new_tab_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.new_tab_btn.get_style_context().add_class("term-tb-btn")
        self.new_tab_btn.set_tooltip_text("New terminal tab (Ctrl+Shift+T)")
        self.new_tab_btn.connect("clicked", lambda *_: self.new_tab("shell"))
        actions.pack_start(self.new_tab_btn, False, False, 0)

        # Merge /btw stays accessible via terminal right-click, ≡ menu, and Ctrl+Shift+M (hidden from top bar)
        self.merge_btw_btn = Gtk.Button(label="Merge /btw")
        self.merge_btw_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.merge_btw_btn.get_style_context().add_class("term-tb-btn")
        self.merge_btw_btn.set_tooltip_text("Merge active /btw side thread into main thread (Ctrl+Shift+M)")
        if self._on_merge_btw is not None:
            self.merge_btw_btn.connect("clicked", lambda *_: self._on_merge_btw())
        self.merge_btw_btn.set_no_show_all(True)
        self.merge_btw_btn.set_visible(False)
        actions.pack_start(self.merge_btw_btn, False, False, 0)

        self.detach_btn = Gtk.Button(label="\u2197")
        self.detach_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.detach_btn.get_style_context().add_class("term-tb-btn")
        self.detach_btn.set_tooltip_text("Pop out terminal to separate monitor window (Ctrl+Shift+D)")
        if self._on_toggle_detach is not None:
            self.detach_btn.connect("clicked", lambda *_: self._on_toggle_detach())
        else:
            self.detach_btn.set_no_show_all(True)
            self.detach_btn.set_visible(False)
        actions.pack_start(self.detach_btn, False, False, 0)

        self.settings_btn = Gtk.Button(label="\u2699")
        self.settings_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.settings_btn.get_style_context().add_class("term-tb-btn")
        self.settings_btn.set_tooltip_text("Terminal Settings (Ctrl+,)")
        self.settings_btn.connect("clicked", lambda *_: self.open_preferences_dialog())
        actions.pack_start(self.settings_btn, False, False, 0)

        self.menu_btn = Gtk.MenuButton(label="\u2261")
        self.menu_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.menu_btn.get_style_context().add_class("term-tb-btn")
        self.menu_btn.set_tooltip_text("Terminal & GEM menu")
        self.menu_btn.set_popup(self._build_menu())
        actions.pack_start(self.menu_btn, False, False, 0)
        actions.show_all()
        self.notebook.set_action_widget(actions, Gtk.PackType.END)
        self.pack_start(self.notebook, True, True, 0)

        # Compact Digital Research 25th-line Virtual Console status strip
        self.vc_status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.vc_status_bar.set_border_width(2)
        self.vc_status_lbl = Gtk.Label(label="VC0:shell[DYN] | MX:OLLAMA=FREE", xalign=0)
        self.vc_status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.vc_status_lbl.get_style_context().add_class("burp-subtle")
        self.vc_mode_btn = Gtk.Button(label="VCMODE: DYN")
        self.vc_mode_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.vc_mode_btn.set_can_focus(False)
        self.vc_mode_btn.get_style_context().add_class("term-tb-btn")
        self.vc_mode_btn.set_tooltip_text("Cycle active Virtual Console mode: DYNAMIC / BUFFERED / HOLD_ON_IO")
        self.vc_mode_btn.connect("clicked", lambda *_: self.cycle_active_vc_mode())
        self.vc_status_bar.pack_start(self.vc_status_lbl, True, True, 4)

        self.lume_read_btn = Gtk.Button(label="Lume Read")
        self.lume_read_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.lume_read_btn.set_can_focus(False)
        self.lume_read_btn.get_style_context().add_class("term-tb-btn")
        self.lume_read_btn.set_tooltip_text("Read selected or latest terminal output aloud via Lume (Ctrl+Shift+L)")
        self.lume_read_btn.connect("clicked", lambda *_: self.read_active_terminal_with_lume())

        self.lume_stop_btn = Gtk.Button(label="Stop")
        self.lume_stop_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.lume_stop_btn.set_can_focus(False)
        self.lume_stop_btn.get_style_context().add_class("term-tb-btn")
        self.lume_stop_btn.set_tooltip_text("Instant O(1) Lume barge-in stop (Ctrl+Shift+S)")
        self.lume_stop_btn.connect("clicked", lambda *_: self.stop_lume_speech())

        if self._lume_engine is not None:
            self.vc_status_bar.pack_end(self.lume_stop_btn, False, False, 0)
            self.vc_status_bar.pack_end(self.lume_read_btn, False, False, 0)

        self.vc_status_bar.pack_end(self.vc_mode_btn, False, False, 0)
        self.pack_start(self.vc_status_bar, False, False, 0)

        # High-contrast spoken caption bar above status strip (revealed only while Lume speaks)
        self.lume_caption_revealer = Gtk.Revealer()
        self.lume_caption_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.lume_caption_revealer.set_reveal_child(False)
        self.lume_caption_lbl = Gtk.Label(label="", xalign=0)
        self.lume_caption_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.lume_caption_lbl.set_margin_start(8)
        self.lume_caption_lbl.set_margin_end(8)
        self.lume_caption_lbl.set_margin_top(3)
        self.lume_caption_lbl.set_margin_bottom(3)
        self.lume_caption_revealer.add(self.lume_caption_lbl)
        self.pack_start(self.lume_caption_revealer, False, False, 0)
        self._apply_padding_css()

    def set_lume_caption(self, text: str) -> None:
        clean = str(text or "").strip()
        show = bool(clean) and (
            self._lume_engine is None
            or bool(self._lume_engine.prefs.get("high_contrast_captions", True))
        )
        if show:
            self.lume_caption_lbl.set_text(f"Lume: {clean}")
            self.lume_caption_revealer.set_reveal_child(True)
        else:
            self.lume_caption_revealer.set_reveal_child(False)
        if self._prefs_lume_panel is not None:
            try:
                self._prefs_lume_panel.update_caption(clean)
            except Exception:
                pass

    def _extract_terminal_text_for_lume(self, tab: TerminalTab | None = None, *, prefer_selection: bool = True) -> str:
        tb = tab or self.active_tab
        if tb is None:
            return ""
        term = tb.terminal
        if prefer_selection and term.get_has_selection():
            try:
                term.copy_clipboard_format(Vte.Format.TEXT)
                cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                sel = (cb.wait_for_text() or "").strip()
                if sel:
                    return sel
            except Exception:
                pass
        try:
            res = term.get_text(None)
            raw = res[0] if isinstance(res, tuple) else str(res or "")
            lines = [ln.strip() for ln in str(raw).splitlines() if ln.strip()]
            if lines:
                return "\n".join(lines[-14:])
        except Exception:
            pass
        return ""

    def read_active_terminal_with_lume(self, *, prefer_selection: bool = True) -> dict[str, Any]:
        if self._lume_engine is None:
            return {"spoken": False, "reason": "no_lume_engine"}
        txt = self._extract_terminal_text_for_lume(prefer_selection=prefer_selection)
        if not txt:
            return {"spoken": False, "reason": "empty_terminal"}
        return self._lume_engine.speak(txt, source="terminal_pane", force=True)

    def stop_lume_speech(self, *, reason: str = "terminal_hotkey") -> dict[str, Any]:
        if self._lume_engine is None:
            return {"stopped": False}
        return self._lume_engine.preempt(reason=reason)

    def dictate_into_active_terminal(self, *, seconds: float = 4.0) -> None:
        if self._lume_engine is None:
            return
        import threading

        self.set_lume_caption("Listening on local microphone (PipeWire + Audio VPIN)...")

        def _worker() -> None:
            res = self._lume_engine.dictate_once(seconds=seconds)

            def _apply() -> bool:
                if res.get("ok") and res.get("transcript"):
                    self.send_escape_then_prompt(
                        str(res["transcript"]),
                        escape_sequence="",
                        delay_ms=10,
                        submit=False,
                    )
                    self.set_lume_caption("")
                elif res.get("dead_mic_veto"):
                    self.set_lume_caption("Dead/silent microphone vetoed by Audio VPIN.")
                else:
                    self.set_lume_caption("")
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def set_tab_vcmode(self, tab: TerminalTab, mode: str) -> None:
        m = str(mode or "DYNAMIC").upper()
        if m not in ("DYNAMIC", "BUFFERED", "HOLD_ON_IO"):
            m = "DYNAMIC"
        tab.vc_mode = m
        self.refresh_vc_status_strip()

    def cycle_active_vc_mode(self) -> str:
        tab = self.active_tab()
        if tab is None:
            return "DYNAMIC"
        order = ("DYNAMIC", "BUFFERED", "HOLD_ON_IO")
        nxt = order[(order.index(tab.vc_mode) + 1) % len(order)] if tab.vc_mode in order else "DYNAMIC"
        self.set_tab_vcmode(tab, nxt)
        return nxt

    def refresh_vc_status_strip(self, mx_ollama_owner: int | None = None) -> None:
        parts: list[str] = []
        active = self.active_tab()
        for idx, t in enumerate(self.tabs):
            t.vc_id = idx
            tag = "DYN" if t.vc_mode == "DYNAMIC" else ("BUF" if t.vc_mode == "BUFFERED" else "HLD")
            star = "*" if t is active else ""
            title = (t.custom_title or t.agent_key or f"VC{idx}")[:12]
            parts.append(f"{star}VC{idx}:{title}[{tag}]")
        if not parts:
            parts.append("VC0:idle[DYN]")
        mx_txt = "FREE" if mx_ollama_owner is None else f"PID:{mx_ollama_owner}"
        self.vc_status_lbl.set_text(" | ".join(parts) + f" | MX:OLLAMA={mx_txt}")
        if active is not None:
            short = "DYN" if active.vc_mode == "DYNAMIC" else ("BUF" if active.vc_mode == "BUFFERED" else "HLD")
            self.vc_mode_btn.set_label(f"VCMODE: {short}")

    def set_detached_ui(self, detached: bool) -> None:
        """Toggle Pop-Out / Dock icon & tooltip when moving between main window and monitor 2."""
        self._detached_ui = bool(detached)
        if detached:
            self.detach_btn.set_label("\u2199")
            self.detach_btn.set_tooltip_text("Dock terminal back into GEM (Ctrl+Shift+D)")
        else:
            self.detach_btn.set_label("\u2197")
            self.detach_btn.set_tooltip_text("Pop out terminal to separate monitor window (Ctrl+Shift+D)")
        if hasattr(self, "_detach_menu_item") and self._detach_menu_item is not None:
            self._detach_menu_item.set_label(
                "Dock Terminal into GEM (Ctrl+Shift+D)" if detached else "Pop Out Terminal (Dual-Monitor, Ctrl+Shift+D)"
            )

    def set_btw_pending(self, count: int, titles: Sequence[str] = ()) -> None:
        """Update the live Merge /btw toolbar button badge & highlight when packets are staged."""
        n = max(0, int(count))
        sc = self.merge_btw_btn.get_style_context()
        if n > 0:
            self.merge_btw_btn.set_label(f"Merge /btw ({n})")
            sc.add_class("burp-verdict-warn")
            preview = "; ".join(str(t)[:60] for t in list(titles)[:3] if str(t).strip())
            tip = f"{n} pending /btw handoff ready (Ctrl+Shift+M)"
            if preview:
                tip = f"{tip}: {preview}"
            self.merge_btw_btn.set_tooltip_text(tip)
            if getattr(self, "_merge_btw_menu_item", None) is not None:
                self._merge_btw_menu_item.set_label(f"Merge /btw into Main Thread ({n}) (Ctrl+Shift+M)")
        else:
            self.merge_btw_btn.set_label("Merge /btw")
            sc.remove_class("burp-verdict-warn")
            self.merge_btw_btn.set_tooltip_text("Merge active /btw side thread into main thread (Ctrl+Shift+M)")
            if getattr(self, "_merge_btw_menu_item", None) is not None:
                self._merge_btw_menu_item.set_label("Merge /btw into Main Thread (Ctrl+Shift+M)")

    def _merge_prefs_dict(self, updates: dict[str, Any]) -> None:
        for k, v in updates.items():
            if k not in DEFAULT_TERMINAL_PREFS:
                continue
            self.term_prefs[k] = copy.deepcopy(v)
        # Keep backward compatibility: setting non-empty `font` without explicit `use_system_font` enables custom font.
        if "font" in updates and "use_system_font" not in updates:
            self.term_prefs["use_system_font"] = not bool(str(updates["font"] or "").strip())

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

        dup_item = Gtk.MenuItem(label="Duplicate Tab")
        dup_item.connect("activate", lambda *_: self.duplicate_active_tab())
        menu.append(dup_item)

        ren_item = Gtk.MenuItem(label="Rename Tab... (F2)")
        ren_item.connect("activate", lambda *_: self.rename_active_tab_dialog())
        menu.append(ren_item)

        if self._on_merge_btw is not None:
            self._merge_btw_menu_item = Gtk.MenuItem(label="Merge /btw into Main Thread (Ctrl+Shift+M)")
            self._merge_btw_menu_item.connect("activate", lambda *_: self._on_merge_btw())
            menu.append(self._merge_btw_menu_item)
        else:
            self._merge_btw_menu_item = None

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

        pref_item = Gtk.MenuItem(label="Terminal Settings... (Ctrl+,)")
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
        for lbl, key in (
            ("CLI Left | BP Right (Default)", "bp_right"),
            ("BP Left | CLI Right", "bp_left"),
            ("3-Column Ultrawide (Blue | Black | Pink)", "3col"),
            ("2-Column Blue / Pink (No CLI)", "2col"),
        ):
            li = Gtk.MenuItem(label=lbl)
            li.connect("activate", lambda _w, k=key: self._on_apply_layout(k, True))
            lsub.append(li)
        ro = Gtk.MenuItem(label="Reset 3-Column Order (Blue | Black | Pink)")
        ro.connect("activate", lambda *_: self._on_reset_order())
        lsub.append(ro)
        if self._on_toggle_detach is not None:
            lsub.append(Gtk.SeparatorMenuItem())
            self._detach_menu_item = Gtk.MenuItem(label="Pop Out Terminal (Dual-Monitor, Ctrl+Shift+D)")
            self._detach_menu_item.connect("activate", lambda *_: self._on_toggle_detach())
            lsub.append(self._detach_menu_item)
        else:
            self._detach_menu_item = None
        lay_item.set_submenu(lsub)
        menu.append(lay_item)

        tools_item = Gtk.MenuItem(label="Quick CLI Commands")
        tsub = Gtk.Menu()
        for lbl, cmd in (
            ("Run Offline Demo", "gem-dashboard demo"),
            ("Distributional Gate Probe", 'gem-dashboard observe --options \'{"A":0.55,"B":0.35,"C":0.08,"D":0.02}\' --tau 0.12'),
            ("Taint Proxy Self-Test", "gem-dashboard proxy --self-test --session-taint"),
            ("Verify Symbolic Proofs", "gem-dashboard proofs"),
        ):
            ti = Gtk.MenuItem(label=lbl)
            ti.connect("activate", lambda _w, c=cmd: self.run_in_active(c))
            tsub.append(ti)
        tools_item.set_submenu(tsub)
        menu.append(tools_item)

        self.pro_item = Gtk.CheckMenuItem(label="Logprob Geometry on Probes")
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

    def tab_descriptors(self) -> list[dict[str, Any]]:
        """Describe every open terminal tab (1-based index, active flag, PID, command, title)."""
        active = self.active_tab
        out: list[dict[str, Any]] = []
        for idx, tab in enumerate(self.tabs):
            title = ""
            try:
                title = str(tab.title_label.get_text() or "").strip()
            except Exception:
                title = tab.custom_title or tab.agent_key
            out.append({
                "tab_index": idx + 1,
                "is_active": tab is active,
                "pid": tab.pid,
                "agent_key": tab.agent_key,
                "command": tab.command or "",
                "title": title,
            })
        return out

    def focus_tab_index(self, tab_index_1based: int) -> bool:
        """Switch to a 1-based terminal tab index and focus its VTE widget."""
        idx = int(tab_index_1based) - 1
        if 0 <= idx < len(self.tabs):
            self.notebook.set_current_page(idx)
            self.focus_active()
            return True
        return False

    def _active_tab_live_cwd(self, tab: TerminalTab | None = None) -> str:
        tb = tab or self.active_tab
        if tb is not None and tb.pid:
            proc_cwd = Path(f"/proc/{tb.pid}/cwd")
            try:
                resolved = str(proc_cwd.resolve())
                if os.path.isdir(resolved):
                    return resolved
            except OSError:
                pass
        pref_cwd = str(self.term_prefs.get("start_cwd") or "").strip()
        if pref_cwd and os.path.isdir(pref_cwd):
            return pref_cwd
        return self._cwd

    def _resolve_argv(self, agent_key: str, command: str | None) -> tuple[list[str], str]:
        if command:
            argv = shlex.split(command)
            return argv, Path(argv[0]).name if argv else "cmd"
        agents = self._agents_provider()
        table = {k: (lbl, a) for k, lbl, a in agents}
        if agent_key == "shell":
            custom_shell = str(self.term_prefs.get("shell_path") or "").strip()
            if custom_shell and os.path.isfile(custom_shell) and os.access(custom_shell, os.X_OK):
                argv = [custom_shell]
                lbl = Path(custom_shell).name
            else:
                lbl, base_argv = table["shell"]
                argv = list(base_argv)
            if self.term_prefs.get("login_shell") and "-l" not in argv:
                argv.append("-l")
            return argv, lbl
        lbl, argv = table.get(agent_key) or table["shell"]
        argv = list(argv)
        if agent_key == "claude":
            argv += ["--append-system-prompt", self._bridge_prompt]
        return argv, lbl

    def _merged_spawn_env(self) -> list[str]:
        base = list(self._env_provider())
        extra = parse_custom_env_text(str(self.term_prefs.get("custom_env") or ""))
        if not extra:
            return base
        env_map: dict[str, str] = {}
        for item in base:
            if "=" in item:
                k, v = item.split("=", 1)
                env_map[k] = v
        env_map.update(extra)
        return [f"{k}={v}" for k, v in env_map.items()]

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
        custom_title: str | None = None
        if title:
            custom_title = str(title).strip()[:32] or None
            if custom_title:
                default_title = custom_title
        pref_cwd = str(self.term_prefs.get("start_cwd") or "").strip()
        if cwd and Path(cwd).is_dir():
            spawn_cwd = cwd
        elif pref_cwd and Path(pref_cwd).is_dir():
            spawn_cwd = pref_cwd
        else:
            spawn_cwd = self._cwd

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

        tab_eb = Gtk.EventBox()
        tab_eb.set_visible_window(False)
        tab_hdr = Gtk.Box(spacing=4)
        lbl = Gtk.Label(label=default_title)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_width_chars(10)
        lbl.set_max_width_chars(20)
        close_btn = Gtk.Button(label="\u00d7")
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.get_style_context().add_class("term-tb-btn")
        close_btn.set_tooltip_text("Close tab (Ctrl+Shift+W)")
        tab_hdr.pack_start(lbl, True, True, 0)
        tab_hdr.pack_end(close_btn, False, False, 0)
        tab_eb.add(tab_hdr)
        tab_eb.show_all()

        tab = TerminalTab(
            container=page_box,
            terminal=term,
            scrollbar=vscroll,
            title_label=lbl,
            agent_key=agent_key,
            command=command,
            url_tag=url_tag,
            custom_title=custom_title,
        )
        self._apply_prefs_to_tab(tab)

        close_btn.connect("clicked", lambda *_: self.request_close_tab(tab))
        tab_eb.connect("button-press-event", lambda _w, ev, tb=tab: self._on_tab_header_click(tb, ev))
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
                self._merged_spawn_env(),
                GLib.SpawnFlags.SEARCH_PATH,
                None,
                None,
                None,
            )
        except (GLib.Error, OSError):
            ok, pid = False, None
        tab.pid = pid if ok else None

        # Optional startup command for interactive shell tabs
        startup_cmd = str(self.term_prefs.get("startup_command") or "").strip()
        if ok and agent_key == "shell" and command is None and startup_cmd:
            GLib.timeout_add(180, lambda tm=term, cmd=startup_cmd: (tm.feed_child((cmd + "\n").encode("utf-8")), False)[1])

        self.tabs.append(tab)
        page_idx = self.notebook.append_page(page_box, tab_eb)
        self.notebook.set_tab_reorderable(page_box, True)
        if switch_to:
            self.notebook.set_current_page(page_idx)
            term.grab_focus()
        if self._on_active_changed is not None:
            self._on_active_changed(agent_key if not command else argv[0])
        return tab

    def duplicate_active_tab(self) -> TerminalTab | None:
        tab = self.active_tab
        if tab is None:
            return self.new_tab("shell")
        return self.new_tab(tab.agent_key, command=tab.command, cwd=self._active_tab_live_cwd(tab), switch_to=True)

    def rename_tab(self, tab: TerminalTab, new_title: str) -> None:
        clean = (new_title or "").strip()[:32]
        tab.custom_title = clean or None
        if clean:
            tab.title_label.set_text(clean)
            tab.title_label.set_tooltip_text(clean)
        else:
            osc = (tab.terminal.get_window_title() or "").strip() or tab.agent_key
            tab.title_label.set_text(osc)

    def rename_active_tab_dialog(self, tab: TerminalTab | None = None) -> None:
        tb = tab or self.active_tab
        if tb is None:
            return
        top = self.get_toplevel()
        dlg = Gtk.Dialog(
            title="Rename Terminal Tab",
            transient_for=top if isinstance(top, Gtk.Window) else None,
            modal=True,
        )
        dlg.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Rename", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_border_width(12)
        box.set_spacing(6)
        box.pack_start(Gtk.Label(label="Tab title (leave blank to follow shell automatically):", xalign=0), False, False, 0)
        ent = Gtk.Entry()
        ent.set_text(tb.custom_title or tb.title_label.get_text() or "")
        ent.set_activates_default(True)
        box.pack_start(ent, False, False, 0)
        dlg.show_all()
        resp = dlg.run()
        txt = ent.get_text()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK:
            self.rename_tab(tb, txt)

    def _on_tab_header_click(self, tab: TerminalTab, ev: Gdk.EventButton) -> bool:
        if ev.button == 2 and self.term_prefs.get("middle_click_close", True):
            self.request_close_tab(tab)
            return True
        if ev.button == 3:
            menu = Gtk.Menu()
            for lbl, cb in (
                ("Rename Tab... (F2)", lambda: self.rename_active_tab_dialog(tab)),
                ("Duplicate Tab", lambda: self.new_tab(tab.agent_key, command=tab.command, cwd=self._active_tab_live_cwd(tab))),
                ("Close Tab", lambda: self.request_close_tab(tab)),
            ):
                mi = Gtk.MenuItem(label=lbl)
                mi.connect("activate", lambda *_a, fn=cb: fn())
                menu.append(mi)
            menu.show_all()
            menu.popup_at_pointer(ev)
            return True
        return False

    def request_close_tab(self, tab: TerminalTab) -> None:
        if self.term_prefs.get("confirm_close_running") and tab.pid is not None:
            top = self.get_toplevel()
            dlg = Gtk.MessageDialog(
                transient_for=top if isinstance(top, Gtk.Window) else None,
                modal=True,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.OK_CANCEL,
                text="Close running terminal tab?",
            )
            dlg.format_secondary_text("Closing this tab will end the running shell or process inside it.")
            resp = dlg.run()
            dlg.destroy()
            if resp != Gtk.ResponseType.OK:
                return
        self.close_tab_obj(tab)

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
        if self._prefs_window is not None:
            try:
                self._prefs_window.destroy()
            except Exception:
                pass
            self._prefs_window = None
        for tab in list(self.tabs):
            self._kill_tab(tab)

    def _on_child_exit(self, tab: TerminalTab) -> None:
        tab.pid = None
        try:
            tab.terminal.feed(b"\r\n[Process exited. Press Ctrl+Shift+T for a new tab or close this tab.]\r\n")
        except Exception:
            pass

    def _on_title_changed(self, tab: TerminalTab, term: Vte.Terminal) -> None:
        if tab.custom_title:
            return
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
                self.request_close_tab(tab)
                return True
            if ev.keyval in (Gdk.KEY_F, Gdk.KEY_f):
                self.set_search_visible(True)
                return True
            if ev.keyval in (Gdk.KEY_M, Gdk.KEY_m) and self._on_merge_btw is not None:
                self._on_merge_btw()
                return True
            if ev.keyval in (Gdk.KEY_L, Gdk.KEY_l) and self._lume_engine is not None:
                self.read_active_terminal_with_lume(prefer_selection=True)
                return True
            if ev.keyval in (Gdk.KEY_S, Gdk.KEY_s) and self._lume_engine is not None:
                self.stop_lume_speech(reason="terminal_ctrl_shift_s")
                return True
            if ev.keyval in (Gdk.KEY_P, Gdk.KEY_p) and self._lume_engine is not None:
                self._lume_engine.toggle_pause()
                return True
        if mods == (ctrl | alt) and ev.keyval in (Gdk.KEY_V, Gdk.KEY_v) and self._lume_engine is not None:
            self.dictate_into_active_terminal(seconds=4.0)
            return True
        if (
            self._lume_engine is not None
            and self._lume_engine.prefs.get("barge_in_on_input", True)
            and ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter)
            and self._lume_engine.dsp.get_telemetry().get("state") in ("S2_SYNTH", "S3_SPEAK")
        ):
            self._lume_engine.preempt(reason="terminal_enter_barge_in")
        if mods == ctrl:
            if ev.keyval == Gdk.KEY_comma:
                self.open_preferences_dialog()
                return True
            if ev.keyval == Gdk.KEY_Page_Down:
                self.notebook.next_page()
                return True
            if ev.keyval == Gdk.KEY_Page_Up:
                self.notebook.prev_page()
                return True
        if mods == 0 and ev.keyval == Gdk.KEY_F2:
            self.rename_active_tab_dialog(tab)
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
            ("Duplicate Tab", lambda: self.duplicate_active_tab()),
            ("Rename Tab... (F2)", lambda: self.rename_active_tab_dialog(tab)),
        ]
        if self._on_merge_btw is not None:
            ctx_items.append(("Merge /btw into Main Thread (Ctrl+Shift+M)", self._on_merge_btw))
        if self._lume_engine is not None:
            ctx_items.extend([
                ("Read Selection Aloud via Lume (Ctrl+Shift+L)", lambda: self.read_active_terminal_with_lume(prefer_selection=True)),
                ("Read Latest Output Aloud via Lume", lambda: self.read_active_terminal_with_lume(prefer_selection=False)),
                ("Dictate into Prompt via Lume (Ctrl+Alt+V)", lambda: self.dictate_into_active_terminal(seconds=4.0)),
                ("Stop Lume Speech (Ctrl+Shift+S)", lambda: self.stop_lume_speech(reason="terminal_ctx_stop")),
                ("Lume Accessibility Settings...", lambda: self.open_preferences_dialog(initial_page="lume")),
            ])
        ctx_items.extend([
            ("Close Tab (Ctrl+Shift+W)", lambda: self.request_close_tab(tab)),
            ("Reset & Clear", lambda: tab.terminal.reset(True, True)),
            ("Terminal Settings... (Ctrl+,)", lambda: self.open_preferences_dialog()),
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
        if not self.term_prefs.get("use_system_font", True):
            custom = str(self.term_prefs.get("font") or "").strip()
            if custom:
                return Pango.FontDescription.from_string(custom)
        return self._system_mono_font

    def _effective_palette_tuple(self) -> tuple[str, str, tuple[str, ...]] | None:
        scheme_name = str(self.term_prefs.get("scheme", "System"))
        scheme = TERMINAL_SCHEMES.get(scheme_name)
        custom_on = bool(self.term_prefs.get("custom_colors", False))
        custom_pal = self.term_prefs.get("palette_16") or []
        if not custom_on and scheme is None:
            return None
        if scheme is not None:
            fg, bg, pal = scheme
        else:
            fg, bg, pal = "#eeeeec", "#131316", _DEFAULT_ANSI_16
        if custom_on:
            fg = str(self.term_prefs.get("fg_color") or fg)
            bg = str(self.term_prefs.get("bg_color") or bg)
            if isinstance(custom_pal, (list, tuple)) and len(custom_pal) == 16:
                pal = tuple(str(c) for c in custom_pal)
        return fg, bg, pal

    def _apply_padding_css(self) -> None:
        px = max(0, min(24, int(self.term_prefs.get("padding_px", 6))))
        css = f".panel-center vte-terminal {{ padding: {px}px; }}\n"
        try:
            self._pad_provider.load_from_data(css.encode("utf-8"))
        except Exception:
            pass

    def _apply_notebook_tab_pos(self) -> None:
        pos = Gtk.PositionType.BOTTOM if str(self.term_prefs.get("tab_position", "top")).lower() == "bottom" else Gtk.PositionType.TOP
        self.notebook.set_tab_pos(pos)

    def _apply_prefs_to_terminal(self, term: Vte.Terminal) -> None:
        eff = self._effective_palette_tuple()
        op = max(65, min(100, int(self.term_prefs.get("bg_opacity", 100)))) / 100.0
        if eff is None:
            term.set_colors(None, None, [])
        else:
            fg, bg, pal = eff
            term.set_colors(_rgba(fg), _rgba(bg, alpha=op), [_rgba(c) for c in pal])

        if self.term_prefs.get("custom_colors"):
            cur_hex = str(self.term_prefs.get("cursor_color") or "").strip()
            term.set_color_cursor(_rgba(cur_hex) if cur_hex else None)
            hl_bg = str(self.term_prefs.get("highlight_bg") or "").strip()
            term.set_color_highlight(_rgba(hl_bg) if hl_bg else None)
            hl_fg = str(self.term_prefs.get("highlight_fg") or "").strip()
            term.set_color_highlight_foreground(_rgba(hl_fg) if hl_fg else None)
            bold_hex = str(self.term_prefs.get("bold_color") or "").strip()
            term.set_color_bold(_rgba(bold_hex) if bold_hex else None)
        else:
            term.set_color_cursor(None)
            term.set_color_highlight(None)
            term.set_color_highlight_foreground(None)
            term.set_color_bold(None)

        term.set_bold_is_bright(bool(self.term_prefs.get("bold_is_bright", True)))
        term.set_allow_bold(bool(self.term_prefs.get("allow_bold", True)))
        term.set_font(self._effective_font())
        term.set_font_scale(self._font_scale)
        cw = max(0.85, min(1.50, float(self.term_prefs.get("cell_width_scale", 1.0))))
        ch = max(1.00, min(1.80, float(self.term_prefs.get("cell_height_scale", 1.05))))
        term.set_cell_width_scale(cw)
        term.set_cell_height_scale(ch)
        term.set_scrollback_lines(int(self.term_prefs.get("scrollback", 10000)))
        term.set_scroll_on_keystroke(bool(self.term_prefs.get("scroll_on_keystroke", True)))
        term.set_scroll_on_output(bool(self.term_prefs.get("scroll_on_output", False)))
        term.set_rewrap_on_resize(bool(self.term_prefs.get("rewrap_on_resize", True)))
        term.set_cursor_shape(CURSOR_SHAPES.get(str(self.term_prefs.get("cursor_shape", "Block")), Vte.CursorShape.BLOCK))
        term.set_cursor_blink_mode(CURSOR_BLINKS.get(str(self.term_prefs.get("cursor_blink", "System")), Vte.CursorBlinkMode.SYSTEM))
        term.set_audible_bell(bool(self.term_prefs.get("audible_bell", False)))
        term.set_allow_hyperlink(bool(self.term_prefs.get("allow_hyperlinks", True)))
        wc = str(self.term_prefs.get("word_char_exceptions") or "").strip()
        try:
            term.set_word_char_exceptions(wc or DEFAULT_WORD_CHARS)
        except Exception:
            pass

    def _apply_prefs_to_tab(self, tab: TerminalTab) -> None:
        self._apply_prefs_to_terminal(tab.terminal)
        show_sb = bool(self.term_prefs.get("show_scrollbar", True))
        tab.scrollbar.set_visible(show_sb)
        tab.scrollbar.set_no_show_all(not show_sb)

    def apply_prefs(self, updates: dict[str, Any] | None = None, *, persist: bool = True) -> dict[str, Any]:
        if updates:
            self._merge_prefs_dict(updates)
        self._apply_padding_css()
        self._apply_notebook_tab_pos()
        for tab in self.tabs:
            self._apply_prefs_to_tab(tab)
        if persist:
            self._on_save_prefs(copy.deepcopy(self.term_prefs))
        return copy.deepcopy(self.term_prefs)

    def reset_prefs_to_defaults(self, *, keep_profiles: bool = True) -> dict[str, Any]:
        saved_profiles = copy.deepcopy(self.term_prefs.get("profiles") or {}) if keep_profiles else {}
        self.term_prefs = copy.deepcopy(DEFAULT_TERMINAL_PREFS)
        self.term_prefs["profiles"] = saved_profiles
        return self.apply_prefs(persist=True)

    def save_profile(self, name: str) -> bool:
        clean = (name or "").strip()[:40]
        if not clean or clean == "Default":
            return False
        snap = {k: copy.deepcopy(v) for k, v in self.term_prefs.items() if k not in _PROFILE_SKIP_KEYS}
        profs = dict(self.term_prefs.get("profiles") or {})
        profs[clean] = snap
        self.term_prefs["profiles"] = profs
        self.term_prefs["active_profile"] = clean
        self.apply_prefs(persist=True)
        return True

    def load_profile(self, name: str) -> bool:
        if name == "Default":
            self.term_prefs["active_profile"] = "Default"
            self.apply_prefs(persist=True)
            return True
        profs = self.term_prefs.get("profiles") or {}
        if name not in profs or not isinstance(profs[name], dict):
            return False
        self._merge_prefs_dict(profs[name])
        self.term_prefs["active_profile"] = name
        self.apply_prefs(persist=True)
        return True

    def delete_profile(self, name: str) -> bool:
        profs = dict(self.term_prefs.get("profiles") or {})
        if name == "Default" or name not in profs:
            return False
        del profs[name]
        self.term_prefs["profiles"] = profs
        if self.term_prefs.get("active_profile") == name:
            self.term_prefs["active_profile"] = "Default"
        self.apply_prefs(persist=True)
        return True

    def sync_from_ubuntu_terminal(self) -> dict[str, Any]:
        """Pull live Ubuntu Ptyxis / GNOME Terminal settings and apply instantly."""
        updates = read_ubuntu_terminal_settings()
        return self.apply_prefs(updates, persist=True)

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

    def send_escape_then_prompt(
        self,
        prompt_text: str,
        *,
        escape_sequence: str = "\x1b",
        delay_ms: int = 180,
        submit_delay_ms: int = 40,
        submit: bool = True,
        terminal: Any | None = None,
    ) -> bool:
        """Exit any /btw overlay with Esc, then submit (or prefill) a sanitized single-line prompt."""
        term = terminal if terminal is not None else self.active_terminal
        if term is None:
            return False
        trailing_space = (not submit) and str(prompt_text or "").endswith(" ")
        clean_prompt = _sanitize_btw_prompt(prompt_text)
        if not clean_prompt:
            return False
        if trailing_space:
            clean_prompt = clean_prompt + " "
        if hasattr(term, "grab_focus"):
            try:
                term.grab_focus()
            except Exception:
                pass
        if escape_sequence:
            term.feed_child(str(escape_sequence).encode("utf-8"))

        prompt_bytes = clean_prompt.encode("utf-8")
        if int(delay_ms) <= 0:
            term.feed_child(prompt_bytes)
            if submit:
                term.feed_child(b"\r")
            return True

        def _send_submit() -> bool:
            try:
                term.feed_child(b"\r")
            except Exception:
                pass
            return False

        def _send_prompt() -> bool:
            try:
                term.feed_child(prompt_bytes)
                if submit:
                    if int(submit_delay_ms) <= 0:
                        term.feed_child(b"\r")
                    else:
                        GLib.timeout_add(int(submit_delay_ms), _send_submit)
            except Exception:
                pass
            return False

        GLib.timeout_add(int(delay_ms), _send_prompt)
        return True

    def reset_active_terminal(self) -> None:
        term = self.active_terminal
        if term is not None:
            term.reset(True, True)

    def focus_active(self) -> None:
        term = self.active_terminal
        if term is not None:
            term.grab_focus()

    # ---------------------------------------- Ubuntu Settings-style Preferences
    @staticmethod
    def _pref_group(title: str, subtitle: str = "") -> tuple[Gtk.Box, Gtk.Box]:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hdr = Gtk.Label(xalign=0)
        hdr.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        hdr.get_style_context().add_class("ubuntu-pref-heading")
        wrap.pack_start(hdr, False, False, 0)
        if subtitle:
            sub = Gtk.Label(label=subtitle, xalign=0)
            sub.get_style_context().add_class("ubuntu-pref-sub")
            sub.set_line_wrap(True)
            wrap.pack_start(sub, False, False, 0)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        card.get_style_context().add_class("ubuntu-pref-group")
        wrap.pack_start(card, False, False, 2)
        return wrap, card

    @staticmethod
    def _pref_row(card: Gtk.Box, title: str, subtitle: str, control: Gtk.Widget, *, first: bool = False) -> Gtk.Box:
        if not first:
            card.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.get_style_context().add_class("ubuntu-pref-row")
        lhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_lbl = Gtk.Label(label=title, xalign=0)
        lhs.pack_start(t_lbl, False, False, 0)
        if subtitle:
            s_lbl = Gtk.Label(label=subtitle, xalign=0)
            s_lbl.get_style_context().add_class("ubuntu-pref-sub")
            s_lbl.set_line_wrap(True)
            lhs.pack_start(s_lbl, False, False, 0)
        control.set_valign(Gtk.Align.CENTER)
        row.pack_start(lhs, True, True, 0)
        row.pack_end(control, False, False, 0)
        card.pack_start(row, False, False, 0)
        return row

    def open_preferences_dialog(self, initial_page: str | None = None) -> Gtk.Window:
        """Open (or focus) the non-blocking Ubuntu Settings-style Terminal Settings window."""
        if self._prefs_window is not None:
            if initial_page and self._prefs_stack is not None:
                self._prefs_stack.set_visible_child_name(initial_page)
            self._prefs_window.present()
            return self._prefs_window

        top = self.get_toplevel()
        win = Gtk.Window(title="Terminal Settings")
        if isinstance(top, Gtk.Window):
            win.set_transient_for(top)
        win.set_modal(False)
        win.set_default_size(760, 560)
        win.set_size_request(620, 440)
        win.get_style_context().add_class("ubuntu-prefs-win")
        self._prefs_window = win

        def _on_close(*_a: Any) -> bool:
            self._prefs_window = None
            self._prefs_stack = None
            self._prefs_lume_panel = None
            return False

        win.connect("destroy", _on_close)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        win.add(root)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        root.pack_start(body, True, True, 0)

        stack = Gtk.Stack()
        self._prefs_stack = stack
        stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        stack.set_transition_duration(120)
        sidebar = Gtk.StackSidebar()
        sidebar.set_stack(stack)
        sidebar.set_size_request(164, -1)
        sidebar.get_style_context().add_class("ubuntu-pref-sidebar")
        body.pack_start(sidebar, False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        body.pack_start(stack, True, True, 0)

        # Keep widget handles so Sync / Reset / Profile Load refreshes all controls cleanly
        ctrls: dict[str, Any] = {}

        def _make_page() -> tuple[Gtk.ScrolledWindow, Gtk.Box]:
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            vb.set_border_width(16)
            sc.add(vb)
            return sc, vb

        # ================================================================ 1. Appearance
        sc_app, p_app = _make_page()

        # 1a. Profiles & Ubuntu Sync
        g_prof, c_prof = self._pref_group("Profiles & Ubuntu Sync", "Save your favorite looks or copy Ubuntu Terminal settings in one click.")
        prof_box = Gtk.Box(spacing=6)
        cb_prof = Gtk.ComboBoxText()
        ctrls["profile_combo"] = cb_prof

        def _rebuild_profiles_combo() -> None:
            self._prefs_ui_syncing = True
            try:
                cb_prof.remove_all()
                names = ["Default"] + sorted((self.term_prefs.get("profiles") or {}).keys())
                for n in names:
                    cb_prof.append_text(n)
                act = str(self.term_prefs.get("active_profile") or "Default")
                cb_prof.set_active(names.index(act) if act in names else 0)
            finally:
                self._prefs_ui_syncing = False

        def _on_prof_changed(w: Gtk.ComboBoxText) -> None:
            if self._prefs_ui_syncing:
                return
            name = w.get_active_text()
            if name:
                self.load_profile(name)
                _sync_widgets_from_prefs()

        cb_prof.connect("changed", _on_prof_changed)
        b_save_p = Gtk.Button(label="Save As...")
        b_del_p = Gtk.Button(label="Delete")

        def _on_save_profile(_b: Gtk.Button) -> None:
            d = Gtk.Dialog(title="Save Terminal Profile", transient_for=win, modal=True)
            d.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Save", Gtk.ResponseType.OK)
            d.set_default_response(Gtk.ResponseType.OK)
            ca = d.get_content_area()
            ca.set_border_width(12)
            ca.set_spacing(6)
            ca.pack_start(Gtk.Label(label="Profile name:", xalign=0), False, False, 0)
            ent = Gtk.Entry()
            ent.set_placeholder_text("e.g. Night Coding, High Contrast")
            ent.set_activates_default(True)
            ca.pack_start(ent, False, False, 0)
            d.show_all()
            r = d.run()
            pname = ent.get_text().strip()
            d.destroy()
            if r == Gtk.ResponseType.OK and pname and self.save_profile(pname):
                _rebuild_profiles_combo()

        def _on_del_profile(_b: Gtk.Button) -> None:
            cur = cb_prof.get_active_text() or "Default"
            if self.delete_profile(cur):
                _rebuild_profiles_combo()

        b_save_p.connect("clicked", _on_save_profile)
        b_del_p.connect("clicked", _on_del_profile)
        prof_box.pack_start(cb_prof, False, False, 0)
        prof_box.pack_start(b_save_p, False, False, 0)
        prof_box.pack_start(b_del_p, False, False, 0)
        self._pref_row(c_prof, "Active Profile", "Switch between saved terminal presets", prof_box, first=True)

        sync_box = Gtk.Box(spacing=6)
        b_ubuntu = Gtk.Button(label="Sync from Ubuntu")
        b_ubuntu.set_tooltip_text("Copy font, cursor, bell, scrollbar, and palette mode from Ubuntu Ptyxis / GNOME Terminal")
        b_exp = Gtk.Button(label="Export JSON")
        b_imp = Gtk.Button(label="Import JSON")

        def _on_sync_ubuntu(_b: Gtk.Button) -> None:
            self.sync_from_ubuntu_terminal()
            _sync_widgets_from_prefs()
            status_lbl.set_text("Synced live settings from Ubuntu desktop terminal.")

        def _on_export_json(_b: Gtk.Button) -> None:
            fc = Gtk.FileChooserDialog(title="Export Terminal Settings", transient_for=win, action=Gtk.FileChooserAction.SAVE)
            fc.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Save", Gtk.ResponseType.OK)
            fc.set_current_name("gem-terminal-settings.json")
            if fc.run() == Gtk.ResponseType.OK and fc.get_filename():
                Path(fc.get_filename()).write_text(json.dumps(self.term_prefs, indent=2), encoding="utf-8")
                status_lbl.set_text(f"Exported settings to {Path(fc.get_filename()).name}")
            fc.destroy()

        def _on_import_json(_b: Gtk.Button) -> None:
            fc = Gtk.FileChooserDialog(title="Import Terminal Settings", transient_for=win, action=Gtk.FileChooserAction.OPEN)
            fc.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Import", Gtk.ResponseType.OK)
            if fc.run() == Gtk.ResponseType.OK and fc.get_filename():
                try:
                    data = json.loads(Path(fc.get_filename()).read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        self.apply_prefs(data, persist=True)
                        _sync_widgets_from_prefs()
                        status_lbl.set_text(f"Imported settings from {Path(fc.get_filename()).name}")
                except Exception as exc:
                    status_lbl.set_text(f"Import failed: {exc}")
            fc.destroy()

        b_ubuntu.connect("clicked", _on_sync_ubuntu)
        b_exp.connect("clicked", _on_export_json)
        b_imp.connect("clicked", _on_import_json)
        sync_box.pack_start(b_ubuntu, False, False, 0)
        sync_box.pack_start(b_exp, False, False, 0)
        sync_box.pack_start(b_imp, False, False, 0)
        self._pref_row(c_prof, "Ubuntu & Backup", "Match Ubuntu's native terminal or move settings between computers", sync_box)
        p_app.pack_start(g_prof, False, False, 0)

        # 1b. Color Palette & Custom Colors
        g_col, c_col = self._pref_group("Colors", "Pick a built-in palette or customize every color directly.")
        cb_scheme = Gtk.ComboBoxText()
        scheme_names = list(TERMINAL_SCHEMES.keys())
        for n in scheme_names:
            cb_scheme.append_text(n)
        ctrls["scheme"] = cb_scheme
        self._pref_row(c_col, "Color Palette", "Follow Ubuntu's desktop theme or choose a curated scheme", cb_scheme, first=True)

        # Live swatch preview strip
        swatch_da = Gtk.DrawingArea()
        swatch_da.set_size_request(-1, 28)

        def _draw_swatch(_da: Gtk.DrawingArea, cr: Any) -> bool:
            w = _da.get_allocated_width()
            h = _da.get_allocated_height()
            eff = self._effective_palette_tuple()
            if eff is None:
                fg, bg, pal = "#eeeeec", "#1d1d20", _DEFAULT_ANSI_16
            else:
                fg, bg, pal = eff
            c_bg = _rgba(bg)
            cr.set_source_rgb(c_bg.red, c_bg.green, c_bg.blue)
            cr.rectangle(0, 0, w, h)
            cr.fill()
            # Draw fg + 16 ANSI color chips across the strip
            chips = [fg] + list(pal)
            cw = max(8.0, (w - 16.0) / len(chips))
            for idx, hx in enumerate(chips):
                c = _rgba(hx)
                cr.set_source_rgb(c.red, c.green, c.blue)
                cr.rectangle(8.0 + idx * cw + 1.5, 6.0, max(4.0, cw - 3.0), max(6.0, h - 12.0))
                cr.fill()
            return False

        swatch_da.connect("draw", _draw_swatch)
        ctrls["swatch"] = swatch_da
        sw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sw_box.set_border_width(8)
        sw_box.pack_start(swatch_da, False, False, 0)
        c_col.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        c_col.pack_start(sw_box, False, False, 0)

        sw_custom = Gtk.Switch()
        ctrls["custom_colors"] = sw_custom
        self._pref_row(c_col, "Use Custom Colors", "Override text, background, cursor, selection, and ANSI colors", sw_custom)

        custom_grid_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        custom_grid_wrap.set_border_width(10)
        pick_grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        color_specs = (
            ("fg_color", "Text", "#eeeeec"),
            ("bg_color", "Background", "#131316"),
            ("cursor_color", "Cursor", "#3b82f6"),
            ("highlight_bg", "Selection", "#3b82f6"),
            ("bold_color", "Bold Text", "#ffffff"),
        )
        color_btns: dict[str, Gtk.ColorButton] = {}
        for idx, (key, lbl, fb) in enumerate(color_specs):
            r_i, c_i = divmod(idx, 3)
            box_c = Gtk.Box(spacing=6)
            cb = Gtk.ColorButton()
            cb.set_rgba(_rgba(str(self.term_prefs.get(key) or fb)))
            cb.connect("color-set", lambda w, k=key: (not self._prefs_ui_syncing) and (self.apply_prefs({k: _rgba_to_hex(w.get_rgba()), "custom_colors": True}), swatch_da.queue_draw()))
            color_btns[key] = cb
            box_c.pack_start(Gtk.Label(label=lbl, xalign=0), False, False, 0)
            box_c.pack_end(cb, False, False, 0)
            pick_grid.attach(box_c, c_i, r_i, 1, 1)
        ctrls["color_btns"] = color_btns
        custom_grid_wrap.pack_start(pick_grid, False, False, 0)

        # Expandable 16-color ANSI palette grid
        ansi_exp = Gtk.Expander(label="Customize 16 ANSI Colors")
        ansi_grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        ansi_grid.set_margin_top(6)
        ansi_btns: list[Gtk.ColorButton] = []
        ansi_names = (
            "Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White",
            "Br Black", "Br Red", "Br Green", "Br Yellow", "Br Blue", "Br Magenta", "Br Cyan", "Br White",
        )
        for idx in range(16):
            ab = Gtk.ColorButton()
            ab.set_tooltip_text(f"ANSI {idx}: {ansi_names[idx]}")

            def _on_ansi_set(w: Gtk.ColorButton, i: int = idx) -> None:
                if self._prefs_ui_syncing:
                    return
                eff = self._effective_palette_tuple()
                cur_pal = list(eff[2]) if eff is not None else list(_DEFAULT_ANSI_16)
                cur_pal[i] = _rgba_to_hex(w.get_rgba())
                self.apply_prefs({"palette_16": cur_pal, "custom_colors": True})
                swatch_da.queue_draw()

            ab.connect("color-set", _on_ansi_set)
            ansi_btns.append(ab)
            ansi_grid.attach(ab, idx % 8, idx // 8, 1, 1)
        ctrls["ansi_btns"] = ansi_btns
        ansi_exp.add(ansi_grid)
        custom_grid_wrap.pack_start(ansi_exp, False, False, 0)
        ctrls["custom_wrap"] = custom_grid_wrap
        c_col.pack_start(custom_grid_wrap, False, False, 0)

        sc_op = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 65, 100, 1)
        sc_op.set_size_request(150, -1)
        sc_op.set_value_pos(Gtk.PositionType.RIGHT)
        ctrls["bg_opacity"] = sc_op
        self._pref_row(c_col, "Background Opacity (%)", "Keep 100% for crisp contrast or lower slightly for tint", sc_op)

        sw_bb = Gtk.Switch()
        ctrls["bold_is_bright"] = sw_bb
        self._pref_row(c_col, "Show Bold Text in Bright Colors", "Matches standard Ubuntu and GNOME Terminal behavior", sw_bb)

        sw_ab = Gtk.Switch()
        ctrls["allow_bold"] = sw_ab
        self._pref_row(c_col, "Allow Bold Text", "Render bold terminal output with thicker font weight", sw_ab)

        cb_scheme.connect(
            "changed",
            lambda w: (not self._prefs_ui_syncing) and (
                self.apply_prefs({"scheme": w.get_active_text(), "custom_colors": False}),
                _sync_widgets_from_prefs(),
            ),
        )
        sw_custom.connect(
            "notify::active",
            lambda w, _p: (not self._prefs_ui_syncing) and (
                self.apply_prefs({"custom_colors": bool(w.get_active())}),
                custom_grid_wrap.set_sensitive(bool(w.get_active())),
                swatch_da.queue_draw(),
            ),
        )
        sc_op.connect("value-changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"bg_opacity": int(w.get_value())}))
        sw_bb.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"bold_is_bright": bool(w.get_active())}))
        sw_ab.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"allow_bold": bool(w.get_active())}))

        p_app.pack_start(g_col, False, False, 0)
        stack.add_titled(sc_app, "appearance", "Appearance")

        # ============================================================== 2. Text & Layout
        sc_txt, p_txt = _make_page()

        g_font, c_font = self._pref_group("Font & Zoom", "Follow Ubuntu's monospace font or pick your own.")
        sw_sys_f = Gtk.Switch()
        ctrls["use_system_font"] = sw_sys_f
        self._pref_row(c_font, "Use Ubuntu System Monospace Font", "Automatically follows Ubuntu Settings font changes", sw_sys_f, first=True)

        fb = Gtk.FontButton()
        ctrls["font_btn"] = fb
        self._pref_row(c_font, "Custom Terminal Font", "Used whenever System Monospace Font is turned off", fb)

        zoom_box = Gtk.Box(spacing=4)
        z_out = Gtk.Button(label="-")
        z_rst = Gtk.Button(label="100%")
        z_in = Gtk.Button(label="+")
        z_out.connect("clicked", lambda *_: self._on_scale_delta(-0.1))
        z_rst.connect("clicked", lambda *_: self._on_scale_delta(None))
        z_in.connect("clicked", lambda *_: self._on_scale_delta(0.1))
        for b in (z_out, z_rst, z_in):
            zoom_box.pack_start(b, False, False, 0)
        self._pref_row(c_font, "Text Zoom", "Keyboard shortcuts: Ctrl++ / Ctrl+- / Ctrl+0", zoom_box)

        sw_sys_f.connect(
            "notify::active",
            lambda w, _p: (not self._prefs_ui_syncing) and (
                self.apply_prefs({"use_system_font": bool(w.get_active())}),
                fb.set_sensitive(not bool(w.get_active())),
            ),
        )
        fb.connect("font-set", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"font": w.get_font(), "use_system_font": False}))
        p_txt.pack_start(g_font, False, False, 0)

        g_sp, c_sp = self._pref_group("Spacing & Layout", "Fine-tune breathing room, scrollbar, and tab bar.")
        sp_cw = Gtk.SpinButton.new_with_range(0.85, 1.50, 0.05)
        sp_cw.set_digits(2)
        ctrls["cell_width_scale"] = sp_cw
        self._pref_row(c_sp, "Character Width", "Horizontal spacing multiplier (1.00 = normal)", sp_cw, first=True)

        sp_ch = Gtk.SpinButton.new_with_range(1.00, 1.80, 0.05)
        sp_ch.set_digits(2)
        ctrls["cell_height_scale"] = sp_ch
        self._pref_row(c_sp, "Line Height", "Vertical breathing room between lines (1.05 = comfortable)", sp_ch)

        sp_pad = Gtk.SpinButton.new_with_range(0, 24, 1)
        ctrls["padding_px"] = sp_pad
        self._pref_row(c_sp, "Inner Padding (px)", "Margin inside the terminal edges", sp_pad)

        sw_sb = Gtk.Switch()
        ctrls["show_scrollbar"] = sw_sb
        self._pref_row(c_sp, "Show Scrollbar", "Display vertical scrollbar on the right edge of each tab", sw_sb)

        cb_tpos = Gtk.ComboBoxText()
        cb_tpos.append_text("Top")
        cb_tpos.append_text("Bottom")
        ctrls["tab_position"] = cb_tpos
        self._pref_row(c_sp, "Tab Bar Position", "Place terminal tabs at the top or bottom of the center column", cb_tpos)

        sw_mid = Gtk.Switch()
        ctrls["middle_click_close"] = sw_mid
        self._pref_row(c_sp, "Middle-Click Closes Tab", "Matches Ubuntu Ptyxis tab behavior", sw_mid)

        sp_cw.connect("value-changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"cell_width_scale": round(w.get_value(), 2)}))
        sp_ch.connect("value-changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"cell_height_scale": round(w.get_value(), 2)}))
        sp_pad.connect("value-changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"padding_px": int(w.get_value())}))
        sw_sb.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"show_scrollbar": bool(w.get_active())}))
        cb_tpos.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"tab_position": (w.get_active_text() or "Top").lower()}))
        sw_mid.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"middle_click_close": bool(w.get_active())}))

        p_txt.pack_start(g_sp, False, False, 0)
        stack.add_titled(sc_txt, "text", "Text & Layout")

        # ================================================================ 3. Behavior
        sc_beh, p_beh = _make_page()

        g_cur, c_cur = self._pref_group("Cursor", "Choose how your typing cursor looks and blinks.")
        cb_cshape = Gtk.ComboBoxText()
        c_names = list(CURSOR_SHAPES.keys())
        for n in c_names:
            cb_cshape.append_text(n)
        ctrls["cursor_shape"] = cb_cshape
        self._pref_row(c_cur, "Cursor Shape", "Block, vertical I-Beam, or Underline", cb_cshape, first=True)

        cb_cblink = Gtk.ComboBoxText()
        b_names = list(CURSOR_BLINKS.keys())
        for n in b_names:
            cb_cblink.append_text(n)
        ctrls["cursor_blink"] = cb_cblink
        self._pref_row(c_cur, "Cursor Blink", "Follow Ubuntu Settings, always blink, or stay steady", cb_cblink)

        cb_cshape.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"cursor_shape": w.get_active_text()}))
        cb_cblink.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"cursor_blink": w.get_active_text()}))
        p_beh.pack_start(g_cur, False, False, 0)

        g_scr, c_scr = self._pref_group("Scrolling", "Control history depth and automatic scrolling.")
        sw_lim = Gtk.Switch()
        ctrls["limit_scrollback"] = sw_lim
        self._pref_row(c_scr, "Limit Scrollback History", "Turn off for unlimited scrollback memory", sw_lim, first=True)

        sp_sb = Gtk.SpinButton.new_with_range(500, 500000, 1000)
        ctrls["scrollback_spin"] = sp_sb
        self._pref_row(c_scr, "Scrollback Lines", "How many lines of past output stay scrollable", sp_sb)

        sw_so = Gtk.Switch()
        ctrls["scroll_on_output"] = sw_so
        self._pref_row(c_scr, "Scroll on Output", "Jump to bottom whenever new text prints", sw_so)

        sw_sk = Gtk.Switch()
        ctrls["scroll_on_keystroke"] = sw_sk
        self._pref_row(c_scr, "Scroll on Keystroke", "Jump to bottom as soon as you type", sw_sk)

        sw_rw = Gtk.Switch()
        ctrls["rewrap_on_resize"] = sw_rw
        self._pref_row(c_scr, "Rewrap Lines on Resize", "Reflow long lines cleanly when dragging side panels", sw_rw)

        def _on_limit_toggle(w: Gtk.Switch, _p: Any) -> None:
            if self._prefs_ui_syncing:
                return
            limited = bool(w.get_active())
            sp_sb.set_sensitive(limited)
            self.apply_prefs({"scrollback": int(sp_sb.get_value()) if limited else -1})

        sw_lim.connect("notify::active", _on_limit_toggle)
        sp_sb.connect("value-changed", lambda w: (not self._prefs_ui_syncing) and sw_lim.get_active() and self.apply_prefs({"scrollback": int(w.get_value())}))
        sw_so.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"scroll_on_output": bool(w.get_active())}))
        sw_sk.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"scroll_on_keystroke": bool(w.get_active())}))
        sw_rw.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"rewrap_on_resize": bool(w.get_active())}))
        p_beh.pack_start(g_scr, False, False, 0)

        g_int, c_int = self._pref_group("Selection, Links & Sound", "Everyday comfort toggles.")
        sw_cos = Gtk.Switch()
        ctrls["copy_on_select"] = sw_cos
        self._pref_row(c_int, "Copy Automatically on Select", "Highlight text to copy it without pressing Ctrl+Shift+C", sw_cos, first=True)

        sw_url = Gtk.Switch()
        ctrls["allow_hyperlinks"] = sw_url
        self._pref_row(c_int, "Clickable Web Links (Ctrl+Click)", "Open URLs straight from terminal output", sw_url)

        sw_bell = Gtk.Switch()
        ctrls["audible_bell"] = sw_bell
        self._pref_row(c_int, "Audible Bell Sound", "Play a sound on terminal alert characters", sw_bell)

        sw_conf = Gtk.Switch()
        ctrls["confirm_close_running"] = sw_conf
        self._pref_row(c_int, "Confirm Closing Running Tabs", "Ask before closing a tab with an active process", sw_conf)

        ent_wc = Gtk.Entry()
        ent_wc.set_width_chars(22)
        ctrls["word_char_exceptions"] = ent_wc
        self._pref_row(c_int, "Double-Click Word Characters", "Extra symbols treated as part of a word when double-clicking", ent_wc)

        sw_cos.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"copy_on_select": bool(w.get_active())}))
        sw_url.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"allow_hyperlinks": bool(w.get_active())}))
        sw_bell.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"audible_bell": bool(w.get_active())}))
        sw_conf.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"confirm_close_running": bool(w.get_active())}))
        ent_wc.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"word_char_exceptions": w.get_text()}))
        p_beh.pack_start(g_int, False, False, 0)
        stack.add_titled(sc_beh, "behavior", "Behavior")

        # ============================================================ 4. Shell & Startup
        sc_sh, p_sh = _make_page()

        g_sh, c_sh = self._pref_group("Shell & Working Folder", "Applies automatically to every new tab you open.")
        shells = detect_installed_shells()
        cb_sh = Gtk.ComboBoxText()
        for lbl, _path in shells:
            cb_sh.append_text(lbl)
        ctrls["shell_combo"] = cb_sh
        ctrls["shells_list"] = shells
        self._pref_row(c_sh, "Default Shell", "Choose bash, zsh, fish, or your system default shell", cb_sh, first=True)

        sw_login = Gtk.Switch()
        ctrls["login_shell"] = sw_login
        self._pref_row(c_sh, "Run as Login Shell (-l)", "Load ~/.profile and login environment on startup", sw_login)

        cwd_box = Gtk.Box(spacing=6)
        fc_cwd = Gtk.FileChooserButton(title="Choose Starting Folder", action=Gtk.FileChooserAction.SELECT_FOLDER)
        fc_cwd.set_size_request(180, -1)
        b_cwd_rst = Gtk.Button(label="Default")
        b_cwd_rst.set_tooltip_text("Reset to GEM launch folder")
        ctrls["cwd_chooser"] = fc_cwd
        cwd_box.pack_start(fc_cwd, False, False, 0)
        cwd_box.pack_start(b_cwd_rst, False, False, 0)
        self._pref_row(c_sh, "Starting Folder", "Folder opened inside new terminal tabs", cwd_box)

        cb_sh.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"shell_path": shells[max(0, w.get_active())][1]}))
        sw_login.connect("notify::active", lambda w, _p: (not self._prefs_ui_syncing) and self.apply_prefs({"login_shell": bool(w.get_active())}))
        fc_cwd.connect("file-set", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"start_cwd": w.get_filename() or ""}))
        b_cwd_rst.connect("clicked", lambda *_: (self.apply_prefs({"start_cwd": ""}), fc_cwd.set_current_folder(self._cwd)))
        p_sh.pack_start(g_sh, False, False, 0)

        g_st, c_st = self._pref_group("Startup Command & Environment", "Optional command and variables added to new shell tabs.")
        ent_cmd = Gtk.Entry()
        ent_cmd.set_placeholder_text("Optional command, e.g. clear or fastfetch")
        ent_cmd.set_width_chars(24)
        ctrls["startup_command"] = ent_cmd
        self._pref_row(c_st, "Run on New Tab", "Executed right after a new shell starts", ent_cmd, first=True)

        env_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        env_wrap.set_border_width(10)
        env_wrap.pack_start(Gtk.Label(label="Extra Environment Variables (one KEY=VALUE per line):", xalign=0), False, False, 0)
        tv_env = Gtk.TextView(wrap_mode=Gtk.WrapMode.NONE)
        tv_env.set_size_request(-1, 88)
        ctrls["env_buf"] = tv_env.get_buffer()
        esc = Gtk.ScrolledWindow()
        esc.set_min_content_height(88)
        esc.set_shadow_type(Gtk.ShadowType.IN)
        esc.add(tv_env)
        env_wrap.pack_start(esc, False, False, 0)
        c_st.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        c_st.pack_start(env_wrap, False, False, 0)

        ent_cmd.connect("changed", lambda w: (not self._prefs_ui_syncing) and self.apply_prefs({"startup_command": w.get_text()}))

        def _on_env_changed(buf: Gtk.TextBuffer) -> None:
            if self._prefs_ui_syncing:
                return
            txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
            self.apply_prefs({"custom_env": txt})

        tv_env.get_buffer().connect("changed", _on_env_changed)
        p_sh.pack_start(g_st, False, False, 0)
        stack.add_titled(sc_sh, "shell", "Shell & Startup")

        # ================================================= 5. Lume Accessibility
        if self._lume_engine is not None:
            try:
                from .lume_settings_ui import LumeAccessibilityPanel

                sc_lume = Gtk.ScrolledWindow()
                sc_lume.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                lume_panel = LumeAccessibilityPanel(
                    self._lume_engine,
                    on_dictated_text=lambda txt: self.send_escape_then_prompt(
                        txt, escape_sequence="", delay_ms=10, submit=False
                    ),
                )
                self._prefs_lume_panel = lume_panel
                sc_lume.add(lume_panel)
                stack.add_titled(sc_lume, "lume", "Lume Accessibility")
            except Exception:
                self._prefs_lume_panel = None

        # ============================================================== Bottom Bar
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        footer = Gtk.Box(spacing=8)
        footer.set_border_width(10)
        b_reset = Gtk.Button(label="Reset Defaults")
        status_lbl = Gtk.Label(label="Changes apply live to every open tab.", xalign=0)
        status_lbl.get_style_context().add_class("ubuntu-pref-sub")
        status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        b_done = Gtk.Button(label="Done")
        b_done.get_style_context().add_class("suggested-action")
        b_done.connect("clicked", lambda *_: win.destroy())

        def _on_reset(_b: Gtk.Button) -> None:
            self.reset_prefs_to_defaults(keep_profiles=True)
            _sync_widgets_from_prefs()
            status_lbl.set_text("Restored default terminal settings.")

        b_reset.connect("clicked", _on_reset)
        footer.pack_start(b_reset, False, False, 0)
        footer.pack_start(status_lbl, True, True, 4)
        footer.pack_end(b_done, False, False, 0)
        root.pack_start(footer, False, False, 0)

        def _sync_widgets_from_prefs() -> None:
            self._prefs_ui_syncing = True
            try:
                _rebuild_profiles_combo()
                cur_s = str(self.term_prefs.get("scheme", "System"))
                cb_scheme.set_active(scheme_names.index(cur_s) if cur_s in scheme_names else 0)
                c_on = bool(self.term_prefs.get("custom_colors", False))
                sw_custom.set_active(c_on)
                custom_grid_wrap.set_sensitive(c_on)
                eff = self._effective_palette_tuple()
                eff_fg = eff[0] if eff else "#eeeeec"
                eff_bg = eff[1] if eff else "#131316"
                eff_pal = eff[2] if eff else _DEFAULT_ANSI_16
                color_btns["fg_color"].set_rgba(_rgba(str(self.term_prefs.get("fg_color") or eff_fg)))
                color_btns["bg_color"].set_rgba(_rgba(str(self.term_prefs.get("bg_color") or eff_bg)))
                color_btns["cursor_color"].set_rgba(_rgba(str(self.term_prefs.get("cursor_color") or eff_fg)))
                color_btns["highlight_bg"].set_rgba(_rgba(str(self.term_prefs.get("highlight_bg") or "#3b82f6")))
                color_btns["bold_color"].set_rgba(_rgba(str(self.term_prefs.get("bold_color") or eff_fg)))
                for i, ab in enumerate(ansi_btns):
                    ab.set_rgba(_rgba(eff_pal[i] if i < len(eff_pal) else _DEFAULT_ANSI_16[i]))
                sc_op.set_value(int(self.term_prefs.get("bg_opacity", 100)))
                sw_bb.set_active(bool(self.term_prefs.get("bold_is_bright", True)))
                sw_ab.set_active(bool(self.term_prefs.get("allow_bold", True)))

                use_sys = bool(self.term_prefs.get("use_system_font", True))
                sw_sys_f.set_active(use_sys)
                fb.set_sensitive(not use_sys)
                fb.set_font_desc(self._effective_font())
                sp_cw.set_value(float(self.term_prefs.get("cell_width_scale", 1.0)))
                sp_ch.set_value(float(self.term_prefs.get("cell_height_scale", 1.05)))
                sp_pad.set_value(int(self.term_prefs.get("padding_px", 6)))
                sw_sb.set_active(bool(self.term_prefs.get("show_scrollbar", True)))
                cb_tpos.set_active(1 if str(self.term_prefs.get("tab_position", "top")).lower() == "bottom" else 0)
                sw_mid.set_active(bool(self.term_prefs.get("middle_click_close", True)))

                cur_c = str(self.term_prefs.get("cursor_shape", "Block"))
                cb_cshape.set_active(c_names.index(cur_c) if cur_c in c_names else 0)
                cur_b = str(self.term_prefs.get("cursor_blink", "System"))
                cb_cblink.set_active(b_names.index(cur_b) if cur_b in b_names else 0)
                sb_val = int(self.term_prefs.get("scrollback", 10000))
                sw_lim.set_active(sb_val >= 0)
                sp_sb.set_sensitive(sb_val >= 0)
                sp_sb.set_value(sb_val if sb_val >= 0 else 10000)
                sw_so.set_active(bool(self.term_prefs.get("scroll_on_output", False)))
                sw_sk.set_active(bool(self.term_prefs.get("scroll_on_keystroke", True)))
                sw_rw.set_active(bool(self.term_prefs.get("rewrap_on_resize", True)))
                sw_cos.set_active(bool(self.term_prefs.get("copy_on_select", False)))
                sw_url.set_active(bool(self.term_prefs.get("allow_hyperlinks", True)))
                sw_bell.set_active(bool(self.term_prefs.get("audible_bell", False)))
                sw_conf.set_active(bool(self.term_prefs.get("confirm_close_running", False)))
                ent_wc.set_text(str(self.term_prefs.get("word_char_exceptions") or DEFAULT_WORD_CHARS))

                cur_sh = str(self.term_prefs.get("shell_path") or "")
                sh_idx = next((i for i, (_l, p) in enumerate(shells) if p == cur_sh), 0)
                cb_sh.set_active(sh_idx)
                sw_login.set_active(bool(self.term_prefs.get("login_shell", False)))
                cur_cwd = str(self.term_prefs.get("start_cwd") or "")
                fc_cwd.set_current_folder(cur_cwd if (cur_cwd and os.path.isdir(cur_cwd)) else self._cwd)
                ent_cmd.set_text(str(self.term_prefs.get("startup_command") or ""))
                ctrls["env_buf"].set_text(str(self.term_prefs.get("custom_env") or ""))
                swatch_da.queue_draw()
            finally:
                self._prefs_ui_syncing = False

        _sync_widgets_from_prefs()
        win.show_all()
        if initial_page:
            stack.set_visible_child_name(initial_page)
        return win
