"""Ubuntu-App-Center-Inspired Native GEM App Store with Real 3-State Lifecycle & Publisher Workflow.

Architecture modeled on Ubuntu's modern App Center / GNOME Software + Microkernel & TUF:
  - Left semantic navigation rail:
      * Explore (Featured banner + built-in highlights + optional Store picks)
      * Store Catalog (Optional store-only apps in 'Available' state: never clutter Canvas)
      * Productivity, Development, AI & Web, Social & Shop, Science & Bio, System & Privacy
      * Manage (All active installed apps with Open, opt-in + Canvas toggle, and Offload)
      * Offloaded (Hidden from Canvas/Dock/Show Apps, code/RAM reclaimed, user data intact,
        1-click Reinstall / Restore + progressive-disclosure Delete Saved Data)
      * Updates (Local GEM release status, SHA-384 catalog Refresh, + Publish App, host updater)
  - 3-State Lifecycle (`available` / `installed` / `offloaded`):
      * Available: optional catalog app living strictly inside App Center (0 Canvas clutter).
      * Installed: verified via SHA-384 (.gemss.zip SpeedStart bundles or isolated web apps),
        hot-registered without restart; user explicitly opts in if they want it on Canvas.
      * Offloaded: destroys live GTK panel (frees RAM), deletes immutable store code payload
        (reclaims disk), preserves user data/config on disk, hides icon from Canvas/Dock/Top Bar/
        Show Apps, and restores/re-downloads cleanly in 1 click.
  - Pull-Only Publisher Flow:
      * '+ Publish App' lets publishers add new .gemss.zip bundles or HTTPS/loopback apps into
        the sealed SHA-384 catalog with default_on_canvas=False so everyone's Canvas stays clean.

Theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable, Iterable

from .gem_app_store_registry import (
    CORE_PROTECTED_APP_IDS,
    CURATED_COLLECTIONS,
    DEFAULT_STORE_ROOT,
    STORE_CATEGORIES,
    GemAppStoreRegistry,
    StoreAppEntry,
    _CANONICAL_DEFAULT_STORE_ROOT,
    fuzzy_search_score,
)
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
    opacity: 0.88;
}
.gem-store-card-available {
    border-color: alpha(#60A5FA, 0.28);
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
.gem-store-badge-available {
    border-color: alpha(#60A5FA, 0.55);
    color: #60A5FA;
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
.gem-store-install-btn {
    padding: 5px 12px;
    border-radius: 8px;
    border: 1px solid alpha(#EC4899, 0.52);
    background: alpha(#EC4899, 0.18);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-store-install-btn:hover {
    background: alpha(#EC4899, 0.28);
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

NATIVE_STORE_PANEL_IDS: frozenset[str] = frozenset({
    "x_academy_xpert",
    "all_religious_texts",
    "cisco",
    "fortinet",
    "darpa_internet",
    "ibm",
    "gutenberg_library",
    "cern_hci",
    "storage",
    "rome_os",
})

STOREFRONT_BRIDGES: tuple[tuple[str, str, str], ...] = (
    ("apple_app_store", "Apple App Store", "https://apps.apple.com/"),
    ("graphene_app_store", "GrapheneOS Apps", "https://apps.grapheneos.org/"),
    ("google_play", "Google Play", "https://play.google.com/"),
)

_CATEGORY_RULES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "Social & Shop",
        frozenset({"tiktok", "x_com", "instagram", "youtube", "doordash", "ebay", "amazon", "white_house", "apple_app_store", "graphene_app_store", "google_play", "comms"}),
    ),
    (
        "Productivity",
        frozenset({"files", "clock", "calendar", "excel", "libreoffice", "doc_viewer", "fonts", "characters", "wordchart", "decks", "publisher", "first_word", "artline", "draw", "scan", "cisco_webex"}),
    ),
    (
        "Development",
        frozenset({"terminal", "github", "antigravity", "claude", "codex", "ablation", "vim", "htop", "sid_debug", "vdi", "dr_suite", "action:gemz_os", "idea_vault", "os_apps", "app_library", "cisco_packet_tracer", "cisco_cml"}),
    ),
    (
        "AI & Web",
        frozenset({"zoe", "presentation_team", "huggingface", "gemini", "perplexity", "grok", "copilot", "browser", "brave", "tor_browser", "models", "repeater", "lume"}),
    ),
    (
        "Science & Bio",
        frozenset({"everyome", "oreilly_learn", "gutenberg_library", "ibm", "darpa_internet", "live", "dashboard", "optics", "graphs", "automaton", "sunburst", "discordance", "evaluate", "cern_hci", "live_monitor", "systat", "capture", "tracking"}),
    ),
    (
        "System & Privacy",
        frozenset({"model_safety", "software_updater", "profiles", "safeconvert", "mullvad_vpn", "cisco", "fortinet", "cisco_vpn", "forticlient_vpn", "netsec_lab", "transmission", "security_center", "logs", "evals", "intercept", "fuzzer", "attest", "ptq_audit", "storage", "camera", "vlc", "shotwell"}),
    ),
)

FEATURED_APP_IDS: tuple[str, ...] = (
    "repo_helix",
    "zoe",
    "huggingface",
    "github",
    "model_safety",
    "netsec_lab",
    "cisco_webex",
    "cisco_cml",
    "cisco_vpn",
    "forticlient_vpn",
    "software_updater",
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
    "gutenberg_library",
    "ibm",
    "cisco",
    "fortinet",
    "darpa_internet",
    "all_religious_texts",
    "x_academy_xpert",
    "cern_hci",
    "gem_sr71_flight",
    "gem_computer",
    "zoe_desktop",
    "spectral",
    "atau_proxy",
    "betterconnect",
    "universe_map",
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
                return {
                    str(x).strip()
                    for x in raw
                    if isinstance(x, str) and str(x).strip() and str(x).strip() not in CORE_PROTECTED_APP_IDS
                }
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


class _StoreDisplayItem:
    """Normalized display card model bridging built-in GemAppSpec and optional StoreAppEntry."""

    __slots__ = (
        "id",
        "label",
        "accent",
        "description",
        "keywords",
        "category",
        "is_store_pkg",
        "version",
        "publisher",
        "state",
        "entry",
    )

    def __init__(
        self,
        *,
        app_id: str,
        label: str,
        accent: str,
        description: str,
        keywords: tuple[str, ...],
        category: str,
        is_store_pkg: bool,
        version: str,
        publisher: str,
        state: str,
        entry: StoreAppEntry | None = None,
    ) -> None:
        self.id = app_id
        self.label = label
        self.accent = accent
        self.description = description
        self.keywords = keywords
        self.category = category
        self.is_store_pkg = is_store_pkg
        self.version = version
        self.publisher = publisher
        self.state = state
        self.entry = entry


class GemAppStoreView:
    """Ubuntu App Center inspired native GEM App Store with 3-State Lifecycle & Pull-Only Publishing."""

    NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
        ("explore", "Explore", "view-app-grid-symbolic"),
        ("catalog", "Store Catalog", "system-software-install-symbolic"),
        ("Productivity", "Productivity", "x-office-document-symbolic"),
        ("Development", "Development", "utilities-terminal-symbolic"),
        ("AI & Web", "AI & Web", "web-browser-symbolic"),
        ("Social & Shop", "Social & Shop", "applications-internet-symbolic"),
        ("Science & Bio", "Science & Bio", "applications-science-symbolic"),
        ("Books & Texts", "Books & Texts", "accessories-dictionary-symbolic"),
        ("System & Privacy", "System & Privacy", "security-high-symbolic"),
        ("manage", "Installed", "emblem-ok-symbolic"),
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
        on_install_store_app: Callable[[str], dict[str, Any]] | None = None,
        on_toggle_canvas_app: Callable[[str], bool] | None = None,
        get_canvas_icons: Callable[[], list[str]] | None = None,
        get_offloaded_apps: Callable[[], set[str]] | None = None,
        get_icon_pack: Callable[[], str] | None = None,
        get_app_looks: Callable[[], dict[str, str]] | None = None,
        store_path: Path | None = None,
        registry: GemAppStoreRegistry | None = None,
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
        self._on_install_store_app = on_install_store_app
        self._on_toggle_canvas_app = on_toggle_canvas_app
        self._get_canvas_icons = get_canvas_icons or (lambda: [])
        self._get_offloaded_apps = get_offloaded_apps
        self._get_icon_pack = get_icon_pack or (lambda: "presentation_obsidian")
        self._get_app_looks = get_app_looks or (lambda: {})
        self._store_path = store_path or OFFLOADED_STORE_PATH
        if registry is not None:
            self._registry: GemAppStoreRegistry = registry
        elif Path(self._store_path) == (_CANONICAL_DEFAULT_STORE_ROOT.parent / "offloaded_apps.json"):
            self._registry = GemAppStoreRegistry(legacy_offloaded_path=self._store_path)
        else:
            self._registry = GemAppStoreRegistry(
                store_root=Path(self._store_path).parent / "store",
                legacy_offloaded_path=self._store_path,
            )

        self._active_section = "explore"
        self._catalog_cat_filter = "All"
        self._active_collection = ""
        self._nav_btns: dict[str, Any] = {}
        self._nav_labels: dict[str, Any] = {}
        self._open_popovers: list[Any] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # ---- Left Ubuntu App Center Sidebar ----
        rail_sw = Gtk.ScrolledWindow()
        rail_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rail_sw.set_size_request(176, -1)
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

        # Top Search + Publish / Sync + Compact Storefronts Menu (fits cleanly in 50/50 split & full width)
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search apps...")
        self.search_entry.set_width_chars(12)
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("changed", lambda *_: self.refresh())
        top_bar.pack_start(self.search_entry, True, True, 0)

        self.publish_btn = Gtk.Button(label="+ Publish")
        self.publish_btn.set_can_focus(False)
        self.publish_btn.set_tooltip_text("Add a new app to the Store Catalog without filling up anyone's Canvas")
        self.publish_btn.get_style_context().add_class("gem-store-install-btn")
        self.publish_btn.connect("clicked", self._open_publish_popover)
        top_bar.pack_start(self.publish_btn, False, False, 0)

        self.sync_btn = Gtk.Button(label="Refresh")
        self.sync_btn.set_can_focus(False)
        self.sync_btn.set_tooltip_text("Sync verified SHA-384 optional apps from the signed GEM App Center feed")
        self.sync_btn.get_style_context().add_class("gem-os-seg-btn")
        self.sync_btn.connect("clicked", lambda *_: self._do_sync_catalog())
        top_bar.pack_start(self.sync_btn, False, False, 0)

        sf_menu_btn = Gtk.Button(label="Stores ▾")
        sf_menu_btn.set_can_focus(False)
        sf_menu_btn.set_tooltip_text("Open external storefronts (Apple App Store, GrapheneOS Apps, Google Play)")
        sf_menu_btn.get_style_context().add_class("gem-os-seg-btn")
        sf_menu_btn.connect("clicked", self._open_storefronts_popover)
        top_bar.pack_start(sf_menu_btn, False, False, 0)
        right.pack_start(top_bar, False, False, 0)

        # Scrollable Content Container
        self.content_sw = Gtk.ScrolledWindow()
        self.content_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content_sw.set_propagate_natural_width(False)
        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.content_sw.add(self.content_box)
        right.pack_start(self.content_sw, True, True, 0)

        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_lbl.set_max_width_chars(44)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        right.pack_end(self.status_lbl, False, False, 0)

        self.widget.pack_start(right, True, True, 0)
        self.select_section("explore")

    def _current_offloaded(self) -> set[str]:
        if self._get_offloaded_apps is not None:
            return set(self._get_offloaded_apps())
        return load_offloaded_apps(self._store_path) | self._registry.get_offloaded_ids()

    def _open_storefront(self, label: str, url: str) -> None:
        if _in_test_runner():
            self.status_lbl.set_text(f"Test guard: storefront ready -> {label} ({url})")
            return
        if self._on_open_url is not None:
            self._on_open_url(url)
            self.status_lbl.set_text(f"Opened {label} in GEM isolated Browser.")

    def _open_storefronts_popover(self, anchor: Any) -> None:
        Gtk = self._Gtk
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_border_width(8)
        for _sf_id, sf_lbl, sf_url in STOREFRONT_BRIDGES:
            b = Gtk.Button(label=sf_lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-menu-btn")
            b.connect("clicked", lambda _w, u=sf_url, lbl=sf_lbl: (pop.popdown(), self._open_storefront(lbl, u)))
            box.pack_start(b, False, False, 0)
        box.show_all()
        pop.add(box)
        self._open_popovers.append(pop)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        pop.popup()

    def _do_install(self, app_id: str, label: str) -> None:
        self.status_lbl.set_text(f"Installing {label} (verifying SHA-384)...")
        if self._on_install_store_app is not None:
            res = self._on_install_store_app(app_id)
        else:
            res = self._registry.install_store_app(app_id)
        if res.get("ok"):
            self.status_lbl.set_text(
                f"Installed {label} (not added to Canvas automatically). Open it now or click + Canvas if you want a tile."
            )
        else:
            err = str(res.get("error") or "Verification failed.")
            self.status_lbl.set_text(f"Install blocked for {label}: {err}")
        self.refresh()

    def _do_offload(self, app_id: str, label: str) -> None:
        if app_id in CORE_PROTECTED_APP_IDS:
            self.status_lbl.set_text(f"{label} is a core system app and cannot be offloaded.")
            return
        self.status_lbl.set_text(f"Offloading {label}...")
        if self._on_offload_app is not None:
            self._on_offload_app(app_id)
        else:
            self._registry.offload_app(app_id)
            cur = load_offloaded_apps(self._store_path)
            cur.add(app_id)
            save_offloaded_apps(cur, self._store_path)
        self.status_lbl.set_text(
            f"Offloaded {label}: hidden from Canvas/Show Apps and active payload reclaimed; saved data remains intact."
        )
        self.refresh()

    def _do_restore(self, app_id: str, label: str) -> None:
        self.status_lbl.set_text(f"Restoring {label}...")
        if self._on_restore_app is not None:
            self._on_restore_app(app_id)
        else:
            self._registry.restore_app(app_id)
            cur = load_offloaded_apps(self._store_path)
            cur.discard(app_id)
            save_offloaded_apps(cur, self._store_path)
        self.status_lbl.set_text(f"Restored {label}: ready to launch with your saved data intact.")
        self.refresh()

    def _do_purge_data(self, app_id: str, label: str) -> None:
        res = self._registry.purge_app_data(app_id)
        if res.get("ok"):
            self.status_lbl.set_text(f"Deleted saved local data for {label}.")
        else:
            self.status_lbl.set_text(f"Could not delete saved data for {label}: {res.get('error', '')}")
        self.refresh()

    def _do_open(self, app_id: str, label: str, *, state: str = "installed") -> None:
        if state == "available":
            self._do_install(app_id, label)
            return
        if state == "offloaded" or app_id in self._current_offloaded():
            self._do_restore(app_id, label)
        try:
            self._registry.record_app_launch(app_id)
        except Exception:
            pass
        if self._on_open_app is not None:
            self._on_open_app(app_id)

    def _do_sync_catalog(self, feed_url: str | None = None) -> None:
        if _in_test_runner() and not feed_url:
            self.status_lbl.set_text("Test guard: local sealed catalog active (pass a local/custom feed URL to sync).")
            return
        res = self._registry.sync_catalog(feed_url=feed_url)
        if res.get("ok"):
            self.status_lbl.set_text(
                f"Catalog refreshed (epoch {res.get('epoch')}, {res.get('app_count')} optional apps, SHA-384 verified)."
            )
            self.refresh()
        else:
            errs = "; ".join(str(e) for e in (res.get("errors") or ("Offline or unreachable",)))
            self.status_lbl.set_text(f"Catalog refresh skipped: {errs}")

    def _open_publish_popover(self, anchor: Any) -> None:
        Gtk = self._Gtk
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        box.set_size_request(360, -1)

        title_lbl = Gtk.Label(label="Publish Optional App to GEM App Center", xalign=0)
        title_lbl.get_style_context().add_class("gem-os-app-label")
        sub_lbl = Gtk.Label(
            label="Published apps appear as Available in App Center only (default_on_canvas=False) so they never fill up anyone's Canvas.",
            xalign=0,
        )
        sub_lbl.set_line_wrap(True)
        sub_lbl.set_max_width_chars(46)
        sub_lbl.get_style_context().add_class("gem-os-settings-sub")
        box.pack_start(title_lbl, False, False, 0)
        box.pack_start(sub_lbl, False, False, 0)

        id_ent = Gtk.Entry()
        id_ent.set_placeholder_text("App ID (lowercase, e.g. protein_viewer)")
        name_ent = Gtk.Entry()
        name_ent.set_placeholder_text("Display Title (e.g. Protein Viewer)")
        cat_combo = Gtk.ComboBoxText()
        for c in STORE_CATEGORIES:
            cat_combo.append_text(c)
        cat_combo.set_active(0)
        desc_ent = Gtk.Entry()
        desc_ent.set_placeholder_text("Short description")
        url_ent = Gtk.Entry()
        url_ent.set_placeholder_text("HTTPS or local loopback URL (or leave blank if bundling dir)")
        dir_ent = Gtk.Entry()
        dir_ent.set_placeholder_text("Optional local folder to seal into SHA-384 .gemss.zip")

        for lbl_t, w in (
            ("App ID", id_ent),
            ("Title", name_ent),
            ("Category", cat_combo),
            ("Description", desc_ent),
            ("Launch URL", url_ent),
            ("Bundle Source Folder", dir_ent),
        ):
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            fl = Gtk.Label(label=lbl_t, xalign=0)
            fl.get_style_context().add_class("gem-os-settings-sub")
            row.pack_start(fl, False, False, 0)
            row.pack_start(w, False, False, 0)
            box.pack_start(row, False, False, 0)

        err_lbl = Gtk.Label(label="", xalign=0)
        err_lbl.set_line_wrap(True)
        err_lbl.get_style_context().add_class("gem-os-settings-sub")
        box.pack_start(err_lbl, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.set_can_focus(False)
        cancel_b.connect("clicked", lambda *_: pop.popdown())
        pub_b = Gtk.Button(label="Publish to Store")
        pub_b.set_can_focus(False)
        pub_b.get_style_context().add_class("gem-store-install-btn")

        def _submit(*_args: Any) -> None:
            res = self._registry.publish_app(
                app_id=id_ent.get_text().strip(),
                title=name_ent.get_text().strip(),
                category=cat_combo.get_active_text() or "Productivity",
                description=desc_ent.get_text().strip(),
                launch_url=url_ent.get_text().strip(),
                source_dir=dir_ent.get_text().strip() or None,
            )
            if res.get("ok"):
                pop.popdown()
                self.status_lbl.set_text(
                    f"Published {res['title']} to Store Catalog (SHA-384 sealed, Available only, 0 Canvas clutter)."
                )
                self.select_section("catalog")
            else:
                err_lbl.set_text(str(res.get("error") or "Could not publish app."))

        pub_b.connect("clicked", _submit)
        btn_row.pack_end(pub_b, False, False, 0)
        btn_row.pack_end(cancel_b, False, False, 0)
        box.pack_start(btn_row, False, False, 0)

        box.show_all()
        pop.add(box)
        self._open_popovers.append(pop)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        pop.popup()

    def select_section(self, section: str) -> None:
        self._active_section = section
        for k, btn in self._nav_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-store-nav-active") if k == section else sc.remove_class("gem-store-nav-active")
        self.refresh()

    def _catalog_apps(self) -> list[Any]:
        from .gem_os_shell import GEM_APP_CATALOG
        return [s for s in GEM_APP_CATALOG if s.category == "app"]

    def _unified_items(self) -> list[_StoreDisplayItem]:
        """Combine built-in apps and optional verified Store Catalog apps with exact 3-state status."""
        offloaded = self._current_offloaded()
        installed_store = self._registry.get_installed_store_apps()
        store_catalog = self._registry.load_store_catalog()

        items: list[_StoreDisplayItem] = []
        seen: set[str] = set()

        for spec in self._catalog_apps():
            seen.add(spec.id)
            state = "offloaded" if spec.id in offloaded else "installed"
            items.append(
                _StoreDisplayItem(
                    app_id=spec.id,
                    label=spec.label,
                    accent=spec.accent,
                    description=spec.description,
                    keywords=tuple(spec.keywords),
                    category=classify_store_category(spec.id),
                    is_store_pkg=False,
                    version="Built-in",
                    publisher="GEM Core",
                    state=state,
                )
            )

        for aid, entry in sorted(store_catalog.items()):
            if aid in seen:
                continue
            seen.add(aid)
            if aid in offloaded:
                state = "offloaded"
            elif aid in installed_store:
                state = "installed"
            else:
                state = "available"
            items.append(
                _StoreDisplayItem(
                    app_id=entry.app_id,
                    label=entry.title,
                    accent=entry.accent,
                    description=entry.description,
                    keywords=entry.keywords,
                    category=entry.category,
                    is_store_pkg=True,
                    version=f"v{entry.version}",
                    publisher=entry.publisher,
                    state=state,
                    entry=entry,
                )
            )
        return items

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

        all_items = self._unified_items()
        available_items = [it for it in all_items if it.state == "available"]
        installed_items = [it for it in all_items if it.state == "installed"]
        offloaded_items = [it for it in all_items if it.state == "offloaded"]
        canvas_icons = set(self._get_canvas_icons())

        if "catalog" in self._nav_labels:
            self._nav_labels["catalog"].set_text(
                f"Store Catalog ({len(available_items)})" if available_items else "Store Catalog"
            )
        if "manage" in self._nav_labels:
            self._nav_labels["manage"].set_text(f"Installed ({len(installed_items)})")
        if "offloaded" in self._nav_labels:
            self._nav_labels["offloaded"].set_text(
                f"Offloaded ({len(offloaded_items)})" if offloaded_items else "Offloaded"
            )

        q = self.search_entry.get_text().strip().lower()

        if self._active_section == "updates" and not q:
            from . import CAUSTIC_VERSION

            integrity = self._registry.verify_integrity()
            hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hero.get_style_context().add_class("gem-store-hero")
            ht = Gtk.Label(label=f"GEM OS {CAUSTIC_VERSION} · App Store & Catalog Integrity", xalign=0)
            ht.get_style_context().add_class("gem-store-hero-title")
            hs = Gtk.Label(
                label=(
                    f"{len(installed_items)} installed · {len(available_items)} optional store-only apps · "
                    f"{len(offloaded_items)} offloaded · Catalog SHA-384 verified: {integrity['ok']}."
                ),
                xalign=0,
            )
            hs.set_line_wrap(True)
            hs.get_style_context().add_class("gem-os-settings-sub")
            brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            rb = Gtk.Button(label="Refresh Signed Catalog")
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-store-open-btn")
            rb.connect("clicked", lambda *_: self._do_sync_catalog())
            pb = Gtk.Button(label="+ Publish App to Catalog")
            pb.set_can_focus(False)
            pb.get_style_context().add_class("gem-store-install-btn")
            pb.connect("clicked", self._open_publish_popover)
            ub = Gtk.Button(label="Open Host Ubuntu Software")
            ub.set_can_focus(False)
            ub.get_style_context().add_class("gem-os-seg-btn")
            ub.connect("clicked", lambda *_: self._launch_ubuntu_software())
            brow.pack_start(rb, False, False, 0)
            brow.pack_start(pb, False, False, 0)
            brow.pack_start(ub, False, False, 0)
            hero.pack_start(ht, False, False, 0)
            hero.pack_start(hs, False, False, 0)
            hero.pack_start(brow, False, False, 0)
            self.content_box.pack_start(hero, False, False, 0)
            self.content_box.show_all()
            self.status_lbl.set_text(
                f"GEM v{CAUSTIC_VERSION} · {len(available_items)} available in store · {len(offloaded_items)} offloaded."
            )
            return

        if self._active_section == "explore" and not q:
            total_apps = len(all_items)
            hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hero.get_style_context().add_class("gem-store-hero")
            ht = Gtk.Label(label=f"GEM App Center · {total_apps} Apps, Curated Collections & Cosmos", xalign=0)
            ht.get_style_context().add_class("gem-store-hero-title")
            hs = Gtk.Label(
                label=(
                    "Optional apps stay strictly inside App Center until you click Install (never filling up your Canvas). "
                    f"Explore curated collections, fuzzy search across all {total_apps} apps, or offload anytime with user data preserved."
                ),
                xalign=0,
            )
            hs.set_line_wrap(True)
            hs.set_max_width_chars(42)
            hs.get_style_context().add_class("gem-os-settings-sub")
            hero.pack_start(ht, False, False, 0)
            hero.pack_start(hs, False, False, 0)
            self.content_box.pack_start(hero, False, False, 0)

            # Curated Collections selector strip
            col_flow = Gtk.FlowBox()
            col_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            col_flow.set_column_spacing(6)
            col_flow.set_row_spacing(6)
            col_flow.set_max_children_per_line(6)
            for cid, ctitle in [("", "All Featured")] + [(c["id"], c["title"]) for c in CURATED_COLLECTIONS]:
                cb = Gtk.Button(label=ctitle)
                cb.set_can_focus(False)
                cb.get_style_context().add_class("gem-store-nav")
                if self._active_collection == cid:
                    cb.get_style_context().add_class("gem-store-nav-active")
                cb.connect("clicked", lambda _b, k=cid: (setattr(self, "_active_collection", k), self.refresh()))
                col_flow.add(cb)
            self.content_box.pack_start(col_flow, False, False, 2)

            # Recently Launched quick-reopen strip (when user has launch history)
            recents = self._registry.get_recent_apps(limit=6)
            by_id_rec = {it.id: it for it in all_items}
            recent_hits = [by_id_rec[rid] for rid in recents if rid in by_id_rec]
            if recent_hits:
                rec_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                rlbl = Gtk.Label(label="Recent:", xalign=0)
                rlbl.get_style_context().add_class("gem-os-settings-kicker")
                rec_row.pack_start(rlbl, False, False, 0)
                for rit in recent_hits[:5]:
                    rb = Gtk.Button(label=rit.label)
                    rb.set_can_focus(False)
                    rb.get_style_context().add_class("gem-store-offload-btn")
                    rb.connect("clicked", lambda _b, aid=rit.id, lbl=rit.label, st=rit.state: self._do_open(aid, lbl, state=st))
                    rec_row.pack_start(rb, False, False, 0)
                self.content_box.pack_start(rec_row, False, False, 2)

        if self._active_section == "catalog" and not q:
            hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hero.get_style_context().add_class("gem-store-hero")
            ht = Gtk.Label(label="Store Catalog · Optional Apps", xalign=0)
            ht.set_line_wrap(True)
            ht.get_style_context().add_class("gem-store-hero-title")
            hs = Gtk.Label(
                label=(
                    "Add SHA-384 verified .gemss.zip bundles or apps via + Publish "
                    "or `gem-dashboard store publish`. Zero Canvas clutter."
                ),
                xalign=0,
            )
            hs.set_line_wrap(True)
            hs.set_max_width_chars(42)
            hs.get_style_context().add_class("gem-os-settings-sub")
            hero.pack_start(ht, False, False, 0)
            hero.pack_start(hs, False, False, 0)
            self.content_box.pack_start(hero, False, False, 0)

            # Inline category filter pills inside Store Catalog
            cat_counts: dict[str, int] = {}
            for av in available_items:
                cat_counts[av.category] = cat_counts.get(av.category, 0) + 1
            pill_flow = Gtk.FlowBox()
            pill_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            pill_flow.set_column_spacing(6)
            pill_flow.set_row_spacing(6)
            pill_flow.set_max_children_per_line(8)
            for cname, cnt in [("All", len(available_items))] + [
                (c, cat_counts.get(c, 0)) for c in STORE_CATEGORIES if cat_counts.get(c, 0) > 0
            ]:
                pb = Gtk.Button(label=f"{cname} ({cnt})")
                pb.set_can_focus(False)
                pb.get_style_context().add_class("gem-store-nav")
                if self._catalog_cat_filter == cname:
                    pb.get_style_context().add_class("gem-store-nav-active")
                pb.connect("clicked", lambda _b, c=cname: (setattr(self, "_catalog_cat_filter", c), self.refresh()))
                pill_flow.add(pb)
            self.content_box.pack_start(pill_flow, False, False, 2)

        # Filter cards for current section or smart fuzzy search query
        if q:
            scored_items = [
                (
                    fuzzy_search_score(
                        q,
                        app_id=it.id,
                        title=it.label,
                        description=it.description,
                        category=it.category,
                        keywords=it.keywords,
                    ),
                    it,
                )
                for it in all_items
            ]
            scored_items = [(sc, it) for sc, it in scored_items if sc > 0.0]
            scored_items.sort(key=lambda pair: (-pair[0], pair[1].label.lower()))
            items = [it for _sc, it in scored_items]
        elif self._active_section == "explore":
            by_id = {it.id: it for it in all_items}
            if self._active_collection:
                col_ids = next((c["app_ids"] for c in CURATED_COLLECTIONS if c["id"] == self._active_collection), ())
                items = [by_id[aid] for aid in col_ids if aid in by_id]
            else:
                featured = [by_id[aid] for aid in ("open_reality", *FEATURED_APP_IDS) if aid in by_id]
                seen_f: set[str] = set()
                dedup_f = []
                for it in featured:
                    if it.id not in seen_f:
                        seen_f.add(it.id)
                        dedup_f.append(it)
                featured_avail = [it for it in dedup_f if it.state == "available"][:9]
                seen_avail = {it.id for it in featured_avail}
                other_avail = [it for it in available_items if it.id not in seen_avail]
                items = featured_avail + other_avail[: max(0, 9 - len(featured_avail))] + [it for it in dedup_f if it.state != "available"]
        elif self._active_section == "catalog":
            filtered_avail = (
                available_items
                if self._catalog_cat_filter == "All"
                else [it for it in available_items if it.category == self._catalog_cat_filter]
            )
            items = sorted(filtered_avail, key=lambda it: it.label.lower())
        elif self._active_section == "manage":
            items = sorted(installed_items, key=lambda it: it.label.lower())
        elif self._active_section == "offloaded":
            items = sorted(offloaded_items, key=lambda it: it.label.lower())
        else:
            items = [it for it in all_items if it.category == self._active_section]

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
            if self._active_section == "offloaded":
                empty_txt = (
                    "No apps are currently offloaded. Click Offload on any app to hide it from Canvas/Show Apps "
                    "and reclaim memory while keeping your local data intact."
                )
            elif self._active_section == "catalog":
                empty_txt = "All optional Store Catalog apps are already installed. Click + Publish App to add another."
            else:
                empty_txt = "No matching apps found."
            elbl = Gtk.Label(label=empty_txt, xalign=0)
            elbl.set_line_wrap(True)
            elbl.get_style_context().add_class("gem-os-settings-sub")
            self.content_box.pack_start(elbl, False, False, 6)
        else:
            for item in items:
                is_off = item.state == "offloaded"
                is_avail = item.state == "available"
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
                card.set_size_request(196, -1)
                card.get_style_context().add_class("gem-store-card")
                if is_off:
                    card.get_style_context().add_class("gem-store-card-offloaded")
                elif is_avail:
                    card.get_style_context().add_class("gem-store-card-available")

                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                surf = render_packed_app_icon(
                    item.id, item.accent, size=40, scale=scale, pack_id=pack_id, app_looks=app_looks
                )
                top.pack_start(Gtk.Image.new_from_surface(surf), False, False, 0)

                tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                tl = Gtk.Label(label=item.label, xalign=0)
                tl.set_ellipsize(Pango.EllipsizeMode.END)
                tl.get_style_context().add_class("gem-os-app-label")
                if item.is_store_pkg:
                    ek = str(getattr(item.entry, "entry_kind", "web") or "web").lower()
                    lcmd = tuple(getattr(item.entry, "launch_command", ()) or ())
                    orig = str(getattr(item.entry, "origin", "") or "")
                    if item.id in NATIVE_STORE_PANEL_IDS:
                        rt_tag = "Native GTK3"
                    elif orig == "private_local":
                        rt_tag = "Local Workbench"
                    elif "caustic.gem_repo_helix" in lcmd:
                        rt_tag = "Repo Workbench"
                    elif ek == "command":
                        rt_tag = "Terminal CLI"
                    elif ek == "bundle":
                        rt_tag = "Bundle"
                    else:
                        rt_tag = "Isolated Web"
                    meta = f"{item.category} · {rt_tag} · {item.version}"
                else:
                    meta = item.category
                cat_lbl = Gtk.Label(label=meta, xalign=0)
                cat_lbl.get_style_context().add_class("gem-os-settings-sub")
                tcol.pack_start(tl, False, False, 0)
                tcol.pack_start(cat_lbl, False, False, 0)
                top.pack_start(tcol, True, True, 0)

                badge_txt = "Offloaded" if is_off else ("Available" if is_avail else "Installed")
                badge = Gtk.Label(label=badge_txt)
                badge.set_valign(Gtk.Align.START)
                badge.get_style_context().add_class("gem-store-badge")
                if is_off:
                    badge.get_style_context().add_class("gem-store-badge-offloaded")
                elif is_avail:
                    badge.get_style_context().add_class("gem-store-badge-available")
                top.pack_end(badge, False, False, 0)
                card.pack_start(top, False, False, 0)

                desc = Gtk.Label(label=item.description, xalign=0)
                desc.set_line_wrap(True)
                desc.set_lines(2)
                desc.set_ellipsize(Pango.EllipsizeMode.END)
                desc.set_max_width_chars(28)
                desc.get_style_context().add_class("gem-os-settings-sub")
                card.pack_start(desc, True, True, 0)

                actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                if is_avail:
                    ibtn = Gtk.Button(label="Install")
                    ibtn.set_can_focus(False)
                    ibtn.set_tooltip_text("Verify SHA-384 and install (does not auto-add to your Canvas)")
                    ibtn.get_style_context().add_class("gem-store-install-btn")
                    ibtn.connect("clicked", lambda _b, aid=item.id, lbl=item.label: self._do_install(aid, lbl))
                    actions.pack_start(ibtn, False, False, 0)
                elif is_off:
                    r_lbl = "Reinstall" if item.is_store_pkg else "Restore"
                    rbtn = Gtk.Button(label=r_lbl)
                    rbtn.set_can_focus(False)
                    rbtn.set_tooltip_text("Re-download/restore this app with your saved local data intact")
                    rbtn.get_style_context().add_class("gem-store-open-btn")
                    rbtn.connect("clicked", lambda _b, aid=item.id, lbl=item.label: self._do_restore(aid, lbl))
                    actions.pack_start(rbtn, False, False, 0)
                    if item.is_store_pkg and self._registry.get_app_data_dir(item.id).exists():
                        pbtn = Gtk.Button(label="Delete Data")
                        pbtn.set_can_focus(False)
                        pbtn.set_tooltip_text("Permanently remove saved local user data for this offloaded app")
                        pbtn.get_style_context().add_class("gem-store-offload-btn")
                        pbtn.connect("clicked", lambda _b, aid=item.id, lbl=item.label: self._do_purge_data(aid, lbl))
                        actions.pack_end(pbtn, False, False, 0)
                else:
                    obtn = Gtk.Button(label="Open")
                    obtn.set_can_focus(False)
                    obtn.get_style_context().add_class("gem-store-open-btn")
                    obtn.connect(
                        "clicked",
                        lambda _b, aid=item.id, lbl=item.label, st=item.state: self._do_open(aid, lbl, state=st),
                    )
                    actions.pack_start(obtn, False, False, 0)
                    if self._on_toggle_canvas_app is not None and item.id != "canvas":
                        on_c = item.id in canvas_icons
                        cbtn = Gtk.Button(label="On Canvas" if on_c else "+ Canvas")
                        cbtn.set_can_focus(False)
                        cbtn.set_tooltip_text("Opt-in toggle: pin or remove this app tile on your Canvas")
                        cbtn.get_style_context().add_class("gem-store-offload-btn")
                        cbtn.connect(
                            "clicked",
                            lambda _b, aid=item.id: (self._on_toggle_canvas_app(aid), self.refresh()),
                        )
                        actions.pack_start(cbtn, False, False, 0)
                    if item.id not in CORE_PROTECTED_APP_IDS:
                        off_btn = Gtk.Button(label="Offload")
                        off_btn.set_can_focus(False)
                        off_btn.set_tooltip_text(
                            "Hide from Canvas/Show Apps and reclaim memory/code payload while keeping local data"
                        )
                        off_btn.get_style_context().add_class("gem-store-offload-btn")
                        off_btn.connect("clicked", lambda _b, aid=item.id, lbl=item.label: self._do_offload(aid, lbl))
                        actions.pack_end(off_btn, False, False, 0)
                card.pack_start(actions, False, False, 0)
                flow.add(card)
            self.content_box.pack_start(flow, True, True, 0)

        self.content_box.show_all()
        self.status_lbl.set_text(
            f"{len(items)} shown · {len(installed_items)} installed · {len(available_items)} in Store Catalog · {len(offloaded_items)} offloaded (data preserved)"
        )
