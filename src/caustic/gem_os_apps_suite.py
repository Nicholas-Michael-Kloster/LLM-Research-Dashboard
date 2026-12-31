"""Unified Desktop OS Applications Suite & Native System Utilities for GEM OS.

Covers every desktop OS application from the user's complete Linux OS workflow:
  - Office & Documents: LibreOffice Suite (Start Center, Writer, Calc, Impress, Draw, Math),
    Microsoft Excel, Document Viewer, Document Scanner, Characters, Fonts, Language Support
  - Media & Graphics: Shotwell Photos, VLC Media Player, Camera (V4L2 + Snapshot)
  - Web, Privacy & Security: Brave Browser, Tor Browser, Transmission, Mullvad VPN,
    Shodan, Security Center
  - Developer & Terminal: Vim (native VTE tab), Htop (native VTE tab), Winetricks,
    Black Box Terminal, IDLE Python, Resources / System Monitor, Sysprof, scrcpy,
    Gscriptor, DOSBox-X, XDot
  - System & Maintenance: Software / App Center, Software Updater, Startup Disk Creator,
    Firmware & Hardware Drivers, System Logs (native journalctl viewer)

All external launches are strictly guarded against PYTEST_CURRENT_TEST and
GEM_NO_EXTERNAL_LAUNCH=1 so automated test suites never spawn desktop windows.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable

OS_APPS_CSS = """
.gem-osapp-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-osapp-card:hover {
    border-color: alpha(#60A5FA, 0.42);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-osapp-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
}
.gem-char-btn {
    min-width: 44px;
    min-height: 44px;
    font-size: 18px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
}
.gem-char-btn:hover {
    background: alpha(#60A5FA, 0.18);
    border-color: alpha(#60A5FA, 0.45);
}
"""


@dataclass(frozen=True)
class OsDesktopAppSpec:
    id: str
    label: str
    category: str  # "Office" | "Media" | "Privacy & Web" | "Developer" | "System"
    description: str
    commands: tuple[tuple[str, ...], ...] = ()
    desktop_ids: tuple[str, ...] = ()
    native_page: str = ""  # Optional built-in GEM page ID
    vte_command: str = ""  # Optional command to spawn inside GEM's VTE terminal
    web_fallback: str = ""  # Optional URL in GEM isolated Browser


OS_DESKTOP_APPS: tuple[OsDesktopAppSpec, ...] = (
    # ---- Office & Documents ----
    OsDesktopAppSpec("files", "Files", "Office", "Native GEM file manager for Home, Starred, Network, Trash, and mounted volumes.", (("nautilus",),), ("org.gnome.Nautilus.desktop",), native_page="files"),
    OsDesktopAppSpec("clock", "Clock", "Office", "World clocks, analog dial, alarms, stopwatch, and countdown timer.", (("gnome-clocks",),), ("org.gnome.clocks.desktop",), native_page="clock"),
    OsDesktopAppSpec("calendar", "Calendar", "Office", "Interactive monthly calendar with persistent local agenda and milestones.", (("gnome-calendar",),), ("org.gnome.Calendar.desktop",), native_page="calendar"),
    OsDesktopAppSpec("excel", "Microsoft Excel", "Office", "Native spreadsheet with formulas, CSV/XLSX import, Excel 365 Web, and Calc bridge.", (("localc",), ("libreoffice", "--calc")), ("libreoffice-calc.desktop",), native_page="excel", web_fallback="https://excel.cloud.microsoft/"),
    OsDesktopAppSpec("libreoffice", "LibreOffice", "Office", "LibreOffice Start Center for documents, spreadsheets, presentations, and diagrams.", (("libreoffice",),), ("libreoffice-startcenter.desktop",)),
    OsDesktopAppSpec("libreoffice_writer", "LibreOffice Writer", "Office", "Word processor for ODT, DOCX, and publication manuscripts.", (("lowriter",), ("libreoffice", "--writer")), ("libreoffice-writer.desktop",)),
    OsDesktopAppSpec("libreoffice_calc", "LibreOffice Calc", "Office", "Full local desktop spreadsheet engine for ODS, XLSX, and CSV.", (("localc",), ("libreoffice", "--calc")), ("libreoffice-calc.desktop",)),
    OsDesktopAppSpec("libreoffice_impress", "LibreOffice Impress", "Office", "Slide deck authoring and presentation editor.", (("loimpress",), ("libreoffice", "--impress")), ("libreoffice-impress.desktop",)),
    OsDesktopAppSpec("libreoffice_draw", "LibreOffice Draw", "Office", "Vector diagramming, flowcharts, and PDF annotation.", (("lodraw",), ("libreoffice", "--draw")), ("libreoffice-draw.desktop",)),
    OsDesktopAppSpec("libreoffice_math", "LibreOffice Math", "Office", "Mathematical formula and equation editor.", (("lomath",), ("libreoffice", "--math")), ("libreoffice-math.desktop",)),
    OsDesktopAppSpec("doc_viewer", "Document Viewer", "Office", "PDF, DjVu, and multi-page document reader (Papers / Evince).", (("papers",), ("evince",)), ("org.gnome.Papers.desktop", "org.gnome.Evince.desktop")),
    OsDesktopAppSpec("doc_scanner", "Document Scanner", "Office", "Scan paper documents and photos directly from local SANE scanners.", (("simple-scan",),), ("simple-scan.desktop",)),
    OsDesktopAppSpec("characters", "Characters", "Office", "Native Unicode symbol, math operator, Greek letter, and box-drawing picker.", (("gnome-characters",),), ("org.gnome.Characters.desktop",), native_page="characters"),
    OsDesktopAppSpec("fonts", "Fonts", "Office", "Native Pango system font browser with live specimen preview.", (("gnome-font-viewer",),), ("org.gnome.font-viewer.desktop",), native_page="fonts"),
    OsDesktopAppSpec("language_support", "Language Support", "Office", "Configure system display languages, locale formats, and input methods.", (("gnome-language-selector",),), ("gnome-language-selector.desktop",)),
    # ---- Media & Graphics ----
    OsDesktopAppSpec("shotwell", "Shotwell Photos", "Media", "Photo organizer, RAW viewer, and local image library.", (("shotwell",),), ("org.gnome.Shotwell.desktop",)),
    OsDesktopAppSpec("vlc", "VLC Media Player", "Media", "Universal local audio and video player.", (("vlc",),), ("vlc.desktop",)),
    OsDesktopAppSpec("camera", "Camera", "Media", "Local V4L2 camera capture (GNOME Snapshot / Cheese).", (("snapshot",), ("cheese",)), ("org.gnome.Snapshot.desktop",)),
    # ---- Web, Privacy & Security ----
    OsDesktopAppSpec("brave", "Brave Browser", "Privacy & Web", "Privacy-focused Chromium web browser.", (("brave-browser",), ("brave",), ("snap", "run", "brave")), ("brave_brave.desktop", "brave-browser.desktop")),
    OsDesktopAppSpec("tor_browser", "Tor Browser", "Privacy & Web", "Onion-routed private browser launcher.", (("torbrowser-launcher",), ("start-tor-browser",)), ("start-tor-browser.desktop",)),
    OsDesktopAppSpec("transmission", "Transmission", "Privacy & Web", "Lightweight BitTorrent client for Linux ISOs and open datasets.", (("transmission-gtk",),), ("transmission-gtk.desktop",)),
    OsDesktopAppSpec("mullvad_vpn", "Mullvad VPN", "Privacy & Web", "WireGuard / OpenVPN privacy tunnel desktop client.", (("mullvad-vpn",), ("/opt/Mullvad VPN/mullvad-vpn",)), ("mullvad-vpn.desktop",)),
    OsDesktopAppSpec("cisco_vpn", "Cisco VPN", "Privacy & Web", "Cisco ASA / AnyConnect SSL-VPN launcher (Cisco Secure Client GUI or OpenConnect in GEM NetSec Lab).", (("/opt/cisco/secureclient/bin/vpnui",), ("/opt/cisco/anyconnect/bin/vpnui",), ("vpnui",)), ("com.cisco.secureclient.gui.desktop", "com.cisco.anyconnect.gui.desktop"), web_fallback="https://www.infradead.org/openconnect/"),
    OsDesktopAppSpec("forticlient_vpn", "FortiClient VPN", "Privacy & Web", "Free Fortinet FortiClient SSL-VPN desktop client or OpenConnect/OpenFortiVPN via GEM NetSec Lab.", (("forticlient",), ("/opt/forticlient/gui/FortiClient-linux-x64/FortiClient",)), ("forticlient.desktop",), web_fallback="https://www.fortinet.com/support/product-downloads#vpn"),
    OsDesktopAppSpec("cisco_packet_tracer", "Packet Tracer", "Developer", "Free Cisco Networking Academy simulator with Cisco ASA firewalls, routers, and switches.", (("packettracer",), ("/opt/pt/packettracer",)), ("cisco-pt.desktop", "cisco-pt822.desktop", "packettracer.desktop"), web_fallback="https://www.netacad.com/cisco-packet-tracer"),
    OsDesktopAppSpec("cisco_webex", "Cisco Webex", "Office", "Cisco Webex meetings, calling, and team messaging (native Linux .deb or isolated GEM Browser Webex).", (("/opt/Webex/bin/CiscoCollabHost",), ("webex",)), ("webex.desktop",), web_fallback="https://web.webex.com/"),
    OsDesktopAppSpec("cisco_cml", "Cisco CML Server", "Developer", "Cisco Modeling Labs (CML Free 5-node KVM server) and live GEM Cisco Virtual Server Rack.", (("qemu-system-x86_64",),), (), web_fallback="https://www.cisco.com/go/cml"),
    OsDesktopAppSpec("netsec_lab", "NetSec Lab", "Privacy & Web", "Native Cisco & Fortinet Enterprise VPN, Live Cisco Server Rack, and Private BYOI QEMU/KVM Appliance Lab.", (("qemu-system-x86_64",), ("openconnect",)), (), native_page="netsec_lab"),
    OsDesktopAppSpec("shodan", "Shodan", "Privacy & Web", "Shodan internet asset search CLI or isolated web workspace.", (("shodan",),), ("shodan-terminal.desktop",), web_fallback="https://www.shodan.io/"),
    OsDesktopAppSpec("security_center", "Security Center", "Privacy & Web", "Desktop application permissions, encryption, and firewall center.", (("desktop-security-center",), ("snap", "run", "desktop-security-center")), ("desktop-security-center_desktop-security-center.desktop",)),
    # ---- Developer & Terminal ----
    OsDesktopAppSpec("vim", "Vim", "Developer", "Launch Vim editor directly inside a native GEM VTE terminal tab.", (("vim",),), (), vte_command="vim"),
    OsDesktopAppSpec("htop", "Htop", "Developer", "Interactive process and CPU monitor inside a native GEM VTE terminal tab.", (("htop",),), (), vte_command="htop"),
    OsDesktopAppSpec("black_box", "Black Box", "Developer", "Modern GTK terminal emulator (or opens a native GEM VTE shell tab).", (("blackbox",), ("blackbox-terminal",)), (), native_page="terminal"),
    OsDesktopAppSpec("idle", "IDLE (Python)", "Developer", "Interactive Python IDE and REPL shell.", (("idle-python3.14",), ("idle3",), ("idle",)), ("idle-python3.14.desktop", "idle.desktop")),
    OsDesktopAppSpec("winetricks", "Winetricks", "Developer", "Manage Wine prefixes and Windows compatibility libraries.", (("winetricks", "--gui"),), ("winetricks.desktop",)),
    OsDesktopAppSpec("resources", "Resources", "Developer", "Real-time CPU, GPU, memory, and disk monitor (Resources / System Monitor).", (("resources",), ("gnome-system-monitor",)), ("org.gnome.SystemMonitor.desktop",), native_page="live_monitor"),
    OsDesktopAppSpec("sysprof", "Sysprof", "Developer", "System-wide Linux kernel and application flamegraph profiler.", (("sysprof",),), ("org.gnome.Sysprof.desktop",)),
    OsDesktopAppSpec("scrcpy", "scrcpy", "Developer", "Display and control connected USB/Wi-Fi Android devices with low latency.", (("scrcpy",),), ()),
    OsDesktopAppSpec("gscriptor", "Gscriptor", "Developer", "PC/SC smartcard APDU scripting and reader utility.", (("gscriptor",),), ("gscriptor.desktop",)),
    OsDesktopAppSpec("dosbox_x", "DOSBox-X", "Developer", "Accurate DOS / x86 retro PC emulator for classic GEM/DOS executables.", (("dosbox-x",), ("dosbox",)), ("dosbox.desktop",)),
    OsDesktopAppSpec("xdot", "XDot", "Developer", "Interactive Graphviz DOT graph viewer.", (("xdot",),), ()),
    # ---- System & Maintenance ----
    OsDesktopAppSpec("software_center", "Software Center", "System", "Browse, install, and manage Linux desktop packages and snaps.", (("gnome-software",), ("snap-store",)), ("snap-store_snap-store.desktop",)),
    OsDesktopAppSpec("software_updater", "Software Updater", "System", "Ubuntu-style signed Software Updater for GEM Core, App Center bundles, and host OS checks.", (("update-manager",),), ("update-manager.desktop",), native_page="software_updater"),
    OsDesktopAppSpec("startup_disk", "Startup Disk Creator", "System", "Write bootable Linux ISO images to USB flash drives.", (("usb-creator-gtk",),), ("usb-creator-gtk.desktop",)),
    OsDesktopAppSpec("firmware_drivers", "Firmware & Drivers", "System", "Inspect hardware drivers (Additional Drivers) and LVFS firmware status.", (("software-properties-gtk", "--open-tab=4"), ("gnome-firmware",)), ()),
    OsDesktopAppSpec("logs", "System Logs", "System", "Native systemd journalctl inspector with error/warning/kernel filtering.", (("gnome-logs",),), ("org.gnome.Logs.desktop",), native_page="logs"),
)

OS_DESKTOP_APP_BY_ID: dict[str, OsDesktopAppSpec] = {s.id: s for s in OS_DESKTOP_APPS}


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _find_desktop_file(desktop_ids: tuple[str, ...]) -> Path | None:
    if not desktop_ids:
        return None
    dirs = (
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
    )
    for did in desktop_ids:
        for d in dirs:
            cand = d / did
            if cand.is_file():
                return cand
    return None


def probe_os_app_availability(spec: OsDesktopAppSpec) -> dict[str, Any]:
    """Return install/availability state for a desktop OS app without launching it."""
    found_cmd: list[str] | None = None
    for cmd in spec.commands:
        if not cmd:
            continue
        exe = cmd[0]
        if exe.startswith("/") and Path(exe).is_file():
            found_cmd = list(cmd)
            break
        resolved = shutil.which(exe)
        if resolved:
            found_cmd = [resolved, *cmd[1:]]
            break
    desktop_path = _find_desktop_file(spec.desktop_ids)
    mode = "missing"
    if spec.native_page:
        mode = "native"
    elif spec.vte_command and found_cmd:
        mode = "vte"
    elif found_cmd or desktop_path:
        mode = "host"
    elif spec.web_fallback:
        mode = "web"
    return {
        "id": spec.id,
        "installed": bool(found_cmd or desktop_path),
        "mode": mode,
        "command": found_cmd,
        "desktop_file": str(desktop_path) if desktop_path else "",
    }


def launch_host_os_app(
    app_id: str,
    *,
    on_open_native: Callable[[str], None] | None = None,
    on_open_vte_command: Callable[[str, str], None] | None = None,
    on_open_web: Callable[[str], None] | None = None,
    prefer_host: bool = False,
) -> dict[str, Any]:
    """Launch a desktop OS app cleanly via native GEM page, VTE tab, host binary, or web fallback."""
    spec = OS_DESKTOP_APP_BY_ID.get(app_id)
    if spec is None:
        return {"ok": False, "status": "unknown_app", "message": f"Unknown OS app: {app_id}"}

    if spec.native_page and not prefer_host and on_open_native is not None:
        on_open_native(spec.native_page)
        return {"ok": True, "status": "native_page", "message": f"Opened native GEM {spec.label}"}

    if spec.vte_command and on_open_vte_command is not None:
        if _in_test_runner():
            return {"ok": True, "status": "test_guarded", "message": f"Test guard: skipped VTE spawn for {spec.label}"}
        on_open_vte_command(spec.label, spec.vte_command)
        return {"ok": True, "status": "vte_tab", "message": f"Started {spec.label} in GEM Terminal"}

    info = probe_os_app_availability(spec)
    if _in_test_runner():
        return {"ok": True, "status": "test_guarded", "message": f"Test guard: skipped host launch for {spec.label}"}

    if info["command"]:
        try:
            subprocess.Popen(
                info["command"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "status": "launched_host", "message": f"Launched {spec.label}"}
        except Exception as exc:
            return {"ok": False, "status": "launch_error", "message": f"Failed to launch {spec.label}: {exc}"}

    if info["desktop_file"] and shutil.which("gtk-launch"):
        try:
            desktop_stem = Path(info["desktop_file"]).stem
            subprocess.Popen(
                ["gtk-launch", desktop_stem],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "status": "launched_desktop", "message": f"Launched {spec.label}"}
        except Exception as exc:
            return {"ok": False, "status": "launch_error", "message": str(exc)}

    if spec.web_fallback and on_open_web is not None:
        on_open_web(spec.web_fallback)
        return {"ok": True, "status": "opened_web", "message": f"Opened {spec.label} in GEM Browser"}

    return {
        "ok": False,
        "status": "not_installed",
        "message": f"{spec.label} is not installed on this host yet.",
    }


class GemOsAppsLauncherView:
    """Full Desktop OS Applications Hub organizing all 40 OS apps by category."""

    CATEGORIES = ("All", "Office", "Media", "Privacy & Web", "Developer", "System")

    def __init__(
        self,
        *,
        on_open_native: Callable[[str], None] | None = None,
        on_open_vte_command: Callable[[str, str], None] | None = None,
        on_open_web: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self._on_open_native = on_open_native
        self._on_open_vte_command = on_open_vte_command
        self._on_open_web = on_open_web
        self._active_category = "All"
        self._cat_btns: dict[str, Any] = {}
        self._avail_cache: dict[str, dict[str, Any]] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hdr = Gtk.Label(label="OS Applications & Utilities", xalign=0)
        hdr.get_style_context().add_class("gem-os-settings-title")
        rescan_btn = Gtk.Button(label="Rescan")
        rescan_btn.set_can_focus(False)
        rescan_btn.set_tooltip_text("Re-probe installed host OS binaries and .desktop files")
        rescan_btn.get_style_context().add_class("gem-os-seg-btn")
        rescan_btn.connect("clicked", lambda *_: self.rescan())
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search 40 OS apps (LibreOffice, VLC, Brave, Tor, Vim, scrcpy...)")
        self.search_entry.set_size_request(320, -1)
        self.search_entry.connect("changed", lambda *_: self.refresh())
        top.pack_start(hdr, True, True, 0)
        top.pack_end(rescan_btn, False, False, 0)
        top.pack_end(self.search_entry, False, False, 0)
        self.widget.pack_start(top, False, False, 0)

        cat_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for cat in self.CATEGORIES:
            b = Gtk.Button(label=cat)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _w, c=cat: self.select_category(c))
            cat_bar.pack_start(b, False, False, 0)
            self._cat_btns[cat] = b
        self.widget.pack_start(cat_bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.flow = Gtk.FlowBox()
        self.flow.set_valign(Gtk.Align.START)
        self.flow.set_max_children_per_line(3)
        self.flow.set_min_children_per_line(1)
        self.flow.set_column_spacing(10)
        self.flow.set_row_spacing(10)
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        sw.add(self.flow)
        self.widget.pack_start(sw, True, True, 0)

        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        self.widget.pack_end(self.status_lbl, False, False, 0)
        self.select_category("All")

    def select_category(self, category: str) -> None:
        self._active_category = category
        for c, b in self._cat_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if c == category else sc.remove_class("gem-os-seg-btn-active")
        self.refresh()

    def _on_launch_clicked(self, app_id: str) -> None:
        res = launch_host_os_app(
            app_id,
            on_open_native=self._on_open_native,
            on_open_vte_command=self._on_open_vte_command,
            on_open_web=self._on_open_web,
        )
        self.status_lbl.set_text(str(res.get("message") or ""))

    def rescan(self) -> None:
        self._avail_cache.clear()
        self.refresh()

    def _get_availability(self, spec: OsDesktopAppSpec) -> dict[str, Any]:
        cached = self._avail_cache.get(spec.id)
        if cached is None:
            cached = probe_os_app_availability(spec)
            self._avail_cache[spec.id] = cached
        return cached

    def refresh(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.flow.get_children()):
            self.flow.remove(ch)
        q = self.search_entry.get_text().strip().lower()
        shown = 0
        for spec in OS_DESKTOP_APPS:
            if self._active_category != "All" and spec.category != self._active_category:
                continue
            if q and q not in spec.label.lower() and q not in spec.description.lower() and q not in spec.id.lower():
                continue
            info = self._get_availability(spec)
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("gem-osapp-card")
            card.set_size_request(260, -1)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            tl = Gtk.Label(label=spec.label, xalign=0)
            tl.get_style_context().add_class("gem-os-app-label")
            badge_txt = {
                "native": "Native GEM",
                "vte": "Terminal",
                "host": "Installed",
                "web": "Web App",
                "missing": "Not Installed",
            }.get(info["mode"], "App")
            bl = Gtk.Label(label=badge_txt)
            bl.get_style_context().add_class("gem-osapp-badge")
            row.pack_start(tl, True, True, 0)
            row.pack_end(bl, False, False, 0)

            dl = Gtk.Label(label=spec.description, xalign=0)
            dl.set_line_wrap(True)
            dl.set_max_width_chars(34)
            dl.get_style_context().add_class("gem-os-settings-sub")

            lbtn = Gtk.Button(label="Open")
            lbtn.set_halign(Gtk.Align.START)
            lbtn.set_can_focus(False)
            lbtn.get_style_context().add_class("gem-os-seg-btn")
            lbtn.connect("clicked", lambda _b, aid=spec.id: self._on_launch_clicked(aid))

            card.pack_start(row, False, False, 0)
            card.pack_start(dl, True, True, 0)
            card.pack_start(lbtn, False, False, 0)
            self.flow.add(card)
            shown += 1

        self.flow.show_all()
        self.status_lbl.set_text(f"Showing {shown} of {len(OS_DESKTOP_APPS)} OS apps · category: {self._active_category}")


class GemLogsAppView:
    """Native System Logs viewer reading systemd journalctl without leaving GEM."""

    def __init__(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self._mode = "all"
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.set_border_width(14)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl = Gtk.Label(label="System Logs (journalctl)", xalign=0)
        lbl.get_style_context().add_class("gem-os-settings-title")
        bar.pack_start(lbl, True, True, 0)

        self._mode_btns: dict[str, Any] = {}
        for key, title in (("all", "All"), ("err", "Errors"), ("warn", "Warnings"), ("kernel", "Kernel")):
            b = Gtk.Button(label=title)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _w, k=key: self.set_mode(k))
            bar.pack_start(b, False, False, 0)
            self._mode_btns[key] = b

        ref = Gtk.Button(label="Refresh")
        ref.set_can_focus(False)
        ref.get_style_context().add_class("gem-os-seg-btn")
        ref.connect("clicked", lambda *_: self.refresh())
        bar.pack_start(ref, False, False, 0)
        self.widget.pack_start(bar, False, False, 0)

        self.filter_entry = Gtk.SearchEntry()
        self.filter_entry.set_placeholder_text("Filter log lines...")
        self.filter_entry.connect("changed", lambda *_: self._apply_filter())
        self.widget.pack_start(self.filter_entry, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.tv = Gtk.TextView()
        self.tv.set_editable(False)
        self.tv.set_monospace(True)
        self.tv.set_wrap_mode(Gtk.WrapMode.NONE)
        sw.add(self.tv)
        self.widget.pack_start(sw, True, True, 0)

        self._raw_lines: list[str] = []
        self.set_mode("all")

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for k, b in self._mode_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if k == mode else sc.remove_class("gem-os-seg-btn-active")
        self.refresh()

    def refresh(self) -> None:
        lines: list[str] = []
        jctl = shutil.which("journalctl")
        if jctl:
            cmd = [jctl, "-n", "160", "--no-pager", "-o", "short-iso"]
            if self._mode == "err":
                cmd += ["-p", "err"]
            elif self._mode == "warn":
                cmd += ["-p", "warning"]
            elif self._mode == "kernel":
                cmd += ["-k"]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=3.0, check=False)
                out = (proc.stdout or proc.stderr or "").strip()
                lines = out.splitlines() if out else ["(No matching log entries in current user journal scope.)"]
            except Exception as exc:
                lines = [f"Unable to read journalctl: {exc}"]
        else:
            lines = ["journalctl not found on this platform."]
        self._raw_lines = lines
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self.filter_entry.get_text().strip().lower()
        shown = [ln for ln in self._raw_lines if not q or q in ln.lower()]
        self.tv.get_buffer().set_text("\n".join(shown))


class GemCharactersAppView:
    """Native Unicode Character & Mathematical Symbol Picker."""

    GROUPS: tuple[tuple[str, str], ...] = (
        ("Math & Logic", "∀∃∅∈∉⊂⊃⊆⊇∪∩∧∨¬⇒⇔≡≠≤≥±×÷√∞∫∮∑∏∂∇≈∝∴∵"),
        ("Greek", "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΘΛΞΠΣΦΨΩ"),
        ("Arrows", "←↑→↓↔↕↖↗↘↙⇐⇑⇒⇓⇔↦↪↺↻⟶⟷⟹"),
        ("Geometry & Box", "─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬■□▪▫●○◆◇▲△▼▽"),
        ("Typography", "·•…§¶†‡°′″‰℃℉©®™✓✗★☆♠♣♥♦"),
    )

    def __init__(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)

        hdr = Gtk.Label(label="Characters & Scientific Symbols", xalign=0)
        hdr.get_style_context().add_class("gem-os-settings-title")
        self.widget.pack_start(hdr, False, False, 0)

        self.copied_lbl = Gtk.Label(label="Click any symbol to copy it to your clipboard.", xalign=0)
        self.copied_lbl.get_style_context().add_class("gem-os-settings-sub")
        self.widget.pack_start(self.copied_lbl, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for gname, chars in self.GROUPS:
            gl = Gtk.Label(label=gname.upper(), xalign=0)
            gl.get_style_context().add_class("gem-os-settings-kicker")
            outer.pack_start(gl, False, False, 0)
            fb = Gtk.FlowBox()
            fb.set_selection_mode(Gtk.SelectionMode.NONE)
            fb.set_max_children_per_line(14)
            fb.set_column_spacing(6)
            fb.set_row_spacing(6)
            for ch in chars:
                b = Gtk.Button(label=ch)
                b.set_can_focus(False)
                b.get_style_context().add_class("gem-char-btn")
                b.set_tooltip_text(f"U+{ord(ch):04X}")
                b.connect("clicked", lambda _w, c=ch: self._copy_char(c))
                fb.add(b)
            outer.pack_start(fb, False, False, 0)
        sw.add(outer)
        self.widget.pack_start(sw, True, True, 0)

    def _copy_char(self, ch: str) -> None:
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(ch, -1)
        except Exception:
            pass
        self.copied_lbl.set_text(f"Copied '{ch}' (U+{ord(ch):04X}) to clipboard.")

    def refresh(self) -> None:
        pass


class GemFontsAppView:
    """Native System Font Browser using live Pango font map enumeration."""

    def __init__(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, Pango

        self._Gtk = Gtk
        self._Pango = Pango
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hdr = Gtk.Label(label="System Fonts", xalign=0)
        hdr.get_style_context().add_class("gem-os-settings-title")
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Filter installed font families...")
        self.search_entry.set_size_request(240, -1)
        self.search_entry.connect("changed", lambda *_: self.refresh())
        top.pack_start(hdr, True, True, 0)
        top.pack_end(self.search_entry, False, False, 0)
        self.widget.pack_start(top, False, False, 0)

        self.specimen_entry = Gtk.Entry()
        self.specimen_entry.set_text("The quick brown fox jumps over 0123456789 · A_tau(p)")
        self.specimen_entry.connect("changed", lambda *_: self._update_specimen_text())
        self.widget.pack_start(self.specimen_entry, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sw.add(self.list_box)
        self.widget.pack_start(sw, True, True, 0)

        self._specimen_labels: list[Any] = []
        self._families: list[str] = []
        try:
            ctx = self.widget.get_pango_context()
            self._families = sorted({f.get_name() for f in ctx.list_families() if f.get_name()})
        except Exception:
            self._families = ["Sans", "Serif", "Monospace"]
        self.refresh()

    def _update_specimen_text(self) -> None:
        sample = self.specimen_entry.get_text() or "AaBbCc 0123456789"
        for sl in self._specimen_labels:
            sl.set_text(sample)

    def refresh(self) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        for ch in list(self.list_box.get_children()):
            self.list_box.remove(ch)
        self._specimen_labels.clear()
        q = self.search_entry.get_text().strip().lower()
        sample = self.specimen_entry.get_text() or "AaBbCc 0123456789"
        shown = [f for f in self._families if not q or q in f.lower()][:45]
        for fam in shown:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-osapp-card")
            nl = Gtk.Label(label=fam, xalign=0)
            nl.get_style_context().add_class("gem-os-settings-kicker")
            sl = Gtk.Label(label=sample, xalign=0)
            sl.set_ellipsize(Pango.EllipsizeMode.END)
            try:
                attrs = Pango.AttrList()
                attrs.insert(Pango.attr_font_desc_new(Pango.FontDescription(f"{fam} 14")))
                sl.set_attributes(attrs)
            except Exception:
                pass
            self._specimen_labels.append(sl)
            card.pack_start(nl, False, False, 0)
            card.pack_start(sl, False, False, 0)
            self.list_box.pack_start(card, False, False, 0)
        self.list_box.show_all()
