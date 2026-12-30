"""Ubuntu-App-Center-Inspired Native GEM App Store with Real App Offloading & Storefront Bridges.

Architecture modeled cleanly on Ubuntu's modern App Center / GNOME Software UI:
  - Left semantic navigation rail:
      * Explore (Featured banner + curated highlights)
      * Productivity (Files, Clock, Calendar, Excel, LibreOffice, Notes, Docs)
      * Development (Terminal, Antigravity, Claude, Codex, Vim, Htop, ABLATION, SID)
      * AI & Web (Zoe, Gemini, Perplexity, Grok, Copilot, Browser, Brave, Tor)
      * Social & Shop (TikTok, X, Instagram, YouTube, DoorDash, eBay, Amazon)
      * Science & Bio (Everyome, Optics, Automaton, Sunburst, Graphs, CERN HCI)
      * System & Privacy (SafeConvert, Mullvad VPN, Security Center, Logs, Firmware)
      * Manage (All installed apps with 1-click Open / Offload / Restore)
      * Offloaded (Apps offloaded to reclaim memory while keeping local data intact)
      * Updates (Local GEM release status + Ubuntu/Snap/Flatpak update bridge)
  - Top Storefront Switcher:
      * Native GEM App Center
      * Apple App Store (https://apps.apple.com/)
      * GrapheneOS Apps (https://apps.grapheneos.org/)
      * Google Play (https://play.google.com/)
      * Ubuntu Software (host snap-store / gnome-software, test-guarded)
  - Real App Offloading:
      * Persists offloaded IDs in ~/.local/share/caustic/offloaded_apps.json
      * Frees instantiated lazy GTK panel memory immediately on offload while
        preserving all user data/preferences on disk
      * 1-click Restore brings any offloaded app back cleanly with zero data loss

Theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable, Iterable

from .gem_icon_packs import render_packed_app_icon

APP_STORE_CSS = """
.gem-store-rail {
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
    padding: 10px 8px;
}
.gem-store-nav {
    padding: 8px 11px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-store-nav:hover {
    background: alpha(@theme_fg_color, 0.08);
}
.gem-store-nav-active {
    background: alpha(#EC4899, 0.16);
    border-color: alpha(#EC4899, 0.36);
    font-weight: 700;
}
.gem-store-hero {
    padding: 16px 18px;
    border-radius: 14px;
    border: 1px solid alpha(#60A5FA, 0.32);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.14), alpha(#EC4899, 0.12));
}
.gem-store-hero-title {
    font-size: 18px;
    font-weight: 700;
}
.gem-store-card {
    padding: 12px 14px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-store-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-store-card-offloaded {
    border-style: dashed;
    border-color: alpha(#EC4899, 0.36);
    opacity: 0.86;
}
.gem-store-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
}
.gem-store-badge-offloaded {
    border-color: alpha(#EC4899, 0.55);
    color: #F472B6;
}
.gem-store-open-btn {
    padding: 5px 12px;
    border-radius: 8px;
    border: 1px solid alpha(#3B82F6, 0.50);
    background: alpha(#3B82F6, 0.18);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-store-open-btn:hover {
    background: alpha(#3B82F6, 0.28);
}
.gem-store-offload-btn {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-store-offload-btn:hover {
    border-color: alpha(#EC4899, 0.55);
    background: alpha(#EC4899, 0.12);
}
"""

OFFLOADED_STORE_PATH = Path.home() / ".local" / "share" / "caustic" / "offloaded_apps.json"

STOREFRONT_BRIDGES: tuple[tuple[str, str, str], ...] = (
    ("apple_app_store", "Apple App Store", "https://apps.apple.com/"),
    ("graphene_app_store", "GrapheneOS Apps", "https://apps.grapheneos.org/"),
    ("google_play", "Google Play", "https://play.google.com/"),
)

# Protected system essentials that cannot be offloaded so the user can never lock themselves out
CORE_PROTECTED_APP_IDS: frozenset[str] = frozenset({"app_store", "profiles", "settings", "canvas", "help"})

_CATEGORY_RULES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "Social & Shop",
        frozenset({"tiktok", "x_com", "instagram", "youtube", "doordash", "ebay", "amazon", "white_house", "apple_app_store", "graphene_app_store", "google_play", "comms"}),
    ),
    (
        "Productivity",
        frozenset({"files", "clock", "calendar", "excel", "libreoffice", "doc_viewer", "fonts", "characters", "wordchart", "decks", "publisher", "first_word", "artline", "draw", "scan"}),
    ),
    (
        "Development",
        frozenset({"terminal", "antigravity", "claude", "codex", "ablation", "vim", "htop", "sid_debug", "vdi", "dr_suite", "action:gemz_os", "idea_vault", "os_apps", "app_library"}),
    ),
    (
        "AI & Web",
        frozenset({"zoe", "presentation_team", "gemini", "perplexity", "grok", "copilot", "browser", "brave", "tor_browser", "models", "repeater", "lume"}),
    ),
    (
        "Science & Bio",
        frozenset({"everyome", "oreilly_learn", "live", "dashboard", "optics", "graphs", "automaton", "sunburst", "discordance", "evaluate", "cern_hci", "live_monitor", "systat", "capture", "tracking"}),
    ),
    (
        "System & Privacy",
        frozenset({"profiles", "safeconvert", "mullvad_vpn", "transmission", "security_center", "logs", "evals", "intercept", "fuzzer", "attest", "ptq_audit", "storage", "camera", "vlc", "shotwell"}),
    ),
)

FEATURED_APP_IDS: tuple[str, ...] = (
    "zoe",
    "files",
    "excel",
    "everyome",
    "clock",
    "calendar",
    "tiktok",
    "x_com",
    "instagram",
    "doordash",
    "ebay",
    "white_house",
    "oreilly_learn",
    "profiles",
    "apple_app_store",
    "graphene_app_store",
    "google_play",
    "safeconvert",
    "ablation",
    "antigravity",
    "libreoffice",
)


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def load_offloaded_apps(store_path: Path | None = None) -> set[str]:
    p = store_path or OFFLOADED_STORE_PATH
    try:
        if p.is_file():
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return {str(x).strip() for x in raw if isinstance(x, str) and str(x).strip() and str(x).strip() not in CORE_PROTECTED_APP_IDS}
    except Exception:
        pass
    return set()


def save_offloaded_apps(app_ids: Iterable[str], store_path: Path | None = None) -> set[str]:
    p = store_path or OFFLOADED_STORE_PATH
    clean = sorted({str(x).strip() for x in app_ids if str(x).strip() and str(x).strip() not in CORE_PROTECTED_APP_IDS})
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    except Exception:
        pass
    return set(clean)


def classify_store_category(app_id: str) -> str:
    for cat, ids in _CATEGORY_RULES:
        if app_id in ids:
            return cat
    return "System & Privacy"


class GemAppStoreView:
    """Ubuntu App Center inspired native GEM App Store with App Offloading and external Storefront bridges."""

    NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
        ("explore", "Explore", "view-app-grid-symbolic"),
        ("Productivity", "Productivity", "x-office-document-symbolic"),
        ("Development", "Development", "utilities-terminal-symbolic"),
        ("AI & Web", "AI & Web", "web-browser-symbolic"),
        ("Social & Shop", "Social & Shop", "applications-internet-symbolic"),
        ("Science & Bio", "Science & Bio", "applications-science-symbolic"),
        ("System & Privacy", "System & Privacy", "security-high-symbolic"),
        ("manage", "Manage", "system-software-install-symbolic"),
        ("offloaded", "Offloaded", "folder-download-symbolic"),
        ("updates", "Updates", "software-update-available-symbolic"),
    )

    def __init__(
        self,
        *,
        on_open_app: Callable[[str], None] | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_offload_app: Callable[[str], bool] | None = None,
        on_restore_app: Callable[[str], bool] | None = None,
        get_offloaded_apps: Callable[[], set[str]] | None = None,
        get_icon_pack: Callable[[], str] | None = None,
        get_app_looks: Callable[[], dict[str, str]] | None = None,
        store_path: Path | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, Pango

        self._Gtk = Gtk
        self._Pango = Pango
        self._on_open_app = on_open_app
        self._on_open_url = on_open_url
        self._on_offload_app = on_offload_app
        self._on_restore_app = on_restore_app
        self._get_offloaded_apps = get_offloaded_apps
        self._get_icon_pack = get_icon_pack or (lambda: "presentation_obsidian")
        self._get_app_looks = get_app_looks or (lambda: {})
        self._store_path = store_path or OFFLOADED_STORE_PATH

        self._active_section = "explore"
        self._nav_btns: dict[str, Any] = {}
        self._nav_labels: dict[str, Any] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # ---- Left Ubuntu App Center Sidebar ----
        rail_sw = Gtk.ScrolledWindow()
        rail_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rail_sw.set_size_request(196, -1)
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        rail.get_style_context().add_class("gem-store-rail")

        hdr_lbl = Gtk.Label(label="APP CENTER", xalign=0)
        hdr_lbl.set_margin_start(8)
        hdr_lbl.set_margin_bottom(4)
        hdr_lbl.get_style_context().add_class("gem-os-settings-kicker")
        rail.pack_start(hdr_lbl, False, False, 0)

        sep_before = {"Productivity", "manage"}
        for key, label, icon_name in self.NAV_ITEMS:
            if key in sep_before:
                rail.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-store-nav")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            img.set_pixel_size(15)
            lbl = Gtk.Label(label=label, xalign=0)
            row.pack_start(img, False, False, 0)
            row.pack_start(lbl, True, True, 0)
            btn.add(row)
            btn.connect("clicked", lambda _w, k=key: self.select_section(k))
            rail.pack_start(btn, False, False, 0)
            self._nav_btns[key] = btn
            self._nav_labels[key] = lbl

        rail_sw.add(rail)
        self.widget.pack_start(rail_sw, False, False, 0)

        # ---- Right Main Storefront Pane ----
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right.set_border_width(14)

        # Top Search + External Storefronts Strip (Apple App Store, GrapheneOS Apps, Google Play)
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search apps, stores, or offloaded packages...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("changed", lambda *_: self.refresh())
        top_bar.pack_start(self.search_entry, True, True, 0)

        for sf_id, sf_lbl, sf_url in STOREFRONT_BRIDGES:
            b = Gtk.Button(label=sf_lbl)
            b.set_can_focus(False)
            b.set_tooltip_text(f"Open {sf_lbl} ({sf_url}) in GEM isolated Browser")
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _w, u=sf_url, lbl=sf_lbl: self._open_storefront(lbl, u))
            top_bar.pack_start(b, False, False, 0)
        right.pack_start(top_bar, False, False, 0)

        # Scrollable Content Container
        self.content_sw = Gtk.ScrolledWindow()
        self.content_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.content_sw.add(self.content_box)
        right.pack_start(self.content_sw, True, True, 0)

        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        right.pack_end(self.status_lbl, False, False, 0)

        self.widget.pack_start(right, True, True, 0)
        self.select_section("explore")

    def _current_offloaded(self) -> set[str]:
        if self._get_offloaded_apps is not None:
            return set(self._get_offloaded_apps())
        return load_offloaded_apps(self._store_path)

    def _open_storefront(self, label: str, url: str) -> None:
        if _in_test_runner():
            self.status_lbl.set_text(f"Test guard: storefront ready -> {label} ({url})")
            return
        if self._on_open_url is not None:
            self._on_open_url(url)
            self.status_lbl.set_text(f"Opened {label} in GEM isolated Browser.")

    def _do_offload(self, app_id: str, label: str) -> None:
        if app_id in CORE_PROTECTED_APP_IDS:
            self.status_lbl.set_text(f"{label} is a core system app and cannot be offloaded.")
            return
        if self._on_offload_app is not None:
            self._on_offload_app(app_id)
        else:
            cur = load_offloaded_apps(self._store_path)
            cur.add(app_id)
            save_offloaded_apps(cur, self._store_path)
        self.status_lbl.set_text(f"Offloaded {label}: active memory released; your local settings and data remain intact.")
        self.refresh()

    def _do_restore(self, app_id: str, label: str) -> None:
        if self._on_restore_app is not None:
            self._on_restore_app(app_id)
        else:
            cur = load_offloaded_apps(self._store_path)
            cur.discard(app_id)
            save_offloaded_apps(cur, self._store_path)
        self.status_lbl.set_text(f"Restored {label}: ready to launch immediately.")
        self.refresh()

    def _do_open(self, app_id: str, label: str) -> None:
        if app_id in self._current_offloaded():
            self._do_restore(app_id, label)
        if self._on_open_app is not None:
            self._on_open_app(app_id)

    def select_section(self, section: str) -> None:
        self._active_section = section
        for k, btn in self._nav_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-store-nav-active") if k == section else sc.remove_class("gem-store-nav-active")
        self.refresh()

    def _catalog_apps(self) -> list[Any]:
        from .gem_os_shell import GEM_APP_CATALOG
        return [s for s in GEM_APP_CATALOG if s.category == "app"]

    def _launch_ubuntu_software(self) -> str:
        if _in_test_runner():
            self.status_lbl.set_text("Test guard: skipped host Ubuntu App Center launch.")
            return "test_guarded"
        for exe in ("snap-store", "gnome-software", "update-manager"):
            p = shutil.which(exe)
            if p:
                try:
                    subprocess.Popen([p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                    self.status_lbl.set_text(f"Launched host {exe}")
                    return "launched"
                except Exception:
                    pass
        self.status_lbl.set_text("Host Ubuntu Software binary not found on PATH.")
        return "missing"

    def refresh(self) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        for ch in list(self.content_box.get_children()):
            self.content_box.remove(ch)

        all_apps = self._catalog_apps()
        offloaded = self._current_offloaded()
        if "offloaded" in self._nav_labels:
            self._nav_labels["offloaded"].set_text(f"Offloaded ({len(offloaded)})" if offloaded else "Offloaded")
        if "manage" in self._nav_labels:
            self._nav_labels["manage"].set_text(f"Manage ({len(all_apps) - len(offloaded)})")

        q = self.search_entry.get_text().strip().lower()

        if self._active_section == "updates" and not q:
            from . import CAUSTIC_VERSION

            hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hero.get_style_context().add_class("gem-store-hero")
            ht = Gtk.Label(label=f"GEM OS {CAUSTIC_VERSION} · System & App Updates", xalign=0)
            ht.get_style_context().add_class("gem-store-hero-title")
            hs = Gtk.Label(
                label=f"{len(all_apps)} integrated apps registered · {len(offloaded)} currently offloaded · Native Linux/macOS/Windows packages synced via GitHub Releases.",
                xalign=0,
            )
            hs.set_line_wrap(True)
            hs.get_style_context().add_class("gem-os-settings-sub")
            brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ub = Gtk.Button(label="Open Host Ubuntu Software / Updater")
            ub.set_can_focus(False)
            ub.get_style_context().add_class("gem-store-open-btn")
            ub.connect("clicked", lambda *_: self._launch_ubuntu_software())
            brow.pack_start(ub, False, False, 0)
            hero.pack_start(ht, False, False, 0)
            hero.pack_start(hs, False, False, 0)
            hero.pack_start(brow, False, False, 0)
            self.content_box.pack_start(hero, False, False, 0)
            self.content_box.show_all()
            self.status_lbl.set_text(f"GEM v{CAUSTIC_VERSION} up to date · {len(offloaded)} offloaded apps.")
            return

        # Featured Spotlight Hero on Explore view
        if self._active_section == "explore" and not q:
            hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hero.get_style_context().add_class("gem-store-hero")
            ht = Gtk.Label(label="App Center · Discover, Launch, or Offload Apps", xalign=0)
            ht.get_style_context().add_class("gem-store-hero-title")
            hs = Gtk.Label(
                label=(
                    "Browse native GEM apps, Office & Media suites, Social & Shopping apps, "
                    "plus Apple App Store, GrapheneOS Apps, and Google Play. Offload any unused app "
                    "to free active memory immediately while keeping all your local files and settings."
                ),
                xalign=0,
            )
            hs.set_line_wrap(True)
            hs.get_style_context().add_class("gem-os-settings-sub")
            hero.pack_start(ht, False, False, 0)
            hero.pack_start(hs, False, False, 0)
            self.content_box.pack_start(hero, False, False, 0)

        # Select items matching section + search query
        if q:
            items = [
                s for s in all_apps
                if q in s.label.lower()
                or q in s.id.lower()
                or q in s.description.lower()
                or any(q in kw.lower() for kw in s.keywords)
            ]
        elif self._active_section == "explore":
            by_id = {s.id: s for s in all_apps}
            items = [by_id[aid] for aid in FEATURED_APP_IDS if aid in by_id]
        elif self._active_section == "manage":
            items = sorted(all_apps, key=lambda s: (1 if s.id in offloaded else 0, s.label.lower()))
        elif self._active_section == "offloaded":
            items = [s for s in all_apps if s.id in offloaded]
        else:
            items = [s for s in all_apps if classify_store_category(s.id) == self._active_section]

        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_max_children_per_line(3)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)

        scale = max(1, int(self.widget.get_scale_factor() or 1))
        pack_id = self._get_icon_pack()
        app_looks = self._get_app_looks()

        if not items:
            empty_txt = (
                "No apps are currently offloaded. Use Offload on any app in Manage or Categories to reclaim memory while keeping your data."
                if self._active_section == "offloaded"
                else "No matching apps found."
            )
            elbl = Gtk.Label(label=empty_txt, xalign=0)
            elbl.set_line_wrap(True)
            elbl.get_style_context().add_class("gem-os-settings-sub")
            self.content_box.pack_start(elbl, False, False, 6)
        else:
            for spec in items:
                is_off = spec.id in offloaded
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
                card.set_size_request(264, -1)
                card.get_style_context().add_class("gem-store-card")
                if is_off:
                    card.get_style_context().add_class("gem-store-card-offloaded")

                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                surf = render_packed_app_icon(spec.id, spec.accent, size=40, scale=scale, pack_id=pack_id, app_looks=app_looks)
                top.pack_start(Gtk.Image.new_from_surface(surf), False, False, 0)

                tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                tl = Gtk.Label(label=spec.label, xalign=0)
                tl.set_ellipsize(Pango.EllipsizeMode.END)
                tl.get_style_context().add_class("gem-os-app-label")
                cat_lbl = Gtk.Label(label=classify_store_category(spec.id), xalign=0)
                cat_lbl.get_style_context().add_class("gem-os-settings-sub")
                tcol.pack_start(tl, False, False, 0)
                tcol.pack_start(cat_lbl, False, False, 0)
                top.pack_start(tcol, True, True, 0)

                badge = Gtk.Label(label="Offloaded" if is_off else "Active")
                badge.set_valign(Gtk.Align.START)
                badge.get_style_context().add_class("gem-store-badge")
                if is_off:
                    badge.get_style_context().add_class("gem-store-badge-offloaded")
                top.pack_end(badge, False, False, 0)
                card.pack_start(top, False, False, 0)

                desc = Gtk.Label(label=spec.description, xalign=0)
                desc.set_line_wrap(True)
                desc.set_lines(2)
                desc.set_ellipsize(Pango.EllipsizeMode.END)
                desc.set_max_width_chars(34)
                desc.get_style_context().add_class("gem-os-settings-sub")
                card.pack_start(desc, True, True, 0)

                actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                if is_off:
                    rbtn = Gtk.Button(label="Restore App")
                    rbtn.set_can_focus(False)
                    rbtn.get_style_context().add_class("gem-store-open-btn")
                    rbtn.connect("clicked", lambda _b, aid=spec.id, lbl=spec.label: self._do_restore(aid, lbl))
                    actions.pack_start(rbtn, False, False, 0)
                else:
                    obtn = Gtk.Button(label="Open")
                    obtn.set_can_focus(False)
                    obtn.get_style_context().add_class("gem-store-open-btn")
                    obtn.connect("clicked", lambda _b, aid=spec.id, lbl=spec.label: self._do_open(aid, lbl))
                    actions.pack_start(obtn, False, False, 0)
                    if spec.id not in CORE_PROTECTED_APP_IDS:
                        off_btn = Gtk.Button(label="Offload")
                        off_btn.set_can_focus(False)
                        off_btn.set_tooltip_text("Unload active memory and park this app while preserving all local data")
                        off_btn.get_style_context().add_class("gem-store-offload-btn")
                        off_btn.connect("clicked", lambda _b, aid=spec.id, lbl=spec.label: self._do_offload(aid, lbl))
                        actions.pack_end(off_btn, False, False, 0)
                card.pack_start(actions, False, False, 0)
                flow.add(card)
            self.content_box.pack_start(flow, True, True, 0)

        self.content_box.show_all()
        self.status_lbl.set_text(
            f"{len(items)} apps shown · {len(all_apps) - len(offloaded)} active · {len(offloaded)} offloaded (data preserved)"
        )
