"""Native Embedded GEM-N DARPA Internet + Camera, Optical Vision & Firmware Vault Compartment.

Strict theme-neutral GTK3 CSS (reuses `IBM_APP_CSS`, zero `background-color`,
zero forbidden dark hexes, zero U+2014 em dashes) and AT-SPI names (`gem-darpa:*`).
"""
from __future__ import annotations

import html as _html
import threading
from typing import Any, Callable

from .gem_darpa_internet import (
    ABLATION_CAMERA_VMS_ECOSYSTEM,
    DARPA_RFC_ATLAS,
    DarpaInternetEngine,
)
from .gem_gdrive_vault import build_gdrive_vault_gtk_pane
from .gem_ibm_app_view import IBM_APP_CSS, _clear_box, _ensure_ibm_css, _set_a11y
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine

GEM_DARPA_INTERNET_APP_CONTRACT: str = "gem-darpa-internet-app-compartment/v1.0"
DARPA_INTERNET_APP_CSS: str = IBM_APP_CSS


class GemDarpaInternetAppView:
    """Native 4-tab GTK3 DARPA Internet (GEM-N) & Camera/Optical Firmware Vault."""

    def __init__(
        self,
        *,
        engine: DarpaInternetEngine | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk, Pango

        self._Gtk = Gtk
        self._GLib = GLib
        self._Pango = Pango
        _ensure_ibm_css()

        self.engine = engine if engine is not None else DarpaInternetEngine()
        self._on_open_url = on_open_url
        self._on_status = on_status
        self._lume = LumeAccessibilityEngine()
        self._destroyed = False
        self._tab_buttons: dict[str, Any] = {}

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        _set_a11y(self.root, "gem-darpa:root", "GEM-N DARPA Internet and optical firmware compartment")
        self.root.connect("destroy", lambda *_a: setattr(self, "_destroyed", True))

        self._build_toolbar()

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.root.pack_start(self.stack, True, True, 0)

        self._build_atlas_tab()
        self._build_sim_tab()
        self._camera_pane = build_gdrive_vault_gtk_pane(
            bridge=self.engine.camera_gdrive,
            title="Google Drive Camera, Optical Vision & Embedded Firmware Vault (AXIS, Video/VMS, Enigma2, Embedded FW)",
            search_placeholder="Search indexed Camera/Vision/Firmware items (axis, eap, sbom, mib, bodyworn, enigma2, huawei, darpa)...",
            on_status=self._set_status,
            on_synced=self._populate_overview,
            on_speak=self._speak_text,
        )
        self.stack.add_named(self._camera_pane["widget"], "camera_fw")
        self._build_bridge_tab()

        fbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fbar.get_style_context().add_class("gem-ibm-subbar")
        self._status_lbl = Gtk.Label(label="GEM-N DARPA Internet core ready.")
        self._status_lbl.set_xalign(0.0)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        fbar.pack_start(self._status_lbl, True, True, 4)
        cl = Gtk.Label(label="Halbwachs Loop-Free | Defensive Static FW Only | Zero Unauthorized Biometrics")
        cl.get_style_context().add_class("gem-ibm-mono")
        fbar.pack_end(cl, False, False, 4)
        self.root.pack_end(fbar, False, False, 0)

        self._populate_overview()
        self.root.show_all()
        self.switch_tab("atlas")

    @property
    def widget(self) -> Any:
        return self.root

    def refresh(self) -> None:
        self._populate_overview()
        self._camera_pane["refresh"]()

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
        brand.set_markup("<b>DARPA Internet</b>  <span alpha='68%'>GEM-N Core &amp; Optical FW Vault</span>")
        bar.pack_start(brand, False, False, 6)
        for tid, lbl in (
            ("atlas", "ARPANET & RFC Atlas"),
            ("sim", "Packet / TCP / BGP Lab"),
            ("camera_fw", "Camera & Vision FW Drive"),
            ("bridge", "GEM-N Loopback & VMS"),
        ):
            btn = Gtk.Button(label=lbl)
            btn.get_style_context().add_class("gem-ibm-pill")
            _set_a11y(btn, f"gem-darpa:tab-{tid}", f"Open DARPA Internet {lbl}")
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
            tab_id = "atlas"
        self.stack.set_visible_child_name(tab_id)
        for tid, btn in self._tab_buttons.items():
            ctx = btn.get_style_context()
            ctx.add_class("gem-ibm-pill-active") if tid == tab_id else ctx.remove_class("gem-ibm-pill-active")

    def _build_atlas_tab(self) -> None:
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
        t.set_markup("<span size='x-large' weight='bold'>DARPA Internet Embedded in GEM-N + Camera &amp; Optical Firmware Vault</span>")
        s = Gtk.Label(
            label="Embeds the 1969 ARPANET 4-Node IMP packet-switching lineage, TCP/IP, BGP-4 + RPKI ROA hijack defense, DNS resolution, Halbwachs loop-free invariants, and your authenticated Google Drive Camera / AXIS / Optical Firmware archive strictly for defensive static inspection."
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

        self._rfc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for r in DARPA_RFC_ATLAS:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_markup(f"<b>{_html.escape(r['rfc'])} ({r['year']})</b> - {_html.escape(r['title'])}  <span size='small' alpha='72%'>[{_html.escape(r['layer'])}]</span>")
            dl = Gtk.Label(label=r["summary"])
            dl.set_xalign(0.0)
            dl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            self._rfc_box.pack_start(card, False, False, 0)
        outer.pack_start(self._rfc_box, False, False, 0)
        self.stack.add_named(scr, "atlas")

    def _build_sim_tab(self) -> None:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)

        hdr = Gtk.Label()
        hdr.set_xalign(0.0)
        hdr.set_markup("<span size='large' weight='bold'>GEM-N Synchronous ARPANET Packet-Switching, TCP AIMD, BGP RPKI &amp; DNS Lab</span>")
        box.pack_start(hdr, False, False, 0)

        row = Gtk.FlowBox()
        row.set_selection_mode(Gtk.SelectionMode.NONE)
        row.set_column_spacing(6)
        row.set_row_spacing(6)
        for lbl, fn in (
            ("Route UCLA -> GEM-N", self._sim_route_normal),
            ("Cut UCSB-IXP Link & Reroute", self._sim_cut_reroute),
            ("TCP 3-Way + AIMD cwnd", self._sim_tcp),
            ("BGP RPKI Hijack Test", self._sim_bgp),
            ("DNS Iterative Trace", self._sim_dns),
        ):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gem-ibm-pill")
            b.connect("clicked", lambda _b, f=fn: f())
            row.add(b)
        box.pack_start(row, False, False, 0)

        scr = Gtk.ScrolledWindow()
        scr.set_vexpand(True)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.get_style_context().add_class("gem-ibm-mono")
        self._sim_buf = tv.get_buffer()
        scr.add(tv)
        box.pack_start(scr, True, True, 0)
        self.stack.add_named(box, "sim")
        self._sim_route_normal()

    def _build_bridge_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)
        scr.add(box)

        b_probe = Gtk.Button(label="Probe Live GEM-N Loopback Services (127.0.0.1)")
        b_probe.get_style_context().add_class("gem-ibm-pill")
        b_probe.get_style_context().add_class("gem-ibm-pill-active")
        b_probe.connect("clicked", lambda _b: self._probe_loopback_async())
        box.pack_start(b_probe, False, False, 0)

        self._loopback_lbl = Gtk.Label(label="Click above to inspect live GEM-N loopback TCP ports.")
        self._loopback_lbl.set_xalign(0.0)
        self._loopback_lbl.set_line_wrap(True)
        self._loopback_lbl.get_style_context().add_class("gem-ibm-mono")
        box.pack_start(self._loopback_lbl, False, False, 0)

        vh = Gtk.Label()
        vh.set_xalign(0.0)
        vh.set_markup("<span size='large' weight='bold'>Ablation Camera / Optical Vision / VMS Defensive Research Index</span>")
        box.pack_start(vh, False, False, 4)

        for v in ABLATION_CAMERA_VMS_ECOSYSTEM:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_markup(f"<b>{_html.escape(v['vendor'])}</b>")
            dl = Gtk.Label(label=v["focus"])
            dl.set_xalign(0.0)
            dl.set_line_wrap(True)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            box.pack_start(card, False, False, 0)

        self.stack.add_named(scr, "bridge")

    def _sim_route_normal(self) -> None:
        self.engine.sim.set_link_state("IMP-3-UCSB", "IXP-DARPA-CORE", True)
        r = self.engine.sim.route_packet("IMP-1-UCLA", "EDGE-GEM-N")
        self._sim_buf.set_text(
            f"=== ARPANET -> GEM-N Packet Route (All Links UP) ===\n"
            f"Path:              {' -> '.join(r['path'])}\n"
            f"Hops / RTT:        {r['hops']} hops | {r['rtt_ms']} ms | TTL remaining: {r['ttl_remaining']}\n"
            f"Kloster A_0.12:    {r['kloster_a_tau_routes']} viable routes (of {r['viable_paths_total']} loop-free)\n"
            f"Halbwachs Guards:  never_route_loop={r['halbwachs_invariants']['never_route_loop']} | always_ttl_positive={r['halbwachs_invariants']['always_ttl_positive']}\n"
            f"SHA-384 Receipt:   {r['sha384']}"
        )

    def _sim_cut_reroute(self) -> None:
        self.engine.sim.set_link_state("IMP-3-UCSB", "IXP-DARPA-CORE", False)
        r = self.engine.sim.route_packet("IMP-1-UCLA", "EDGE-GEM-N")
        self._sim_buf.set_text(
            f"=== LINK CUT: IMP-3-UCSB <-> IXP-DARPA-CORE DOWN -> AUTOMATIC REROUTE ===\n"
            f"Fallback Path:     {' -> '.join(r['path'])}\n"
            f"Hops / RTT:        {r['hops']} hops | {r['rtt_ms']} ms | TTL remaining: {r['ttl_remaining']}\n"
            f"Kloster A_0.12:    {r['kloster_a_tau_routes']} viable routes (of {r['viable_paths_total']} surviving)\n"
            f"Halbwachs Guards:  never_route_loop={r['halbwachs_invariants']['never_route_loop']}\n"
            f"SHA-384 Receipt:   {r['sha384']}"
        )

    def _sim_tcp(self) -> None:
        t = self.engine.sim.simulate_tcp_aimd(rtts=8, loss_at_rtt=5)
        lines = ["=== RFC 9293 TCP 3-Way Handshake & AIMD Congestion Control ==="] + t["handshake"] + [""]
        for row in t["trace"]:
            lines.append(f"RTT {row['rtt']:2d}: cwnd={row['cwnd_mss']:5.1f} MSS | ssthresh={row['ssthresh']:4.1f} | {row['event']}")
        self._sim_buf.set_text("\n".join(lines))

    def _sim_bgp(self) -> None:
        ok_b = self.engine.sim.validate_bgp_announcement("10.196.9.0/24", 64501, [64512, 64510, 64501])
        bad_b = self.engine.sim.validate_bgp_announcement("10.196.9.0/24", 64999, [64512, 64999])
        self._sim_buf.set_text(
            f"=== RFC 4271 BGP-4 FSM + RFC 6811 RPKI ROA Guard ===\n"
            f"1) Legit Origin AS64501 for 10.196.9.0/24: rpki={ok_b['rpki_status']} | accepted={ok_b['route_accepted']} | {ok_b['halbwachs_invariant']}\n"
            f"2) Hijack Attempt AS64999 for 10.196.9.0/24: rpki={bad_b['rpki_status']} | accepted={bad_b['route_accepted']} | {bad_b['halbwachs_invariant']}"
        )

    def _sim_dns(self) -> None:
        d = self.engine.sim.trace_dns_resolution("www.nuclide-research.com")
        self._sim_buf.set_text("=== RFC 1035 DNS Iterative Resolution Trace ===\n" + "\n".join(d["steps"]))

    def _probe_loopback_async(self) -> None:
        self._loopback_lbl.set_text("Probing local GEM-N loopback services (127.0.0.1)...")

        def _w() -> None:
            inv = self.engine.build_inventory(probe_ports=True)

            def _a() -> bool:
                if not self._destroyed:
                    lines = [
                        f"  [{'ONLINE ' if p['online'] else 'OFFLINE'}] 127.0.0.1:{p['port']}  {p['label']}"
                        for p in inv["loopback_services"]
                    ]
                    devs = ", ".join(inv["local_v4l2_devices"]) or "none detected"
                    self._loopback_lbl.set_text(
                        "GEM-N Loopback Services:\n" + "\n".join(lines) + f"\n\nLocal V4L2 Optical Devices: {devs}"
                    )
                return False

            self._GLib.idle_add(_a)

        threading.Thread(target=_w, daemon=True).start()

    def _populate_overview(self) -> None:
        Gtk = self._Gtk
        inv = self.engine.build_inventory(probe_ports=False)
        c = inv["counts"]
        for ch in list(self._kpi_grid.get_children()):
            self._kpi_grid.remove(ch)
        kpis = [
            ("DARPA Internet Core", f"{c['rfcs']} RFCs / {c['arpanet_nodes']} IMP nodes", "ARPANET 1969 -> TCP/IP -> BGP RPKI -> QUIC"),
            ("Camera & FW Drive", f"{c['gdrive_indexed_items']} items / {c['gdrive_indexed_human']}" if c["gdrive_indexed_items"] else "Ready to Sync", f"{c['gdrive_roots']} Drive vaults (AXIS, VMS, FW)"),
            ("Optical & Hardware", f"{c['local_v4l2_devices']} V4L2 | {c['camera_vms_vendors']} VMS families", "Defensive static SBOM/MIB/FW inspection only"),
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


__all__ = ["DARPA_INTERNET_APP_CSS", "GEM_DARPA_INTERNET_APP_CONTRACT", "GemDarpaInternetAppView"]
