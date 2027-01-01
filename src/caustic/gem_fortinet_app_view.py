"""Native Embedded GEM Fortinet Compartment (21-Family Google Drive Vault, Ablation & FortiOS Policy Auditor).

Strict theme-neutral GTK3 CSS (reuses `IBM_APP_CSS`, zero `background-color`,
zero forbidden dark hexes, zero U+2014 em dashes) and AT-SPI names (`gem-fortinet:*`).
"""
from __future__ import annotations

import html as _html
import threading
from typing import Any, Callable

from .gem_fortinet import (
    FORTINET_PRODUCT_FAMILIES,
    FortinetHubEngine,
    SAMPLE_FORTIOS_POLICY,
    audit_fortios_policy_config,
)
from .gem_gdrive_vault import build_gdrive_vault_gtk_pane
from .gem_ibm_app_view import IBM_APP_CSS, _clear_box, _ensure_ibm_css, _set_a11y
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine

GEM_FORTINET_APP_CONTRACT: str = "gem-fortinet-app-compartment/v1.0"
FORTINET_APP_CSS: str = IBM_APP_CSS


class GemFortinetAppView:
    """Native 4-tab GTK3 Fortinet Unified Hub inside GEM's Spatial Shell."""

    def __init__(
        self,
        *,
        engine: FortinetHubEngine | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, Pango

        self._Gtk = Gtk
        self._Pango = Pango
        _ensure_ibm_css()

        self.engine = engine if engine is not None else FortinetHubEngine()
        self._on_open_app = on_open_app
        self._on_status = on_status
        self._lume = LumeAccessibilityEngine()
        self._destroyed = False
        self._tab_buttons: dict[str, Any] = {}

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        _set_a11y(self.root, "gem-fortinet:root", "GEM Fortinet unified hub compartment")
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
            title="Google Drive Fortinet Vault (21 Forti* Families + Ablation Research)",
            search_placeholder="Search indexed Google Drive Fortinet items (fortigate, fortiweb, fortios, fortimail, fortiap, vmdk, out)...",
            on_status=self._set_status,
            on_synced=self._populate_overview,
            on_speak=self._speak_text,
        )
        self.stack.add_named(self._gdrive_pane["widget"], "gdrive")
        self._build_ablation_tab()
        self._build_policy_tab()

        fbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fbar.get_style_context().add_class("gem-ibm-subbar")
        self._status_lbl = Gtk.Label(label="Fortinet Hub ready.")
        self._status_lbl.set_xalign(0.0)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        fbar.pack_start(self._status_lbl, True, True, 4)
        cl = Gtk.Label(label="0-Exec Static RE | 21 Forti* Families | Advisory Only")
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
        brand.set_markup("<b>Fortinet</b>  <span alpha='68%'>Nuclide Firewall &amp; RE Hub</span>")
        bar.pack_start(brand, False, False, 6)
        for tid, lbl in (
            ("overview", "Overview & Search"),
            ("gdrive", "Google Drive Fortinet"),
            ("ablation", "Ablation FortiOS Stack"),
            ("policy", "FortiOS Policy Auditor"),
        ):
            btn = Gtk.Button(label=lbl)
            btn.get_style_context().add_class("gem-ibm-pill")
            _set_a11y(btn, f"gem-fortinet:tab-{tid}", f"Open Fortinet {lbl}")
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
        t.set_markup("<span size='x-large' weight='bold'>Fortinet Unified Security, Firmware &amp; Policy Hub</span>")
        s = Gtk.Label(
            label="Consolidates all 21 Fortinet product families from your authenticated Google Drive Fortinet vault, local Ablation FortiOS/FortiGate/FortiMail static analyzers, FortiClient VPN & BYOI KVM lab, and a 0-token FortiOS firewall policy shadowing auditor."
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

        lrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for aid, lbl in (("forticlient_vpn", "Open FortiClient VPN"), ("netsec_lab", "Open NetSec / BYOI Lab")):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gem-ibm-pill")
            b.connect("clicked", lambda _b, a=aid: self._on_open_app(a) if self._on_open_app else self._set_status(f"App route: {a}"))
            lrow.pack_start(b, False, False, 0)
        outer.pack_start(lrow, False, False, 0)

        # Product family chip bar
        fams = Gtk.Label(label="21 Product Families: " + ", ".join(FORTINET_PRODUCT_FAMILIES))
        fams.set_xalign(0.0)
        fams.set_line_wrap(True)
        fams.get_style_context().add_class("gem-ibm-mono")
        outer.pack_start(fams, False, False, 0)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search all Fortinet holdings (FortiGate, FortiOS, FortiWeb, FortiMail, VMDK, CMDB, cert)...")
        self._search_entry.connect("search-changed", lambda _e: self._run_search())
        outer.pack_start(self._search_entry, False, False, 0)

        self._results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.pack_start(self._results_box, False, False, 0)
        self.stack.add_named(scr, "overview")

    def _build_ablation_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._ablation_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._ablation_box.set_border_width(14)
        scr.add(self._ablation_box)
        self.stack.add_named(scr, "ablation")

    def _build_policy_tab(self) -> None:
        Gtk = self._Gtk
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_border_width(12)
        h = Gtk.Label()
        h.set_xalign(0.0)
        h.set_markup("<b>FortiOS `config firewall policy` Input (0-Token Deterministic Audit)</b>")
        left.pack_start(h, False, False, 0)
        b_run = Gtk.Button(label="Audit FortiOS Policy")
        b_run.get_style_context().add_class("gem-ibm-pill")
        b_run.get_style_context().add_class("gem-ibm-pill-active")
        b_run.connect("clicked", lambda _b: self._run_policy_audit())
        left.pack_start(b_run, False, False, 0)

        scr1 = Gtk.ScrolledWindow()
        tv1 = Gtk.TextView()
        tv1.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv1.get_style_context().add_class("gem-ibm-mono")
        self._policy_in_buf = tv1.get_buffer()
        self._policy_in_buf.set_text(SAMPLE_FORTIOS_POLICY)
        scr1.add(tv1)
        left.pack_start(scr1, True, True, 0)
        paned.pack1(left, True, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.set_border_width(12)
        rh = Gtk.Label()
        rh.set_xalign(0.0)
        rh.set_markup("<b>Audit Findings &amp; SHA-384 Receipt</b>")
        right.pack_start(rh, False, False, 0)
        scr2 = Gtk.ScrolledWindow()
        tv2 = Gtk.TextView()
        tv2.set_editable(False)
        tv2.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv2.get_style_context().add_class("gem-ibm-mono")
        self._policy_out_buf = tv2.get_buffer()
        scr2.add(tv2)
        right.pack_start(scr2, True, True, 0)
        paned.pack2(right, True, False)
        paned.set_position(580)
        self.stack.add_named(paned, "policy")
        self._run_policy_audit()

    def _run_policy_audit(self) -> None:
        s, e = self._policy_in_buf.get_bounds()
        res = audit_fortios_policy_config(self._policy_in_buf.get_text(s, e, False))
        lines = [
            f"Rules parsed: {res['rules_parsed']} | Findings: {res['finding_count']} | SHA-384: {res['sha384'][:24]}...",
            "",
        ]
        for f in res["findings"]:
            lines.append(f"[{f['severity']}] {f['code']} (rule {f['rule_id']}): {f['message']}")
        if not res["findings"]:
            lines.append("No shadowing or overly broad policy issues detected.")
        self._policy_out_buf.set_text("\n".join(lines))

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
            ("Fortinet Families", f"{c['product_families']} product lines", "FortiGate -> FortiWeb / FortiSOAR / FortiAP"),
            ("Google Drive Fortinet", f"{c['gdrive_indexed_items']} items / {c['gdrive_indexed_human']}" if c["gdrive_indexed_items"] else "Ready to Sync", f"{c['gdrive_roots']} Drive collections"),
            ("Ablation FortiOS Stack", f"{c['ablation_on_disk']}/{c['ablation_modules']} verified on disk", "Firmware, VMDK, X.509, CMDB & BSS taint"),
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
        self._ablation_box.show_all()


__all__ = ["FORTINET_APP_CSS", "GEM_FORTINET_APP_CONTRACT", "GemFortinetAppView"]
