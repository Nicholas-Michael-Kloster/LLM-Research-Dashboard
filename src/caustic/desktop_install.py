"""Install the GEM 3-bar icon and desktop entry so Ubuntu (Wayland) shows the real icon in the Dock."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

APP_ID = "com.nuclide.gem"
BROWSER_APP_ID = "com.nuclide.gem.browser"
OREILLY_APP_ID = "com.nuclide.gem.oreilly"
GUTENBERG_APP_ID = "com.nuclide.gem.gutenberg"
IBM_APP_ID = "com.nuclide.gem.ibm"
CISCO_APP_ID = "com.nuclide.gem.cisco"
FORTINET_APP_ID = "com.nuclide.gem.fortinet"
DARPA_INTERNET_APP_ID = "com.nuclide.gem.darpa_internet"
CAPTURE_APP_ID = "com.nuclide.gem.capture"
HELP_APP_ID = "com.nuclide.gem.help"
ICON_SIZES = (24, 32, 48, 64, 128, 256)
ICONS_DIR = Path(__file__).resolve().parent / "icons"
LEGACY_DESKTOP = "gem-omr.desktop"


def default_exec() -> str:
    exe = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{exe} gui"


def default_browser_exec() -> str:
    exe = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{exe} browser-window"


def default_oreilly_exec() -> str:
    exe = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{exe} oreilly-window"


def default_gutenberg_exec() -> str:
    exe = shutil.which("gem-gutenberg") or str(Path.home() / "bin" / "gem-gutenberg")
    if Path(exe).exists():
        return exe
    dash = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{dash} gutenberg-window"


def default_ibm_exec() -> str:
    exe = shutil.which("gem-ibm") or str(Path.home() / "bin" / "gem-ibm")
    if Path(exe).exists():
        return exe
    dash = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{dash} ibm-window"


def default_capture_exec() -> str:
    exe = shutil.which("gem-capture") or str(Path.home() / "bin" / "gem-capture")
    if Path(exe).exists():
        return exe
    dash = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{dash} capture-window"


def default_help_exec() -> str:
    exe = shutil.which("gem-help") or str(Path.home() / "bin" / "gem-help")
    if Path(exe).exists():
        return exe
    dash = shutil.which("gem-dashboard") or shutil.which("gem-omr") or str(Path.home() / "bin" / "gem-dashboard")
    return f"{dash} help-window"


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


def browser_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM Browser\n"
        "GenericName=Isolated Optical Security Browser\n"
        "Comment=Isolated WebKit2GTK GEM Browser sandbox with DOM taint scanning and loopback Agent Handoff\n"
        "Keywords=GEM;Browser;Sandbox;Security;WebKit;\n"
        f"Exec={exec_cmd or default_browser_exec()}\n"
        f"Icon={BROWSER_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={BROWSER_APP_ID}\n"
        "Categories=Network;WebBrowser;Development;Security;\n"
    )


def _render_png(size: int, dst: Path) -> None:
    from .gtk_app import PANEL_ORDERS, render_gem_logo_pixbuf

    dst.parent.mkdir(parents=True, exist_ok=True)
    render_gem_logo_pixbuf(PANEL_ORDERS[0], size).savev(str(dst), "png", [], [])


def _render_browser_png(size: int, dst: Path) -> None:
    from .browser_icon import render_gem_browser_icon_png

    render_gem_browser_icon_png(size, dst)


def _render_oreilly_png(size: int, dst: Path) -> None:
    from .gem_oreilly import render_gem_oreilly_icon_png

    render_gem_oreilly_icon_png(size, dst)


def _render_gutenberg_png(size: int, dst: Path) -> None:
    from .gem_gutenberg import render_gem_gutenberg_icon_png

    render_gem_gutenberg_icon_png(size, dst)


def _render_ibm_png(size: int, dst: Path) -> None:
    from .gem_ibm import render_gem_ibm_icon_png

    render_gem_ibm_icon_png(size, dst)


def _render_capture_png(size: int, dst: Path) -> None:
    from .capture_icon import render_gem_capture_icon_png

    render_gem_capture_icon_png(size, dst)


def _render_help_png(size: int, dst: Path) -> None:
    from .help_icon import render_gem_help_icon_png

    render_gem_help_icon_png(size, dst)


def help_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM Help\n"
        "GenericName=GEM Desktop Guide\n"
        "Comment=GEM Desktop Guide: native searchable offline documentation, quick-start cards, CLI reference, and F1 context help\n"
        "Keywords=GEM;Help;Guide;Documentation;Manual;Reference;Shortcuts;\n"
        f"Exec={exec_cmd or default_help_exec()}\n"
        f"Icon={HELP_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={HELP_APP_ID}\n"
        "Categories=Documentation;Utility;Development;Science;\n"
    )


def capture_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM Capture\n"
        "GenericName=Wayland & PipeWire Screen + Audio Recorder\n"
        "Comment=GEM Capture Studio: native Wayland screen recorder with PipeWire on-device audio, mic mixer, and SHA-384 receipts\n"
        "Keywords=GEM;Capture;Screen;Record;Audio;PipeWire;Wayland;Video;\n"
        f"Exec={exec_cmd or default_capture_exec()}\n"
        f"Icon={CAPTURE_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={CAPTURE_APP_ID}\n"
        "Categories=AudioVideo;Recorder;Video;Utility;\n"
    )


def oreilly_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM O'Reilly\n"
        "GenericName=O'Reilly Books, Sandboxes & Certification Dojo\n"
        "Comment=GEM O'Reilly Dojo: Zero-CDP Folio Books, Live Container Sandboxes, and Practice Exam Arena\n"
        "Keywords=GEM;OReilly;Folio;Books;Sandbox;Certifications;Dojo;\n"
        f"Exec={exec_cmd or default_oreilly_exec()}\n"
        f"Icon={OREILLY_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={OREILLY_APP_ID}\n"
        "Categories=Education;Development;Science;Security;\n"
    )


def gutenberg_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GEM Gutenberg Library\n"
        "GenericName=Public-Domain Books with Lume Voice & Zoe Reader\n"
        "Comment=Project Gutenberg 75,000+ public-domain books narrated natively by Lume with Zoe reading aloud to listeners or studying for herself\n"
        "Keywords=GEM;Gutenberg;Books;Library;Audiobook;Lume;Zoe;Voice;Reading;\n"
        f"Exec={exec_cmd or default_gutenberg_exec()}\n"
        f"Icon={GUTENBERG_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={GUTENBERG_APP_ID}\n"
        "Categories=Education;Literature;AudioVideo;Utility;\n"
    )


def ibm_desktop_entry_text(exec_cmd: str | None = None) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=IBM\n"
        "GenericName=GEM IBM Unified Research & Systems Hub\n"
        "Comment=Local IBM Granite models, OMR benchmarks, Ablation z/OS TIMI AIX POWER OS/2 4690 analyzers, archival RE sessions, and AS/400 TIMI / AIX HACMP controls\n"
        "Keywords=GEM;IBM;Granite;Mainframe;zOS;TIMI;AIX;POWER;OS2;FlexOS;4690;OMR;Ablation;\n"
        f"Exec={exec_cmd or default_ibm_exec()}\n"
        f"Icon={IBM_APP_ID}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        f"StartupWMClass={IBM_APP_ID}\n"
        "Categories=Development;Science;System;\n"
    )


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


def install_desktop_integration(
    data_home: Path | None = None,
    exec_cmd: str | None = None,
    browser_exec_cmd: str | None = None,
) -> dict[str, Any]:
    home = Path(data_home) if data_home else Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    hicolor = home / "icons" / "hicolor"
    apps = home / "applications"

    # 1. Main GEM icon + desktop entry (com.nuclide.gem)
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

    # 2. GEM Browser icon + desktop entry (com.nuclide.gem.browser)
    br_svg_dst = hicolor / "scalable" / "apps" / f"{BROWSER_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-browser-icon.svg", br_svg_dst)
    br_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{BROWSER_APP_ID}.png"
        _render_browser_png(s, dst)
        br_pngs.append(str(dst))
    br_desktop = apps / f"{BROWSER_APP_ID}.desktop"
    br_desktop.write_text(browser_desktop_entry_text(browser_exec_cmd), encoding="utf-8")

    # 3. GEM O'Reilly Dojo icon + desktop entry (com.nuclide.gem.oreilly)
    or_svg_dst = hicolor / "scalable" / "apps" / f"{OREILLY_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-oreilly-icon.svg", or_svg_dst)
    or_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{OREILLY_APP_ID}.png"
        _render_oreilly_png(s, dst)
        or_pngs.append(str(dst))
    or_desktop = apps / f"{OREILLY_APP_ID}.desktop"
    or_desktop.write_text(oreilly_desktop_entry_text(), encoding="utf-8")

    # 4. GEM Capture Studio icon + desktop entry (com.nuclide.gem.capture)
    cap_svg_dst = hicolor / "scalable" / "apps" / f"{CAPTURE_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-capture-icon.svg", cap_svg_dst)
    cap_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{CAPTURE_APP_ID}.png"
        _render_capture_png(s, dst)
        cap_pngs.append(str(dst))
    cap_desktop = apps / f"{CAPTURE_APP_ID}.desktop"
    cap_desktop.write_text(capture_desktop_entry_text(), encoding="utf-8")

    # 5. GEM Help / Desktop Guide icon + desktop entry (com.nuclide.gem.help)
    help_svg_dst = hicolor / "scalable" / "apps" / f"{HELP_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-help-icon.svg", help_svg_dst)
    help_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{HELP_APP_ID}.png"
        _render_help_png(s, dst)
        help_pngs.append(str(dst))
    help_desktop = apps / f"{HELP_APP_ID}.desktop"
    help_desktop.write_text(help_desktop_entry_text(), encoding="utf-8")

    # 6. GEM Gutenberg Library icon + desktop entry (com.nuclide.gem.gutenberg)
    gut_svg_dst = hicolor / "scalable" / "apps" / f"{GUTENBERG_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-gutenberg-icon.svg", gut_svg_dst)
    gut_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{GUTENBERG_APP_ID}.png"
        _render_gutenberg_png(s, dst)
        gut_pngs.append(str(dst))
    gut_desktop = apps / f"{GUTENBERG_APP_ID}.desktop"
    gut_desktop.write_text(gutenberg_desktop_entry_text(), encoding="utf-8")

    # 7. GEM IBM Hub icon + desktop entry (com.nuclide.gem.ibm)
    ibm_svg_dst = hicolor / "scalable" / "apps" / f"{IBM_APP_ID}.svg"
    shutil.copyfile(ICONS_DIR / "gem-ibm-icon.svg", ibm_svg_dst)
    ibm_pngs: list[str] = []
    for s in ICON_SIZES:
        dst = hicolor / f"{s}x{s}" / "apps" / f"{IBM_APP_ID}.png"
        _render_ibm_png(s, dst)
        ibm_pngs.append(str(dst))
    ibm_desktop = apps / f"{IBM_APP_ID}.desktop"
    ibm_desktop.write_text(ibm_desktop_entry_text(), encoding="utf-8")

    # 8-10. GEM Cisco, Fortinet & DARPA Internet hubs
    from .gem_cisco import render_gem_cisco_icon_png
    from .gem_fortinet import render_gem_fortinet_icon_png
    from .gem_darpa_internet import render_gem_darpa_internet_icon_png

    extra_hubs = {}
    for key, aid, name, gname, comment, kw, exe_name, svg_name, png_fn in (
        ("cisco", CISCO_APP_ID, "Cisco", "GEM Cisco Unified Hub", "Live Cisco IOS-XE/ASA server, IPsec/ACL engine, Ablation stack & Google Drive Cisco Vault", "GEM;Cisco;IOS;ASA;LINA;FMC;HyperFlex;PSIRT;", "gem-cisco", "gem-cisco-icon.svg", render_gem_cisco_icon_png),
        ("fortinet", FORTINET_APP_ID, "Fortinet", "GEM Fortinet Unified Hub", "21 Forti* product families Google Drive Vault, Ablation FortiOS stack & policy auditor", "GEM;Fortinet;FortiGate;FortiOS;FortiWeb;Firewall;", "gem-fortinet", "gem-fortinet-icon.svg", render_gem_fortinet_icon_png),
        ("darpa_internet", DARPA_INTERNET_APP_ID, "DARPA Internet", "GEM-N DARPA Internet & Camera FW Vault", "ARPANET IMP packet switching, TCP/BGP/DNS lab & Google Drive Camera/Optical Firmware Vault", "GEM;DARPA;ARPANET;Internet;TCP;BGP;DNS;AXIS;Firmware;", "gem-internet", "gem-darpa-internet-icon.svg", render_gem_darpa_internet_icon_png),
    ):
        esvg = hicolor / "scalable" / "apps" / f"{aid}.svg"
        shutil.copyfile(ICONS_DIR / svg_name, esvg)
        epngs = []
        for s in ICON_SIZES:
            dst = hicolor / f"{s}x{s}" / "apps" / f"{aid}.png"
            png_fn(s, dst)
            epngs.append(str(dst))
        ecmd = shutil.which(exe_name) or str(Path.home() / "bin" / exe_name)
        edesk = apps / f"{aid}.desktop"
        edesk.write_text(
            f"[Desktop Entry]\nType=Application\nName={name}\nGenericName={gname}\nComment={comment}\nKeywords={kw}\n"
            f"Exec={ecmd}\nIcon={aid}\nTerminal=false\nStartupNotify=true\nStartupWMClass={aid}\nCategories=Network;Development;Science;Security;\n",
            encoding="utf-8",
        )
        extra_hubs[key] = {"app_id": aid, "desktop_file": str(edesk), "svg_icon": str(esvg), "png_icons": epngs}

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
        "browser": {
            "app_id": BROWSER_APP_ID,
            "desktop_file": str(br_desktop),
            "svg_icon": str(br_svg_dst),
            "png_icons": br_pngs,
        },
        "oreilly": {
            "app_id": OREILLY_APP_ID,
            "desktop_file": str(or_desktop),
            "svg_icon": str(or_svg_dst),
            "png_icons": or_pngs,
        },
        "capture": {
            "app_id": CAPTURE_APP_ID,
            "desktop_file": str(cap_desktop),
            "svg_icon": str(cap_svg_dst),
            "png_icons": cap_pngs,
        },
        "help": {
            "app_id": HELP_APP_ID,
            "desktop_file": str(help_desktop),
            "svg_icon": str(help_svg_dst),
            "png_icons": help_pngs,
        },
        "gutenberg": {
            "app_id": GUTENBERG_APP_ID,
            "desktop_file": str(gut_desktop),
            "svg_icon": str(gut_svg_dst),
            "png_icons": gut_pngs,
        },
        "ibm": {
            "app_id": IBM_APP_ID,
            "desktop_file": str(ibm_desktop),
            "svg_icon": str(ibm_svg_dst),
            "png_icons": ibm_pngs,
        },
        **extra_hubs,
        "removed_legacy": removed,
        "cache_updated": {"icons": icon_ok, "desktop_db": db_ok},
    }
