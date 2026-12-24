"""Install the GEM 3-bar icon and desktop entry so Ubuntu (Wayland) shows the real icon in the Dock."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

APP_ID = "com.nuclide.gem"
ICON_SIZES = (24, 32, 48, 64, 128, 256)
ICONS_DIR = Path(__file__).resolve().parent / "icons"
LEGACY_DESKTOP = "gem-omr.desktop"


def default_exec() -> str:
    exe = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{exe} gui"


def desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM\n"
        "GenericName=LLM Research Dashboard\n"
        "Comment=LLM Research Dashboard (GEM): live three-column steering, optics, and Halbwachs verification\n"
        "Keywords=GEM;LLM;Research;Dashboard;\n"
        f"Exec={exec_cmd or default_exec()}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={APP_ID}\n"
        "Categories=Development;Science;\n"
    )


def _render_png(size: int, dst: Path) -> None:
    from .gtk_app import PANEL_ORDERS, render_gem_logo_pixbuf

    dst.parent.mkdir(parents=True, exist_ok=True)
    render_gem_logo_pixbuf(PANEL_ORDERS[0], size).savev(str(dst), "png", [], [])


def export_repo_icon_png(path: Path | None = None, size: int = 256) -> Path:
    dst = path or (ICONS_DIR / "gem-icon.png")
    _render_png(size, dst)
    return dst


def _run(argv: list[str]) -> bool:
    if shutil.which(argv[0]) is None:
        return False
    try:
        return subprocess.run(argv, capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install_desktop_integration(data_home: Path | None = None, exec_cmd: str | None = None) -> dict[str, Any]:
    home = Path(data_home) if data_home else Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    hicolor = home / "icons" / "hicolor"
    apps = home / "applications"
    svg_dst = hicolor / "scalable" / "apps" / f"{APP_ID}.svg"
    svg_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ICONS_DIR / "gem-icon.svg", svg_dst)
    pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{APP_ID}.png"
        _render_png(s, dst)
        pngs.append(str(dst))
    apps.mkdir(parents=True, exist_ok=True)
    desktop = apps / f"{APP_ID}.desktop"
    desktop.write_text(desktop_entry_text(exec_cmd), encoding="utf-8")
    legacy = apps / LEGACY_DESKTOP
    removed = legacy.exists()
    if removed:
        legacy.unlink()
    cache = ["gtk-update-icon-cache", "-f", "-t"]
    if not (hicolor / "index.theme").exists():
        cache.append("--ignore-theme-index")
    icon_ok = _run(cache + [str(hicolor)])
    db_ok = _run(["update-desktop-database", str(apps)])
    return {
        "app_id": APP_ID,
        "desktop_file": str(desktop),
        "svg_icon": str(svg_dst),
        "png_icons": pngs,
        "removed_legacy": removed,
        "cache_updated": {"icons": icon_ok, "desktop_db": db_ok},
    }
