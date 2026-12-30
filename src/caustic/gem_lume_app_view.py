"""Native Lume Voice Studio App View for GEM.

Unites GEM's zero-heap C99 Lume Accessibility & 5-Band EQ Studio with 1-click
launching of the native C++20 & CUDA `/usr/bin/lume-gui` desktop studio when
installed on the host.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable

from .lume_settings_ui import LumeAccessibilityPanel

LUME_APP_CONTRACT: str = "gem-lume-app-view/v1.0"

LUME_APP_CSS: str = """
.gem-lume-toolbar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-lume-btn {
    border-radius: 6px;
    padding: 3px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-lume-btn:hover {
    border-color: alpha(#ec4899, 0.55);
    background: alpha(#ec4899, 0.12);
}
"""


def find_native_lume_gui() -> Path | None:
    for cand in (Path("/usr/bin/lume-gui"), Path.home() / "bin" / "lume-gui"):
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    found = shutil.which("lume-gui")
    return Path(found) if found else None


def is_native_lume_running() -> bool:
    try:
        r = subprocess.run(["pgrep", "-x", "lume-gui"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.0)
        return r.returncode == 0
    except Exception:
        return False


def launch_native_lume_gui(*, skip_if_running: bool = False) -> tuple[bool, str]:
    """Launch the native C++20/CUDA Lume Voice Studio (`/usr/bin/lume-gui`) detached."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped native lume-gui launch under test runner."
    exe = find_native_lume_gui()
    if exe is None:
        return False, "Native lume-gui binary not found; using embedded Lume Studio."
    if skip_if_running and is_native_lume_running():
        return True, "Native Lume Voice Studio is already running."
    try:
        subprocess.Popen(
            [str(exe)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched native Lume Voice Studio ({exe})."
    except Exception as exc:
        return False, f"Failed to launch lume-gui: {exc}"


class GemLumeAppView:
    """Dedicated full-panel Lume Voice Studio embedding LumeAccessibilityPanel + native launcher."""

    def __init__(
        self,
        *,
        lume_engine: Any,
        on_status: Callable[[str], None] | None = None,
        on_dictated_text: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._on_status = on_status
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.widget = root

        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tbar.get_style_context().add_class("gem-lume-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        lbl.set_markup("<b>Lume</b>  <span alpha='65%'>Voice Studio &amp; 5-Band EQ</span>")
        tbar.pack_start(lbl, False, False, 4)

        self._status_lbl = Gtk.Label(label="Embedded Studio Ready", xalign=1.0)
        self._status_lbl.set_opacity(0.72)
        tbar.pack_end(self._status_lbl, False, False, 6)

        native_exe = find_native_lume_gui()
        b_native = Gtk.Button(label="Open Native Lume Studio" if native_exe else "Lume Studio Active")
        b_native.set_relief(Gtk.ReliefStyle.NONE)
        b_native.get_style_context().add_class("gem-lume-btn")
        b_native.set_sensitive(native_exe is not None)
        b_native.connect("clicked", lambda *_: self.open_native_window(skip_if_running=False))
        tbar.pack_end(b_native, False, False, 0)
        root.pack_start(tbar, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_hexpand(True)
        sc.set_vexpand(True)
        self.panel = LumeAccessibilityPanel(
            lume_engine,
            on_dictated_text=on_dictated_text,
        )
        sc.add(self.panel)
        root.pack_start(sc, True, True, 0)

    def open_native_window(self, *, skip_if_running: bool = False) -> bool:
        ok, msg = launch_native_lume_gui(skip_if_running=skip_if_running)
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass
        return ok

    def refresh(self) -> None:
        if hasattr(self.panel, "sync_from_prefs"):
            try:
                self.panel.sync_from_prefs()
            except Exception:
                pass
