"""Native Embedded GEM Cisco Compartment (Live IOS-XE/ASA Server, Ablation, PSIRT & Google Drive Vault).

Strict theme-neutral GTK3 CSS (reuses `IBM_APP_CSS`, zero `background-color`,
zero forbidden dark hexes, zero U+2014 em dashes) and AT-SPI names (`gem-cisco:*`).
"""
from __future__ import annotations

import html as _html
import threading
from typing import Any, Callable

from .gem_cisco import CISCO_CLI_COMMANDS, CiscoHubEngine
from .gem_gdrive_vault import build_gdrive_vault_gtk_pane
from .gem_ibm_app_view import IBM_APP_CSS, _clear_box, _ensure_ibm_css, _set_a11y
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine

GEM_CISCO_APP_CONTRACT: str = "gem-cisco-app-compartment/v1.0"
CISCO_APP_CSS: str = IBM_APP_CSS


class GemCiscoAppView:
    """Native 4-tab GTK3 Cisco Unified Hub inside GEM's Spatial Shell."""

    def __init__(
        self,
        *,
        engine: CiscoHubEngine | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk, Pango

        self._Gtk = Gtk
        self._GLib = GLib
        self._Pango = Pango
        _ensure_ibm_css()

        self.engine = engine if engine is not None else CiscoHubEngine()
        self._on_open_app = on_open_app
        self._on_status = on_status
        self._lume = LumeAccessibilityEngine()
        self._destroyed = False
        self._tab_buttons: dict[str, Any] = {}

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        _set_a11y(self.root, "gem-cisco:root", "GEM Cisco unified hub compartment")
        self.root.connect("destroy", lambda *_a: setattr(self, "_destroyed", True))

        self._build_toolbar()

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.root.pack_start(self.stack, True, True, 0)

        self._build_overview_tab()
        self._gdrive_pane = build_gdrive_vault_gtk_pane(
            bridge=self.engine.gdrive,
            title="Google Drive Cisco Vault (LINA, FMC, HyperFlex, IOS-XE, PSIRT & VINCE)",
            search_placeholder="Search indexed Google Drive Cisco items (lina, fmc, hyperflex, ucs, ios, vince, psirt, apic)...",
            on_status=self._set_status,
            on_synced=self._populate_overview,
            on_speak=self._speak_text,
        )
        self.stack.add_named(self._gdrive_pane["widget"], "gdrive")
        self._build_server_tab()
        self._build_ablation_tab()

        # Footer
        fbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fbar.get_style_context().add_class("gem-ibm-subbar")
        self._status_lbl = Gtk.Label(label="Cisco Hub ready.")
        self._status_lbl.set_xalign(0.0)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        fbar.pack_start(self._status_lbl, True, True, 4)
        cl = Gtk.Label(label="Loopback 127.0.0.1 | BYOI Zero Redistribution | Advisory Only")
        cl.get_style_context().add_class("gem-ibm-mono")
        fbar.pack_end(cl, False, False, 4)
        self.root.pack_end(fbar, False, False, 0)

        self._populate_overview()
        self.root.show_all()
        self.switch_tab("overview")

    @property
    def widget(self) -> Any:
        return self.root

    def refresh(self) -> None:
        self._populate_overview()
        self._gdrive_pane["refresh"]()

    def _set_status(self, msg: str) -> None:
        clean = str(msg or "").replace("\u2014", " - ")
        if not self._destroyed:
            self._status_lbl.set_text(clean)
        if self._on_status is not None:
            try:
                self._on_status(clean)
            except Exception:
                pass

    def _speak_text(self, text: str) -> None:
        clean = str(text or "").strip()
        if clean:
            self._set_status("Speaking via GEM Lume voice...")
            threading.Thread(
                target=lambda: self._lume.speak_async(clean, voice_id=DEFAULT_LUME_VOICE_ID),
                daemon=True,
            ).start()

    def _build_toolbar(self) -> None:
        Gtk = self._Gtk
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-ibm-toolbar")
        brand = Gtk.Label()
        brand.set_markup("<b>Cisco</b>  <span alpha='68%'>Nuclide Network &amp; RE Hub</span>")
        bar.pack_start(brand, False, False, 6)
        for tid, lbl in (
            ("overview", "Overview & Search"),
            ("gdrive", "Google Drive Cisco"),
            ("server", "Live IOS-XE / IPsec Lab"),
            ("ablation", "Ablation & PSIRT"),
        ):
            btn = Gtk.Button(label=lbl)
            btn.get_style_context().add_class("gem-ibm-pill")
            _set_a11y(btn, f"gem-cisco:tab-{tid}", f"Open Cisco {lbl}")
            btn.connect("clicked", lambda _b, t=tid: self.switch_tab(t))
            bar.pack_start(btn, False, False, 0)
            self._tab_buttons[tid] = btn
        bar.pack_start(Gtk.Box(), True, True, 0)

        b_brief = Gtk.Button(label="Briefing (Lume)")
        b_brief.get_style_context().add_class("gem-ibm-pill")
        b_brief.get_style_context().add_class("gem-ibm-pill-pink")
        b_brief.connect("clicked", lambda _b: self._speak_text(self.engine.build_briefing_text()))
        bar.pack_end(b_brief, False, False, 0)

        b_stop = Gtk.Button(label="Stop Voice")
        b_stop.get_style_context().add_class("gem-ibm-pill")
        b_stop.connect("clicked", lambda _b: self._lume.stop())
        bar.pack_end(b_stop, False, False, 0)
        self.root.pack_start(bar, False, False, 0)

    def switch_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_buttons:
            tab_id = "overview"
        self.stack.set_visible_child_name(tab_id)
        for tid, btn in self._tab_buttons.items():
            ctx = btn.get_style_context()
            ctx.add_class("gem-ibm-pill-active") if tid == tab_id else ctx.remove_class("gem-ibm-pill-active")

    def _build_overview_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(14)
        scr.add(outer)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hero.get_style_context().add_class("gem-ibm-hero")
        t = Gtk.Label()
        t.set_xalign(0.0)
        t.set_markup("<span size='x-large' weight='bold'>Cisco Unified Networking, Server &amp; Security Hub</span>")
        s = Gtk.Label(
            label="Unifies GEM's live loopback Cisco RESTCONF/IOS-XE server & IPsec/ACL engine, AnyConnect VPN, Packet Tracer, CML/BYOI KVM presets, Ablation multi-ISA static analyzers, PSIRT/VINCE disclosures, and your Google Drive Cisco Vault."
        )
        s.set_xalign(0.0)
        s.set_line_wrap(True)
        hero.pack_start(t, False, False, 0)
        hero.pack_start(s, False, False, 0)
        outer.pack_start(hero, False, False, 0)

        self._kpi_grid = Gtk.Grid()
        self._kpi_grid.set_column_spacing(10)
        self._kpi_grid.set_row_spacing(10)
        self._kpi_grid.set_column_homogeneous(True)
        outer.pack_start(self._kpi_grid, False, False, 0)

        # Quick launchers into sibling GEM Cisco apps
        lrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for aid, lbl in (
            ("cisco_vpn", "Open Cisco VPN"),
            ("cisco_packet_tracer", "Open Packet Tracer"),
            ("cisco_cml", "Open Cisco CML"),
            ("cisco_webex", "Open Webex"),
            ("netsec_lab", "Open NetSec Lab"),
        ):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gem-ibm-pill")
            b.connect("clicked", lambda _b, a=aid: self._on_open_app(a) if self._on_open_app else self._set_status(f"App route: {a}"))
            lrow.pack_start(b, False, False, 0)
        outer.pack_start(lrow, False, False, 0)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search all Cisco holdings (LINA, FMC, HyperFlex, IOS-XE, U-Boot, BGP, IPsec, VINCE)...")
        self._search_entry.connect("search-changed", lambda _e: self._run_search())
        outer.pack_start(self._search_entry, False, False, 0)

        self._results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.pack_start(self._results_box, False, False, 0)
        self.stack.add_named(scr, "overview")

    def _build_server_tab(self) -> None:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)

        hdr = Gtk.Label()
        hdr.set_xalign(0.0)
        hdr.set_markup("<span size='large' weight='bold'>Live Loopback Cisco IOS-XE / ASA Console &amp; Multi-Core IPsec/ACL Engine</span>")
        box.pack_start(hdr, False, False, 0)

        crow = Gtk.FlowBox()
        crow.set_selection_mode(Gtk.SelectionMode.NONE)
        crow.set_column_spacing(6)
        crow.set_row_spacing(6)
        crow.set_max_children_per_line(5)
        for cmd in CISCO_CLI_COMMANDS:
            b = Gtk.Button(label=cmd)
            b.get_style_context().add_class("gem-ibm-pill")
            b.connect("clicked", lambda _b, c=cmd: self._run_cli(c))
            crow.add(b)
        b_bench = Gtk.Button(label="Run Live IPsec + ACL Burst (0.6s)")
        b_bench.get_style_context().add_class("gem-ibm-pill")
        b_bench.get_style_context().add_class("gem-ibm-pill-active")
        b_bench.connect("clicked", lambda _b: self._run_bench_async())
        crow.add(b_bench)
        box.pack_start(crow, False, False, 0)

        scr = Gtk.ScrolledWindow()
        scr.set_vexpand(True)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.get_style_context().add_class("gem-ibm-mono")
        self._cli_buf = tv.get_buffer()
        self._cli_buf.set_text(self.engine.run_cli_command("show version")["output"])
        scr.add(tv)
        box.pack_start(scr, True, True, 0)
        self.stack.add_named(box, "server")

    def _build_ablation_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._ablation_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._ablation_box.set_border_width(14)
        scr.add(self._ablation_box)
        self.stack.add_named(scr, "ablation")

    def _run_cli(self, cmd: str) -> None:
        res = self.engine.run_cli_command(cmd)
        self._cli_buf.set_text(f"GEM-Cisco# {cmd}\n\n{res['output']}")
        self._set_status(f"Executed Cisco CLI: {cmd}")

    def _run_bench_async(self) -> None:
        self._cli_buf.set_text("Running multi-core SHA-384 IPsec + 5-tuple CIDR ACL benchmark (0.6s)...")

        def _w() -> None:
            res = self.engine.run_ipsec_acl_benchmark(duration_sec=0.6, threads=2)

            def _a() -> bool:
                if not self._destroyed:
                    snap = res["snapshot"]
                    self._cli_buf.set_text(
                        f"=== Live Cisco Multi-Core IPsec + ACL Benchmark (0.6s, 2 threads) ===\n"
                        f"Throughput:    {snap.get('mb_per_sec', 0):.2f} MB/s ({snap.get('gbps', 0):.3f} Gbps)\n"
                        f"ACL Rate:      {snap.get('kpps', 0):.1f} kPPS\n"
                        f"Packets:       {snap.get('packets_processed', 0)}\n"
                        f"SHA-384 Proof: {res['sha384']}"
                    )
                    self._set_status("Cisco IPsec/ACL benchmark complete.")
                return False

            self._GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _run_search(self) -> None:
        Gtk = self._Gtk
        res = self.engine.search(self._search_entry.get_text().strip(), limit=50)
        _clear_box(self._results_box)
        for row in res["results"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_line_wrap(True)
            tl.set_markup(f"<b>{_html.escape(row['title'])}</b>  <span size='small' alpha='72%'>[{_html.escape(row['badge'])}]</span>")
            dl = Gtk.Label(label=f"{row['subtitle']} -- {row['detail']}")
            dl.set_xalign(0.0)
            dl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            self._results_box.pack_start(card, False, False, 0)
        self._results_box.show_all()

    def _populate_overview(self) -> None:
        Gtk = self._Gtk
        inv = self.engine.build_inventory()
        c = inv["counts"]
        for ch in list(self._kpi_grid.get_children()):
            self._kpi_grid.remove(ch)
        kpis = [
            ("GEM Cisco Stack", f"{c['gem_subsystems']} native apps", f"{c['kvm_presets']} KVM presets + RESTCONF/CLI"),
            ("Google Drive Cisco", f"{c['gdrive_indexed_items']} items / {c['gdrive_indexed_human']}" if c["gdrive_indexed_items"] else "Ready to Sync", f"{c['gdrive_roots']} Drive collections"),
            ("Ablation & Advisories", f"{c['ablation_on_disk']}/{c['ablation_modules']} mods | {c['advisory_tracks']} tracks", "Zero-exec static analysis + coordinated PSIRT/VINCE"),
        ]
        for i, (l1, l2, l3) in enumerate(kpis):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("gem-ibm-kpi")
            for txt, mk in ((l1, "<span size='small' alpha='72%'>{}</span>"), (l2, "<span size='large' weight='bold'>{}</span>"), (l3, "<span size='x-small' alpha='68%'>{}</span>")):
                lbl = Gtk.Label()
                lbl.set_xalign(0.0)
                lbl.set_line_wrap(True)
                lbl.set_markup(mk.format(_html.escape(txt)))
                card.pack_start(lbl, False, False, 0)
            self._kpi_grid.attach(card, i, 0, 1, 1)
        self._kpi_grid.show_all()
        self._run_search()

        _clear_box(self._ablation_box)
        for m in inv["ablation_modules"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_markup(f"<b>{_html.escape(m['id'])}</b> - {_html.escape(m['platform'])} [{'ON DISK' if m['present'] else 'REF'}]")
            dl = Gtk.Label(label=f"{m['summary']} ({m['rel_path']})")
            dl.set_xalign(0.0)
            dl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            self._ablation_box.pack_start(card, False, False, 0)
        for adv in inv["advisories"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_markup(f"<b>{_html.escape(adv['id'])}: {_html.escape(adv['product'])}</b> [{_html.escape(adv['status'])}]")
            dl = Gtk.Label(label=adv["scope"])
            dl.set_xalign(0.0)
            dl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            self._ablation_box.pack_start(card, False, False, 0)
        self._ablation_box.show_all()


__all__ = ["CISCO_APP_CSS", "GEM_CISCO_APP_CONTRACT", "GemCiscoAppView"]
