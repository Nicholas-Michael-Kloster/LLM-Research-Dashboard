"""Dedicated launcher for GEM App Center (`gem-store` CLI & desktop entry).

Dispatches store CLI subcommands cleanly to ``caustic.cli.main(["store", ...])``,
launches the native GTK3 App Center window (``CausticWindow`` +
``win.activate_shell_app("app_store")``) when ``--gui`` is passed or when a
display is active with no CLI subcommand, and falls back safely to
``store list`` in headless environments.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Sequence


def _has_display() -> bool:
    """Return True when a graphical display session is available and not disabled."""
    if os.environ.get("GEM_STORE_HEADLESS", "") == "1":
        return False
    if os.environ.get("GEM_NO_EXTERNAL_LAUNCH", "") == "1":
        return False
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def launch_store_gui(*, session_dir: str | None = None, dry_run: bool = False) -> int:
    """Open the native GTK3 GEM window focused directly on App Center (``app_store``)."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk  # noqa: E402

    if not dry_run:
        ok, _ = Gtk.init_check([])
        if not ok:
            print("error: GTK display initialization failed for gem-store --gui", file=sys.stderr)
            return 2

    from .events import CausticSession
    from .gtk_app import APP_ID, CausticWindow

    GLib.set_prgname(APP_ID)
    GLib.set_application_name("GEM App Center")

    session = CausticSession(session_dir=Path(session_dir).expanduser()) if session_dir else CausticSession()
    win = CausticWindow(session, embed_terminal=False)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if hasattr(win, "bp_dock_cli_btn"):
        win.bp_dock_cli_btn.set_visible(False)
    win.activate_shell_app("app_store")
    win.present()
    if not dry_run:
        Gtk.main()
    return 0


def _extract_opt(argv: list[str], flag: str) -> tuple[str | None, list[str]]:
    """Remove `--flag VALUE` or `--flag=VALUE` from argv and return (value, rest)."""
    out: list[str] = []
    val: str | None = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == flag and i + 1 < len(argv):
            val = argv[i + 1]
            i += 2
            continue
        if tok.startswith(flag + "="):
            val = tok.split("=", 1)[1]
            i += 1
            continue
        out.append(tok)
        i += 1
    return val, out


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for `gem-store` and `com.nuclide.gem.store.desktop`."""
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        if _has_display():
            try:
                return launch_store_gui()
            except Exception as exc:
                print(f"[gem-store] GUI unavailable ({exc}); falling back to CLI store list.", file=sys.stderr)
        from . import cli

        return int(cli.main(["store", "list"]))

    if "--gui" in args:
        filtered = [a for a in args if a != "--gui"]
        dry_run = "--dry-run" in filtered
        filtered = [a for a in filtered if a != "--dry-run"]
        session_dir, _ = _extract_opt(filtered, "--session")
        return launch_store_gui(session_dir=session_dir, dry_run=dry_run)

    if args[0] == "store":
        args = args[1:] or ["list"]

    from . import cli

    return int(cli.main(["store", *args]))


if __name__ == "__main__":
    raise SystemExit(main())
